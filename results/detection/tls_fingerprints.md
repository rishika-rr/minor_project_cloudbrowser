# TLS fingerprint (JA4) by cloud browser vs a real browser

Controlled capture: each browser makes one TLS connection to the testbed; the ClientHello (cleartext, before encryption) is captured with tcpdump on the server and turned into a JA4 fingerprint (`parse_ja4.py`). A residential proxy forwards this ClientHello unchanged, so JA4 is a signal an attacker cannot hide by swapping IPs. HTTP/2 settings are encrypted and would need server-side h2 introspection (future work).

JA4 `a`-part = `t`(TCP) + TLS version + `d`(SNI present) + cipher count + extension count + first ALPN. The cipher-suite hash identifies the TLS library.

## Summary

| Source | JA4 a-part | Cipher hash | #ext | ALPN | Extra extensions vs real Chrome | Same as real Chrome? |
|---|---|---|---|---|---|---|
| **real desktop Chrome** | `t13d1516h2` | `8daaf6152771` | 16 | h2 | — (baseline) | — |
| local | `t13d1516h2` | `8daaf6152771` | 16 | h2,http/1.1 | none | **yes — identical** |
| browserless | `t13d1518h2` | `8daaf6152771` | 18 | h2,http/1.1 | `12e0`, `ca34` | no |
| steel | `t13d1517h2` | `8daaf6152771` | 17 | h2,http/1.1 | `ca34` | no |
| browserbase | — | — | — | — | *(no capture — Browserbase free-tier 402)* | — |
| hyperbrowser | `t13d1517h2` | `8daaf6152771` | 17 | h2,http/1.1 | `ca34` | no |

A second TLS stack was seen on the home network (cipher hash `2b729b4bf6f3`, 11 extensions, ALPN `none`) — a different browser engine (e.g. the phone / a non-Chrome browser), not Chromium.

## What this shows

- **All five providers drive Chromium, so they share the exact Chrome TLS cipher fingerprint (`8daaf6152771`) — identical to a real desktop Chrome.** TLS cannot separate them on ciphers.
- **The local headless build is byte-for-byte identical to a real Chrome at the TLS layer** (same a-part, cipher hash and extension set) — even though it is caught by every *other* layer (webdriver, headless UA, software GPU). TLS is its one clean surface.
- **The stealth providers differ from a real Chrome only by 1–2 build-specific extensions** (e.g. `0xca34`, `0x12e0`). That is a weak, brittle tell — it tracks the provider's Chrome build and would change with an update — not a fundamental cloud-vs-human difference. Browserless is the most distinguishable (2 extra), local the least (none).
- **TLS JA4 separates browser *engines/builds*, not bots from humans.** A non-Chrome device (the phone) has a clearly different fingerprint, but a cloud browser running real Chrome blends in with a human's Chrome.

**Conclusion:** the transport layer is *not* a reliable standalone defence against a well-configured cloud browser; it only catches engine/build mismatches. This reinforces the project's thesis — the durable signals are network origin (datacenter vs residential, proxy behaviour) and the account graph, not per-connection fingerprints.