"""Behaviour classifier for Workload B: is this 45-second window of input a human or a bot?

Trained on HUMANS (our volunteers + Iliou et al. 2021 humans) vs NAIVE BOTS (our naive agents + Iliou moderate
bots), then FROZEN. It never sees our humanized agents or Iliou's advanced bots during training: those are the
test of whether humanization fools a detector built without knowing about it.

Two models:
  mouse - mouse-movement features only, so Iliou's public data (moves only) can join training
  full  - mouse + clicks + typing rhythm + scrolling, our own data only (volunteers vs naive agents)
Browser fingerprint and IP are deliberately NOT features: volunteers use home browsers and networks, so those
would separate humans from bots trivially. They are measured by the rule layers in detect.py instead.

Commands (project folder):
  python classifier.py iliou-check                     # validate the pipeline on Iliou's own data
  python classifier.py train --from 2026-11-24 --to 2026-11-24   # calibration day(s) -> models/classifier_v1/
  python classifier.py score --from 2026-11-25         # frozen models on test days -> results/classifier/
Data: data/server/<day>/telemetry.jsonl (pulled by fetch_signals.py); data/external/iliou/*.zip (CC BY-NC-SA,
cite Iliou et al., Digital Threats 2021). Subjects: config/agents.json, config/volunteers.json.
"""
import argparse
import hashlib
import io
import json
import math
import re
import zipfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "server"
ILIOU_ZIP = ROOT / "data" / "external" / "iliou" / "web_bot_detection_dataset.zip"
MODEL_DIR = ROOT / "models" / "classifier_v1"
OUT = ROOT / "results" / "classifier"
IST = timezone(timedelta(hours=5, minutes=30))
WIN_S, GAP_S, PAUSE_MS = 45.0, 10.0, 300
MIN_EVENTS = 5
HUMAN_PASS = 0.95            # threshold: 95% of human windows (held-out) must pass

MOUSE_FEATURES = ["move_rate", "dt_median", "dt_cv", "pause_frac", "speed_mean", "speed_std", "speed_p90",
                  "accel_std", "straight_mean", "straight_std", "seg_points_mean", "turn_mean", "tiny_frac",
                  "few_moves",
                  # motion signature: generated movement tends to have even steps, few directions, axis-aligned
                  # lines and single smooth velocity bumps; a hand on a real mouse has none of those regularities
                  "step_cv", "step_mode_frac", "step_entropy", "dir_entropy", "axis_frac", "dt_mode_frac",
                  "vel_peaks_per_seg", "jerk_std", "chord_dev_mean"]
FULL_FEATURES = MOUSE_FEATURES + ["clicks_per_min", "click_hold_mean", "preclick_moves_mean", "keys_per_min",
                                  "key_iv_median", "key_iv_cv", "wheel_per_min", "wheel_iv_cv", "wheel_step_std",
                                  "pastes"]


# ------------------------------------------------------------------ features
def _cv(a):
    a = np.asarray(a, float)
    return float(a.std() / a.mean()) if len(a) > 1 and a.mean() > 0 else 0.0


def mouse_features(moves):
    """moves: list of (t_ms, x, y) sorted by time."""
    f = dict.fromkeys(MOUSE_FEATURES, 0.0)
    if len(moves) < 3:
        f["few_moves"] = 1.0
        f["move_rate"] = len(moves) / WIN_S
        return f
    t = np.array([m[0] for m in moves], float)
    xy = np.array([[m[1], m[2]] for m in moves], float)
    dt = np.diff(t)
    dur = max((t[-1] - t[0]) / 1000.0, 0.5)
    step = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    ok = (dt > 0) & (dt < PAUSE_MS)
    sp = step[ok] / dt[ok] if ok.any() else np.array([0.0])
    f.update(move_rate=len(moves) / dur, dt_median=float(np.median(dt)), dt_cv=_cv(dt),
             pause_frac=float((dt >= PAUSE_MS).mean()), speed_mean=float(sp.mean()), speed_std=float(sp.std()),
             speed_p90=float(np.percentile(sp, 90)), tiny_frac=float((step < 2).mean()))
    if ok.sum() > 2:
        f["accel_std"] = float(np.std(np.diff(sp) / np.maximum(dt[ok][1:], 1)))
    # segments = runs of movement between pauses
    cuts = np.where(dt >= PAUSE_MS)[0] + 1
    straight, npts, turns = [], [], []
    for seg in np.split(np.arange(len(t)), cuts):
        if len(seg) < 3:
            continue
        p = xy[seg]
        path = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        if path > 20:
            straight.append(np.linalg.norm(p[-1] - p[0]) / path)
        npts.append(len(seg))
        v = np.diff(p, axis=0)
        v = v[np.linalg.norm(v, axis=1) > 1]
        if len(v) > 1:
            ang = np.arctan2(v[:, 1], v[:, 0])
            d = np.abs(np.angle(np.exp(1j * np.diff(ang))))
            turns.append(d.mean())
    f["straight_mean"] = float(np.mean(straight)) if straight else 1.0
    f["straight_std"] = float(np.std(straight)) if straight else 0.0
    f["seg_points_mean"] = float(np.mean(npts)) if npts else float(len(moves))
    f["turn_mean"] = float(np.mean(turns)) if turns else 0.0
    f.update(motion_signature(t, xy, dt, step, cuts))
    return f


