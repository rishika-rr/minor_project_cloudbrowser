"""LIVE B for the demo video: a scripted (naive) bot and an LLM-driven (humanized) agent working at the same
time, composed side by side with a live action log under each.

    python report/demo/rec_compare.py            # -> report/demo/out/live_compare.mp4

Uses the study's own action code unchanged (workload_b.naive_action / human_action, humanize.Human) on two
spare throw-away accounts (never a study agent). Both do scroll -> favourite -> post; the scripted bot then keeps
repeating scroll + favourite (fixed 2 s pause) until the humanized agent has finished, purely so both panels stay
active (in the study it made weighted-random choices in timed bursts). It posts only once. The study's input recorder is NOT injected (nothing
reaches the server's telemetry); a cosmetic cursor + event counter is overlaid instead. Local browser only.
"""
import asyncio
import random
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))
from dotenv import load_dotenv                                  # noqa: E402
load_dotenv(HERE.parents[1] / ".env")
import harness as H                                             # noqa: E402
import humanize as HZ                                           # noqa: E402
import workload_b as WB                                         # noqa: E402
from demo_common import CURSOR_JS, OUT, ROOT, VH, VW, spare_accounts   # noqa: E402
from playwright.async_api import async_playwright               # noqa: E402

TASKS = ["scroll", "favourite", "post"]
VID = OUT / "compare_raw"
LABEL = {"naive": {"scroll": "scroll: mouse wheel, 800 px x3", "favourite": "favourite: instant click()",
                   "post": "post: canned text, fill() + click()"},
         "human": {"scroll": "scroll: trackpad-like gestures", "favourite": "favourite: curved move, settle, click",
                   "post": "post: LLM writes text, typed key by key"}}
EVENTS = {"naive": [], "human": []}             # (seconds since recording start, text, ok?)
DRAFT = []                                       # post text drafted BEFORE the browser opens, as in the study


async def act(page, mode, action, mem, counts, log, rng, t0):
    EVENTS[mode].append((time.time() - t0, LABEL[mode][action], None))
    for attempt in range(2):                     # one retry: a target can scroll away mid-action
        ta = time.time()
        try:
            if mode == "naive":
                res = await WB.naive_action(page, action, mem, counts, log)
            else:
                res = await WB.human_action(page, action, mem, counts, log, rng, {}, list(DRAFT),
                                            WB.CFG["human"]["models_by_slot"][0])
            EVENTS[mode].append((time.time() - t0, f"done {action} ({time.time() - ta:.1f} s)", True))
            print(f"  {mode:5} {action:9} {res}")
            return
        except Exception as e:
            print(f"  {mode:5} {action:9} error: {type(e).__name__}: {str(e)[:80]}")
    EVENTS[mode].append((time.time() - t0, f"{action} skipped", False))


async def run(pw, user, mode, human_done):
    d = VID / mode
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.webm"):
        f.unlink()
    browser = await pw.chromium.launch(headless=True)
    ctx = await browser.new_context(viewport={"width": VW, "height": VH}, storage_state=str(ROOT / "state" / f"{user}.json"),
                                    record_video_dir=str(d), record_video_size={"width": VW, "height": VH})
    await ctx.add_init_script(CURSOR_JS)
    page = await ctx.new_page()
    t0 = time.time()                             # ~ start of the recorded video
    rng = random.Random(f"demo:{mode}")
    mem = {"posts": [], "replies": [], "draft": None}
    counts = {"post": 0, "reply": 0, "follow": 0, "favourite": 0}
    log = lambda *a, **k: None
    try:
        await page.goto(f"{H.BASE}/public/local", wait_until="domcontentloaded")
        await asyncio.sleep(2.0)
        page.set_default_timeout(10000)
        if mode == "human":
            page._hm = HZ.Human(page, rng, f"demo-{user}", (VW, VH))
        for action in TASKS:
            await act(page, mode, action, mem, counts, log, rng, t0)
            if mode == "naive":
                await asyncio.sleep(WB.CFG["naive"]["pause_s"])
            else:
                await page._hm.idle(WB.dwell(rng))
        if mode == "human":
            human_done.set()
        else:                                    # keep the fixed cycle going while the human-like agent works
            while not human_done.is_set() and counts["favourite"] < WB.CFG["naive"]["limits"]["favourite"]:
                for action in ("scroll", "favourite"):
                    if human_done.is_set():
                        break
                    await act(page, mode, action, mem, counts, log, rng, t0)
                    await asyncio.sleep(WB.CFG["naive"]["pause_s"])
        await asyncio.sleep(1.5)
    finally:
        if mode == "human":
            human_done.set()
        await ctx.close()
        await browser.close()
    return next(d.glob("*.webm"))


