"""Humanized input v2 for Workload B, sampled from the volunteers' profile (config/human_profile.json,
written by fit_profile.py).

Why v2: v1 (harness.human_*) awaited every CDP call, so on a cloud browser ~200 ms away each mouse move cost a
round trip (measured on Steel: one move per ~400 ms awaited from India, ~200 ms from the VM), while people
produce ~100 pointer events/s. v2 sends moves, wheel ticks and key presses on a schedule WITHOUT waiting for
each reply (CDP keeps them in order; measured on all four cloud browsers: text exact, deltas exact), so the
page sees human timing whatever the latency. Headless Chrome dispatches pointer moves once per frame, so
the rate tops out at ~60/s; that remaining gap is reported, not hidden.

What is sampled from the profile: key intervals and thinking pauses, click hold and the rest on the target
before pressing, aimed-movement duration (Fitts' law fit) and where the speed peaks, trackpad-style scroll
gestures (size, ticks, momentum shape, gaps, how often people scroll back), and how often the pointer drifts
while reading. Each agent also gets a stable personal speed factor, as people differ.

v3 (2026-11-25, "ultimate humanizer" - attacker's fullest effort): adds the structure that pure sampling
missed, aimed at the exact features the adaptive classifier used (step_entropy, jerk_std, preclick_moves):
physiological tremor (~8-12 Hz sinusoid along the path), 1-3 corrective sub-movements per aim, occasional
mid-move micro-pauses, pre-click hover-and-settle, and much wider per-agent personalities (speed, tremor,
jitter, overshoot, impulsiveness) so the agents feel like different people.

KNOWN, IRREDUCIBLE LIMITATIONS (report these - what humanization CANNOT fix from a cloud browser):
  1. Input cadence is capped at the headless frame rate (~60 Hz); real devices report at 100-1000 Hz. This
     bounds speed_p90, dt_median and high-frequency jerk - the hardest tell.
  2. Added tremor/noise is synthetic; it lacks a real hand's physiological-tremor spectrum and sensor
     quantization.
  3. Motion is open-loop (moves to known coordinates); there is no real visual-feedback correction loop.
  4. Typing models inter-key intervals but not key-hold (keydown->keyup) durations or n-key rollover.
  5. Action choice is weighted-random, not coupled to on-screen content as a human's attention is.
"""
import asyncio
import json
import math
import random
from pathlib import Path

VERSION = "v3-2026-11-25"
PROFILE_PATH = Path(__file__).parent / "config" / "human_profile.json"
_PROFILE = None


def profile():
    global _PROFILE
    if _PROFILE is None:
        _PROFILE = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    return _PROFILE


NEIGHBOURS = {c: n for row in ("qwertyuiop", "asdfghjkl", "zxcvbnm") for i, c in enumerate(row)
              for n in [row[max(i - 1, 0)] + row[min(i + 1, len(row) - 1)]]}


