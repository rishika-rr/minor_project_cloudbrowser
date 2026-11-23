"""Dependency-free JA4 (TLS client) fingerprint extractor from a tcpdump pcap.

    python parse_ja4.py capture.pcap [schedule.json]

Reads a libpcap file, finds every TLS ClientHello, and computes its JA4 fingerprint plus the raw components
(TLS version, SNI presence, cipher list, extension list, ALPN, signature algorithms). No scapy / dpkt /
tshark needed - the pcap, Ethernet/SLL, IPv4, TCP and TLS ClientHello are parsed directly. GREASE values are
removed per the JA4 spec (FoxIO). A ClientHello split across TCP segments is skipped (Chrome's fits in one).

With an optional schedule.json ( [{"tag","t0","t1"}, ...] from tls_fingerprint.py ), each ClientHello is
labelled with the capture window it falls in, so a fingerprint is attributed to the browser that produced it.
Prints a table and writes <pcap>.ja4.json. Reporting only.
"""
import hashlib
import json
import socket
import struct
import sys
from pathlib import Path

GREASE = {0x0a0a, 0x1a1a, 0x2a2a, 0x3a3a, 0x4a4a, 0x5a5a, 0x6a6a, 0x7a7a,
          0x8a8a, 0x9a9a, 0xaaaa, 0xbaba, 0xcaca, 0xdada, 0xeaea, 0xfafa}
VER = {0x0304: "13", 0x0303: "12", 0x0302: "11", 0x0301: "10"}


def _u16(b, i):
    return (b[i] << 8) | b[i + 1]


def parse_client_hello(p):
    """p = TCP payload starting at a TLS record. Return dict of ClientHello fields, or None."""
    if len(p) < 6 or p[0] != 0x16 or p[5] != 0x01:        # handshake record, ClientHello
        return None
    try:
        i = 5 + 4                                          # TLS record header (5) + handshake header (4)
        i += 2 + 32                                        # client_version + random
        i += 1 + p[i]                                      # session_id
        n = _u16(p, i); i += 2                             # cipher suites
        ciphers = [c for j in range(i, i + n, 2) for c in [_u16(p, j)] if c not in GREASE]
        i += n
        i += 1 + p[i]                                      # compression methods
        if i + 2 > len(p):
            return None
        ext_total = _u16(p, i); i += 2
        end = min(i + ext_total, len(p))
        exts, sni, alpn, sigalgs, sup_ver = [], 0, [], [], []
        while i + 4 <= end:
            et = _u16(p, i); el = _u16(p, i + 2); i += 4
            body = p[i:i + el]; i += el
            if et not in GREASE:
                exts.append(et)
            if et == 0x0000:                               # SNI
                sni = 1
            elif et == 0x0010 and len(body) >= 2:          # ALPN
                j = 2
                while j + 1 <= len(body):
                    ln = body[j]; j += 1
                    if j + ln <= len(body):
                        alpn.append(body[j:j + ln].decode("latin1"))
                    j += ln
            elif et == 0x000d and len(body) >= 2:          # signature_algorithms
                ln = _u16(body, 0)
                sigalgs = [_u16(body, 2 + k) for k in range(0, ln, 2)]
            elif et == 0x002b and len(body) >= 1:          # supported_versions
                ln = body[0]
                sup_ver = [_u16(body, 1 + k) for k in range(0, ln, 2) if _u16(body, 1 + k) not in GREASE]
        tls = max((VER.get(v) for v in sup_ver if v in VER), default=None) or VER.get(
            (p[1] << 8) | p[2], "00")
        return {"tls": tls, "sni": sni, "ciphers": ciphers, "exts": exts, "alpn": alpn, "sigalgs": sigalgs}
    except (IndexError, struct.error):
        return None