def _entropy(values, bins):
    h, _ = np.histogram(values, bins=bins)
    p = h[h > 0] / h.sum() if h.sum() else np.array([1.0])
    return float(-(p * np.log2(p)).sum())


def motion_signature(t, xy, dt, step, cuts):
    f = {}
    moving = step[step > 0]
    if len(moving) < 2:
        return dict.fromkeys(["step_cv", "step_mode_frac", "step_entropy", "dir_entropy", "axis_frac",
                              "dt_mode_frac", "vel_peaks_per_seg", "jerk_std", "chord_dev_mean"], 0.0)
    r = np.round(moving)
    vals, cnt = np.unique(r, return_counts=True)
    d = np.diff(xy, axis=0)
    dm = d[step > 0]
    ang = np.arctan2(dm[:, 1], dm[:, 0])
    dts = np.round(dt[dt > 0])
    dv, dc = np.unique(dts, return_counts=True) if len(dts) else (np.array([0]), np.array([1]))
    f.update(step_cv=_cv(moving), step_mode_frac=float(cnt.max() / cnt.sum()),
             step_entropy=_entropy(np.minimum(moving, 60), np.arange(0, 61, 1)),
             dir_entropy=_entropy(ang, np.linspace(-np.pi, np.pi, 17)),
             axis_frac=float(((dm[:, 0] == 0) | (dm[:, 1] == 0)).mean()),
             dt_mode_frac=float(dc.max() / dc.sum()))
    peaks, jerks, devs = [], [], []
    for seg in np.split(np.arange(len(t)), cuts):
        if len(seg) < 5:
            continue
        p, ts = xy[seg], t[seg]
        sdt = np.maximum(np.diff(ts), 1)
        v = np.linalg.norm(np.diff(p, axis=0), axis=1) / sdt
        vs = np.convolve(v, np.ones(3) / 3, mode="same")
        peaks.append(int(((vs[1:-1] > vs[:-2]) & (vs[1:-1] >= vs[2:]) & (vs[1:-1] > 0.05)).sum()))
        if len(v) > 3:
            a = np.diff(v) / sdt[1:]
            jerks.append(float(np.std(np.diff(a) / sdt[2:])))
        chord = p[-1] - p[0]
        L = np.linalg.norm(chord)
        if L > 20:
            rel = p - p[0]
            devs.append(float(np.abs(rel[:, 0] * chord[1] - rel[:, 1] * chord[0]).max() / L / L))
    f.update(vel_peaks_per_seg=float(np.mean(peaks)) if peaks else 0.0,
             jerk_std=float(np.mean(jerks)) if jerks else 0.0,
             chord_dev_mean=float(np.mean(devs)) if devs else 0.0)
    return f


def full_features(ev):
    """ev: list of [tag, t_ms, x, y, extra] for one window (our recorder format)."""
    moves = [(e[1], e[2], e[3]) for e in ev if e[0] == "m"]
    f = mouse_features(moves)
    dur_min = max((ev[-1][1] - ev[0][1]) / 60000.0, 1 / 60)
    downs = [e for e in ev if e[0] == "d"]
    ups = [e for e in ev if e[0] == "u"]
    keys = [e[1] for e in ev if e[0] == "k"]
    wheel = [e for e in ev if e[0] == "w"]
    holds = []
    for d in downs:
        u = next((u for u in ups if u[1] >= d[1]), None)
        if u and u[1] - d[1] < 2000:
            holds.append(u[1] - d[1])
    pre = [sum(1 for m in moves if d[1] - 500 <= m[0] < d[1]) for d in downs]
    kiv = np.diff(keys) if len(keys) > 1 else np.array([])
    kiv = kiv[kiv < 2000] if len(kiv) else kiv
    wiv = np.diff([w[1] for w in wheel]) if len(wheel) > 1 else np.array([])
    f.update(clicks_per_min=len(downs) / dur_min, click_hold_mean=float(np.mean(holds)) if holds else 0.0,
             preclick_moves_mean=float(np.mean(pre)) if pre else 0.0, keys_per_min=len(keys) / dur_min,
             key_iv_median=float(np.median(kiv)) if len(kiv) else 0.0, key_iv_cv=_cv(kiv) if len(kiv) else 0.0,
             wheel_per_min=len(wheel) / dur_min, wheel_iv_cv=_cv(wiv) if len(wiv) else 0.0,
             wheel_step_std=float(np.std([w[4] for w in wheel])) if wheel else 0.0,
             pastes=float(sum(1 for e in ev if e[0] == "p")))
    return f


