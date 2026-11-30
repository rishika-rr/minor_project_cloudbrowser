"""LIVE A for the demo video: every browser runs the identical Workload A registration at the same time,
captured live and composed into one grid with per-browser timers.

    python report/demo/rec_registration.py [--providers local browserless steel browserbase hyperbrowser]
                                           [--per-browser 1]
    -> report/demo/out/live_registration.mp4

Uses benchmark_register.register_one UNCHANGED. Its log and throw-away credentials are redirected to
logs/demo_benchmark.jsonl and state/demo_accounts.jsonl, so the study's logs/benchmark.jsonl is never touched.
Frames come from CDP Page.startScreencast (works for local and remote browsers). Needs the Mailpit SSH tunnel
(see README). Cost: one registration (~45 s of browser time) per cloud provider.
"""
import argparse
import asyncio
import io
import json
import sys
import time
import uuid
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv                                   # noqa: E402
load_dotenv(ROOT / ".env")
import benchmark_register as BR                                  # noqa: E402
import harness as H                                              # noqa: E402
from playwright.async_api import async_playwright                # noqa: E402

BR.BENCH_LOG = ROOT / "logs" / "demo_benchmark.jsonl"
BR.CREDS = ROOT / "state" / "demo_accounts.jsonl"
OUT = HERE / "out" / "live_registration.mp4"
NAME = {"local": "Local Chromium", "browserless": "Browserless", "steel": "Steel",
        "browserbase": "Browserbase", "hyperbrowser": "Hyperbrowser"}
COL = {"local": (85, 85, 85), "browserless": (0, 114, 178), "steel": (230, 159, 0),
       "browserbase": (0, 158, 115), "hyperbrowser": (204, 121, 167)}

TILES = {}            # tile id -> {"provider", "t_open", "frames": [(t, jpeg)], "nav": [(t, label)], "t_end", ...}
_orig_open = H.open_browser


def phase_of(url):
    if "/auth/sign_up" in url:
        return "sign-up form"
    if "confirmation" in url:
        return "confirming e-mail"
    if "/auth/sign_in" in url:
        return "logging in"
    if "/auth/setup" in url or "/auth" in url:
        return "account set-up"
    if "/home" in url or url.rstrip("/").endswith(".com"):
        return "logged in"
    return ""


def tile_for(provider):
    k = sum(1 for t in TILES.values() if t["provider"] == provider)
    tid = f"{provider}#{k}"
    TILES[tid] = {"provider": provider, "t_open": time.time(), "frames": [], "nav": [], "t_end": None}
    return tid


async def open_and_capture(pw, provider, storage_state, headed=False):
    tid = tile_for(provider)
    tile = TILES[tid]
    try:
        browser, ctx, page, connect_ms = await _orig_open(pw, provider, storage_state, headed)
    except Exception as e:
        tile["t_end"], tile["error"] = time.time(), f"{type(e).__name__}: {str(e)[:160]}"
        raise
    tile["t_connected"] = time.time()
    browser._demo_tile = tid
    page.on("framenavigated", lambda fr: fr == page.main_frame and tile["nav"].append((time.time(), phase_of(fr.url))))
    try:
        cdp = await ctx.new_cdp_session(page)

        def on_frame(ev):
            tile["frames"].append((time.time(), ev["data"]))
            asyncio.ensure_future(cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]}))
        cdp.on("Page.screencastFrame", on_frame)
        await cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 70, "maxWidth": 1280, "maxHeight": 800})
    except Exception as e:                           # fallback: poll screenshots
        print(f"  {tid}: screencast unavailable ({type(e).__name__}); polling screenshots")

        async def poll():
            while tile["t_end"] is None and not page.is_closed():
                try:
                    tile["frames"].append((time.time(), await page.screenshot(type="jpeg", quality=70)))
                except Exception:
                    pass
                await asyncio.sleep(0.3)
        asyncio.ensure_future(poll())
    return browser, ctx, page, connect_ms


H.open_browser = open_and_capture


async def record(providers, per):
    run_id = "dm" + uuid.uuid4().hex[:2]
    async with async_playwright() as pw:
        async def one(p, slot):
            t0 = time.time()
            ok = False
            try:
                ok = await BR.register_one(pw, p, run_id, 1, per, slot, "plain", False)
            finally:
                for t in TILES.values():
                    if t["provider"] == p and t["t_end"] is None and t["t_open"] >= t0 - 1:
                        t["t_end"], t["ok"] = time.time(), ok
                        break
            return ok
        res = await asyncio.gather(*[one(p, s) for p in providers for s in range(per)], return_exceptions=True)
    recs = [json.loads(l) for l in BR.BENCH_LOG.read_text(encoding="utf-8").splitlines()
            if l.strip() and f'"run": "{run_id}"' in l and '"bench_account"' in l]
    return run_id, res, recs


