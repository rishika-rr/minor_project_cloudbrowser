"""Per-cloud-browser fingerprint report: what each provider's browser reveals to the website, from the probe
check-ins every agent makes on each visit (data/server/*/probe.jsonl), plus where its traffic comes from.

    python fingerprint_report.py [--since 2026-11-14]   -> results/detection/fingerprints.md (+ .csv)

The fingerprint is a property of the PROVIDER's browser, not of the agent's behaviour, so naive and
humanized agents on the same provider are pooled (the per-mode split is shown to confirm they match).
Reuses the frozen detector's IP->ASN table, datacenter words and timezone rule (detect.py), so the
rule columns here agree with results/detection/detection.md.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime

import detect as D

PROVIDERS = ["local", "browserless", "steel", "browserbase", "hyperbrowser"]
TELLS = [("webdriver", "navigator.webdriver = true"), ("headless_ua", "\"HeadlessChrome\" in user agent"),
         ("software_gpu", "software GPU (SwiftShader / llvmpipe)"), ("no_plugins", "no browser plugins"),
         ("no_window_chrome", "window.chrome missing"), ("notification_mismatch", "notification permission inconsistent"),
         ("no_languages", "no languages list"), ("zero_outer_size", "window outer size 0")]


def platform(ua):
    return "Windows" if "Windows" in ua else "macOS" if "Mac OS" in ua else "Linux" if "Linux" in ua else "other"


def short_gpu(g):
    g = g or "none"
    for k in ("SwiftShader", "llvmpipe", "Mesa", "Intel", "NVIDIA", "AMD", "Apple", "WebKit WebGL"):
        if k in g:
            return k
    return g[:30]


def top(counter, n=2):
    tot = sum(counter.values()) or 1
    return ", ".join(f"{k} ({v / tot:.0%})" for k, v in counter.most_common(n)) or "-"


CLF_NOTE = "threshold set so 95% of held-out volunteer windows pass"


def classifier_rates(model="full"):
    """Per provider: humanized windows flagged as bot, Day 1 -> Day 2 (naive is 100% everywhere, stated in text).
    Reads the per-day frozen-model scores; falls back to the single windows.csv if the split files are absent."""
    cdir = D.ROOT / "results" / "classifier"
    files = [cdir / "windows_test1.csv", cdir / "windows_test2.csv"]
    files = [f for f in files if f.exists()] or [cdir / "windows.csv"]
    per_day = []
    for f in files:
        agg = defaultdict(lambda: [0, 0])
        for r in csv.DictReader(f.open(encoding="utf-8")):
            if r["model"] == model and r["label"] == "humanized":
                a = agg[r["group"]]; a[0] += int(r["flagged"]); a[1] += 1
        per_day.append(agg)
    out = {}
    for g in {g for d in per_day for g in d}:
        parts = [f"{d[g][0] / d[g][1]:.0%}" + (" *" if d[g][1] < 10 else "") if d[g][1] else "-" for d in per_day]
        out[g] = " / ".join(parts)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-14", help="first IST study day to include")
    a = ap.parse_args()
    agents = json.loads((D.ROOT / "config" / "agents.json").read_text(encoding="utf-8"))
    asn = D.ASN()
    P = defaultdict(list)
    for row in D.read_jsonl_dir("probe.jsonl"):
        aid = (row.get("data") or {}).get("subject")
        if aid not in agents:
            continue
        dd = D.day(datetime.fromtimestamp(row["server_ts"], D.timezone.utc))
        if dd < a.since:
            continue
        P[agents[aid]["provider"]].append((aid, agents[aid]["mode"], dd, row))

    out, csv_rows = [f"# Browser fingerprints by cloud browser (probe check-ins from {a.since})", "",
                     "What each provider's browser reveals to the website, independent of how the agent behaves. "
                     "% = share of probe check-ins. Rule IDs as in detection.md (rules "
                     f"{D.RULES_VERSION}, hash {D.RULES_HASH}).", ""], []
    clf = classifier_rates()
    head = ["Provider", "Check-ins", "BotD says bot (F1)", "webdriver / headless UA (F2)", "Software GPU (F3)",
            "Timezone vs IP mismatch (F4)", "Datacenter IP (N1)", "Reported OS", "Timezone", "IP country",
            "Classifier: humanized flagged (D1 / D2)"]
    out += ["## Summary", "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    details = []
    for prov in PROVIDERS:
        rows = P.get(prov, [])
        if not rows:
            continue
        n = len(rows)
        tell = Counter()
        botd = f2 = f3 = f4 = dc = f4_known = 0
        osc, tz, gpu, cc, org, scr, hw, ua_ver, modes = (Counter() for _ in range(9))
        ips = set()
        for aid, mode, dd, r in rows:
            d = r["data"]
            props = d.get("props") or {}
            t = set(d.get("tells", []))
            tell.update(t)
            botd += (d.get("botd") or {}).get("bot") is True
            f2 += bool({"webdriver", "headless_ua"} & t)
            f3 += "software_gpu" in t
            ua = props.get("user_agent") or r.get("ua", "")
            osc[platform(ua)] += 1
            ua_ver["HeadlessChrome" if "HeadlessChrome" in ua else "Chrome"] += 1
            tz[props.get("timezone") or "?"] += 1
            gpu[short_gpu(props.get("webgl"))] += 1
            scr[props.get("screen") or "?"] += 1
            hw[f"{props.get('cpu', '?')} CPU / {props.get('memory_gb', '?')} GB"] += 1
            modes[mode] += 1
            ip = r.get("ip", "")
            ips.add(ip)
            info = asn.lookup(ip)
            if info:
                cc[info["country"]] += 1
                org[info["desc"][:40]] += 1
                dc += D.is_datacenter(info)
                off = props.get("utc_offset_min")
                if info["country"] in D.COUNTRY_OFFSETS and off is not None:
                    f4_known += 1
                    f4 += off not in D.COUNTRY_OFFSETS[info["country"]]
        pct = lambda k: f"{k / n:.0%}"
        f4s = f"{f4 / f4_known:.0%}" if f4_known else "n/a"
        dcs = pct(dc) if asn.available else "n/a"
        out.append(f"| {prov} | {n} | {pct(botd)} | {pct(f2)} | {pct(f3)} | {f4s} | {dcs} | {top(osc, 1)} | "
                   f"{top(tz, 1)} | {top(cc, 2)} | {clf.get(prov, '-')} |")
        details += [f"### {prov}", "",
                    f"- Check-ins: {n} ({', '.join(f'{m} {c}' for m, c in sorted(modes.items()))}), distinct IPs: {len(ips)}",
                    f"- Automation tells: " + (", ".join(f"{label} {tell[k] / n:.0%}" for k, label in TELLS if tell[k]) or "none"),
                    f"- Browser build: {top(ua_ver, 2)}; OS claimed: {top(osc, 2)}",
                    f"- Graphics (WebGL): {top(gpu, 2)}", f"- Screen: {top(scr, 2)}; hardware: {top(hw, 2)}",
                    f"- Timezone: {top(tz, 2)}", f"- Network: {top(org, 2)}", ""]
        # humanized vs naive: same browser, so the same tells are expected
        by_mode = {m: sum(1 for _, mm, _, r in rows if mm == m and r["data"].get("tells")) / max(c, 1)
                   for m, c in modes.items()}
        details.insert(-1, "- Check-ins with any tell, by mode: " + ", ".join(f"{m} {v:.0%}" for m, v in sorted(by_mode.items())))
        csv_rows.append({"provider": prov, "checkins": n, "botd_bot": round(botd / n, 3), "F2": round(f2 / n, 3),
                         "F3": round(f3 / n, 3), "F4": round(f4 / f4_known, 3) if f4_known else "",
                         "N1": round(dc / n, 3) if asn.available else "", "os": osc.most_common(1)[0][0],
                         "timezone": tz.most_common(1)[0][0], "ip_country": cc.most_common(1)[0][0] if cc else "",
                         **{f"tell_{k}": round(tell[k] / n, 3) for k, _ in TELLS}})
    out += ["", "Classifier column: frozen behaviour classifier v1 (full model, " + CLF_NOTE + "), share of 45-s "
            "humanized-agent windows flagged as bot on each test evening (Day 1 = 22 Nov / Day 2 = 23 Nov). Naive "
            "bots were flagged 100% on every provider both days, so only the humanized rate is shown; * = too few "
            "windows (Browserbase free-tier 402 on Day 2). This column measures behaviour; the others measure the "
            "browser itself and are the same for naive and humanized agents.", "",
            "Rules: F1 BotD (FingerprintJS) classifies the browser as automated; F2 webdriver flag or "
            "\"HeadlessChrome\" user agent; F3 software-rendered graphics; F4 browser timezone not plausible for "
            "the IP's country; N1 IP belongs to a hosting/datacenter network.", "", "## Detail per provider", ""] + details
    path = D.OUT / "fingerprints.md"
    D.OUT.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out), encoding="utf-8")
    with (D.OUT / "fingerprints.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(csv_rows[0]))
        w.writeheader()
        w.writerows(csv_rows)
    print("\n".join(out))


if __name__ == "__main__":
    main()
