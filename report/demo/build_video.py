"""Assemble the demo video from slides, live clips and the narration.

    python report/demo/build_video.py                 # silent preview (estimated timings) -> out/demo_preview.mp4
    python report/demo/build_video.py --captions      # same, with burned-in narration captions
    (put audio/S1.* ... audio/S9.* in place)          # -> out/demo_final.mp4, each segment fitted to its recording

Inputs: script.md (narration text per segment), audio/S*.{m4a,mp3,wav,...} (optional), build/diag_*.png
(render_diagrams.py), report figures (report/figures/*.png), live clips out/live_*.mp4 (rec_*.py; a placeholder slate
is shown for any clip not recorded yet). Also writes out/demo.srt. Needs imageio-ffmpeg (pip).
"""
import argparse
import math
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIGS = ROOT / "report" / "figures"
BUILD = HERE / "build"
OUT = HERE / "out"
AUDIO = HERE / "audio"
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1920, 1080, 30
HEAD, FOOT = 96, 0                      # header bar height; footer reserved by captions when enabled

FD = "C:/Windows/Fonts/"
def font(name, size):
    return ImageFont.truetype(FD + name, size)
F_HEAD = font("segoeuib.ttf", 40)
F_TAG = font("segoeui.ttf", 26)
F_CAP = font("segoeui.ttf", 36)
F_KEY = font("segoeuib.ttf", 34)
NAVY, ACCENT, GREY = (22, 41, 66), (178, 34, 34), (110, 110, 110)


