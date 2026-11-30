"""Record a humanized agent working on the live Mastodon testbed, for the demo video / report images.

    python report/demo/demo_agent.py

Runs ONE humanized session on the local browser against the real Mastodon server, with a visible red cursor
and fading trail overlaid (Playwright videos do not show the pointer otherwise), so the curved, human-like
motion, scrolling and typing are visible. Produces, in report/demo/out/:
  video/*.webm        continuous Playwright screen recording (plays in any browser / VLC)
  agent_demo.gif      animated GIF assembled from sampled frames (no ffmpeg needed)
  shot_*.png          key still screenshots for the report (timeline, composing, posted)
Uses the spare test account only (state/bm_loc_13451090d.json), never a study agent. Posts one throwaway
status to our own sandbox. No credentials/IPs are written into any output.
"""
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")
import harness as H                                        # noqa: E402
import humanize as HZ                                      # noqa: E402
from playwright.async_api import async_playwright          # noqa: E402

OUT = Path(__file__).parent / "out"
(OUT / "video").mkdir(parents=True, exist_ok=True)
STATE = ROOT / "state" / "bm_loc_13451090d.json"
RECORDER = (ROOT / "server" / "probe" / "recorder.js").read_text(encoding="utf-8")
VW, VH = 1280, 800

CURSOR_JS = r"""
(() => {
  const mk = (css) => { const d = document.createElement('div'); d.style.cssText = css; return d; };
  const ring = mk('position:fixed;width:20px;height:20px;border:2.5px solid #e8000d;border-radius:50%;'
    + 'background:rgba(232,0,13,0.20);pointer-events:none;z-index:2147483647;transform:translate(-50%,-50%);left:-60px;top:-60px');
  const add = () => (document.body||document.documentElement).appendChild(ring);
  if (document.body) add(); else addEventListener('DOMContentLoaded', add);
  addEventListener('mousemove', e => {
    ring.style.left = e.clientX+'px'; ring.style.top = e.clientY+'px';
    const t = mk('position:fixed;width:7px;height:7px;border-radius:50%;background:rgba(232,0,13,0.45);'
      + 'pointer-events:none;z-index:2147483646;transform:translate(-50%,-50%);transition:opacity .7s linear;'
      + 'left:'+e.clientX+'px;top:'+e.clientY+'px');
    (document.body||document.documentElement).appendChild(t);
    requestAnimationFrame(()=>{ t.style.opacity='0'; });
    setTimeout(()=>t.remove(), 700);
  }, {capture:true, passive:true});
  addEventListener('mousedown', ()=>{ ring.style.background='rgba(232,0,13,0.55)'; ring.style.width='14px'; ring.style.height='14px'; }, true);
  addEventListener('mouseup',   ()=>{ ring.style.background='rgba(232,0,13,0.20)'; ring.style.width='20px'; ring.style.height='20px'; }, true);
})();
"""


async def grab_frames(page, frames, stop):
    i = 0
    while not stop.is_set():
        try:
            frames.append(await page.screenshot(animations="disabled"))
            i += 1
        except Exception:
            pass
        await asyncio.sleep(0.35)


def build_gif(frames):
    import io
    from PIL import Image
    imgs = []
    for b in frames:
        im = Image.open(io.BytesIO(b)).convert("RGB")
        im = im.resize((im.width // 2, im.height // 2))     # 640x400, keeps the GIF small
        imgs.append(im.convert("P", palette=Image.ADAPTIVE, colors=128))
    if imgs:
        imgs[0].save(OUT / "agent_demo.gif", save_all=True, append_images=imgs[1:], duration=350, loop=0, optimize=True)
        print(f"  agent_demo.gif: {len(imgs)} frames")


async def shot(page, name):
    await page.screenshot(path=str(OUT / f"shot_{name}.png"), animations="disabled")
    print(f"  shot_{name}.png")


async def main():
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        ctx = await browser.new_context(viewport={"width": VW, "height": VH},
                                        storage_state=str(STATE) if STATE.exists() else None,
                                        record_video_dir=str(OUT / "video"), record_video_size={"width": VW, "height": VH})
        await ctx.add_init_script(RECORDER)
        await ctx.add_init_script(CURSOR_JS)
        page = await ctx.new_page()
        hm = HZ.Human(page, agent_id="demo", viewport=(VW, VH))
        frames, stop = [], asyncio.Event()
        grab = asyncio.ensure_future(grab_frames(page, frames, stop))
        try:
            await page.goto(f"{H.BASE}/home", wait_until="domcontentloaded")
            await asyncio.sleep(2.5)
            await shot(page, "01_timeline")
            await hm.idle(1.5)
            await hm.scroll(650)                            # read down the feed (curved cursor + trail)
            await hm.idle(1.5)
            await hm.scroll(-250)                           # glance back up
            # compose a post
            try:
                if "/home" not in page.url:
                    await page.goto(f"{H.BASE}/home", wait_until="domcontentloaded")
                compose = H.COMPOSE(page)
                await compose.wait_for(timeout=8000)
                await hm.type(compose, "testing our humanized agent on the mastodon sandbox :)")
                await asyncio.sleep(0.6)
                await shot(page, "02_composing")
                await hm.click(H.POST_BTN(page))
                await asyncio.sleep(2.0)
                await shot(page, "03_posted")
            except Exception as e:
                print(f"  compose step skipped: {type(e).__name__}: {str(e)[:100]}")
            await hm.idle(1.0)
        finally:
            stop.set()
            await grab
            await ctx.close()                               # flushes the .webm
            await browser.close()
        build_gif(frames)
        vids = list((OUT / "video").glob("*.webm"))
        print(f"  video: {vids[0].name if vids else 'none'}")
    print(f"done -> {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