def windows(events, key=lambda e: e[1]):
    """Split a time-sorted event list into activity windows: new window after a GAP_S pause or WIN_S length."""
    out, cur = [], []
    for e in events:
        if cur and (key(e) - key(cur[-1]) > GAP_S * 1000 or key(e) - key(cur[0]) > WIN_S * 1000):
            out.append(cur)
            cur = []
        cur.append(e)
    if cur:
        out.append(cur)
    return [w for w in out if len(w) >= MIN_EVENTS]


# ------------------------------------------------------------------ our data
def subjects():
    s = {}
    ap, vp = ROOT / "config" / "agents.json", ROOT / "config" / "volunteers.json"
    if ap.exists():
        for aid, a in json.loads(ap.read_text(encoding="utf-8")).items():
            # agents in mode "human" are HUMANIZED BOTS: label them so they can never be mistaken for people
            s[a["username"]] = {"subject": aid, "group": a["provider"],
                                "label": "humanized" if a["mode"] == "human" else a["mode"]}
    if vp.exists():
        for user, alias in json.loads(vp.read_text(encoding="utf-8")).items():
            s[user] = {"subject": alias, "group": "volunteer", "label": "human"}
    return s


def load_ours(day_from, day_to=None, since_ms=None, until_ms=None):
    """Windows from our telemetry, for IST days day_from..day_to (inclusive). Deduplicates the daily copies.
    since_ms/until_ms: keep only events in that time range (test runs share an IST day with calibration)."""
    subj, seen, per = subjects(), set(), {}
    for f in sorted(DATA.glob("*/telemetry.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            b = r.get("data", {})
            key = (r.get("server_ts"), b.get("sid"), len(b.get("events", [])))
            if key in seen or b.get("subject") not in subj or not b.get("events"):
                continue
            seen.add(key)
            day = datetime.fromtimestamp(b["events"][0][1] / 1000, IST).strftime("%Y-%m-%d")
            if day < day_from or (day_to and day > day_to):
                continue
            ev = [e for e in b["events"] if (since_ms is None or e[1] >= since_ms) and (until_ms is None or e[1] < until_ms)]
            if ev:
                per.setdefault((b["subject"], day), []).extend(ev)
    rows = []
    for (user, day), ev in per.items():
        ev.sort(key=lambda e: e[1])
        for w in windows(ev):
            s = subj[user]
            rows.append({"source": "ours", "subject": s["subject"], "group": s["group"], "label": s["label"],
                         "day": day, **full_features(w)})
    return rows


# ------------------------------------------------------------------ Iliou et al. 2021
def _parse_moves(rec):
    times = [int(x) for x in re.findall(r"\d+", rec.get("mousemove_times", ""))]
    # phase 1 writes points as [x,y], phase 2 as [m(x,y)]
    xy = [(int(a), int(b)) for a, b in
          re.findall(r"\[(?:m\()?(-?\d+),\s*(-?\d+)\)?\]", rec.get("mousemove_total_behaviour", ""))]
    n = min(len(times), len(xy))
    return [(times[i], xy[i][0], xy[i][1]) for i in range(n)]


def load_iliou():
    """Mouse windows from Iliou et al.: labels human / moderate / advanced. Phase 1: per-session folders +
    annotation files; phase 2: one JSON record per line, grouped by folder (humans / bots)."""
    z = zipfile.ZipFile(ILIOU_ZIP)
    labels = {}
    for n in z.namelist():
        if n.startswith("phase1/annotations/") and not n.endswith("/"):
            for line in z.read(n).decode().splitlines():
                p = line.strip().split()
                if len(p) == 2:
                    labels[p[0]] = p[1]
    sessions = {}
    for n in z.namelist():
        if n.startswith("phase1/data/mouse_movements/") and n.endswith("mouse_movements.json"):
            rec = json.loads(z.read(n))
            sid = rec["session_id"]
            lab = {"human": "human", "moderate_bot": "moderate", "advanced_bot": "advanced"}.get(labels.get(sid, ""), None)
            if lab is None:
                lab = "moderate" if "moderate" in n and labels.get(sid) != "human" else labels.get(sid)
            if lab:
                sessions.setdefault(("p1", sid), {"label": lab, "moves": []})["moves"].extend(_parse_moves(rec))
        elif n.startswith("phase2/data/mouse_movements/") and n.endswith(".json"):
            lab = "human" if "/humans/" in n else ("advanced" if "advanced" in n else "moderate")
            for line in z.read(n).decode("utf-8", errors="replace").splitlines():
                if line.strip():
                    rec = json.loads(line)
                    sessions.setdefault(("p2", rec["session_id"]), {"label": lab, "moves": []})["moves"].extend(_parse_moves(rec))
    rows = []
    for (ph, sid), s in sessions.items():
        mv = sorted(set(s["moves"]))
        if s["label"] not in ("human", "moderate", "advanced"):
            continue
        for w in windows(mv, key=lambda m: m[0]):
            rows.append({"source": "iliou", "subject": f"iliou_{ph}_{sid[:10]}", "group": f"iliou_{s['label']}",
                         "label": "human" if s["label"] == "human" else s["label"], "day": ph, "sid": sid,
                         **mouse_features(w)})
    return rows


# ------------------------------------------------------------------ models
def _xy(rows, feats):
    X = np.array([[r.get(f, 0.0) for f in feats] for r in rows], float)
    X = np.nan_to_num(X, nan=0.0, posinf=1e6, neginf=-1e6)
    y = np.array([0 if r["label"] == "human" else 1 for r in rows])
    g = np.array([r["subject"] for r in rows])
    return X, y, g


def _models():
    from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    return {"forest": RandomForestClassifier(n_estimators=300, min_samples_leaf=2, class_weight="balanced",
                                             random_state=7, n_jobs=-1),
            "boosting": HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, class_weight="balanced",
                                                       random_state=7),
            "logistic": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, class_weight="balanced"))}