# ---------------------------------------------------------------- helpers
def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def header(img, title, tag=""):
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, HEAD], fill=NAVY)
    d.rectangle([0, HEAD - 5, W, HEAD], fill=ACCENT)
    d.text((48, HEAD // 2 - 3), title, font=F_HEAD, fill="white", anchor="lm")
    d.text((W - 48, HEAD // 2 - 3), tag or "PEC Chandigarh  ·  Group 51", font=F_TAG, fill=(200, 210, 225), anchor="rm")


def keybar(img, text):
    if not text:
        return
    d = ImageDraw.Draw(img)
    tw = d.textlength(text, font=F_KEY)
    x0, y0 = (W - tw) / 2 - 30, H - 92
    d.rounded_rectangle([x0, y0, x0 + tw + 60, y0 + 60], radius=14, fill=(255, 247, 230), outline=(230, 160, 60), width=3)
    d.text((W / 2, y0 + 30), text, font=F_KEY, fill=(120, 60, 0), anchor="mm")


def fit(im, bw, bh):
    s = min(bw / im.width, bh / im.height)
    return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)


# ---------------------------------------------------------------- shots
class Shot:
    weight = 1.0
    def frame(self, t, dur):
        raise NotImplementedError


class Card(Shot):
    def __init__(self, lines, weight=1.0):
        self.lines, self.weight = lines, weight
        self.img = Image.new("RGB", (W, H), NAVY)
        d = ImageDraw.Draw(self.img)
        d.rectangle([0, H - 14, W, H], fill=ACCENT)
        y = sum(l[2] for l in lines) * -0.5 + H / 2
        for text, fnt, gap, col in lines:
            d.text((W / 2, y + gap / 2), text, font=fnt, fill=col, anchor="mm")
            y += gap

    def frame(self, t, dur):
        return self.img


class Picture(Shot):
    """A still (figure or diagram) with an optional slow pan/zoom through keyframes (t_frac, cx, cy, zoom)."""
    def __init__(self, path, title, key=None, keys=None, weight=1.0, tag=""):
        self.title, self.key, self.weight, self.tag = title, key, weight, tag
        self.keys = keys or [(0, 0.5, 0.5, 1.0), (1, 0.5, 0.5, 1.0)]
        top, bottom = HEAD + 24, H - (110 if key else 30)
        self.box = (60, top, W - 60, bottom)
        bw, bh = self.box[2] - self.box[0], self.box[3] - self.box[1]
        src = Image.open(path).convert("RGB")
        self.base = fit(src, bw * 2, bh * 2)               # 2x for sharp zooms
        self.bw, self.bh = bw, bh

    def frame(self, t, dur):
        f = t / dur if dur else 0
        k = self.keys
        i = max(j for j in range(len(k)) if k[j][0] <= f) if f >= k[0][0] else 0
        a, b = k[i], k[min(i + 1, len(k) - 1)]
        u = ease((f - a[0]) / (b[0] - a[0])) if b[0] > a[0] else 0
        cx, cy, z = (a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u, a[3] + (b[3] - a[3]) * u)
        bw2, bh2 = self.base.size
        cw, ch = bw2 / z, bh2 / z
        x0 = min(max(0, cx * bw2 - cw / 2), bw2 - cw)
        y0 = min(max(0, cy * bh2 - ch / 2), bh2 - ch)
        crop = self.base.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch)))
        crop = crop.resize((bw2 // 2, bh2 // 2), Image.BILINEAR)
        img = Image.new("RGB", (W, H), "white")
        img.paste(crop, (self.box[0] + (self.bw - crop.width) // 2, self.box[1] + (self.bh - crop.height) // 2))
        header(img, self.title, self.tag)
        keybar(img, self.key)
        return img


class Clip(Shot):
    """A recorded clip, time-fitted to the shot: sped up (max 3x) or frozen on its last frame."""
    def __init__(self, path, title, key=None, weight=1.0, max_speed=3.0, cut=None, tail=0.8):
        self.path, self.title, self.key, self.weight, self.max_speed = Path(path), title, key, weight, max_speed
        self.cut, self.tail = cut, tail               # cut=(from_s, to_s) removed; tail = hold on the last frame
        self.reader = None

    def _open(self, dur):
        meta_reader = imageio_ffmpeg.read_frames(str(self.path))
        meta = next(meta_reader)
        meta_reader.close()
        self.size, self.src_fps = meta["size"], meta["fps"] or 25
        self.src_dur = meta.get("duration") or 1
        self.eff = self.src_dur - (self.cut[1] - self.cut[0] if self.cut else 0)
        self.speed = min(self.max_speed, max(1.0, self.eff / max(1.0, dur - self.tail)))
        self.reader = imageio_ffmpeg.read_frames(str(self.path))
        next(self.reader)
        self.idx, self.cur = -1, None

    def frame(self, t, dur):
        if not self.path.exists():
            return slate(self.title, f"live clip not recorded yet: {self.path.name}")
        if self.reader is None:
            self._open(dur)
        ts = t * self.speed
        if self.cut and ts >= self.cut[0]:
            ts += self.cut[1] - self.cut[0]
        want = int(ts * self.src_fps)
        while self.idx < want:
            try:
                buf = next(self.reader)
            except StopIteration:
                break
            self.idx += 1
            self.cur = Image.frombytes("RGB", self.size, buf)
        img = Image.new("RGB", (W, H), (236, 239, 243))
        if self.cur is not None:
            top, bottom = HEAD + 18, H - (104 if self.key else 18)
            fr = fit(self.cur, W - 80, bottom - top)
            x, y = (W - fr.width) // 2, top + (bottom - top - fr.height) // 2
            ImageDraw.Draw(img).rectangle([x - 3, y - 3, x + fr.width + 2, y + fr.height + 2], fill=(160, 170, 180))
            img.paste(fr, (x, y))
        header(img, self.title, "LIVE RECORDING" + (f"  ·  {self.speed:.1f}x" if self.speed > 1.05 else "")
               + (f"  ·  {self.cut[1] - self.cut[0]:.0f} s idle wait cut" if self.cut else ""))
        keybar(img, self.key)
        return img


def slate(title, msg):
    img = Image.new("RGB", (W, H), (236, 239, 243))
    header(img, title)
    ImageDraw.Draw(img).text((W / 2, H / 2), msg, font=F_CAP, fill=GREY, anchor="mm")
    return img


class Answers(Shot):
    ROWS = [("RQ1  Which browser?", "Cloud ~10x slower (35–42 s vs 3.3 s); reliability separated providers in the main runs;\nBrowserbase and Browserless tie at the top."),
            ("RQ2  Can agents evade?", "Behaviour: yes (frozen classifier flags 0.5–3.7%).\nOverall: mostly no — provider fingerprint and datacentre IP still flag most of them."),
            ("RQ3  What still separates them?", "Peak speed, step entropy, pre-click motion, path turning: retrained once, the classifier\ncatches about 99% of windows from this agent family, including the maximal humanizer."),
            ("RQ4  Does TLS (JA4) help?", "No — the cloud browsers we captured share real Chrome's TLS cipher fingerprint.")]

    def __init__(self, weight=1.0):
        self.weight = weight
        img = Image.new("RGB", (W, H), "white")
        header(img, "Answers to the research questions")
        d = ImageDraw.Draw(img)
        y = HEAD + 70
        fq, fa = font("segoeuib.ttf", 38), font("segoeui.ttf", 33)
        for q, a in self.ROWS:
            d.rounded_rectangle([80, y - 18, W - 80, y + 172], radius=16, fill=(244, 247, 251), outline=(205, 215, 228), width=2)
            d.text((120, y + 10), q, font=fq, fill=NAVY)
            d.multiline_text((120, y + 70), a, font=fa, fill=(40, 40, 40), spacing=10)
            y += 215
        self.img = img

    def frame(self, t, dur):
        return self.img


class Features(Shot):
    """The key finding: features that separate agentic from human motion (adaptive classifier v2 importances,
    results/classifier/adaptive.md)."""
    ROWS = [("speed_p90", 0.154, "peak pointer speed"), ("step_entropy", 0.143, "variety of step lengths"),
            ("preclick_moves", 0.106, "tiny movements just before a click"), ("speed_mean", 0.093, "average pointer speed"),
            ("turn_mean", 0.070, "how sharply the path turns"), ("jerk_std", 0.062, "smoothness of acceleration")]

    def __init__(self, weight=1.0):
        self.weight = weight
        img = Image.new("RGB", (W, H), "white")
        header(img, "Key finding: the behavioural features that still give agents away")
        d = ImageDraw.Draw(img)
        fm, fn, fv = font("consolab.ttf", 36), font("segoeui.ttf", 32), font("segoeuib.ttf", 32)
        x0, bx, bmax, y = 120, 560, 900, HEAD + 110
        d.text((x0, y - 60), "Importance in the retrained classifier (random forest)", font=F_TAG, fill=GREY)
        for name, v, meaning in self.ROWS:
            d.text((x0, y + 22), name, font=fm, fill=NAVY, anchor="lm")
            w = int(bmax * v / self.ROWS[0][1])
            d.rounded_rectangle([bx, y, bx + w, y + 44], radius=8, fill=(0, 114, 178))
            d.text((bx + w + 16, y + 22), f"{v:.3f}", font=fv, fill=(0, 80, 130), anchor="lm")
            d.text((bx + 14, y + 70), meaning, font=fn, fill=(70, 70, 70), anchor="lm")
            y += 128
        self.img = img
        keybar(self.img, "Measured on this agent family; an unseen humanizer is future work")

    def frame(self, t, dur):
        return self.img


# ---------------------------------------------------------------- storyboard
def F(name):
    return FIGS / f"{name}.png"


def D(name):
    return BUILD / f"diag_{name}.png"


def segments():
    title = Card([("Comparative Analysis of Cloud Browsers for", font("segoeuib.ttf", 64), 86, "white"),
                  ("Automated Social-Media Agents", font("segoeuib.ttf", 64), 110, "white"),
                  ("Performance, Reliability and Bot-Detection Resistance", font("segoeui.ttf", 40), 120, (210, 220, 235)),
                  ("Rishika Rai  ·  Tejas Kaur  ·  Payal Jindal  ·  Owais Raza Khan", font("segoeui.ttf", 36), 64, "white"),
                  ("Guide: Dr. Manish Kumar  ·  Department of CSE  ·  Group 51", font("segoeui.ttf", 32), 56, (190, 200, 215)),
                  ("Punjab Engineering College (Deemed to be University), Chandigarh", font("segoeui.ttf", 32), 56, (190, 200, 215))])
    end = Card([("Thank you", font("segoeuib.ttf", 80), 130, "white"),
                ("Rishika Rai  ·  Tejas Kaur  ·  Payal Jindal  ·  Owais Raza Khan", font("segoeui.ttf", 36), 70, (210, 220, 235)),
                ("Guide: Dr. Manish Kumar  ·  PEC Chandigarh", font("segoeui.ttf", 32), 60, (190, 200, 215))])
    arch_keys = [(0.00, 0.5, 0.5, 1.0), (0.12, 0.5, 0.5, 1.0), (0.30, 0.27, 0.48, 1.75), (0.45, 0.27, 0.48, 1.75),
                 (0.60, 0.78, 0.45, 1.75), (0.75, 0.78, 0.45, 1.75), (0.88, 0.5, 0.86, 1.45), (1.0, 0.5, 0.5, 1.0)]
    return [
        ("S1", 15, [title]),
        ("S2", 20, [Picture(D("overview"), "Three account types, five browsers, one layered detector")]),
        ("S3", 25, [Picture(D("arch"), "System architecture: one experiment, ten data flows", keys=arch_keys)]),
        ("S4", 30, [Clip(OUT / "live_registration.mp4", "Workload A: identical registration script on every browser",
                         max_speed=4.5, key="All five at once here; benchmark medians at concurrency 1 (n = 5–6 each): local 3.3 s vs cloud 35–42 s")]),
        ("S5", 35, [Picture(F("fig_phase_breakdown"), "Where registration time goes", weight=6.9, key="CDP round trip: ~0.3 s each, several per action"),
                    Picture(F("fig_scaling"), "Why cloud anyway: the local host runs out of resources", weight=18.6,
                            key="~375 MB RAM per local browser; 16 sessions: 97% CPU, 95% RAM, throughput falls"),
                    Picture(F("fig_success_failures"), "Reliability", weight=4.0, key="Main runs (levels 1/2/4): provider failures were at connect"),
                    Picture(F("fig_eval_matrix"), "Browser Evaluation Matrix", weight=5.9, key="Browserbase and Browserless tie at the top")]),
        ("S6", 30, [Clip(OUT / "live_compare.mp4", "Workload B: scripted bot (left) vs LLM-driven agent (right)",
                         cut=(20.5, 37.5), tail=1.2)]),
        ("S7", 28, [Clip(OUT / "live_terminal.mp4", "Running the rule detector and the first classifier", weight=1.9,
                         key="Test 4 overall: 3.7% of LLM-driven windows flagged (7 of 191); scripted 100%"),
                    Picture(F("fig_detect_layers"), "Rule detector by layer",
                            key="Behaviour rules mostly passed; browser fingerprint and datacentre IP still flag most agents", weight=0.85)]),
        ("S8", 35, [Picture(F("fig_classifier_nights"), "Retrained once, the classifier catches about 99% on unseen evenings", weight=10.5,
                            key="Frozen v1: 0.5–3.7%  ·  saved v2, unseen evenings: 98.9–99.0%  ·  Test-1-only retrain: 98.4–100%"),
                    Features(weight=9.5),
                    Picture(F("fig_humanizer_v3"), "Maximal humanizer (v3): the features barely moved", weight=7.5,
                            key="Sampling interval stays at 16 ms (one frame at 60 Hz) vs 11 ms for volunteers")]),
        ("S9", 20, [Answers(weight=4.2), end]),
    ]


# ---------------------------------------------------------------- narration
def script_text():
    s = (HERE / "script.md").read_text(encoding="utf-8")
    out = {}
    for m in re.finditer(r"^### (S\d+).*?\n(.*?)(?=^### |\Z)", s, re.S | re.M):
        body = [l for l in m.group(2).strip().splitlines() if l.strip() and not re.match(r"\*[^*]", l)]
        out[m.group(1)] = " ".join(x.strip() for x in body).replace("**", "")
    return out


AUDIO_EXT = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".flac", ".mp4", ".webm", ".3gp", ".amr"}


def audio_for(sid):
    for p in sorted(AUDIO.glob(f"{sid}.*")) if AUDIO.exists() else []:
        if p.suffix.lower() in AUDIO_EXT:
            return (p, None, None)
    return None


def single_recording():
    """One continuous narration file (audio/narration.* or the only audio file in audio/)."""
    if not AUDIO.exists():
        return None
    files = [p for p in AUDIO.iterdir() if p.suffix.lower() in AUDIO_EXT and not re.match(r"S\d+\.", p.name)]
    named = [p for p in files if p.stem.lower() == "narration"]
    return (named or files or [None])[0]


def parse_t(s):
    parts = [float(x) for x in s.strip().split(":")]
    return sum(v * 60 ** i for i, v in enumerate(reversed(parts)))


def split_single(path, sids, text):
    """Split one recording into segments at the N-1 longest pauses (the narrator leaves ~3 s between segments).
    audio/markers.txt (one cut time per line, seconds or m:ss) overrides the detection."""
    total = media_seconds(path)
    n = len(sids)
    mk = AUDIO / "markers.txt"
    if mk.exists():
        cuts = sorted(parse_t(l) for l in mk.read_text(encoding="utf-8").splitlines() if l.strip() and not l.startswith("#"))
        if len(cuts) != n - 1:
            raise SystemExit(f"markers.txt has {len(cuts)} cut times; {n - 1} are needed for {n} segments")
        bounds = [0.0] + cuts + [total]
        spans = [(bounds[i], bounds[i + 1]) for i in range(n)]
        how = "markers.txt"
    else:
        r = subprocess.run([FFMPEG, "-i", str(path), "-af", "silencedetect=noise=-35dB:d=0.9", "-f", "null", "-"],
                           capture_output=True, text=True)
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
        gaps = [(s, e) for s, e in zip(starts, ends)]
        lead = next((e for s, e in gaps if s < 0.3), 0.0)
        trail = next((s for s, e in gaps if e > total - 0.3), total)
        inner = [g for g in gaps if g[0] >= 0.3 and g[1] <= total - 0.3]
        if len(inner) < n - 1:
            raise SystemExit(f"found only {len(inner)} clear pauses in {path.name}; {n - 1} are needed. Leave ~3 s of "
                             f"silence between segments, or list the {n - 1} cut times in audio/markers.txt")
        cut = sorted(sorted(inner, key=lambda g: g[1] - g[0], reverse=True)[:n - 1])
        edges = [(max(0.0, lead - 0.15), None)] + [(g[0], g[1]) for g in cut] + [(None, min(total, trail + 0.15))]
        spans = [(edges[i][1] - 0.15 if i else edges[0][0], edges[i + 1][0] + 0.15 if i < n - 1 else edges[-1][1])
                 for i in range(n)]
        how = "pauses"
    print(f"single recording {path.name} ({total:.1f} s) split at {how}:")
    for sid, (s, e) in zip(sids, spans):
        words = len(text.get(sid, "").split())
        rate = words / max(e - s, 0.1) * 60
        flag = "" if 90 <= rate <= 200 else "   <-- check this cut"
        print(f"  {sid}: {int(s // 60)}:{s % 60:05.2f} - {int(e // 60)}:{e % 60:05.2f}  ({e - s:5.1f} s, {words} words, "
              f"{rate:.0f} wpm){flag}")
    return {sid: (path, s, e) for sid, (s, e) in zip(sids, spans)}


def media_seconds(p):
    r = subprocess.run([FFMPEG, "-i", str(p)], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else None


def srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def caption_cues(text, start, dur):
    sents = [x.strip() for x in re.split(r"(?<=[.!?:])\s+", text) if x.strip()]
    total = sum(len(x) for x in sents) or 1
    cues, t = [], start + 0.3
    for x in sents:
        d = (dur - 0.6) * len(x) / total
        cues.append((t, t + d, x))
        t += d
    return cues


def draw_caption(img, text):
    d = ImageDraw.Draw(img, "RGBA")
    words, lines, cur = text.split(), [], ""
    for w in words:
        if d.textlength(cur + " " + w, font=F_CAP) > W - 360 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    lh = 48
    y0 = H - 40 - lh * len(lines)
    d.rectangle([140, y0 - 14, W - 140, H - 26], fill=(0, 0, 0, 165))
    for i, l in enumerate(lines):
        d.text((W / 2, y0 + i * lh + lh / 2), l, font=F_CAP, fill="white", anchor="mm")


# ---------------------------------------------------------------- build
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--captions", action="store_true", help="burn narration captions into the video")
    ap.add_argument("--only", nargs="*", help="render only these segments (e.g. S3 S4) for a quick check")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    text = script_text()
    segs = [s for s in segments() if not a.only or s[0] in a.only]
    plan, t0, have_audio = [], 0.0, False
    one = single_recording()
    pieces = split_single(one, [s[0] for s in segments()], text) if one else {}
    for sid, est, shots in segs:
        ap_ = pieces.get(sid) or audio_for(sid)
        if ap_:
            p, s, e = ap_
            dur = ((e - s) if s is not None else media_seconds(p)) + 0.6
        else:
            dur = est
        have_audio |= bool(ap_)
        plan.append((sid, t0, dur, shots, ap_))
        t0 += dur
    total = t0
    final = have_audio and not a.only
    name = "demo_final.mp4" if final else ("demo_preview.mp4" if not a.only else f"demo_{'_'.join(a.only)}.mp4")
    print(f"{len(plan)} segments, {total:.1f} s ({int(total // 60)}:{total % 60:04.1f}); audio: {'yes' if have_audio else 'none (silent preview)'}")

    cues = []
    for sid, st, dur, _, _ in plan:
        cues += caption_cues(text.get(sid, ""), st, dur)
    (OUT / "demo.srt").write_text("".join(f"{i + 1}\n{srt_time(s)} --> {srt_time(e)}\n{x}\n\n"
                                          for i, (s, e, x) in enumerate(cues)), encoding="utf-8")

    cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    audio_inputs = [(st, p) for _, st, _, _, p in plan if p]
    for _, (p, s, e) in audio_inputs:
        cmd += (["-ss", f"{s:.3f}", "-to", f"{e:.3f}"] if s is not None else []) + ["-i", str(p)]
    if audio_inputs:
        parts = [f"[{i + 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={int((st + 0.3) * 1000)}:all=1[a{i}]"
                 for i, (st, _) in enumerate(audio_inputs)]
        mix = "".join(f"[a{i}]" for i in range(len(audio_inputs)))
        cmd += ["-filter_complex", ";".join(parts) + f";{mix}amix=inputs={len(audio_inputs)}:normalize=0[aout]",
                "-map", "0:v", "-map", "[aout]", "-c:a", "aac", "-b:a", "160k"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p", "-t", f"{total:.2f}",
            "-movflags", "+faststart", str(OUT / name)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for sid, st, dur, shots, _ in plan:
        wsum = sum(s.weight for s in shots)
        bounds, acc = [], 0.0
        for s in shots:
            d = dur * s.weight / wsum
            bounds.append((acc, d, s))
            acc += d
        n = int(round(dur * FPS))
        for k in range(n):
            t = k / FPS
            off, d, shot = next((b for b in bounds if t < b[0] + b[1]), bounds[-1])
            img = shot.frame(t - off, d)
            if a.captions:
                img = img.copy()
                g = st + t
                cue = next((x for s_, e_, x in cues if s_ <= g < e_), None)
                if cue:
                    draw_caption(img, cue)
            enc.stdin.write(img.tobytes())
        print(f"  {sid}: {dur:5.1f} s")
    enc.stdin.close()
    enc.wait()
    print(f"wrote {OUT / name}  and  {OUT / 'demo.srt'}")


if __name__ == "__main__":
    main()
