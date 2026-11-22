// ==UserScript==
// @name         Cloud-browser study: input recorder
// @namespace    cbtestbed
// @version      1.0
// @description  Records mouse movement, clicks, scrolling and key-press TIMING (never which key) on the study's Mastodon site only.
// @match        https://mastodon.centralindia.cloudapp.azure.com/*
// @run-at       document-start
// @grant        none
// ==/UserScript==
// Generated from server/probe/recorder.js: edit that file, then regenerate this one.
// Input-timing recorder for Workload B: the SAME code runs for volunteers (as a userscript) and for agents
// (injected by workload_b.py), so humans and bots are measured identically.
// Records only: mouse moves/buttons (x, y, time), wheel steps, and WHEN a key is pressed (never which key).
// Sends batches to this site's own collector (/_collect/telemetry). Does nothing on any other site.
(() => {
  if (window.__inRec) return;
  window.__inRec = 1;
  const SUBJECT = () => {                       // the logged-in Mastodon account, read from the page itself
    try {
      const s = JSON.parse(document.getElementById('initial-state').textContent);
      const me = s.meta && s.meta.me;
      return (me && s.accounts && s.accounts[me] && s.accounts[me].username) || 'anon';
    } catch (_) { return new URLSearchParams(location.search).get('a') || 'anon'; }
  };
  const sid = Math.random().toString(36).slice(2, 10);   // one id per page load
  let buf = [];
  const now = () => Math.round(performance.timeOrigin + performance.now());
  const flush = () => {
    if (!buf.length) return;
    const body = JSON.stringify({ v: 1, subject: SUBJECT(), sid, path: location.pathname,
      vw: innerWidth, vh: innerHeight, events: buf });
    buf = [];
    try {
      if (!navigator.sendBeacon('/_collect/telemetry', new Blob([body], { type: 'text/plain' })))
        fetch('/_collect/telemetry', { method: 'POST', body, keepalive: true });
    } catch (_) {}
  };
  const on = (type, tag) => addEventListener(type, e => {
    buf.push([tag, now(), e.clientX | 0, e.clientY | 0, (e.deltaY | 0) || e.button | 0]);
    if (buf.length >= 300) flush();
  }, { capture: true, passive: true });
  on('mousemove', 'm'); on('mousedown', 'd'); on('mouseup', 'u'); on('wheel', 'w');
  addEventListener('keydown', () => buf.push(['k', now(), 0, 0, 0]), { capture: true, passive: true });
  addEventListener('paste', () => buf.push(['p', now(), 0, 0, 0]), { capture: true, passive: true });
  window.__inFlush = flush;
  setInterval(flush, 3000);
  addEventListener('pagehide', flush);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush(); });
})();