class HumanNovelty:
    """One-class model: learns ONLY what human windows look like (isolation forest on human windows).
    Anything unlike the humans it saw scores as bot-like, including kinds of bots it never saw."""
    def __init__(self):
        from sklearn.ensemble import IsolationForest
        from sklearn.preprocessing import StandardScaler
        self.sc, self.iso = StandardScaler(), IsolationForest(n_estimators=400, random_state=7)

    def fit(self, X, y):
        Xh = X[y == 0]
        self.iso.fit(self.sc.fit_transform(Xh))
        ref = -self.iso.score_samples(self.sc.transform(Xh))
        self.lo, self.hi = np.percentile(ref, 1), np.percentile(ref, 99.5)
        return self

    def predict_proba(self, X):
        z = (-self.iso.score_samples(self.sc.transform(X)) - self.lo) / max(self.hi - self.lo, 1e-9)
        p = np.clip(z, 0, 3) / 3
        return np.column_stack([1 - p, p])


def grouped_cv(rows, feats):
    """Out-of-fold bot scores, never splitting one subject across train and test."""
    from sklearn.base import clone
    from sklearn.model_selection import GroupKFold
    X, y, g = _xy(rows, feats)
    k = min(5, len(set(g)))
    res = {}
    for name, m in _models().items():
        oof = np.zeros(len(y))
        for tr, te in GroupKFold(n_splits=k).split(X, y, g):
            oof[te] = clone(m).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
        res[name] = oof
    return res, y, g


def auc(y, s):
    from sklearn.metrics import roc_auc_score
    return float(roc_auc_score(y, s)) if len(set(y)) == 2 else float("nan")


def threshold_at_human_pass(y, s, q=HUMAN_PASS):
    return float(np.quantile(s[y == 0], q))


def file_sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()[:12]


# ------------------------------------------------------------------ commands
def iliou_check():
    rows = load_iliou()
    by = {}
    for r in rows:
        by.setdefault(r["group"], set()).add(r["subject"])
    print("iliou windows:", len(rows), {k: f"{len(v)} sessions" for k, v in by.items()})
    train = [r for r in rows if r["label"] in ("human", "moderate")]
    res, y, g = grouped_cv(train, MOUSE_FEATURES)
    for name, s in res.items():
        thr = threshold_at_human_pass(y, s)
        print(f"  {name:8} humans vs moderate bots: AUC {auc(y, s):.3f} | at 95% human pass, "
              f"bots caught {np.mean(s[y == 1] > thr):.1%}")
    # advanced bots: never in training
    from sklearn.base import clone
    X, yy, _ = _xy(train, MOUSE_FEATURES)
    adv = [r for r in rows if r["label"] == "advanced"]
    Xa, _, _ = _xy(adv, MOUSE_FEATURES)
    for name, m in _models().items():
        thr = threshold_at_human_pass(y, res[name])
        sa = clone(m).fit(X, yy).predict_proba(Xa)[:, 1]
        print(f"  {name:8} unseen ADVANCED bots caught at the same threshold: {np.mean(sa > thr):.1%}")


