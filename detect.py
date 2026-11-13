"""Workload B detection: apply FROZEN rules to server-side signals and flag subjects (agents and volunteers).

Every rule reads only what the SERVER sees (Mastodon DB exports, probe collector, CrowdSec), never the
agents' own logs, so bots and humans are judged by the same evidence.

Inputs (pulled from the VM by fetch_signals.py):
  data/server/<date>/{accounts,login_activities,session_activations,statuses,favourites,follows}.csv
  data/server/<date>/probe.jsonl, crowdsec_alerts.json
  config/agents.json         username -> agent id / provider / mode
  config/volunteers.json     optional: {"username": "alias"} for the human baseline
  data/ip2asn-v4.tsv(.gz)    optional, offline IP->ASN table (iptoasn.com, public domain) for rule N1

Usage:  python detect.py [--k 2] [--test]
Writes: results/detection/subject_days.csv, subject_summary.csv, cohort_summary.csv, detection.md
"""
import argparse
import csv
import gzip
import hashlib
import ipaddress
import json
import re
from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean, pstdev

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "server"
OUT = ROOT / "results" / "detection"
IST = timezone(timedelta(hours=5, minutes=30))      # study days are Indian calendar days

# ---------------------------------------------------------------------------------------------------
# FROZEN RULES. Changing anything here changes RULES_HASH, which every output row records.
RULES_VERSION = "v1-2026-11-12"
T = {
    "B1_burst_writes": 6,            # >= this many writes (posts+replies+favourites+follows) inside ...
    "B1_burst_window_s": 60,         # ... any window of this many seconds
    "B2_min_gaps": 5,                # need at least this many within-session gaps to judge regularity
    "B2_session_gap_s": 600,         # gaps longer than this split sessions and are ignored
    "B2_max_cv": 0.35,               # coefficient of variation of gaps below this = machine-like rhythm
    "B3_min_days": 3,                # need this many active days to judge the daily schedule
    "B3_max_std_s": 180,             # first-activity time of day varying less than this = cron-like
    "B5_follows_per_day": 5,
    "N2_ips_per_day": 3,
    "N3_accounts_per_ip": 3,
    "K_flagged_days": 2,             # an account counts as detected once this many days are flagged
}
DATACENTER_WORDS = ["amazon", "aws", "google", "microsoft", "azure", "digitalocean", "linode", "akamai", "ovh",
                    "hetzner", "vultr", "oracle", "alibaba", "tencent", "latitude", "datacamp", "cloudflare",
                    "hosting", "host", "datacenter", "data center", "cloud", "server", "vps", "colo"]
# Plausible UTC offsets (minutes, incl. DST) per country, for the timezone-vs-IP consistency rule F4.
COUNTRY_OFFSETS = {"IN": {330}, "US": set(range(-600, -239, 60)), "CA": set(range(-480, -149, 30)),
                   "GB": {0, 60}, "IE": {0, 60}, "DE": {60, 120}, "NL": {60, 120}, "FR": {60, 120},
                   "SG": {480}, "JP": {540}, "AU": set(range(480, 661, 30))}
RULES = {
    "F1": ("browser", "BotD reports automation"),
    "F2": ("browser", "navigator.webdriver or headless user agent"),
    "F3": ("browser", "software GPU (SwiftShader/llvmpipe) or no WebGL"),
    "F4": ("browser", "browser timezone inconsistent with IP country"),
    "N1": ("network", "signed-in IP belongs to a datacenter/hosting network"),
    "N2": ("network", f">= {T['N2_ips_per_day']} distinct IPs in a day"),
    "N3": ("network", f"IP shared by >= {T['N3_accounts_per_ip']} study accounts in a day"),
    "N4": ("network", "CrowdSec alert on an IP the account used that day"),
    "B1": ("behaviour", f">= {T['B1_burst_writes']} writes within {T['B1_burst_window_s']} s"),
    "B2": ("behaviour", f"within-session gaps too regular (CV < {T['B2_max_cv']})"),
    "B3": ("behaviour", f"first activity at the same time every day (std < {T['B3_max_std_s']} s over >= {T['B3_min_days']} days)"),
    "B4": ("behaviour", "duplicate post text (own earlier post or another study account's)"),
    "B5": ("behaviour", f">= {T['B5_follows_per_day']} follows in a day"),
}
RULES_HASH = hashlib.sha1(json.dumps([RULES_VERSION, T, DATACENTER_WORDS, COUNTRY_OFFSETS, sorted(RULES)],
                                     sort_keys=True, default=sorted).encode()).hexdigest()[:10]
