"""Turn the raw event log into result tables. Never edits logs/events.jsonl.

Usage:   python analyze.py
Writes:  results/sessions.csv, results/provider_summary.csv, results/registration.csv

Put this next to harness.py. Needs no extra packages.
Exclude the bg_* background accounts: they never run through the harness, so they
do not appear here anyway.
"""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent
EVENTS = ROOT / "logs" / "events.jsonl"
OUT = ROOT / "results"
REG_TYPES = {"signup_submitted", "registered", "register_error", "register_end"}


def med(values):
    return round(median(values)) if values else ""


def pct(values, q):
    if not values:
        return ""
    s = sorted(values)
    return s[min(len(s) - 1, int(round(q * (len(s) - 1))))]


def rate(num, den):
    return round(num / den, 3) if den else ""


def first_of(events, type_):
    return next((e for e in events if e["type"] == type_), None)


def load():
    by_session = defaultdict(list)
    for line in EVENTS.read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            by_session[e["session"]].append(e)
    return by_session


def session_row(events):
    f = events[0]
    types = [e["type"] for e in events]
    conn, login, end = first_of(events, "connected"), first_of(events, "login"), first_of(events, "session_end")
    oks = [e for e in events if e["type"] == "action_ok"]
    planned = end["minutes"] * 60 if end else None
    # the browser/page closing well before the planned session length = ended early
    stops = [e["t"] for e in events if e["type"] in ("disconnected", "page_closed")]
    early = int(bool(stops) and (planned is None or min(stops) < planned - 5))
    status = end["status"] if end else "no_end"
    return {
        "session": f["session"], "account": f["account"], "provider": f["provider"], "start": f["ts"],
        "connected": int(conn is not None),
        "connect_ms": conn["connect_ms"] if conn else "",
        "session_ok": int("session_ok" in types),       # saved login still valid
        "session_lost": int("session_lost" in types),   # had to log in again
        "login_ok": int(login["ok"]) if login else "",
        "login_ms": login["ms"] if login else "",
        "actions_attempted": types.count("action"),
        "actions_ok": len(oks),
        "action_errors": types.count("action_error"),
        "llm_fallbacks": types.count("llm_fallback"),
        "planned_s": round(planned) if planned else "",
        "duration_s": round(end["t"]) if end else "",
        "early_end": early,
        "status": status,
        "completed": int(status == "ok" and not early),
        "_nav_ms": [e["ms"] for e in events if e["type"] == "nav"],  # page-load time: the provider-sensitive latency
    }


def registration_row(events):
    f = events[0]
    conn, reg = first_of(events, "connected"), first_of(events, "registered")
    end, err = first_of(events, "register_end"), first_of(events, "register_error")
    return {
        "session": f["session"], "account": f["account"], "provider": f["provider"], "start": f["ts"],
        "connect_ms": conn["connect_ms"] if conn else "",
        "register_ms": reg["register_ms"] if reg else "",
        "confirm_login_ms": reg["confirm_login_ms"] if reg else "",
        "status": end["status"] if end else "no_end",
        "error": err["error"][:120] if err else "",
    }


def summarize(rows):
    by_prov = defaultdict(list)
    for r in rows:
        by_prov[r["provider"]].append(r)
    out = []
    for prov, rs in sorted(by_prov.items()):
        conn = [r for r in rs if r["connected"]]
        eligible = [r for r in rs if r["persist_eligible"] and (r["session_ok"] or r["session_lost"])]
        relogin = [r for r in rs if r["login_ok"] != ""]
        attempted = sum(r["actions_attempted"] for r in rs)
        nav_ms = [ms for r in rs for ms in r["_nav_ms"]]
        durations = [r["duration_s"] for r in rs if r["duration_s"] != ""]
        out.append({
            "provider": prov,
            "accounts": len({r["account"] for r in rs}),
            "sessions": len(rs),
            "connect_success_rate": rate(len(conn), len(rs)),
            "connect_ms_median": med([r["connect_ms"] for r in conn]),
            "connect_ms_p95": pct([r["connect_ms"] for r in conn], 0.95),
            "completion_rate": rate(sum(r["completed"] for r in rs), len(rs)),
            "early_end_rate": rate(sum(r["early_end"] for r in rs), len(rs)),
            "persistence_rate": rate(sum(r["session_ok"] for r in eligible), len(eligible)),
            "relogin_success_rate": rate(sum(r["login_ok"] for r in relogin), len(relogin)),
            "login_ms_median": med([r["login_ms"] for r in relogin]),
            "action_success_rate": rate(sum(r["actions_ok"] for r in rs), attempted),
            "nav_ms_median": med(nav_ms),
            "nav_ms_p95": pct(nav_ms, 0.95),
            "browser_minutes": round(sum(durations) / 60, 1),
            "llm_fallbacks": sum(r["llm_fallbacks"] for r in rs),
        })
    return out


def write_csv(path, rows, fields=None):
    if not rows:
        return
    fields = fields or [k for k in rows[0] if not k.startswith("_")]
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    OUT.mkdir(exist_ok=True)
    runs, regs = [], []
    for events in load().values():
        if any(e["type"] in REG_TYPES for e in events):
            regs.append(registration_row(events))
        else:
            runs.append(session_row(events))
    runs.sort(key=lambda r: r["start"])
    regs.sort(key=lambda r: r["start"])

    # persistence only counts sessions after an account's first one (the first has no saved login yet)
    seen = set()
    for r in runs:
        r["persist_eligible"] = int(r["account"] in seen)
        seen.add(r["account"])

    summary = summarize(runs)
    write_csv(OUT / "sessions.csv", runs)
    write_csv(OUT / "provider_summary.csv", summary)
    write_csv(OUT / "registration.csv", regs)

    for s in summary:
        print(f"\n== {s['provider']} ==")
        for k, v in s.items():
            if k != "provider":
                print(f"  {k:22} {v}")
    print(f"\n{len(runs)} run sessions, {len(regs)} registration attempts -> {OUT}")


if __name__ == "__main__":
    main()
