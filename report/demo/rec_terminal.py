"""LIVE C for the demo video: the frozen rule detector and the frozen behaviour classifier running on the
collected data, rendered as a terminal animation.

    python report/demo/rec_terminal.py            # -> report/demo/out/live_terminal.mp4

Runs the real code (detect.main, classifier.score) with their output folders redirected to report/demo/build/,
so the committed results/ are never touched. Everything shown is redacted: no IP address, e-mail or account
name can appear (only browser/provider groups and modes).
"""
import contextlib
import csv
import io
import re
import sys
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
TMP = HERE / "build" / "tmp_results"
OUT = HERE / "out" / "live_terminal.mp4"
W, H, FPS = 1920, 960, 30
BG, FG, DIM, OK, PROMPT = (18, 22, 30), (220, 225, 232), (130, 140, 155), (120, 200, 120), (97, 175, 239)
FONT = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 25)
FONTB = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 25)
LH = 31

IP = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
MAIL = re.compile(r"\S+@\S+")
USER = re.compile(r"\b(?:bm|bg)_[a-z]{3}_\w+\b")


PATH = re.compile(r"\s*->\s*[A-Za-z]:\\\S.*$|\s*->\s*/\S.*$")     # local output folders (contain the OS user name)


def redact(s):
    return USER.sub("<account>", MAIL.sub("<e-mail>", IP.sub("<ip>", PATH.sub("", s))))


def run_detect():
    import detect
    detect.OUT = TMP / "detection"
    detect.OUT.mkdir(parents=True, exist_ok=True)
    buf = io.StringIO()
    sys.argv = ["detect.py", "--since", "2026-11-22"]
    with contextlib.redirect_stdout(buf):
        detect.main()
    lines = [redact(l) for l in buf.getvalue().splitlines() if l.strip()][-2:]
    rows = list(csv.DictReader((detect.OUT / "cohort_summary.csv").open(encoding="utf-8")))
    name = {"local": "local", "browserless": "browserless", "steel": "steel", "browserbase": "browserbase",
            "hyperbrowser": "hyperbrowser", "human": "volunteers"}
    lines += ["", f"{'browser':<13}{'account type':<14}{'browser':>9}{'network':>9}{'behaviour':>11}{'detected':>10}"]
    for r in rows:
        mode = "human" if r["group"] == "human" else ("scripted" if r["mode"] == "naive" else "LLM-driven")
        lines.append(f"{name.get(r['group'], 'other'):<13}{mode:<14}{float(r['browser_day_rate']):>9.2f}"
                     f"{float(r['network_day_rate']):>9.2f}{float(r['behaviour_day_rate']):>11.2f}"
                     f"{r['detected'] + '/' + r['subjects']:>10}")
    return lines


def run_classifier():
    import classifier
    classifier.OUT = TMP / "classifier"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        classifier.score("2026-11-25", since_ms=classifier._ms("2026-11-25 19:25"))
    text = buf.getvalue()
    m = re.search(r"## full model\n(.*?)(?:\n\n|\Z)", text, re.S)
    out = []
    for l in (m.group(1) if m else "").splitlines():
        if l.startswith("|---") or not l.startswith("|"):
            continue
        c = [x.strip() for x in l.strip("|").split("|")]
        if c[0] == "Group":
            out.append(f"{'browser':<14}{'account type':<14}{'windows':>9}{'flagged as bot':>17}")
            continue
        mode = {"naive": "scripted", "humanized": "LLM-driven", "human": "human"}.get(c[1], c[1])
        out.append(f"{redact(c[0]):<14}{mode:<14}{c[2]:>9}{c[3]:>17}")
    return out


def script():
    det = run_detect()
    clf = run_classifier()
    return [("cmd", "python detect.py --since 2026-11-22"),
            ("note", "# 13 frozen rules over the nightly server exports (flagged-day rate per layer)"),
            *[("out", l) for l in det], ("gap", ""),
            ("cmd", 'python classifier.py score --from 2026-11-25 --since "2026-11-25 19:25"'),
            ("note", "# frozen classifier v1, Test 4 evening (humanizer v3); threshold = 95% of humans pass"),
            *[("out", l) for l in clf]]


def render(items):
    frames, shown = [], []
    def draw(cursor_line=None):
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, W, 44], fill=(38, 44, 56))
        for i, c in enumerate([(237, 106, 94), (245, 191, 79), (98, 197, 84)]):
            d.ellipse([22 + i * 30, 13, 40 + i * 30, 31], fill=c)
        d.text((W / 2, 22), "analysis host  —  cloudbrowser testbed", font=FONT, fill=DIM, anchor="mm")
        vis = shown[-((H - 70) // LH):]
        for i, (kind, text) in enumerate(vis):
            y = 60 + i * LH
            if kind == "cmd":
                d.text((30, y), "$", font=FONTB, fill=PROMPT)
                d.text((58, y), text, font=FONTB, fill=FG)
            else:
                col = DIM if kind == "note" else (OK if "LLM-driven" in text else FG)
                d.text((30, y), text, font=FONT, fill=col)
        if cursor_line is not None and vis:
            kind, text = vis[-1]
            x = 58 + d.textlength(text, font=FONTB)
            d.rectangle([x + 4, 60 + (len(vis) - 1) * LH + 4, x + 16, 60 + (len(vis) - 1) * LH + 28], fill=FG)
        return img
    for kind, text in items:
        if kind == "cmd":
            for k in range(0, len(text) + 1, 2):           # typing, ~60 chars/s
                shown_now = shown + [("cmd", text[:k])]
                saved, shown[:] = shown[:], shown_now
                frames.append(draw(cursor_line=True))
                shown[:] = saved
            shown.append(("cmd", text))
            frames += [draw()] * int(FPS * 0.9)               # "running..."
        elif kind == "gap":
            shown.append((kind, text))
            frames += [draw()] * int(FPS * 1.8)               # let the detector table be read
        else:
            shown.append((kind, text))
            frames += [draw()] * (6 if kind == "out" else 12)
    frames += [draw()] * int(FPS * 4)
    return frames


def main():
    items = script()
    for k, t in items:
        print(("$ " if k == "cmd" else "  ") + t)
    frames = render(items)
    OUT.parent.mkdir(exist_ok=True)
    w = imageio_ffmpeg.write_frames(str(OUT), (W, H), fps=FPS, codec="libx264", quality=8, macro_block_size=1,
                                    output_params=["-pix_fmt", "yuv420p"])
    w.send(None)
    for f in frames:
        w.send(f.tobytes())
    w.close()
    print(f"wrote {OUT}  ({len(frames) / FPS:.1f} s)")


if __name__ == "__main__":
    main()