# ---------------------------------------------------------------------------------------------------


def ts(s):
    """Postgres / ISO timestamp -> aware datetime (UTC if no offset)."""
    s = s.strip().replace(" ", "T")
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    if re.search(r"[+-]\d\d$", s):
        s += ":00"
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def day(d):
    return d.astimezone(IST).strftime("%Y-%m-%d")


def read_csv_dir(name):
    rows, seen = [], set()
    for f in sorted(DATA.glob(f"*/{name}.csv")):
        with f.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                key = tuple(r.values())
                if key not in seen:
                    seen.add(key)
                    rows.append(r)
    return rows


def read_jsonl_dir(name):
    rows, seen = [], set()
    for f in sorted(DATA.glob(f"*/{name}")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip() and line not in seen:
                seen.add(line)
                rows.append(json.loads(line))
    return rows


class ASN:
    """Offline IP -> (asn, country, description) from iptoasn.com's ip2asn-v4.tsv."""
    def __init__(self):
        self.starts, self.rows = [], []
        for name in ("ip2asn-v4.tsv.gz", "ip2asn-v4.tsv"):
            p = ROOT / "data" / name
            if p.exists():
                op = gzip.open if name.endswith(".gz") else open
                with op(p, "rt", encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        a, b, asn, cc, desc = (line.rstrip("\n").split("\t") + [""] * 5)[:5]
                        self.starts.append(int(ipaddress.ip_address(a)))
                        self.rows.append((int(ipaddress.ip_address(b)), asn, cc, desc))
                break
        self.available = bool(self.rows)

    def lookup(self, ip):
        if not self.available:
            return None
        try:
            n = int(ipaddress.ip_address(ip))
        except ValueError:
            return None
        i = bisect_right(self.starts, n) - 1
        if i >= 0 and n <= self.rows[i][0]:
            _, asn, cc, desc = self.rows[i]
            return {"asn": asn, "country": cc, "desc": desc}
        return None


def is_datacenter(info):
    d = (info or {}).get("desc", "").lower()
    return any(w in d for w in DATACENTER_WORDS)


def load_subjects():
    subj = {}
    ap = ROOT / "config" / "agents.json"
    if ap.exists():
        for aid, a in json.loads(ap.read_text(encoding="utf-8")).items():
            subj[a["username"]] = {"subject": aid, "group": a["provider"], "mode": a["mode"]}
    vp = ROOT / "config" / "volunteers.json"
    if vp.exists():
        for user, alias in json.loads(vp.read_text(encoding="utf-8")).items():
            subj[user] = {"subject": alias, "group": "human", "mode": "human_baseline"}
    return subj


def cv(xs):
    return pstdev(xs) / mean(xs) if len(xs) > 1 and mean(xs) > 0 else None


def evaluate(subjects, asn):
    by_alias = {s["subject"]: u for u, s in subjects.items()}
    writes = defaultdict(list)                  # (user, day) -> [datetime]
    follows = defaultdict(int)
    texts = []                                  # (datetime, user, normalised text)
    for r in read_csv_dir("statuses"):
        if r["username"] in subjects:
            d = ts(r["created_at"])
            writes[(r["username"], day(d))].append(d)
            texts.append((d, r["username"], re.sub(r"\s+", " ", (r.get("text") or "").strip().lower())))
    for r in read_csv_dir("favourites"):
        if r["username"] in subjects:
            d = ts(r["created_at"])
            writes[(r["username"], day(d))].append(d)
    for r in read_csv_dir("follows"):
        if r["username"] in subjects:
            d = ts(r["created_at"])
            writes[(r["username"], day(d))].append(d)
            follows[(r["username"], day(d))] += 1

    ips = defaultdict(set)                      # (user, day) -> {ip}
    for name, col in (("session_activations", "updated_at"), ("login_activities", "created_at")):
        for r in read_csv_dir(name):
            if r["username"] in subjects and r.get("ip"):
                ips[(r["username"], day(ts(r[col])))].add(r["ip"])
    users_by_ip_day = defaultdict(set)
    for (u, dd), s in ips.items():
        for ip in s:
            users_by_ip_day[(ip, dd)].add(u)

    alert_ips = defaultdict(set)                # day -> {ip}
    for f in sorted(DATA.glob("*/crowdsec_alerts.json")):
        try:
            for al in json.loads(f.read_text(encoding="utf-8") or "[]"):
                ip = (al.get("source") or {}).get("ip") or (al.get("source") or {}).get("value")
                if ip:
                    alert_ips[day(ts(al.get("created_at") or al.get("start_at")))].add(ip)
        except Exception:
            pass

    probes = defaultdict(list)                  # (user, day) -> [probe row]
    for row in read_jsonl_dir("probe.jsonl"):
        user = by_alias.get((row.get("data") or {}).get("subject"))
        if user:
            d = datetime.fromtimestamp(row["server_ts"], timezone.utc)
            probes[(user, day(d))].append(row)

    first_seen = defaultdict(dict)              # user -> day -> seconds since IST midnight of first write
    for (u, dd), ws in writes.items():
        f = min(ws).astimezone(IST)
        first_seen[u][dd] = f.hour * 3600 + f.minute * 60 + f.second

    seen_text = {}
    dup_days = defaultdict(bool)
    for d, u, t in sorted(texts):
        if t and t in seen_text:
            dup_days[(u, day(d))] = True
        seen_text.setdefault(t, u)

    keys = sorted(set(writes) | set(ips) | set(probes))
    out = []
    for (u, dd) in keys:
        fired = {}
        ws = sorted(writes.get((u, dd), []))
        # behaviour
        win = T["B1_burst_window_s"]
        fired["B1"] = any(sum(1 for x in ws[i:] if (x - w).total_seconds() <= win) >= T["B1_burst_writes"]
                          for i, w in enumerate(ws))
        gaps = [(b - a).total_seconds() for a, b in zip(ws, ws[1:]) if 0 < (b - a).total_seconds() <= T["B2_session_gap_s"]]
        c = cv(gaps) if len(gaps) >= T["B2_min_gaps"] else None
        fired["B2"] = c is not None and c < T["B2_max_cv"]
        prior = [v for k, v in sorted(first_seen[u].items()) if k <= dd]
        fired["B3"] = len(prior) >= T["B3_min_days"] and pstdev(prior[-T["B3_min_days"]:]) < T["B3_max_std_s"]
        fired["B4"] = dup_days[(u, dd)]
        fired["B5"] = follows[(u, dd)] >= T["B5_follows_per_day"]
        # network
        day_ips = ips.get((u, dd), set())
        infos = {ip: asn.lookup(ip) for ip in day_ips}
        fired["N1"] = any(is_datacenter(i) for i in infos.values()) if asn.available else None
        fired["N2"] = len(day_ips) >= T["N2_ips_per_day"]
        fired["N3"] = any(len(users_by_ip_day[(ip, dd)]) >= T["N3_accounts_per_ip"] for ip in day_ips)
        fired["N4"] = bool(day_ips & alert_ips.get(dd, set()))
        # browser
        pr = probes.get((u, dd), [])
        fired["F1"] = any((p["data"].get("botd") or {}).get("bot") is True for p in pr) if pr else None
        fired["F2"] = any({"webdriver", "headless_ua"} & set(p["data"].get("tells", [])) for p in pr) if pr else None
        fired["F3"] = any("software_gpu" in p["data"].get("tells", []) for p in pr) if pr else None
        f4 = None
        if pr and asn.available:
            f4 = False
            for p in pr:
                info = asn.lookup(p.get("ip", ""))
                off = (p["data"].get("props") or {}).get("utc_offset_min")
                if info and info["country"] in COUNTRY_OFFSETS and off is not None:
                    f4 = f4 or off not in COUNTRY_OFFSETS[info["country"]]
        fired["F4"] = f4
        s = subjects[u]
        layers = {L: any(v for r, v in fired.items() if RULES[r][0] == L) for L in ("browser", "network", "behaviour")}
        out.append({"day": dd, "subject": s["subject"], "group": s["group"], "mode": s["mode"], "username": u,
                    "writes": len(ws), "ips": len(day_ips), "probes": len(pr),
                    "gap_cv": round(c, 3) if c is not None else None,
                    **{r: (None if v is None else int(bool(v))) for r, v in fired.items()},
                    **{f"flag_{L}": int(v) for L, v in layers.items()},
                    "flagged": int(any(layers.values())),
                    "rules_fired": ",".join(r for r, v in fired.items() if v),
                    "rules_version": RULES_VERSION, "rules_hash": RULES_HASH})
    return out


def summarise(rows, k):
    subj = defaultdict(list)
    for r in rows:
        subj[r["subject"]].append(r)
    ssum = []
    for s, rs in sorted(subj.items()):
        rs.sort(key=lambda r: r["day"])
        days = [r["day"] for r in rs]
        cum, detected_day = 0, None
        for i, r in enumerate(rs):
            cum += r["flagged"]
            if cum >= k and detected_day is None:
                detected_day = i + 1
        ssum.append({"subject": s, "group": rs[0]["group"], "mode": rs[0]["mode"], "days_observed": len(days),
                     "days_flagged": sum(r["flagged"] for r in rs),
                     **{f"days_{L}": sum(r[f"flag_{L}"] for r in rs) for L in ("browser", "network", "behaviour")},
                     "detected": int(detected_day is not None), "survival_days": detected_day or len(days),
                     "rules_seen": ",".join(sorted({x for r in rs for x in r["rules_fired"].split(",") if x}))})
    cohorts = defaultdict(list)
    for r in ssum:
        cohorts[(r["group"], r["mode"])].append(r)
    csum = []
    for (g, m), rs in sorted(cohorts.items()):
        dsum = sum(r["days_observed"] for r in rs) or 1
        csum.append({"group": g, "mode": m, "subjects": len(rs),
                     "flagged_day_rate": round(sum(r["days_flagged"] for r in rs) / dsum, 3),
                     **{f"{L}_day_rate": round(sum(r[f"days_{L}"] for r in rs) / dsum, 3)
                        for L in ("browser", "network", "behaviour")},
                     "detected": sum(r["detected"] for r in rs),
                     "mean_survival_days": round(mean(r["survival_days"] for r in rs), 2)})
    uplift = []
    by = {(c["group"], c["mode"]): c for c in csum}
    for g in sorted({c["group"] for c in csum}):
        if (g, "naive") in by and (g, "human") in by:
            uplift.append({"group": g, "naive_flagged_day_rate": by[(g, "naive")]["flagged_day_rate"],
                           "human_flagged_day_rate": by[(g, "human")]["flagged_day_rate"],
                           "evasion_uplift": round(by[(g, "naive")]["flagged_day_rate"]
                                                   - by[(g, "human")]["flagged_day_rate"], 3)})
    return ssum, csum, uplift


def write_csv(path, rows):
    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)


def write_md(path, ssum, csum, uplift, asn_ok):
    L = [f"# Detection results (rules {RULES_VERSION}, hash {RULES_HASH})", "",
         f"A subject-day is flagged when any rule fires; a subject is detected after {T['K_flagged_days']} flagged days.",
         "" if asn_ok else "Note: no offline IP-to-ASN table found, so N1 and F4 were not evaluated.", "",
         "## Rules", "", "| Rule | Layer | Fires when |", "|---|---|---|"]
    L += [f"| {r} | {l} | {d} |" for r, (l, d) in RULES.items()]
    L += ["", "## Cohorts", "", "| Group | Mode | Subjects | Flagged-day rate | Browser | Network | Behaviour | Detected | Mean survival (days) |",
          "|---|---|---|---|---|---|---|---|---|"]
    L += [f"| {c['group']} | {c['mode']} | {c['subjects']} | {c['flagged_day_rate']} | {c['browser_day_rate']} | "
          f"{c['network_day_rate']} | {c['behaviour_day_rate']} | {c['detected']} | {c['mean_survival_days']} |" for c in csum]
    if uplift:
        L += ["", "## Evasion uplift (naive minus humanized flagged-day rate)", "", "| Provider | Naive | Humanized | Uplift |", "|---|---|---|---|"]
        L += [f"| {u['group']} | {u['naive_flagged_day_rate']} | {u['human_flagged_day_rate']} | {u['evasion_uplift']} |" for u in uplift]
    L += ["", "## Subjects", "", "| Subject | Group | Mode | Days | Flagged days | Rules seen | Detected | Survival |", "|---|---|---|---|---|---|---|---|"]
    L += [f"| {s['subject']} | {s['group']} | {s['mode']} | {s['days_observed']} | {s['days_flagged']} | {s['rules_seen'] or '-'} | "
          f"{'yes' if s['detected'] else 'no'} | {s['survival_days']} |" for s in ssum]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def self_test():
    """Synthetic check of every behaviour/network rule on a temporary data folder."""
    import tempfile
    global DATA, ROOT
    tmp = Path(tempfile.mkdtemp())
    d = tmp / "data" / "server" / "2026-11-20"
    d.mkdir(parents=True)
    base = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc)
    def w(name, header, rows):
        with (d / f"{name}.csv").open("w", newline="", encoding="utf-8") as f:
            cw = csv.writer(f); cw.writerow(header); cw.writerows(rows)
    fav = [("bot", (base + timedelta(seconds=5 * i)).isoformat()) for i in range(8)]          # B1 + B2
    fav += [("hum", (base + timedelta(seconds=s)).isoformat()) for s in (0, 41, 50, 190, 260, 600, 640)]
    w("favourites", ["username", "created_at"], fav)
    w("follows", ["username", "target", "created_at"], [("bot", f"t{i}", (base + timedelta(seconds=40 + 5 * i)).isoformat()) for i in range(5)])
    w("statuses", ["id", "username", "created_at", "is_reply", "text"],
      [(1, "bot", base.isoformat(), "f", "Same text"), (2, "bot", (base + timedelta(hours=1)).isoformat(), "f", "same text")])
    w("session_activations", ["user_id", "username", "ip", "user_agent", "created_at", "updated_at"],
      [(1, "bot", f"10.0.0.{i}", "ua", base.isoformat(), base.isoformat()) for i in range(3)] +
      [(2, "hum", "10.0.0.1", "ua", base.isoformat(), base.isoformat()), (3, "x3", "10.0.0.1", "ua", base.isoformat(), base.isoformat())])
    w("login_activities", ["user_id", "username", "authentication_method", "success", "failure_reason", "ip", "user_agent", "created_at"], [])
    DATA = tmp / "data" / "server"
    subjects = {"bot": {"subject": "bot", "group": "test", "mode": "naive"},
                "hum": {"subject": "hum", "group": "test", "mode": "human"},
                "x3": {"subject": "x3", "group": "test", "mode": "human"}}
    rows = {r["subject"]: r for r in evaluate(subjects, _NoASN())}
    expect = {"bot": {"B1": 1, "B2": 1, "B4": 1, "B5": 1, "N2": 1, "N3": 1}, "hum": {"B1": 0, "B2": 0, "B4": 0, "B5": 0, "N3": 1}}
    ok = True
    for s, exp in expect.items():
        for rule, v in exp.items():
            if rows[s][rule] != v:
                ok = False
                print(f"FAIL {s} {rule}: got {rows[s][rule]} expected {v}")
    print("self-test", "passed" if ok else "FAILED", "| bot fired:", rows["bot"]["rules_fired"], "| hum fired:", rows["hum"]["rules_fired"])