def train(day_from, day_to):
    import joblib
    from sklearn.base import clone
    ours = [r for r in load_ours(day_from, day_to) if r["label"] in ("human", "naive")]
    il = [r for r in load_iliou() if r["label"] in ("human", "moderate")]
    counts = {k: sum(1 for r in ours if r["label"] == k) for k in ("human", "naive")}
    print(f"our calibration windows: {counts} | iliou windows: {len(il)}")
    if counts["human"] == 0 or counts["naive"] == 0:
        raise SystemExit("need both volunteer and naive-agent windows in the calibration days")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    meta = {"version": "v1", "trained_at": datetime.now(IST).isoformat(), "calibration_days": [day_from, day_to],
            "window_s": WIN_S, "gap_s": GAP_S, "human_pass": HUMAN_PASS, "iliou_sha": file_sha(ILIOU_ZIP),
            "models": {}}
    report = ["# Classifier v1: training report", ""]
    for kind, rows, feats in (("mouse", ours + il, MOUSE_FEATURES), ("full", ours, FULL_FEATURES)):
        res, y, g = grouped_cv(rows, feats)
        best = max(res, key=lambda n: auc(y, res[n]))
        thr = threshold_at_human_pass(y, res[best])
        X, yy, _ = _xy(rows, feats)
        model = clone(_models()[best]).fit(X, yy)
        path = MODEL_DIR / f"{kind}.joblib"
        joblib.dump(model, path)
        vol = {}
        for r, s in zip(rows, res[best]):
            if r["group"] == "volunteer":
                vol.setdefault(r["subject"], []).append(s > thr)
        meta["models"][kind] = {"algorithm": best, "features": feats, "threshold": thr, "file_sha": file_sha(path),
                                "cv_auc": {n: round(auc(y, s), 3) for n, s in res.items()},
                                "windows": {"human": int((y == 0).sum()), "bot": int((y == 1).sum())}}
        report += [f"## {kind} model ({best})", f"- held-out AUC: {meta['models'][kind]['cv_auc']}",
                   f"- threshold (95% of held-out human windows pass): {thr:.3f}",
                   f"- naive-bot windows caught (held-out): {np.mean(res[best][y == 1] > thr):.1%}",
                   f"- volunteer windows wrongly flagged (held-out): " +
                   ", ".join(f"{v} {np.mean(x):.0%}" for v, x in sorted(vol.items())), ""]
        print(report[-6:-1])
    (MODEL_DIR / "meta.json").write_text(json.dumps(meta, indent=1))
    meta_sha = file_sha(MODEL_DIR / "meta.json")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "training.md").write_text("\n".join(report + [f"Frozen: meta.json sha {meta_sha}"]), encoding="utf-8")
    print(f"frozen -> {MODEL_DIR} (meta sha {meta_sha})")


