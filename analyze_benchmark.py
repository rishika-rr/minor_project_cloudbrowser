"""Summarise logs/benchmark.jsonl (Workload A) into result tables and the ranked Browser Evaluation Matrix.

Usage:   python analyze_benchmark.py                 # all runs
         python analyze_benchmark.py --runs ab12 cd34 # only these run ids
Writes (results/):
  benchmark_summary.csv      provider x mode x concurrency: success, per-phase medians, p95, browser-minutes
  benchmark_concurrency.csv  provider x level: success rate, slowdown vs level 1, throughput, disconnects
  benchmark_network.csv      per provider (probe sessions): connect split, CDP round-trip, TTFB, egress IP/ASN
  benchmark_fingerprint.csv  per provider: what the remote browser exposes (webdriver, UA, WebGL, ...)
  humanization_cost.csv      only if --mode human rows exist: human vs plain provider_ms
  evaluation_matrix.csv/.md  normalised, weighted, ranked matrix (cloud providers; local = reference row)
No extra packages needed.
"""
import argparse
import ast
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).parent
LOG = ROOT / "logs" / "benchmark.jsonl"
OUT = ROOT / "results"
CONTROL = "local"
NO_SESSION_API = {"local", "browserless"}

# (key, better, weight, description). Weights sum to 1. Change them here and say so in the report.
MATRIX = [
    ("provider_ms_L1",        "lower",  0.20, "Script execution speed: median registration time at concurrency 1 (excl. mail + form hold)"),
    ("success_rate",          "higher", 0.20, "Reliability: share of registrations that completed, all levels"),
    ("connect_ms",            "lower",  0.10, "Session start: median connect time (session API + CDP attach)"),
    ("cdp_rtt_ms",            "lower",  0.10, "Integration latency: median script<->browser CDP round-trip"),
    ("success_rate_maxlevel", "higher", 0.10, "Concurrency handling: success rate at the highest concurrency level"),
    ("slowdown_maxlevel",     "lower",  0.10, "Concurrency handling: median provider_ms at max level / at level 1"),
    ("stability_iqr_ratio",   "lower",  0.05, "Multi-session stability: IQR / median of provider_ms at level 1 (+ unexpected disconnects)"),
    ("integration_overhead",  "lower",  0.05, "Integration overhead: adapter LOC + 5 x setup steps + 10 x workarounds"),
    ("stealth_flags",         "lower",  0.10, "Fingerprint: automation tells exposed by the browser (webdriver, headless UA, software GPU, ...)"),
]


def nums(values):
    return [v for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]


def med(values):
    v = nums(values)
    return round(median(v)) if v else None


def fmed(values):
    v = nums(values)
    return round(median(v), 2) if v else None


def pct(values, q):
    v = sorted(nums(values))
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else None


def iqr_ratio(values):
    v = sorted(nums(values))
    if len(v) < 2:
        return None
    m = median(v)
    return round((pct(v, 0.75) - pct(v, 0.25)) / m, 3) if m else None


def col(rows, key):
    return [r.get(key) for r in rows]


def flat(rows, key):
    return [x for r in rows for x in (r.get(key) or [])]


def redact(v):
    """Strip one-time confirmation tokens from error text so result tables are safe to publish."""
    return re.sub(r"(confirmation_token=)[^\s\"'&]+", r"\g<1>REDACTED", v) if isinstance(v, str) else v


def write_csv(path, rows):
    if not rows:
        return
    rows = [{k: redact(v) for k, v in r.items()} for r in rows]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def adapter_loc():
    """Non-blank, non-comment lines of each provider's adapter function in providers.py."""
    src = (ROOT / "providers.py").read_text(encoding="utf-8")
    lines = src.splitlines()
    out = {}
    for node in ast.parse(src).body:
        if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)) and node.name.startswith("_") and node.name != "_quiet":
            body = lines[node.lineno - 1:node.end_lineno]
            out[node.name[1:]] = sum(1 for l in body if l.strip() and not l.strip().startswith("#"))
    return out