def ja4(ch):
    h = lambda xs: hashlib.sha256(",".join(xs).encode()).hexdigest()[:12] if xs else "000000000000"
    proto = "t"
    sni = "d" if ch["sni"] else "i"
    nc, ne = min(len(ch["ciphers"]), 99), min(len(ch["exts"]), 99)
    al = ch["alpn"][0] if ch["alpn"] else ""
    alpn = (al[0] + al[-1]) if al else "00"
    a = f"{proto}{ch['tls']}{sni}{nc:02d}{ne:02d}{alpn}"
    cj = h(sorted(f"{c:04x}" for c in ch["ciphers"]))
    ext_for_hash = sorted(f"{e:04x}" for e in ch["exts"] if e not in (0x0000, 0x0010))
    sig = ",".join(f"{s:04x}" for s in ch["sigalgs"])
    cstr = ",".join(ext_for_hash) + ("_" + sig if sig else "")
    ej = hashlib.sha256(cstr.encode()).hexdigest()[:12] if ext_for_hash or sig else "000000000000"
    return f"{a}_{cj}_{ej}"


def iter_packets(data):
    magic = data[:4]
    if magic in (b"\xa1\xb2\xc3\xd4", b"\xd4\xc3\xb2\xa1"):
        le = magic == b"\xd4\xc3\xb2\xa1"
    else:
        raise SystemExit("not a pcap file (bad magic)")
    end = "<" if le else ">"
    linktype = struct.unpack(end + "I", data[20:24])[0]
    i, n = 24, len(data)
    while i + 16 <= n:
        ts_s, ts_u, incl, orig = struct.unpack(end + "IIII", data[i:i + 16])
        i += 16
        yield ts_s + ts_u / 1e6, linktype, data[i:i + incl]
        i += incl


def l3_offset(linktype, pkt):
    if linktype == 1:                                      # Ethernet
        if len(pkt) < 14:
            return None
        et, off = _u16(pkt, 12), 14
        while et == 0x8100 and len(pkt) >= off + 4:        # VLAN
            et = _u16(pkt, off + 2); off += 4
        return off if et == 0x0800 else None
    if linktype == 113:                                    # Linux cooked v1
        return 16 if len(pkt) >= 16 and _u16(pkt, 14) == 0x0800 else None
    if linktype == 276:                                    # Linux cooked v2
        return 20 if len(pkt) >= 20 and _u16(pkt, 0) == 0x0800 else None
    if linktype == 101:                                    # raw IP
        return 0
    return None


def extract(pkt, linktype):
    off = l3_offset(linktype, pkt)
    if off is None or off + 20 > len(pkt) or (pkt[off] >> 4) != 4:
        return None
    ihl = (pkt[off] & 0x0f) * 4
    if pkt[off + 9] != 6:                                  # TCP
        return None
    src = socket.inet_ntoa(pkt[off + 12:off + 16])
    dst = socket.inet_ntoa(pkt[off + 16:off + 20])
    t = off + ihl
    if t + 13 > len(pkt):
        return None
    doff = (pkt[t + 12] >> 4) * 4
    payload = pkt[t + doff:]
    ch = parse_client_hello(payload)
    return (src, dst, ch) if ch else None


def main():
    pcap = Path(sys.argv[1])
    sched = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else []
    data = pcap.read_bytes()
    seen, rows = set(), []
    for ts, lt, pkt in iter_packets(data):
        r = extract(pkt, lt)
        if not r:
            continue
        src, dst, ch = r
        j = ja4(ch)
        tag = next((s["tag"] for s in sched if s["t0"] <= ts <= s["t1"]), None)
        key = (tag or src, j)
        if key in seen:
            continue
        seen.add(key)
        rows.append({"tag": tag, "src": src, "dst": dst, "ts": round(ts, 1), "ja4": j, "tls": ch["tls"],
                     "sni": ch["sni"], "n_ciphers": len(ch["ciphers"]), "n_exts": len(ch["exts"]),
                     "alpn": ch["alpn"], "ciphers": [f"{c:04x}" for c in ch["ciphers"]],
                     "exts": [f"{e:04x}" for e in ch["exts"]], "sigalgs": [f"{s:04x}" for s in ch["sigalgs"]]})
    rows.sort(key=lambda r: (r["tag"] or "~", r["ts"]))
    print(f"{'tag/src':22} {'JA4':40} ver alpn")
    for r in rows:
        print(f"{(r['tag'] or r['src']):22} {r['ja4']:40} {r['tls']}  {','.join(r['alpn']) or '-'}")
    out = pcap.with_suffix(".ja4.json")
    out.write_text(json.dumps(rows, indent=1))
    print(f"\n{len(rows)} distinct ClientHello(s) -> {out}")


if __name__ == "__main__":
    main()