class Human:
    def __init__(self, page, rng=None, agent_id="", viewport=(1280, 800)):
        self.page, self.rng = page, rng or random.Random()
        self.P = profile()
        me = random.Random(f"person:{agent_id}")              # stable per agent, not per burst
        self.type_speed = me.uniform(0.75, 1.35)               # >1 = slower typist (v3: wider spread)
        self.move_speed = me.uniform(0.75, 1.30)
        self.tremor_amp = me.uniform(0.4, 1.3)                 # px: physiological hand tremor amplitude
        self.tremor_hz = me.uniform(8.0, 12.0)                 # Hz: tremor frequency
        self.jitter = me.uniform(0.4, 1.1)                     # per-point sensor-noise scale
        self.overshoot = me.uniform(-0.06, 0.02)               # <0 undershoots, >0 overshoots the target
        self.settle_factor = me.uniform(0.8, 1.3)              # how long they rest on a target before pressing
        self.hover_p = me.uniform(0.2, 0.6)                    # chance of a pre-click hover-and-adjust
        self.vw, self.vh = viewport
        self.x, self.y = self.rng.uniform(300, 900), self.rng.uniform(200, 600)

    # ------------------------------------------------------------------ sampling
    def q(self, key, lo=None, hi=None):
        """Draw from the profile's quantile curve (inverse CDF, linear between 5% steps)."""
        qs = self.P[key]
        u = self.rng.random() * (len(qs) - 1)
        i = int(u)
        v = qs[i] + (qs[min(i + 1, len(qs) - 1)] - qs[i]) * (u - i)
        if lo is not None:
            v = max(lo, v)
        if hi is not None:
            v = min(hi, v)
        return v

    def frame_s(self):
        return max(0.012, self.q("move_dt_ms", 6, 30) / 1000)   # one move per frame at most: no bunching

    async def _stream(self, steps):
        """steps: [(delay_s, coroutine_factory)]. Fire each at its time without awaiting the reply; then wait
        for all (order on the wire is the firing order)."""
        loop = asyncio.get_running_loop()
        t0, t, tasks = loop.time(), 0.0, []
        for delay, fn in steps:
            t += delay
            wait = t0 + t - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            tasks.append(asyncio.ensure_future(fn()))
        res = await asyncio.gather(*tasks, return_exceptions=True)
        err = next((r for r in res if isinstance(r, Exception)), None)
        if err:
            raise err

    # ------------------------------------------------------------------ pointer
    def _sub(self, x0, y0, x1, y1, dur_s, bow, tremor=True):
        """One submovement: minimum-jerk position on warped time (speed peaks early, long slow approach),
        bowed sideways, with physiological tremor (~8-12 Hz sinusoid along the path), per-point sensor noise,
        and an occasional mid-move micro-pause. v3 adds the tremor + micro-pause for human-like jerk/entropy."""
        pk = min(0.55, max(0.1, self.rng.gauss(0.32, 0.12)))  # where the speed peaks within the submovement
        p = math.log(0.5) / math.log(pk)
        dx, dy = x1 - x0, y1 - y0
        D = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / D, dx / D
        amp = self.tremor_amp * self.rng.uniform(0.6, 1.4) if tremor else 0.0
        w = 2 * math.pi * self.tremor_hz * self.rng.uniform(0.85, 1.15)
        ph = self.rng.uniform(0, 2 * math.pi)
        micro, micro_u, paused = (self.rng.random() < 0.18 and dur_s > 0.3), self.rng.uniform(0.3, 0.7), False
        pts, t = [], 0.0
        while t < dur_s:
            f = self.frame_s()
            t = min(dur_s, t + f)
            u = (t / dur_s) ** p
            s = 10 * u ** 3 - 15 * u ** 4 + 6 * u ** 5
            off = bow * 4 * s * (1 - s) + amp * math.sin(w * t + ph)
            px = x0 + dx * s + nx * off + self.rng.gauss(0, 0.5 * self.jitter)
            py = y0 + dy * s + ny * off + self.rng.gauss(0, 0.5 * self.jitter)
            pts.append((f, px, py))
            if micro and not paused and u >= micro_u:
                pts.append((self.rng.uniform(0.08, 0.22), px, py))      # brief hold mid-movement
                paused = True
        return pts

    def _plan(self, x, y):
        D = math.hypot(x - self.x, y - self.y)
        F = self.P["fitts"]
        r = self.q_list(F["ratio_q"], 0.5, 2.0)
        dur = (F["a_ms"] + F["b_ms"] * math.log2(1 + D / F["w_px"])) * r * self.move_speed / 1000
        bow = self.rng.gauss(0, 0.08) * D
        if D < 50:                                            # short hop: one smooth submovement
            return self._sub(self.x, self.y, x, y, max(0.06, dur), bow)
        # primary movement lands short/off target (per-agent overshoot bias), then 1-3 corrections
        e = (self.overshoot + self.rng.gauss(0, 0.04)) * D
        ux, uy = (x - self.x) / D, (y - self.y) / D
        ax, ay = x + ux * e - uy * self.rng.gauss(0, 0.02 * D), y + uy * e + ux * self.rng.gauss(0, 0.02 * D)
        pts = self._sub(self.x, self.y, ax, ay, dur * 0.8, bow)
        cx, cy = ax, ay
        ncorr = self.rng.randint(1, 3)
        for i in range(ncorr):
            last = i == ncorr - 1
            tx = x if last else x + self.rng.gauss(0, 0.02 * D)        # final correction lands exactly on target
            ty = y if last else y + self.rng.gauss(0, 0.02 * D)
            pts += self._sub(cx, cy, tx, ty, max(0.06, dur * self.rng.uniform(0.18, 0.3)), self.rng.gauss(0, 1.2))
            cx, cy = tx, ty
        return pts

    def q_list(self, qs, lo, hi):
        u = self.rng.random() * (len(qs) - 1)
        i = int(u)
        return min(hi, max(lo, qs[i] + (qs[min(i + 1, len(qs) - 1)] - qs[i]) * (u - i)))

    async def move_to(self, x, y):
        x = min(self.vw - 2, max(1, x))
        y = min(self.vh - 2, max(1, y))
        pts = self._plan(x, y)
        m = self.page.mouse
        await self._stream([(f, (lambda px=px, py=py: m.move(px, py))) for f, px, py in pts])
        self.x, self.y = x, y

    async def drift(self):
        """A small aimless movement, like a hand resting on the mouse while reading: slow, curved, and
        sometimes changing direction half-way (volunteers' segments are often far from straight)."""
        legs = 1 if self.rng.random() < 0.75 else 2
        pts, x, y = [], self.x, self.y
        for _ in range(legs):
            a = self.rng.uniform(0, 2 * math.pi)
            d = self.rng.uniform(8, 140)
            nx = min(self.vw - 2, max(1, x + d * math.cos(a)))
            ny = min(self.vh - 2, max(1, y + d * math.sin(a)))
            dur = self.rng.uniform(0.2, 0.6) * self.move_speed
            pts += self._sub(x, y, nx, ny, dur, self.rng.gauss(0, 0.18) * d)
            x, y = nx, ny
        m = self.page.mouse
        await self._stream([(f, (lambda px=px, py=py: m.move(px, py))) for f, px, py in pts])
        self.x, self.y = x, y

    async def idle(self, seconds):
        """Reading pause: still most of the time, drifting in about the share of seconds people do."""
        loop = asyncio.get_running_loop()
        end = loop.time() + seconds
        frac = self.P.get("motion_second_frac", 0.5)
        while loop.time() < end - 0.2:
            if self.rng.random() < min(0.9, frac * 1.1):
                await self.drift()
            await asyncio.sleep(min(max(0.1, end - loop.time()), self.rng.uniform(0.4, 1.4)))

    # ------------------------------------------------------------------ clicking
    async def _in_view(self, locator):
        for _ in range(5):
            box = await locator.bounding_box()
            if not box:
                return None
            top, bottom = 70, self.vh - 60
            if top <= box["y"] + box["height"] / 2 <= bottom:
                return box
            await self.scroll(box["y"] + box["height"] / 2 - self.vh * self.rng.uniform(0.35, 0.6), reading=False)
        await locator.scroll_into_view_if_needed()             # fallback: the layout fought the wheel
        return await locator.bounding_box()

    async def click(self, locator):
        box = await self._in_view(locator)
        if not box:
            await locator.click()
            return
        x = box["x"] + box["width"] * min(0.85, max(0.15, self.rng.gauss(0.5, 0.18)))
        y = box["y"] + box["height"] * min(0.85, max(0.15, self.rng.gauss(0.5, 0.18)))
        if self.rng.random() < self.hover_p:                   # approach near the target, glance, then settle on it
            await self.move_to(x + self.rng.gauss(0, box["width"] * 0.45), y + self.rng.gauss(0, box["height"] * 0.7))
            await asyncio.sleep(self.rng.uniform(0.08, 0.4))
        await self.move_to(x, y)
        await asyncio.sleep(self.q("click_settle_ms", 60, 900) * self.settle_factor / 1000)
        hold = self.q("click_hold_ms", 60, 400) / 1000
        loop = asyncio.get_running_loop()
        t = loop.time()
        await self.page.mouse.down()                           # awaited: returns ~1 round trip later ...
        rtt = loop.time() - t
        await asyncio.sleep(max(0.0, hold - rtt))              # ... so the page-side hold is still ~`hold`
        await self.page.mouse.up()

    # ------------------------------------------------------------------ scrolling
    def _gesture(self, px):
        """Trackpad-style two-finger flick: many small wheel ticks, peak near the start, decaying momentum."""
        n = max(3, int(self.q("gesture_events", 3, 160)))
        pk = max(1, int(n * min(0.4, max(0.02, self.q("gesture_peak_pos")))))
        w = [((i + 1) / pk) ** 1.5 if i < pk else math.exp(-(i - pk) / max(1.0, (n - pk) / 3.0)) for i in range(n)]
        tot = sum(w)
        sign = 1 if px >= 0 else -1
        ticks, acc = [], 0.0
        for wi in w:
            acc += abs(px) * wi / tot
            k = int(acc)
            if k:
                ticks.append(sign * k)
                acc -= k
        return ticks or [sign]

    async def scroll(self, total, reading=True):
        """Scroll by about `total` px (negative = up) in gestures sized like the volunteers'; when reading,
        sometimes pause on a post or scroll back a little."""
        if not (200 < self.x < self.vw - 200 and 120 < self.y < self.vh - 80):
            await self.move_to(self.rng.uniform(self.vw * 0.35, self.vw * 0.65), self.rng.uniform(self.vh * 0.3, self.vh * 0.7))
        m, done, sign = self.page.mouse, 0.0, 1 if total >= 0 else -1
        while abs(done) < abs(total) - 5:
            size = min(abs(total) - abs(done), self.q("gesture_px", 10, 900)) * sign
            if reading and self.rng.random() < self.P.get("gesture_up_frac", 0.15) * 0.25:
                size = -sign * self.rng.uniform(15, 120)       # glance back up
            else:
                done += size
            await self._stream([(self.q("wheel_dt_ms", 6, 30) / 1000, (lambda d=d: m.wheel(0, d))) for d in self._gesture(size)])
            gap = self.q("gesture_gap_ms", 80, 4000) / 1000
            if reading and self.rng.random() < 0.15:
                await self.idle(self.rng.uniform(1.5, 4.0))   # stop on a post
            elif self.rng.random() < 0.3:
                await self.drift()
            else:
                await asyncio.sleep(gap)

    # ------------------------------------------------------------------ typing
    async def type(self, locator, text, click=True):
        """Type with the volunteers' key rhythm: per-key intervals, occasional thinking pauses at word
        boundaries, and the odd typo fixed with Backspace. click=False: field already focused (reply box
        pre-filled with "@author "), so just put the caret at the end."""
        if click:
            await self.click(locator)
        else:
            await locator.focus()
            await self.page.keyboard.press("Control+End")
        kb = self.page.keyboard
        steps, pause_p = [], self.P.get("key_pause_frac", 0.02)
        prev = ""
        for ch in text:
            d = self.q("key_iv_ms", 40, 1500) * self.type_speed / 1000
            if prev == " " and self.rng.random() < pause_p * 2.5:
                d += self.q("key_pause_ms", 1500, 9000) / 1000
            low = ch.lower()
            if low in NEIGHBOURS and self.rng.random() < 0.025:
                wrong = self.rng.choice(NEIGHBOURS[low])
                steps.append((d, (lambda c=wrong: kb.type(c))))
                steps.append((self.q("key_iv_ms", 150, 1500) * 1.3 / 1000, (lambda: kb.press("Backspace"))))
                d = self.q("key_iv_ms", 40, 1500) * self.type_speed / 1000
            steps.append((d, (lambda c=ch: kb.type(c))))
            prev = ch
        await self._stream(steps)