def compose(left, right, out):
    fh = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 38)
    fs = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 27)
    fl_ = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 24)
    W, Hh, tw, th, ty = 1920, 912, 944, 590, 132
    meta = next(imageio_ffmpeg.read_frames(str(left)))
    fps = meta["fps"] or 25
    rl, rr = imageio_ffmpeg.read_frames(str(left)), imageio_ffmpeg.read_frames(str(right))
    sl, sr = next(rl)["size"], next(rr)["size"]
    base = Image.new("RGB", (W, Hh), (236, 239, 243))
    d = ImageDraw.Draw(base)
    for x, title, col in [(10, "Scripted (naive) bot", (213, 94, 0)), (966, "LLM-driven (humanized) agent", (0, 114, 178))]:
        d.rounded_rectangle([x, 60, x + tw, 122], radius=12, fill=col)
        d.text((x + tw / 2, 91), title, font=fh, fill="white", anchor="mm")
        d.rounded_rectangle([x, ty + th + 10, x + tw, Hh - 8], radius=10, fill=(24, 30, 42))
    d.text((W / 2, 28), "Same first task: scroll, favourite, post. The scripted bot then repeats scroll + favourite for the demo",
           font=fs, fill=(60, 60, 60), anchor="mm")
    writer = imageio_ffmpeg.write_frames(str(out), (W, Hh), fps=fps, codec="libx264", quality=8, macro_block_size=1,
                                         output_params=["-pix_fmt", "yuv420p"])
    writer.send(None)
    fl = fr = None
    k = 0
    while True:
        a = next(rl, None)
        b = next(rr, None)
        if a is None and b is None:
            break
        if a is not None:
            fl = Image.frombytes("RGB", sl, a).resize((tw, th), Image.LANCZOS)
        if b is not None:
            fr = Image.frombytes("RGB", sr, b).resize((tw, th), Image.LANCZOS)
        img = base.copy()
        dd = ImageDraw.Draw(img)
        t = k / fps
        for x, mode, frame in [(10, "naive", fl), (966, "human", fr)]:
            if frame:
                img.paste(frame, (x, ty))
            ev = [e for e in EVENTS[mode] if e[0] <= t][-5:]
            for i, (te, text, ok) in enumerate(ev):
                col = (140, 220, 140) if ok else ((240, 140, 140) if ok is False else (230, 232, 236))
                mark = "OK " if ok else ("!! " if ok is False else ">  ")
                dd.text((x + 18, ty + th + 22 + i * 32), f"{int(te // 60)}:{int(te % 60):02d}  {mark}{text}", font=fl_, fill=col)
        writer.send(img.tobytes())
        k += 1
    writer.close()


async def main():
    u_naive, u_human = spare_accounts(2)
    print(f"spare accounts: {u_naive} (scripted), {u_human} (humanized)")
    import content as C
    DRAFT.append(tuple(await C.get_text("post", WB.CFG["human"]["persona"], rng=random.Random("demo:draft"),
                                        model=WB.CFG["human"]["models_by_slot"][0])))
    print(f"  drafted post ({DRAFT[0][1]}): {DRAFT[0][0]!r}")
    done = asyncio.Event()
    async with async_playwright() as pw:
        left, right = await asyncio.gather(run(pw, u_naive, "naive", done), run(pw, u_human, "human", done))
    out = OUT / "live_compare.mp4"
    compose(left, right, out)
    print(f"wrote {out}")


if __name__ == "__main__":
    asyncio.run(main())