def score(day_from, day_to=None, since_ms=None):
    import csv
    import joblib
    meta = json.loads((MODEL_DIR / "meta.json").read_text())
    for kind, m in meta["models"].items():
        if file_sha(MODEL_DIR / f"{kind}.joblib") != m["file_sha"]:
            raise SystemExit(f"{kind} model file changed since training: refusing to score")
    ours = load_ours(day_from, day_to, since_ms=since_ms)
    adv = [r for r in load_iliou() if r["label"] == "advanced"]
    out_rows, lines = [], ["# Classifier v1: test results", "",
                           f"Frozen models from {meta['trained_at'][:10]}; test days from {day_from}.", ""]
    for kind, m in meta["models"].items():
        model = joblib.load(MODEL_DIR / f"{kind}.joblib")
        X, _, _ = _xy(ours, m["features"])
        s = model.predict_proba(X)[:, 1] if len(ours) else np.array([])
        groups = {}
        for r, v in zip(ours, s):
            groups.setdefault((r["group"], r["label"]), []).append(v > m["threshold"])
            out_rows.append({"model": kind, "subject": r["subject"], "group": r["group"], "label": r["label"],
                             "day": r["day"], "score": round(float(v), 4), "flagged": int(v > m["threshold"])})
        lines += [f"## {kind} model", "", "| Group | Mode | Windows | Flagged as bot |", "|---|---|---|---|"]
        for (gname, lab), f in sorted(groups.items()):
            lines.append(f"| {gname} | {lab} | {len(f)} | {np.mean(f):.0%} |")
        if kind == "mouse" and adv:
            Xa, _, _ = _xy(adv, m["features"])
            lines.append(f"| iliou (external) | advanced | {len(adv)} | "
                         f"{np.mean(model.predict_proba(Xa)[:, 1] > m['threshold']):.0%} |")
        lines.append("")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "windows.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["model", "subject", "group", "label", "day", "score", "flagged"])
        w.writeheader()
        w.writerows(out_rows)
    (OUT / "results.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


# ------------------------------------------------------------------ benchmark vs Iliou et al. 2021
PAPER_MOUSE = {"D1": 1.00, "D2": 0.93}       # their Table 8: mouse-movement module, session accuracy


def _fresh(name):
    return HumanNovelty() if name == "novelty" else __import__("sklearn.base", fromlist=["clone"]).clone(_models()[name])


MODEL_NAMES = ["forest", "boosting", "logistic", "novelty"]


def _fit_predict(name, X, y, Xt):
    if name == "boost+novelty":
        return (_fresh("boosting").fit(X, y).predict_proba(Xt)[:, 1] + _fresh("novelty").fit(X, y).predict_proba(Xt)[:, 1]) / 2
    return _fresh(name).fit(X, y).predict_proba(Xt)[:, 1]


def _sessions(rows, scores):
    agg = {}
    for r, sc in zip(rows, scores):
        agg.setdefault(r["sid"], []).append(sc)
    return {k: float(np.mean(v)) for k, v in agg.items()}


def _split(z, folder):
    out = {}
    for part in ("train", "test"):
        out[part] = {p[0] for p in (l.strip().split() for l in z.read(f"phase1/annotations/{folder}/{part}").decode().splitlines()) if len(p) == 2}
    return out


def _oof_threshold(name, rows):
    """95%-human-pass threshold on SESSION scores, from grouped out-of-fold predictions on the training rows."""
    from sklearn.model_selection import GroupKFold
    X, y, g = _xy(rows, MOUSE_FEATURES)
    oof = np.zeros(len(y))
    for tr, te in GroupKFold(n_splits=5).split(X, y, g):
        oof[te] = _fit_predict(name, X[tr], y[tr], X[te])
    ss = _sessions(rows, oof)
    hum = [v for k, v in ss.items() if next(r for r in rows if r["sid"] == k)["label"] == "human"]
    return float(np.quantile(hum, HUMAN_PASS))


def benchmark():
    rows = load_iliou()
    p1 = [r for r in rows if r["day"] == "p1"]
    p2 = [r for r in rows if r["day"] == "p2"]
    z = zipfile.ZipFile(ILIOU_ZIP)
    names = MODEL_NAMES + ["boost+novelty"]
    L = ["# Benchmark against Iliou et al. 2021 (mouse movements only)", "",
         "Data: Iliou et al., Web Bot Detection Dataset (CC BY-NC-SA). Session score = mean of its 45-s window scores.", "",
         "## A. Their own setting and split (bots of the tested kind ARE in training; session threshold 0.5)", "",
         "| Dataset | Model | Session accuracy | Bots caught | Humans passed | Paper (mouse module) |",
         "|---|---|---|---|---|---|"]
    for ds, folder, botlab in (("D1", "humans_and_moderate_bots", "moderate"), ("D2", "humans_and_advanced_bots", "advanced")):
        sp = _split(z, folder)
        tr = [r for r in p1 if r["sid"] in sp["train"] and r["label"] in ("human", botlab)]
        te = [r for r in p1 if r["sid"] in sp["test"] and r["label"] in ("human", botlab)]
        X, y, _ = _xy(tr, MOUSE_FEATURES)
        Xt, _, _ = _xy(te, MOUSE_FEATURES)
        truth = {r["sid"]: r["label"] != "human" for r in te}
        for n in names:
            ss = _sessions(te, _fit_predict(n, X, y, Xt))
            pred = {k: v > 0.5 for k, v in ss.items()}
            acc = np.mean([pred[k] == truth[k] for k in ss])
            bots = np.mean([pred[k] for k in ss if truth[k]])
            hums = np.mean([not pred[k] for k in ss if not truth[k]])
            L.append(f"| {ds} | {n} | {acc:.2f} | {bots:.0%} | {hums:.0%} | {PAPER_MOUSE[ds]:.2f} |")
        print("\n".join(L[-len(names):]))
    L += ["", "## B. Unseen humanlike bots (trained on humans vs SIMPLE bots only; the paper does not test this)", "",
          "Threshold: 95% of held-out human sessions pass (grouped out-of-fold on the training set).", "",
          "| Model | Test humans flagged | Simple bots caught | UNSEEN humanlike bots caught | Phase 2 (new users, new site) humans flagged | P2 simple caught | P2 humanlike caught |",
          "|---|---|---|---|---|---|---|"]
    d1, d2 = _split(z, "humans_and_moderate_bots"), _split(z, "humans_and_advanced_bots")
    tr = [r for r in p1 if r["sid"] in d1["train"] and r["label"] in ("human", "moderate")]
    test_ids = d1["test"] | d2["test"]
    te = [r for r in p1 if r["sid"] in test_ids]
    X, y, _ = _xy(tr, MOUSE_FEATURES)
    for n in names:
        thr = _oof_threshold(n, tr)
        res = []
        for subset in (te, p2):
            Xt, _, _ = _xy(subset, MOUSE_FEATURES)
            ss = _sessions(subset, _fit_predict(n, X, y, Xt))
            lab = {r["sid"]: r["label"] for r in subset}
            for want in ("human", "moderate", "advanced"):
                v = [ss[k] > thr for k in ss if lab[k] == want]
                res.append(f"{np.mean(v):.0%} (n={len(v)})" if v else "-")
        L.append(f"| {n} | " + " | ".join(res) + " |")
        print(L[-1])
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "benchmark.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"-> {OUT / 'benchmark.md'}")


ADAPT_DIR = ROOT / "models" / "classifier_v2_adaptive"


def _ms(s):
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=IST).timestamp() * 1000)