def stealth_flags(fp):
    if not fp:
        return None, ""
    tells = {
        "webdriver": fp.get("webdriver") is True,
        "headless_ua": fp.get("headless_ua") is True,
        "software_gpu": any(s in str(fp.get("webgl", "")).lower() for s in ("swiftshader", "llvmpipe", "none", "software")),
        "no_plugins": fp.get("plugins") == 0,
        "no_window_chrome": fp.get("chrome_obj") is False,
        "no_languages": not fp.get("languages"),
    }
    hit = [k for k, v in tells.items() if v]
    return len(hit), ",".join(hit)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+")
    ap.add_argument("--out", help="output folder (default results/), e.g. results/scaling")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = ROOT / a.out
    if not LOG.exists():
        raise SystemExit(f"{LOG} not found: run benchmark_register.py first")
    OUT.mkdir(parents=True, exist_ok=True)
    events = [json.loads(l) for l in LOG.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.runs:
        events = [e for e in events if e.get("run") in a.runs]
    acc_all = [e for e in events if e["type"] == "bench_account"]
    # Our own faults (SSH tunnel / Mailpit down) say nothing about the provider: exclude them.
    # Older rows lack the flag, so also recognise a mail_wait connection error to the local tunnel.
    def is_harness_fault(e):
        return e.get("harness_fault") or (e.get("failed_phase") == "mail_wait" and "127.0.0.1" in e.get("error", ""))
    faults = [e for e in acc_all if is_harness_fault(e)]
    acc = [e for e in acc_all if not is_harness_fault(e)]
    write_csv(OUT / "harness_faults.csv", [{k: e.get(k) for k in ("ts", "run", "round", "provider", "level", "failed_phase", "error")}
                                           for e in faults])
    lvl = [e for e in events if e["type"] == "bench_level"]
    probes = [e for e in events if e["type"] == "bench_probe"]
    probe_err = Counter(e["provider"] for e in events if e["type"] == "bench_probe_error")
    providers = sorted({e["provider"] for e in acc + probes}, key=lambda p: (p != CONTROL, p))

    # ---------- 1. summary: provider x mode x level ----------
    groups, walls = defaultdict(list), defaultdict(list)
    for e in acc:
        groups[(e["provider"], e["mode"], e["level"])].append(e)
    for e in lvl:
        walls[(e["provider"], e["mode"], e["level"])].append(e)
    summary = []
    for key in sorted(groups, key=lambda k: (k[0] != CONTROL, k)):
        g = groups[key]
        ok = [e for e in g if e["status"] == "ok"]
        summary.append({
            "provider": key[0], "mode": key[1], "concurrency": key[2],
            "attempted": len(g), "succeeded": len(ok), "success_rate": round(len(ok) / len(g), 3),
            "connect_ms_median": med(col(g, "connect_ms")), "connect_ms_p95": pct(col(g, "connect_ms"), 0.95),
            "create_ms_median": med(col(g, "create_ms")), "cdp_ms_median": med(col(g, "cdp_ms")),
            "load_form_ms_median": med(col(ok, "load_form_ms")),
            "signup_ttfb_ms_median": med(col(ok, "signup_ttfb_ms")),
            "fill_submit_ms_median": med(col(ok, "fill_submit_ms")),
            "confirm_login_ms_median": med(col(ok, "confirm_login_ms")),
            "release_ms_median": med(col(g, "release_ms")),
            "provider_ms_median": med(col(ok, "provider_ms")), "provider_ms_p95": pct(col(ok, "provider_ms"), 0.95),
            "mail_wait_ms_median": med(col(ok, "mail_wait_ms")),
            "level_wall_ms_median": med(col(walls[key], "wall_ms")),
            "throughput_per_min_median": fmed(col(walls[key], "throughput_per_min")),
            "unexpected_disconnects": sum(1 for e in g if e.get("unexpected_disconnect")),
            "browser_minutes": round(sum(nums(col(g, "browser_s"))) / 60, 1),
            "failed_phases": "; ".join(f"{k}:{v}" for k, v in Counter(e["failed_phase"] for e in g if e["status"] != "ok").items()),
            "sample_error": next((e["error"] for e in g if e["status"] != "ok"), ""),
        })
    write_csv(OUT / "benchmark_summary.csv", summary)

    # ---------- 2. concurrency (plain mode) ----------
    plain = {k: v for k, v in groups.items() if k[1] == "plain"}
    conc, per_prov = [], {}
    for p in providers:
        levels = sorted(l for (pp, _, l) in plain if pp == p)
        if not levels:
            continue
        base = med(col([e for e in plain[(p, "plain", levels[0])] if e["status"] == "ok"], "provider_ms"))
        for l in levels:
            g = plain[(p, "plain", l)]
            ok = [e for e in g if e["status"] == "ok"]
            m = med(col(ok, "provider_ms"))
            conc.append({"provider": p, "concurrency": l, "attempted": len(g), "success_rate": round(len(ok) / len(g), 3),
                         "provider_ms_median": m, "slowdown_vs_L1": round(m / base, 2) if m and base else None,
                         "throughput_per_min_median": fmed(col(walls[(p, "plain", l)], "throughput_per_min")),
                         "connect_failures": sum(1 for e in g if e["failed_phase"] == "connect"),
                         "unexpected_disconnects": sum(1 for e in g if e.get("unexpected_disconnect"))})
        allg = [e for l in levels for e in plain[(p, "plain", l)]]
        top = [r for r in conc if r["provider"] == p][-1]
        l1 = [e for e in plain[(p, "plain", levels[0])] if e["status"] == "ok"]
        per_prov[p] = {
            "provider_ms_L1": base,
            "success_rate": round(sum(e["status"] == "ok" for e in allg) / len(allg), 3),
            "connect_ms": med(col(allg, "connect_ms")),
            "success_rate_maxlevel": top["success_rate"],
            "slowdown_maxlevel": top["slowdown_vs_L1"],
            "stability_iqr_ratio": (None if iqr_ratio(col(l1, "provider_ms")) is None else
                                    round(iqr_ratio(col(l1, "provider_ms")) + 0.1 * sum(bool(e.get("unexpected_disconnect")) for e in allg), 3)),
            "max_level": top["concurrency"], "registrations": len(allg),
            "browser_minutes": round(sum(nums(col(allg, "browser_s"))) / 60, 1),
        }
    write_csv(OUT / "benchmark_concurrency.csv", conc)

    # ---------- 3. network + 4. fingerprint (probe sessions) ----------
    net, fps = [], []
    for p in providers:
        pr = [e for e in probes if e["provider"] == p]
        if not pr:
            continue
        ips = [e.get("egress_ip") for e in pr if e.get("egress_ip")]
        net.append({"provider": p, "probes": len(pr), "probe_errors": probe_err.get(p, 0),
                    "connect_ms_median": med(col(pr, "connect_ms")), "create_ms_median": med(col(pr, "create_ms")),
                    "cdp_ms_median": med(col(pr, "cdp_ms")), "cdp_rtt_ms_median": med(col(pr, "cdp_rtt_ms")),
                    "cdp_rtt_ms_p95": pct(flat(pr, "cdp_rtts"), 0.95),
                    "about_wall_ms_median": med(flat(pr, "nav_wall_ms")), "about_ttfb_ms_median": med(flat(pr, "nav_ttfb_ms")),
                    "about_dcl_ms_median": med(flat(pr, "nav_dcl_ms")),
                    "distinct_egress_ips": len(set(ips)), "egress_country": Counter(e.get("egress_country") for e in pr).most_common(1)[0][0],
                    "egress_org": Counter(e.get("egress_org") for e in pr).most_common(1)[0][0]})
        fp = pr[-1].get("fingerprint") or {}
        n, which = stealth_flags(fp)
        fps.append({"provider": p, "stealth_flags": n, "tells": which, **{k: fp.get(k) for k in
                    ("webdriver", "headless_ua", "user_agent", "platform", "cpu", "memory_gb", "languages",
                     "plugins", "timezone", "screen", "window", "webgl", "chrome_obj")}})
        if p in per_prov:
            per_prov[p]["cdp_rtt_ms"] = med(col(pr, "cdp_rtt_ms"))
            per_prov[p]["stealth_flags"] = n
            per_prov[p]["about_ttfb_ms"] = med(flat(pr, "nav_ttfb_ms"))
    write_csv(OUT / "benchmark_network.csv", net)
    write_csv(OUT / "benchmark_fingerprint.csv", fps)

    # ---------- 5. humanization cost ----------
    hum = []
    for p in providers:
        h = [e for (pp, m, _), g in groups.items() if pp == p and m == "human" for e in g if e["status"] == "ok"]
        pl = [e for (pp, m, _), g in groups.items() if pp == p and m == "plain" for e in g if e["status"] == "ok"]
        if h and pl:
            hm, pm = med(col(h, "provider_ms")), med(col(pl, "provider_ms"))
            hum.append({"provider": p, "plain_ms_median": pm, "human_ms_median": hm, "overhead_x": round(hm / pm, 2)})
    write_csv(OUT / "humanization_cost.csv", hum)

    # ---------- 6. ranked evaluation matrix ----------
    ij = ROOT / "config" / "integration.json"
    integ = json.loads(ij.read_text()) if ij.exists() else {}
    loc = adapter_loc()
    for p, row in per_prov.items():
        i = integ.get(p, {})
        row["adapter_loc"] = loc.get(p, 0)
        row["integration_overhead"] = (None if p == CONTROL else
                                       loc.get(p, 0) + 5 * (i.get("setup_steps") or 0) + 10 * (i.get("workarounds") or 0))
    cloud = [p for p in per_prov if p != CONTROL]
    matrix = []
    for p in per_prov:
        row = {"provider": p, **{k: per_prov[p].get(k) for k, *_ in MATRIX}}
        score = 0.0
        for key, better, w, _ in MATRIX:
            vals = nums([per_prov[c].get(key) for c in cloud])
            v = per_prov[p].get(key)
            if v is None or not vals:
                s = 0.0                                   # missing data scores zero (flagged in the .md)
            elif max(vals) == min(vals):
                s = 1.0
            else:
                s = (v - min(vals)) / (max(vals) - min(vals))
                s = max(0.0, min(1.0, s if better == "higher" else 1 - s))
            row[f"{key}_score"] = round(s, 3)
            score += w * s
        row["weighted_score"] = round(score * 100, 1) if p != CONTROL else None
        row["browser_minutes"] = per_prov[p]["browser_minutes"]
        row["registrations"] = per_prov[p]["registrations"]
        matrix.append(row)
    sensitivity = rank_stability([r for r in matrix if r["provider"] != CONTROL])
    for r in matrix:
        r.update(sensitivity.get(r["provider"], {}))
    ranked = sorted([r for r in matrix if r["provider"] != CONTROL], key=lambda r: -r["weighted_score"])
    for i, r in enumerate(ranked, 1):
        r["rank"] = i
    matrix = ranked + [dict(r, rank="control") for r in matrix if r["provider"] == CONTROL]
    write_csv(OUT / "evaluation_matrix.csv", matrix)
    write_markdown(matrix, net, fps, conc, integ, loc)
    write_full_matrix(providers, groups, walls, probes, probe_err, conc, fps, matrix, integ, loc)
    write_scaling(acc, lvl, providers)

    # ---------- console ----------
    print(f"{len(acc)} registrations ({len(faults)} harness faults excluded -> harness_faults.csv), {len(probes)} probes, runs: {sorted({e.get('run') for e in acc})}\n")
    hdr = f"{'rank':>7} {'provider':13} {'score':>6} {'reg ms L1':>9} {'success':>8} {'connect':>8} {'rtt':>5} {'slowdown':>8} {'tells':>5}"
    print(hdr)
    for r in matrix:
        print(f"{str(r['rank']):>7} {r['provider']:13} {str(r['weighted_score'] or '-'):>6} {str(r['provider_ms_L1']):>9} "
              f"{str(r['success_rate']):>8} {str(r['connect_ms']):>8} {str(r['cdp_rtt_ms']):>5} "
              f"{str(r['slowdown_maxlevel']):>8} {str(r['stealth_flags']):>5}")
    print(f"\ntables -> {OUT}")


def write_full_matrix(providers, groups, walls, probes, probe_err, conc, fps, matrix, integ, loc):
    """EVERY tracked metric, one row each, providers as columns (plain mode only).
    better: 'lower' / 'higher' marks the best CLOUD provider in the 'best' column; 'info' = descriptive only."""
    plain = {k: v for k, v in groups.items() if k[1] == "plain"}

    def regs(p, level=None, ok_only=False):
        rows = [e for (pp, _, l), g in plain.items() if pp == p and (level is None or l == level) for e in g]
        return [e for e in rows if e["status"] == "ok"] if ok_only else rows

    def rate(rows):
        return round(sum(e["status"] == "ok" for e in rows) / len(rows), 3) if rows else None

    def cv(values):
        v = nums(values)
        if len(v) < 2:
            return None
        m = sum(v) / len(v)
        return round((sum((x - m) ** 2 for x in v) / (len(v) - 1)) ** 0.5 / m, 3) if m else None

    def conc_val(p, level, key):
        return next((c[key] for c in conc if c["provider"] == p and c["concurrency"] == level), None)

    def probe_rows(p):
        return [e for e in probes if e["provider"] == p]

    fp = {f["provider"]: f for f in fps}
    mx = {r["provider"]: r for r in matrix}
    S = []   # (category, metric, better, unit, fn(provider))

    def add(cat, name, better, unit, fn):
        S.append((cat, name, better, unit, fn))

    # --- Script execution speed (successful registrations, concurrency 1) ---
    for key, label in [("provider_ms", "Registration time, provider-attributable"), ("connect_ms", "Connect (session API + CDP attach)"),
                       ("create_ms", "  Session API call"), ("cdp_ms", "  CDP attach"), ("load_form_ms", "Load sign-up form"),
                       ("signup_ttfb_ms", "  Sign-up page TTFB"), ("fill_submit_ms", "Fill + submit form (excl. form hold)"),
                       ("confirm_login_ms", "Confirm email + log in"), ("release_ms", "Release / close session")]:
        add("Speed (concurrency 1)", f"{label} - median", "lower", "ms",
            # Browserless/local have no separate session API: their create_ms=0 is "not applicable", not "fastest"
            lambda p, k=key: None if k == "create_ms" and p in NO_SESSION_API else med(col(regs(p, 1, True), k)))
    add("Speed (concurrency 1)", "Registration time - p95", "lower", "ms", lambda p: pct(col(regs(p, 1, True), "provider_ms"), 0.95))
    add("Speed (concurrency 1)", "Registration time - min", "lower", "ms", lambda p: min(nums(col(regs(p, 1, True), "provider_ms")), default=None))
    add("Speed (concurrency 1)", "Registration time - max", "lower", "ms", lambda p: max(nums(col(regs(p, 1, True), "provider_ms")), default=None))
    add("Speed (concurrency 1)", "Total incl. mail + form hold - median", "info", "ms", lambda p: med(col(regs(p, 1, True), "total_ms")))
    add("Speed (concurrency 1)", "Mail delivery wait (server-side) - median", "info", "ms", lambda p: med(col(regs(p, 1, True), "mail_wait_ms")))
    add("Speed (concurrency 1)", "Samples (successful registrations)", "info", "n", lambda p: len(regs(p, 1, True)))

    # --- Reliability ---
    add("Reliability", "Registrations attempted (all levels)", "info", "n", lambda p: len(regs(p)))
    add("Reliability", "Success rate - all levels", "higher", "ratio", lambda p: rate(regs(p)))
    for l in (1, 2, 4):
        add("Reliability", f"Success rate - concurrency {l}", "higher", "ratio", lambda p, l=l: rate(regs(p, l)))
    add("Reliability", "Connect refusals (all levels)", "lower", "n", lambda p: sum(e["failed_phase"] == "connect" for e in regs(p)))
    add("Reliability", "Failures in other phases", "lower", "n",
        lambda p: sum(e["status"] != "ok" and e["failed_phase"] != "connect" for e in regs(p)))
    add("Reliability", "Unexpected disconnects", "lower", "n", lambda p: sum(bool(e.get("unexpected_disconnect")) for e in regs(p)))
    add("Reliability", "Probe session failures", "lower", "n", lambda p: probe_err.get(p, 0))
    add("Reliability", "Failure reasons", "info", "", lambda p: "; ".join(f"{k}:{v}" for k, v in
        Counter(e["failed_phase"] for e in regs(p) if e["status"] != "ok").items()) or "none")

    # --- Concurrency handling ---
    for l in (2, 4):
        add("Concurrency", f"Slowdown vs concurrency 1 - at {l}", "lower", "x", lambda p, l=l: conc_val(p, l, "slowdown_vs_L1"))
    for l in (1, 2, 4):
        add("Concurrency", f"Throughput - at {l}", "higher", "reg/min", lambda p, l=l: conc_val(p, l, "throughput_per_min_median"))
    add("Concurrency", "Max parallel sessions observed without refusal", "higher", "n",
        lambda p: max([l for l in (1, 2, 4) if regs(p, l) and all(e["failed_phase"] != "connect" for e in regs(p, l))], default=0))

    # --- Multi-session stability ---
    add("Stability", "Registration time IQR / median (concurrency 1)", "lower", "ratio", lambda p: iqr_ratio(col(regs(p, 1, True), "provider_ms")))
    add("Stability", "Registration time coefficient of variation (concurrency 1)", "lower", "ratio", lambda p: cv(col(regs(p, 1, True), "provider_ms")))
    add("Stability", "p95 / median registration time (all levels)", "lower", "x",
        lambda p: (lambda v: round(pct(v, 0.95) / median(v), 2) if nums(v) else None)(col(regs(p, ok_only=True), "provider_ms")))
    add("Stability", "Connect time p95 (all levels)", "lower", "ms", lambda p: pct(col(regs(p), "connect_ms"), 0.95))

    # --- Network / integration latency (probe sessions) ---
    add("Network", "Script<->browser CDP round-trip - median", "lower", "ms", lambda p: med(col(probe_rows(p), "cdp_rtt_ms")))
    add("Network", "Script<->browser CDP round-trip - p95", "lower", "ms", lambda p: pct(flat(probe_rows(p), "cdp_rtts"), 0.95))
    add("Network", "Static page TTFB (browser->server) - median", "lower", "ms", lambda p: med(flat(probe_rows(p), "nav_ttfb_ms")))
    add("Network", "Static page DOMContentLoaded - median", "lower", "ms", lambda p: med(flat(probe_rows(p), "nav_dcl_ms")))
    add("Network", "Static page load, script-observed - median", "lower", "ms", lambda p: med(flat(probe_rows(p), "nav_wall_ms")))
    add("Network", "Egress country", "info", "", lambda p: Counter(e.get("egress_country") for e in probe_rows(p)).most_common(1)[0][0] if probe_rows(p) else None)
    add("Network", "Egress network (ASN)", "info", "", lambda p: Counter(e.get("egress_org") for e in probe_rows(p)).most_common(1)[0][0] if probe_rows(p) else None)
    add("Network", "Distinct egress IPs across probes", "info", "n", lambda p: len({e.get("egress_ip") for e in probe_rows(p) if e.get("egress_ip")}))
    add("Network", "Probe sessions", "info", "n", lambda p: len(probe_rows(p)))

    # --- Fingerprint / stealth (latest probe) ---
    add("Fingerprint", "Automation tells (count)", "lower", "n", lambda p: fp.get(p, {}).get("stealth_flags"))
    add("Fingerprint", "Tells", "info", "", lambda p: fp.get(p, {}).get("tells") or "none")
    for k, label in [("webdriver", "navigator.webdriver"), ("headless_ua", "Headless user agent"), ("webgl", "WebGL renderer"),
                     ("platform", "Platform"), ("cpu", "CPU cores"), ("memory_gb", "Device memory (GB)"), ("plugins", "Plugins"),
                     ("languages", "Languages"), ("timezone", "Timezone"), ("screen", "Screen"), ("window", "Window"),
                     ("user_agent", "User agent")]:
        add("Fingerprint", label, "info", "", lambda p, k=k: fp.get(p, {}).get(k))

    # --- Integration overhead ---
    add("Integration", "SDK", "info", "", lambda p: integ.get(p, {}).get("sdk", "playwright (built-in)" if p == CONTROL else None))
    add("Integration", "Adapter lines of code", "lower", "LOC", lambda p: loc.get(p))
    add("Integration", "Setup steps", "lower", "n", lambda p: integ.get(p, {}).get("setup_steps"))
    add("Integration", "Provider-specific workarounds", "lower", "n", lambda p: integ.get(p, {}).get("workarounds"))
    add("Integration", "Free tier (as documented)", "info", "", lambda p: integ.get(p, {}).get("free_tier"))

    # --- Cost ---
    add("Cost", "Browser-minutes used (registrations)", "info", "min", lambda p: round(sum(nums(col(regs(p), "browser_s"))) / 60, 1))
    add("Cost", "Browser-minutes used (probes)", "info", "min", lambda p: round(sum(nums(col(probe_rows(p), "browser_s"))) / 60, 1))
    add("Cost", "Browser-seconds per successful registration", "lower", "s",
        lambda p: round(sum(nums(col(regs(p), "browser_s"))) / max(1, len(regs(p, ok_only=True))), 1))

    # --- Overall ---
    add("Overall", "Weighted score (/100)", "higher", "", lambda p: mx.get(p, {}).get("weighted_score"))
    add("Overall", "Rank", "info", "", lambda p: mx.get(p, {}).get("rank"))
    add("Overall", "Rank 1 % (weights perturbed)", "higher", "%", lambda p: mx.get(p, {}).get("rank1_pct_perturbed"))
    add("Overall", "Rank 1 % (any weights)", "higher", "%", lambda p: mx.get(p, {}).get("rank1_pct_uniform"))

    cloud = [p for p in providers if p != CONTROL]
    order = [p for p in providers if p != CONTROL] + ([CONTROL] if CONTROL in providers else [])
    rows = []
    for cat, name, better, unit, fn in S:
        vals = {}
        for p in order:
            try:
                vals[p] = fn(p)
            except Exception:
                vals[p] = None
        best = ""
        if better in ("lower", "higher"):
            cand = {p: vals[p] for p in cloud if isinstance(vals[p], (int, float)) and not isinstance(vals[p], bool)}
            if cand and len(set(cand.values())) > 1:
                target = (min if better == "lower" else max)(cand.values())
                best = ", ".join(p for p, v in cand.items() if v == target)
            elif cand:
                best = "tie"
        rows.append({"category": cat, "metric": name, "unit": unit, "better": better, **vals, "best_cloud": best})
    write_csv(OUT / "full_matrix.csv", rows)

    L = ["# Full Evaluation Matrix: every tracked metric (Workload A)", "",
         "One row per metric, providers as columns. **Bold** = best cloud provider on that row "
         "(local is the control and never marked). `info` rows are descriptive, not scored. Plain mode only.", ""]
    for cat in dict.fromkeys(r["category"] for r in rows):
        L += [f"## {cat}", "", "| Metric | Unit | Better | " + " | ".join(order) + " |",
              "|---|---|---|" + "---|" * len(order)]
        for r in (r for r in rows if r["category"] == cat):
            winners = set(r["best_cloud"].split(", ")) if r["best_cloud"] not in ("", "tie") else set()
            cells = []
            for p in order:
                v = r[p]
                s = "-" if v is None or v == "" else str(v).replace("|", "/")
                cells.append(f"**{s}**" if p in winners else s)
            L.append(f"| {r['metric']} | {r['unit']} | {r['better']} | " + " | ".join(cells) + " |")
        L.append("")
    (OUT / "full_matrix.md").write_text("\n".join(L), encoding="utf-8")


def write_scaling(acc, lvl, providers):
    """Scaling curve per provider. Slowdown is computed WITHIN each round (level L median / level-1 time of the
    same round), which cancels server drift across the run. CPU/RAM are this machine's, sampled per level."""
    plain_acc = [e for e in acc if e["mode"] == "plain"]
    plain_lvl = [e for e in lvl if e["mode"] == "plain"]
    rows = []
    for p in providers:
        levels = sorted({e["level"] for e in plain_acc if e["provider"] == p})
        for l in levels:
            g = [e for e in plain_acc if e["provider"] == p and e["level"] == l]
            ok = [e for e in g if e["status"] == "ok"]
            ratios = []
            for (run, rnd) in {(e["run"], e["round"]) for e in ok}:
                base = med(col([e for e in plain_acc if e["provider"] == p and e["level"] == 1 and e["status"] == "ok"
                                and e["run"] == run and e["round"] == rnd], "provider_ms"))
                cur = med(col([e for e in ok if e["run"] == run and e["round"] == rnd], "provider_ms"))
                if base and cur:
                    ratios.append(cur / base)
            lv = [e for e in plain_lvl if e["provider"] == p and e["level"] == l]
            rows.append({
                "provider": p, "concurrency": l, "attempted": len(g), "succeeded": len(ok),
                "success_rate": round(len(ok) / len(g), 3) if g else None,
                "reg_ms_median": med(col(ok, "provider_ms")), "reg_ms_p95": pct(col(ok, "provider_ms"), 0.95),
                "slowdown_same_round": round(median(ratios), 2) if ratios else None,
                "throughput_per_min": fmed(col(lv, "throughput_per_min")),
                "level_wall_s": round(med(col(lv, "wall_ms")) / 1000, 1) if med(col(lv, "wall_ms")) else None,
                "cpu_mean_pct": fmed(col(lv, "cpu_mean")), "cpu_peak_pct": fmed(col(lv, "cpu_peak")),
                "ram_peak_pct": fmed(col(lv, "ram_peak_pct")), "local_browser_ram_mb": med(col(lv, "chrome_rss_peak_mb")),
                "failures": "; ".join(f"{k}:{v}" for k, v in Counter(
                    (e["failed_phase"] + (" (" + e["error"][:60] + ")" if e["failed_phase"] != "connect" else ""))
                    for e in g if e["status"] != "ok").items()) or "none",
            })
    write_csv(OUT / "scaling.csv", rows)
    if not rows:
        return
    keys = ["provider", "concurrency", "success_rate", "reg_ms_median", "slowdown_same_round", "throughput_per_min",
            "level_wall_s", "cpu_mean_pct", "cpu_peak_pct", "ram_peak_pct", "local_browser_ram_mb", "failures"]
    L = ["# Scaling: registration under rising concurrency", "",
         "Slowdown = median registration time at this level / concurrency-1 time **in the same round** (cancels "
         "server drift). CPU/RAM are the machine running the script: for `local` it hosts the browsers, for cloud "
         "providers only the Playwright client, so the difference is the compute offloaded to the provider.", "",
         "| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    L += ["| " + " | ".join("-" if r[k] is None else str(r[k]) for k in keys) + " |" for r in rows]
    (OUT / "scaling.md").write_text(chr(10).join(L) + chr(10), encoding="utf-8")


def rank_stability(rows, n=2000, seed=7):
    """How much does the ranking depend on the chosen weights?
    'perturbed': weights drawn from a Dirichlet centred on the chosen weights (concentration 20).
    'uniform'  : any weighting at all (flat Dirichlet). Reports % of draws a provider ranks 1st, and mean rank."""
    import random
    rng = random.Random(seed)
    keys = [k for k, *_ in MATRIX]
    base = [w for _, _, w, _ in MATRIX]
    out = {r["provider"]: {} for r in rows}
    for label, alphas in (("perturbed", [20 * w for w in base]), ("uniform", [1.0] * len(base))):
        first, ranks = {p: 0 for p in out}, {p: 0 for p in out}
        for _ in range(n):
            g = [rng.gammavariate(a, 1) for a in alphas]
            w = [x / sum(g) for x in g]
            scores = {r["provider"]: sum(wi * r[f"{k}_score"] for wi, k in zip(w, keys)) for r in rows}
            order = sorted(scores, key=lambda p: -scores[p])
            first[order[0]] += 1
            for i, p in enumerate(order, 1):
                ranks[p] += i
        for p in out:
            out[p][f"rank1_pct_{label}"] = round(100 * first[p] / n, 1)
            out[p][f"mean_rank_{label}"] = round(ranks[p] / n, 2)
    return out


def write_markdown(matrix, net, fps, conc, integ, loc):
    L = ["# Browser Evaluation Matrix (Workload A: registration benchmark)", "",
         "Scores are min-max normalised across the cloud providers (1 = best), then weighted. "
         "`local` is the control: same script, same machine, no cloud hop; it is shown but not ranked. "
         "Missing values score 0.", "",
         "| Rank | Provider | Score /100 | Reg. time L1 (ms) | Success | Connect (ms) | CDP RTT (ms) | Success @max | Slowdown @max | Stability (IQR/med) | Integration | Tells |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in matrix:
        L.append("| " + " | ".join(str(x if x is not None else "-") for x in (
            r["rank"], r["provider"], r["weighted_score"], r["provider_ms_L1"], r["success_rate"], r["connect_ms"],
            r["cdp_rtt_ms"], r["success_rate_maxlevel"], r["slowdown_maxlevel"], r["stability_iqr_ratio"],
            r["integration_overhead"], r["stealth_flags"])) + " |")
    L += ["", "## Rank stability (weight sensitivity, 2,000 draws each)", "",
          "| Provider | Rank 1 % (weights ±perturbed) | Mean rank (perturbed) | Rank 1 % (any weights) | Mean rank (any weights) |",
          "|---|---|---|---|---|"]
    L += [f"| {r['provider']} | {r.get('rank1_pct_perturbed')} | {r.get('mean_rank_perturbed')} | "
          f"{r.get('rank1_pct_uniform')} | {r.get('mean_rank_uniform')} |" for r in matrix if r["provider"] != CONTROL]
    L += ["", "## Weights", "", "| Metric | Better | Weight | Meaning |", "|---|---|---|---|"]
    L += [f"| `{k}` | {b} | {w} | {d} |" for k, b, w, d in MATRIX]
    L += ["", "## Concurrency", "", "| Provider | Level | Success | Reg. ms | Slowdown | Throughput /min | Connect fails | Unexpected disconnects |",
          "|---|---|---|---|---|---|---|---|"]
    L += [f"| {c['provider']} | {c['concurrency']} | {c['success_rate']} | {c['provider_ms_median']} | {c['slowdown_vs_L1']} | "
          f"{c['throughput_per_min_median']} | {c['connect_failures']} | {c['unexpected_disconnects']} |" for c in conc]
    L += ["", "## Network (probe sessions)", "", "| Provider | Session API (ms) | CDP attach (ms) | CDP RTT (ms) | /about TTFB (ms) | /about DCL (ms) | Egress | Distinct IPs |",
          "|---|---|---|---|---|---|---|---|"]
    L += [f"| {n['provider']} | {n['create_ms_median']} | {n['cdp_ms_median']} | {n['cdp_rtt_ms_median']} | {n['about_ttfb_ms_median']} | "
          f"{n['about_dcl_ms_median']} | {n['egress_country']}, {n['egress_org']} | {n['distinct_egress_ips']} |" for n in net]
    L += ["", "## Fingerprint", "", "| Provider | Tells | webdriver | Headless UA | WebGL | Timezone | Window |", "|---|---|---|---|---|---|---|"]
    L += [f"| {f['provider']} | {f['tells'] or 'none'} | {f['webdriver']} | {f['headless_ua']} | {f['webgl']} | {f['timezone']} | {f['window']} |" for f in fps]
    L += ["", "## Integration overhead", "", "| Provider | SDK | Adapter LOC | Setup steps | Workarounds | Free tier |", "|---|---|---|---|---|---|"]
    L += [f"| {p} | {i.get('sdk')} | {loc.get(p)} | {i.get('setup_steps')} | {i.get('workarounds')} | {i.get('free_tier')} |"
          for p, i in integ.items() if not p.startswith("_")]
    L += ["", "Caveats: small samples (report medians, not significance); the server is in Azure Central India, "
          "so latency includes each provider's distance to it (see TTFB); mail delivery and Mastodon's minimum "
          "form time are excluded from registration time."]
    (OUT / "evaluation_matrix.md").write_text("\n".join(L) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
