"""Fit the humanized agents' input profile from the volunteers' recorded sessions.

    python fit_profile.py telemetry.jsonl [more.jsonl ...]     # default: data/server/*/telemetry.jsonl

Reads ONLY the volunteers listed in config/volunteers.json and writes config/human_profile.json: aggregate
quantiles (5% steps) of key timing, click hold, aimed-movement duration vs distance, scroll gestures and how
often the pointer drifts while reading. No raw traces are stored. Each volunteer is weighted equally
(their quantile curves are averaged), so one long session does not dominate.

Threat model this implements: an attacker who has seen aggregate statistics of real users on the site
(not the detector, not its scores). humanize.py samples from this file.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
OUT = ROOT / "config" / "human_profile.json"
Q = np.linspace(0, 100, 21)                  # quantile grid, 5% steps
SEG_GAP_MS = 300                             # pointer still this long = movement segment ends
WHEEL_GAP_MS = 120                           # wheel events further apart = a new scroll gesture
FITTS_W = 30                                 # nominal target width (px) in log2(1 + D/W)


def quant(a):
    a = np.asarray(a, float)
    return [round(float(v), 2) for v in np.percentile(a, Q)] if len(a) >= 5 else None


def load(paths, users):
    ev = {u: set() for u in users}
    for p in paths:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line).get("data") or {}
            if d.get("subject") in ev:
                ev[d["subject"]].update(tuple(e) for e in d.get("events", []))
    return {u: sorted(e, key=lambda e: e[1]) for u, e in ev.items() if e}


def describe(E):
    m = [e for e in E if e[0] == "m"]
    t = np.array([e[1] for e in m], float)
    xy = np.array([[e[2], e[3]] for e in m], float)
    dt = np.diff(t)
    out = {"move_dt_ms": dt[dt < SEG_GAP_MS]}
    # aimed movement segments: duration vs straight-line distance, where the speed peaks, how straight
    dur, dist, peak, straight = [], [], [], []
    for sg in np.split(np.arange(len(t)), np.where(dt > SEG_GAP_MS)[0] + 1):
        if len(sg) < 4:
            continue
        p, tt = xy[sg], t[sg]
        L = np.hypot(*np.diff(p, axis=0).T)
        path, chord = L.sum(), float(np.hypot(*(p[-1] - p[0])))
        if path < 20 or tt[-1] <= tt[0]:
            continue
        v = L / np.maximum(np.diff(tt), 1)
        straight.append(chord / path)
        if chord / path > 0.8:                                     # aimed (not wandering) movement
            dur.append(tt[-1] - tt[0]); dist.append(chord)
            peak.append(float(np.argmax(v)) / max(len(v) - 1, 1))
    out.update(seg_straightness=straight, seg_peak_pos=peak, _dur=dur, _dist=dist)
    # fraction of active seconds in which the pointer moved at all (reading drift)
    allt = np.array([e[1] for e in E], float)
    act = set((allt // 1000).astype(int))
    out["motion_second_frac"] = len(act & set((t // 1000).astype(int))) / max(len(act), 1)
    # scroll gestures
    w = [e for e in E if e[0] == "w"]
    gest = []
    for e in w:
        if gest and e[1] - gest[-1][-1][1] <= WHEEL_GAP_MS:
            gest[-1].append(e)
        else:
            gest.append([e])
    out["wheel_dt_ms"] = [b[1] - a[1] for g in gest for a, b in zip(g, g[1:])]
    out["gesture_px"] = [abs(sum(e[4] for e in g)) for g in gest]
    out["gesture_events"] = [len(g) for g in gest]
    out["gesture_gap_ms"] = [b[0][1] - a[-1][1] for a, b in zip(gest, gest[1:]) if b[0][1] - a[-1][1] < 5000]
    # None when this volunteer never used a wheel/trackpad (e.g. scrolled by touch or scrollbar, which the
    # recorder does not capture): left out of the average instead of counting as "never scrolls back"
    out["gesture_up_frac"] = sum(1 for g in gest if sum(e[4] for e in g) < 0) / len(gest) if gest else None
    out["gesture_peak_pos"] = [int(np.argmax([abs(e[4]) for e in g])) / max(len(g) - 1, 1) for g in gest if len(g) >= 4]
    # typing: intervals between key presses; long pauses (>1.5 s, <10 s) counted separately
    k = np.array([e[1] for e in E if e[0] == "k"], float)
    kd = np.diff(k)
    out["key_iv_ms"] = kd[kd < 1500]
    out["key_pause_ms"] = kd[(kd >= 1500) & (kd < 10000)]
    out["key_pause_frac"] = len(out["key_pause_ms"]) / max(len(kd[kd < 10000]), 1)
    # clicks: hold time, and how long the pointer rests on the target before pressing
    d = [e for e in E if e[0] == "d"]
    u = [e for e in E if e[0] == "u"]
    hold, settle = [], []
    for a in d:
        b = next((b for b in u if b[1] >= a[1]), None)
        if b and b[1] - a[1] < 2000:
            hold.append(b[1] - a[1])
        before = t[t <= a[1]]
        if len(before) and a[1] - before[-1] < 3000:
            settle.append(a[1] - before[-1])
    out.update(click_hold_ms=hold, click_settle_ms=settle)
    return out


def main():
    users = json.loads((ROOT / "config" / "volunteers.json").read_text(encoding="utf-8"))
    paths = sys.argv[1:] or sorted(str(p) for p in (ROOT / "data" / "server").glob("*/telemetry.jsonl"))
    per = {u: describe(E) for u, E in load(paths, users).items() if len(E) > 500}
    if not per:
        sys.exit("no volunteer sessions found")
    prof = {"_note": __doc__.strip().splitlines()[0], "fitted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "volunteers": len(per), "quantile_grid_pct": [round(float(q), 1) for q in Q]}
    keys = [k for k in next(iter(per.values())) if not k.startswith("_")]
    for k in keys:
        vals = [v[k] for v in per.values() if v[k] is not None]
        if not vals:
            prof[k] = None
        elif isinstance(vals[0], float):
            prof[k] = round(float(np.mean(vals)), 3)
        else:
            qs = [quant(v) for v in vals if quant(v)]
            prof[k] = [round(float(x), 2) for x in np.mean(qs, axis=0)] if qs else None
    # aimed-movement duration = a + b * log2(1 + D/W)   (Fitts' law), fitted per volunteer, then averaged
    fits, resid = [], []
    for v in per.values():
        x = np.log2(1 + np.array(v["_dist"]) / FITTS_W)
        y = np.array(v["_dur"])
        b, a = np.polyfit(x, y, 1)
        fits.append((max(a, 40.0), max(b, 20.0)))
        resid.append(quant(y / np.maximum(fits[-1][0] + fits[-1][1] * x, 1)))
    prof["fitts"] = {"a_ms": round(float(np.mean([f[0] for f in fits])), 1),
                     "b_ms": round(float(np.mean([f[1] for f in fits])), 1), "w_px": FITTS_W,
                     "ratio_q": [round(float(x), 3) for x in np.mean(resid, axis=0)]}
    OUT.write_text(json.dumps(prof, indent=1), encoding="utf-8")
    print(f"{len(per)} volunteers -> {OUT.name}")
    for k in ["key_iv_ms", "click_hold_ms", "click_settle_ms", "gesture_px", "gesture_events", "gesture_gap_ms", "move_dt_ms"]:
        q = prof.get(k)
        print(f"  {k:16s} p10 {q[2]:7.1f}  p50 {q[10]:7.1f}  p90 {q[18]:7.1f}" if q else f"  {k}: -")
    print(f"  fitts: {prof['fitts']['a_ms']} + {prof['fitts']['b_ms']} * log2(1+D/{FITTS_W}) ms | "
          f"motion_second_frac {prof['motion_second_frac']} | key_pause_frac {prof['key_pause_frac']} | "
          f"gesture_up_frac {prof['gesture_up_frac']}")


if __name__ == "__main__":
    main()