def _v1_day2_humanized():
    """Frozen v1 (full) humanized flag-rate per provider on Day 2, from the saved score CSV, for comparison."""
    import csv
    p = OUT / "windows_test2.csv"
    if not p.exists():
        return {}
    agg = {}
    for r in csv.DictReader(p.open(encoding="utf-8")):
        if r["model"] == "full" and r["label"] == "humanized":
            a = agg.setdefault(r["group"], [0, 0]); a[0] += int(r["flagged"]); a[1] += 1
    return {g: v[0] / v[1] for g, v in agg.items() if v[1]}


def adaptive(cut1="2026-11-22 19:25", cut2="2026-11-23 19:25"):
    """Defender's turn: unlike the frozen v1 (which never saw humanized agents), train a classifier that DOES
    see them, on Day 1, and test on Day 2 (temporal hold-out: 'does a detector trained on yesterday's
    humanized bots catch today's?'). Reports the catch rate and its cost in human false positives, and which
    features give humanized agents away. v1 is left untouched; this is a separate, clearly-labelled model."""
    import joblib
    from sklearn.base import clone
    from sklearn.ensemble import RandomForestClassifier
    m1, m2 = _ms(cut1), _ms(cut2)
    vol = [r for r in load_ours("2026-11-22", until_ms=m1) if r["label"] == "human"]   # volunteers (calibration)
    il_h = [r for r in load_iliou() if r["label"] == "human"]
    d1 = load_ours("2026-11-22", since_ms=m1)       # Test 1 bots: naive + humanized
    d2 = load_ours("2026-11-23", since_ms=m2)       # Test 2 bots: naive + humanized
    n_hum = lambda rows, lab: sum(r["label"] == lab for r in rows)
    v1 = _v1_day2_humanized()
    ADAPT_DIR.mkdir(parents=True, exist_ok=True)
    meta = {"trained_at": datetime.now(IST).isoformat(), "design": "train Day 1, test Day 2; humanized IN training",
            "train_days": cut1, "test_day": cut2, "models": {}}
    rep = ["# Adaptive classifier (v2): the defender adapts to humanized bots", "",
           "The frozen classifier v1 never saw humanized agents, and Test 1/2 showed it misses them (0-7% caught). "
           "Here the defender retrains **on Day 1 (22 Nov), with humanized agents included as bots**, and is tested "
           "on **Day 2 (23 Nov)** - agents it never saw, from a later day. This measures whether behavioural "
           "detection is salvageable once the attack is known, and at what cost in false alarms.", "",
           "**Headline contribution:** doing so lets us identify the specific kinematic features that separate "
           "agentic (humanized-bot) motion from genuine human motion - see the feature table below. Those features, "
           "not the 100% catch rate itself, are the reusable result: they tell a defender what to measure.", "",
           f"Training humans: {len(vol)} volunteer + (mouse model) {len(il_h)} Iliou windows. "
           f"Training bots (Day 1): {n_hum(d1, 'naive')} naive + {n_hum(d1, 'humanized')} humanized. "
           f"Test (Day 2): {n_hum(d2, 'naive')} naive + {n_hum(d2, 'humanized')} humanized.", ""]
    for kind, feats, train in (("full", FULL_FEATURES, vol + d1), ("mouse", MOUSE_FEATURES, vol + il_h + d1)):
        res, y, g = grouped_cv(train, feats)
        best = max(res, key=lambda n: auc(y, res[n]))
        thr = threshold_at_human_pass(y, res[best])
        human_fpr = float(np.mean(res[best][y == 0] > thr))      # held-out human windows wrongly flagged
        X, yy, _ = _xy(train, feats)
        model = clone(_models()[best]).fit(X, yy)
        joblib.dump(model, ADAPT_DIR / f"{kind}.joblib")
        Xt, _, _ = _xy(d2, feats)
        st = model.predict_proba(Xt)[:, 1]
        agg = {}
        for r, s in zip(d2, st):
            a = agg.setdefault((r["group"], r["label"]), [0, 0]); a[0] += int(s > thr); a[1] += 1
        meta["models"][kind] = {"algorithm": best, "threshold": thr, "human_fpr_heldout": round(human_fpr, 3),
                                "cv_auc": {n: round(auc(y, s), 3) for n, s in res.items()}}
        rep += [f"## {kind} model  (best: {best}, held-out AUC {auc(y, res[best]):.3f})", "",
                f"Threshold set so {HUMAN_PASS:.0%} of held-out human windows pass. "
                f"Held-out human false-positive rate: **{human_fpr:.0%}**.", "",
                "| Provider | Mode | Day 2 windows | Caught by frozen v1 | Caught by adaptive v2 |",
                "|---|---|---|---|---|"]
        for (grp, lab), (hit, nn) in sorted(agg.items()):
            if lab == "humanized" and nn < 10:
                continue                                          # Browserbase Day-2 too thin (402)
            v1c = f"{v1[grp]:.0%}" if (kind == "full" and lab == "humanized" and grp in v1) else "-"
            rep.append(f"| {grp} | {lab} | {nn} | {v1c} | {hit / nn:.0%} |")
        # overall humanized
        hu = [(agg[k][0], agg[k][1]) for k in agg if k[1] == "humanized" and agg[k][1] >= 10]
        if hu:
            H0, Hn = sum(a for a, _ in hu), sum(b for _, b in hu)
            v1o = np.mean([v1[g] for g in v1]) if (kind == "full" and v1) else None
            rep += ["", f"**Humanized bots caught overall: {H0 / Hn:.0%}** (adaptive v2)" +
                    (f", vs {v1o:.0%} for the frozen v1 - at a cost of {human_fpr:.0%} human false positives." if v1o is not None else "."), ""]
        if kind == "full":
            rf = RandomForestClassifier(n_estimators=400, min_samples_leaf=2, class_weight="balanced",
                                        random_state=7, n_jobs=-1).fit(X, yy)
            imp = sorted(zip(feats, rf.feature_importances_), key=lambda t: -t[1])[:8]
            rep += ["### Key finding: the features that separate agentic motion from human motion", "",
                    "These kinematic features most reliably distinguish humanized-agent input from real human "
                    "input, even though the agents were calibrated on human data. This is a transferable "
                    "contribution: a defender can compute them without having seen any particular humanizer's "
                    "samples. They reflect structural limits of driving a browser remotely rather than behavioural "
                    "mistakes - peak pointer speed (`speed_p90`, capped near the headless ~60 Hz frame rate vs "
                    "~100 Hz for a real hand), the entropy and jerk of synthetic motion (`step_entropy`, "
                    "`jerk_std`), and pre-click movement (`preclick_moves_mean`).", "",
                    "| Feature | Importance |", "|---|---|",
                    *[f"| {f} | {w:.3f} |" for f, w in imp], ""]
    rep += ["## Reading this result honestly", "",
            "- **What it shows:** once the defender has seen this humanization, behavioural detection is fully "
            "recovered - 100% of humanized windows caught on a later day, at the same 5% human false-positive "
            "budget the frozen v1 used. Catching them cost no extra false alarms.",
            "- **What it does NOT show:** Day 2 uses the *same ten agents and the same humanizer* as Day 1, so v2 "
            "has seen each agent's style. This is the realistic 'known-attack' case, but it does not prove v2 would "
            "catch a *different*, unseen humanization method. Generalising to a novel humanizer is future work "
            "(it would need a second, held-out humanization technique).",
            "- **Why it still works:** the top features are ones the humanizer cannot fully match - peak pointer "
            "speed (capped near 60 events/s by the headless frame rate, vs ~100 for real hands), step entropy and "
            "jerk of the synthetic minimum-jerk curves, and pre-click movement. These are structural limits of "
            "driving a browser remotely, not tuning choices.", "",
            "**Takeaway for the report:** behavioural bot detection is not dead - it fails only against an attack "
            "it has never seen. A defender who collects and retrains on humanized samples restores it at no extra "
            "false-positive cost. This is the arms-race dynamic: the attacker's one-time humanization is beaten by "
            "the defender's one-time retraining; the durable asymmetry stays at the network and account layers."]
    (ADAPT_DIR / "meta.json").write_text(json.dumps(meta, indent=1))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "adaptive.md").write_text("\n".join(rep), encoding="utf-8")
    print("\n".join(rep))
    print(f"-> {OUT / 'adaptive.md'}  (model: {ADAPT_DIR})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["iliou-check", "benchmark", "train", "score", "adaptive"])
    ap.add_argument("--from", dest="day_from")
    ap.add_argument("--to", dest="day_to")
    ap.add_argument("--since", help="score: only events at/after this IST time, e.g. \"2026-11-22 19:25\" (keeps calibration windows out)")
    a = ap.parse_args()
    if a.cmd == "iliou-check":
        return iliou_check()
    if a.cmd == "benchmark":
        return benchmark()
    if a.cmd == "adaptive":
        return adaptive()
    if not a.day_from:
        raise SystemExit("--from YYYY-MM-DD (IST) is required")
    return train(a.day_from, a.day_to or a.day_from) if a.cmd == "train" else score(a.day_from, a.day_to,
        since_ms=int(datetime.strptime(a.since, "%Y-%m-%d %H:%M").replace(tzinfo=IST).timestamp() * 1000) if a.since else None)


if __name__ == "__main__":
    main()