def compose(providers, recs, fps=15, hold=3.0):
    by_prov = {}
    for r in recs:
        by_prov.setdefault(r["provider"], []).append(r)
    tiles = sorted(TILES.items(), key=lambda kv: providers.index(kv[1]["provider"]))
    t0 = min(t["t_open"] for _, t in tiles)
    t1 = max((t["t_end"] or time.time()) for _, t in tiles) + hold
    cols = 3 if len(tiles) > 4 else 2
    rows = (len(tiles) + cols - 1) // cols
    W = 1920
    tw = W // cols - 16
    th = int(tw * 800 / 1280)
    cell = th + 58
    Hh = rows * cell + 16
    Hh += Hh % 2
    fb = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 30 if cols == 3 else 36)
    fs = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 24 if cols == 3 else 28)
    fbig = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 40)
    cache = {}

    def frame_at(tile, t):
        fr = [f for f in tile["frames"] if f[0] <= t]
        if not fr:
            return None
        key = (id(tile), len(fr))
        if key not in cache:
            data = fr[-1][1]
            raw = __import__("base64").b64decode(data) if isinstance(data, str) else data
            cache[key] = Image.open(io.BytesIO(raw)).convert("RGB").resize((tw, th), Image.BILINEAR)
        return cache[key]

    w = imageio_ffmpeg.write_frames(str(OUT), (W, Hh), fps=fps, codec="libx264", quality=8, macro_block_size=1,
                                    output_params=["-pix_fmt", "yuv420p"])
    w.send(None)
    n = int((t1 - t0) * fps)
    for k in range(n):
        t = t0 + k / fps
        img = Image.new("RGB", (W, Hh), (236, 239, 243))
        d = ImageDraw.Draw(img)
        for i, (tid, tile) in enumerate(tiles):
            p = tile["provider"]
            x, y = 8 + (i % cols) * (tw + 16), 8 + (i // cols) * cell
            d.rounded_rectangle([x, y, x + tw, y + 50], radius=10, fill=COL[p])
            d.text((x + 16, y + 25), NAME[p], font=fb, fill="white", anchor="lm")
            end = tile["t_end"] or t1
            el = max(0.0, min(t, end) - tile["t_open"])
            d.text((x + tw - 16, y + 25), f"{el:5.1f} s", font=fb, fill="white", anchor="rm")
            box = [x, y + 54, x + tw, y + 54 + th]
            im = frame_at(tile, t)
            if im is not None and t >= tile["t_open"]:
                img.paste(im, (x, y + 54))
            else:
                d.rectangle(box, fill=(250, 250, 250), outline=(200, 200, 200))
                if t >= tile["t_open"]:
                    msg = "creating session…" if p != "local" else "launching…"
                    if tile.get("error") and t >= tile["t_end"]:
                        msg = ""
                    d.text(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), msg, font=fs, fill=(120, 120, 120), anchor="mm")
            ph = [lab for (tt, lab) in tile["nav"] if tt <= t and lab]
            if ph and (tile["t_end"] is None or t < tile["t_end"]):
                lab = ph[-1]
                tl = d.textlength(lab, font=fs)
                d.rounded_rectangle([x + 12, y + 66, x + 36 + tl, y + 104], radius=8, fill=(20, 30, 50))
                d.text((x + 24, y + 85), lab, font=fs, fill="white", anchor="lm")
            if tile["t_end"] is not None and t >= tile["t_end"]:
                rec = next((r for r in by_prov.get(p, []) if r.get("status") == "ok"), None)
                l3 = ""
                if tile.get("ok") and rec:
                    l1, l2, bg = "registered", f"provider time {rec['provider_ms'] / 1000:.1f} s", (0, 128, 60)
                    if rec.get("mail_wait_ms") is not None:
                        l3 = f"e-mail verified (mail arrived in {rec['mail_wait_ms'] / 1000:.1f} s)"
                else:
                    err = tile.get("error") or next((r.get("error", "") for r in by_prov.get(p, [])), "") or "failed"
                    l1, l2 = ("free tier exhausted", "HTTP 402") if "402" in err else ("failed", err.split(":")[0][:30])
                    bg = (178, 34, 34)
                bw = max(d.textlength(l1, font=fbig), d.textlength(l2, font=fs), d.textlength(l3, font=fs)) + 48
                cx, cy = x + tw / 2, y + 54 + th / 2
                hh = 64 if l3 else 50
                d.rounded_rectangle([cx - bw / 2, cy - hh, cx + bw / 2, cy + hh], radius=14, fill=bg)
                d.text((cx, cy - hh + 34), l1, font=fbig, fill="white", anchor="mm")
                d.text((cx, cy - hh + 74), l2, font=fs, fill="white", anchor="mm")
                if l3:
                    d.text((cx, cy - hh + 106), l3, font=fs, fill=(210, 245, 215), anchor="mm")
        w.send(img.tobytes())
    w.close()
    return (t1 - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--providers", nargs="+", default=["local", "browserless", "steel", "browserbase", "hyperbrowser"])
    ap.add_argument("--per-browser", type=int, default=1)
    ap.add_argument("--recompose", action="store_true", help="re-render the video from the saved capture (no browsers)")
    a = ap.parse_args()
    cap = HERE / "build" / "registration_capture.pkl"
    if a.recompose:
        import pickle
        saved = pickle.loads(cap.read_bytes())
        TILES.update(saved["tiles"])
        dur = compose(saved["providers"], saved["recs"])
        print(f"wrote {OUT}  ({dur:.1f} s, recomposed)")
        return
    if not BR.check_mailpit():
        raise SystemExit("Mailpit not reachable on 127.0.0.1:8025: open the SSH tunnel first (README).")
    run_id, res, recs = asyncio.run(record(a.providers, a.per_browser))
    import pickle
    cap.parent.mkdir(exist_ok=True)
    cap.write_bytes(pickle.dumps({"tiles": TILES, "recs": recs, "providers": a.providers}))
    for r in recs:
        print(f"  {r['provider']:13} {r['status']:5} provider_ms={r.get('provider_ms')}  {r.get('failed_phase') or ''} "
              f"{(r.get('error') or '')[:80]}")
    OUT.parent.mkdir(exist_ok=True)
    dur = compose(a.providers, recs)
    print(f"wrote {OUT}  ({dur:.1f} s, run {run_id})")


if __name__ == "__main__":
    main()
