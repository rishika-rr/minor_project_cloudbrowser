"""Shared helpers for the demo recordings (report/demo/rec_*.py)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "out"
VW, VH = 1280, 800

# Visible cursor (headless videos show no pointer), a fading trail, and an on-page counter of pointer events,
# so the difference between scripted and humanized input is visible on screen. Purely cosmetic: it sends nothing.
CURSOR_JS = r"""
(() => {
  if (window.__demoCursor) return; window.__demoCursor = 1;
  const mk = (css) => { const d = document.createElement('div'); d.style.cssText = css; return d; };
  const ring = mk('position:fixed;width:22px;height:22px;border:3px solid #e8000d;border-radius:50%;'
    + 'background:rgba(232,0,13,0.20);pointer-events:none;z-index:2147483647;transform:translate(-50%,-50%);left:-60px;top:-60px');
  const badge = mk('position:fixed;right:14px;bottom:14px;padding:8px 14px;border-radius:10px;font:600 18px Segoe UI,Arial;'
    + 'color:#fff;background:rgba(20,30,50,0.85);pointer-events:none;z-index:2147483647');
  let n = 0; try { n = +sessionStorage.getItem('__demoN') || 0; } catch (_) {}
  const upd = () => { badge.textContent = 'pointer events: ' + n; try { sessionStorage.setItem('__demoN', n); } catch (_) {} };
  upd();
  const add = () => { const r = document.body||document.documentElement; r.appendChild(ring); r.appendChild(badge); };
  if (document.body) add(); else addEventListener('DOMContentLoaded', add);
  addEventListener('mousemove', e => {
    n++; upd();
    ring.style.left = e.clientX+'px'; ring.style.top = e.clientY+'px';
    const t = mk('position:fixed;width:7px;height:7px;border-radius:50%;background:rgba(232,0,13,0.45);'
      + 'pointer-events:none;z-index:2147483646;transform:translate(-50%,-50%);transition:opacity .8s linear;'
      + 'left:'+e.clientX+'px;top:'+e.clientY+'px');
    (document.body||document.documentElement).appendChild(t);
    requestAnimationFrame(()=>{ t.style.opacity='0'; });
    setTimeout(()=>t.remove(), 800);
  }, {capture:true, passive:true});
  addEventListener('mousedown', ()=>{ ring.style.background='rgba(232,0,13,0.6)'; ring.style.width='14px'; ring.style.height='14px'; }, true);
  addEventListener('mouseup',   ()=>{ ring.style.background='rgba(232,0,13,0.20)'; ring.style.width='22px'; ring.style.height='22px'; }, true);
})();
"""


def spare_accounts(n):
    """Local throw-away accounts from Workload A that are NOT study agents and have a saved login."""
    study = {a["username"] for a in json.loads((ROOT / "config" / "agents.json").read_text(encoding="utf-8")).values()}
    picks = sorted(p.stem for p in (ROOT / "state").glob("bm_loc_*.json") if p.stem not in study)
    if len(picks) < n:
        raise SystemExit(f"need {n} spare accounts, found {len(picks)}")
    return picks[-n:]