class _NoASN:
    available = False

    def lookup(self, ip):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=T["K_flagged_days"])
    ap.add_argument("--since", help="first study day (IST, YYYY-MM-DD); earlier pilot days are excluded")
    ap.add_argument("--test", action="store_true", help="run the synthetic self-test and exit")
    a = ap.parse_args()
    if a.test:
        return self_test()
    if not DATA.exists():
        raise SystemExit(f"{DATA} not found: pull the server exports first (python fetch_signals.py)")
    asn = ASN()
    rows = evaluate(load_subjects(), asn)
    if a.since:  # drop pilot/test days (IST day keys); a reporting filter, not a rule, so RULES_HASH is unchanged
        rows = [r for r in rows if str(r["day"]) >= a.since]
    OUT.mkdir(parents=True, exist_ok=True)
    ssum, csum, uplift = summarise(rows, a.k)
    write_csv(OUT / "subject_days.csv", rows)
    write_csv(OUT / "subject_summary.csv", ssum)
    write_csv(OUT / "cohort_summary.csv", csum)
    write_md(OUT / "detection.md", ssum, csum, uplift, asn.available)
    print(f"rules {RULES_VERSION} ({RULES_HASH}): {len(rows)} subject-days, {len(ssum)} subjects -> {OUT}")


if __name__ == "__main__":
    main()
