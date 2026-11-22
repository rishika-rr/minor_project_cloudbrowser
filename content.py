"""Post/reply text for Workload B humanized agents.

One entry point, get_text(), with two sources:
  "bank" - a built-in compositional generator (used now): thousands of distinct short posts, never
           repeated by any study agent, so the duplicate-text rule (detect.py B4) is not triggered by reuse.
  "llm"  - an LLM, switched on automatically once a key is in .env: GEMINI_API_KEY (Gemini, preferred) or
           ANTHROPIC_API_KEY (Claude). Config: workload_b.json "content". Always the provider's own endpoint.
           Any LLM failure falls back to the bank, logged as source "bank_fallback".
Every returned text carries its source, so the analysis can compare bank-written and LLM-written days.
Naive agents do NOT use this module: they keep their 5 canned posts (that repetition is part of the naive design).
"""
import asyncio
import hashlib
import json
import os
import random
import re
from pathlib import Path

ROOT = Path(__file__).parent
CFG = json.loads((ROOT / "config" / "workload_b.json").read_text(encoding="utf-8")).get("content", {})
USED_PATH = ROOT / "memory" / "text_used.json"     # hashes of every text any agent has posted
MAX_CHARS = CFG.get("max_chars", 160)              # short: humanized typing has to fit in a 45 s burst

# ------------------------------------------------------------------ bank
TOPICS = {
    "cloud": ["the cloud bill", "our staging cluster", "autoscaling", "the region we picked", "cold starts",
              "a managed database", "spot instances", "the load balancer", "object storage costs"],
    "automation": ["a cron job", "the deploy script", "CI", "a flaky test", "the release checklist",
                   "a bash one-liner", "infrastructure as code", "the build cache", "a scheduled backup"],
    "latency": ["page load time", "a slow API call", "DNS lookups", "the p95 numbers", "a CDN change",
                "connection pooling", "a timeout setting", "round trips to the server"],
    "tools": ["my editor setup", "a new terminal theme", "a note-taking app", "keyboard shortcuts",
              "a password manager", "dark mode everywhere", "a tiny browser extension"],
    "everyday": ["the morning commute", "a rainy afternoon", "chai at the canteen", "weekend plans",
                 "a long power cut", "exam season", "a good playlist", "an early start"],
}
OPENERS = ["Honestly,", "Today I learned that", "Small win:", "Note to self:", "Hot take:", "Unpopular opinion:",
           "Quick one:", "So it turns out", "Mildly annoyed that", "Pleasantly surprised that", "", "", ""]
CLAIMS = ["{t} is doing more work than I expected", "{t} finally behaved", "{t} needed one tiny fix",
          "{t} was the problem all along", "{t} is underrated", "I spent an hour on {t}",
          "{t} broke again, in a new way", "{t} is quieter than usual", "{t} deserves a proper write-up",
          "nobody warned me about {t}", "{t} made my day easier", "I keep putting off {t}",
          "{t} looks different after a break", "I finally understand {t}", "{t} is fine, actually"]
ENDS = ["", "", ".", ".", "!"]                              # people often skip the full stop
CLOSERS = ["Anyway.", "Back to work.", "More later.", "Will report back.", "Lesson learned.",
           "Not complaining.", "Send help.", "Worth it.", "Classic."]
REPLY_OPENERS = ["Same here,", "Agree,", "Interesting,", "Fair point,", "Ha,", "Good to know,", "Hmm,",
                 "Totally,", "Not sure,", "Nice,", "Oh,"]
REPLY_BODIES = ["I ran into that last week", "that matches what I saw", "hadn't thought of it like that",
                "I'd try the simple fix first", "thanks for posting this", "it depends on the setup",
                "that's been my experience too", "I'm saving this for later", "the details matter here",
                "this happens more than people admit", "curious how it turns out", "it's worth testing"]
REPLY_ENDS = ["", "", ".", "!", " :)"]
REPLY_CLOSERS = ["Thanks.", "Good luck."]


def _norm(text):
    return re.sub(r"\W+", " ", text.lower()).strip()


def _h(text):
    return hashlib.sha1(_norm(text).encode()).hexdigest()[:16]


def _load_used():
    try:
        return set(json.loads(USED_PATH.read_text()))
    except Exception:
        return set()


def _mark_used(text):
    used = _load_used()
    used.add(_h(text))
    USED_PATH.parent.mkdir(exist_ok=True)
    USED_PATH.write_text(json.dumps(sorted(used)))


def _bank_post(rng, interests):
    pool = [t for k in interests if k in TOPICS for t in TOPICS[k]] or [t for v in TOPICS.values() for t in v]
    if rng.random() < 0.3:                                   # some off-topic everyday posts, like people do
        pool = TOPICS["everyday"]
    claim = rng.choice(CLAIMS).format(t=rng.choice(pool))
    opener = rng.choice(OPENERS)
    text = f"{opener} {claim}" if opener else claim[0].upper() + claim[1:]
    if rng.random() < 0.35:                                  # a second short sentence needs the first one closed
        return f"{text}{rng.choice(['.', '!'])} {rng.choice(CLOSERS)}"
    return text + rng.choice(ENDS)


def _bank_reply(rng):
    text = f"{rng.choice(REPLY_OPENERS)} {rng.choice(REPLY_BODIES)}"
    if rng.random() < 0.25:
        return f"{text}. {rng.choice(REPLY_CLOSERS)}"
    return text + rng.choice(REPLY_ENDS)


def bank_text(kind, interests=(), rng=None, used=None):
    rng = rng or random.Random()
    used = _load_used() if used is None else used
    for _ in range(200):
        text = _bank_post(rng, interests) if kind == "post" else _bank_reply(rng)
        if _h(text) not in used and len(text) <= MAX_CHARS:
            return text
    raise RuntimeError("text bank exhausted")               # not reachable at study scale (~10^4 combinations)


# ------------------------------------------------------------------ llm
# Provider: config "llm_provider" = "auto" (Gemini if GEMINI_API_KEY is set, else Claude if ANTHROPIC_API_KEY
# is set), or "gemini" / "anthropic". Both call the provider's own endpoint with the user's own key.
def llm_provider():
    mode = CFG.get("llm", "auto")                             # "auto" = on when a key is present, "off"
    if mode == "off":
        return None
    want = CFG.get("llm_provider", "auto")
    gemini_ok = _gemini_proxy() or (not CFG.get("gemini_require_proxy", True) and os.getenv("GEMINI_API_KEY"))
    if want in ("auto", "gemini") and gemini_ok:
        return "gemini"
    if want in ("auto", "anthropic") and os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def llm_enabled():
    return llm_provider() is not None


def llm_model(provider, model=None):
    if model:
        return model
    return CFG.get("llm_models", {}).get(provider) or {"gemini": "gemini-3.5-flash-lite",
                                                       "anthropic": "claude-opus-5-5"}[provider]


def _gemini_proxy():
    """(base_url, key) when the user's own Gemini proxy is configured in .env, else None.
    With a proxy configured, Gemini calls go ONLY through it: on failure the text bank is used,
    never a direct Google call (the proxy's own rule)."""
    url, key = os.getenv("GEMINI_BASE_URL"), os.getenv("GEMINI_PROXY_KEY")
    return (url, key) if url and key else None


def gemini_route():
    return "proxy" if _gemini_proxy() else "direct"


_clients = {}


def _get_client(provider):
    if provider not in _clients:                              # SDKs imported lazily: not needed until a key exists
        if provider == "gemini":
            from google import genai
            proxy = _gemini_proxy()
            if proxy:
                _clients[provider] = genai.Client(api_key=proxy[1], vertexai=False,
                                                  http_options={"base_url": proxy[0], "api_version": "v1beta"})
            elif CFG.get("gemini_require_proxy", True):
                raise RuntimeError("gemini_require_proxy is on but GEMINI_BASE_URL/GEMINI_PROXY_KEY are not set")
            else:
                _clients[provider] = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        else:
            import anthropic
            _clients[provider] = anthropic.AsyncAnthropic(timeout=CFG.get("llm_timeout_s", 20), max_retries=1)
    return _clients[provider]


SYSTEM = ("You write single social-media posts for a test account on a private research Mastodon server. "
          "Write like an ordinary person, not a brand: casual, specific, sometimes imperfect. "
          "Output only the post text: one or two short sentences, no hashtags, no emojis unless the voice asks, "
          "no quotation marks, at most {max} characters.")


def _length_hint(kind, persona):
    """Target length drawn from the range real volunteers wrote on this server (persona["length"])."""
    lo, hi = persona.get("length", {}).get(kind, (0, 0))
    return f" Aim for about {random.randint(lo, hi)} characters." if hi else ""


def _ask(kind, persona, context, recent):
    if kind == "post":
        return (f"Voice: {persona.get('voice', 'casual')}. Interests: {', '.join(persona.get('interests', []))}.\n"
                f"Write a new post.{_length_hint(kind, persona)} Don't repeat these earlier posts: {list(recent)[-5:]}")
    return (f"Voice: {persona.get('voice', 'casual')}.\nWrite a short, natural reply to this post."
            f"{_length_hint(kind, persona)}\n{(context or '')[:400]}")


def max_output_tokens(model):
    """Thinking models bill their hidden reasoning as output and need room for it (Neon used ~700)."""
    return CFG.get("llm_max_output_tokens_by_model", {}).get(model, CFG.get("llm_max_output_tokens", 256))


async def _gemini(ask, model=None):
    from google.genai import types
    model = llm_model("gemini", model)
    resp = await _get_client("gemini").aio.models.generate_content(
        model=model,
        contents=ask,
        config=types.GenerateContentConfig(system_instruction=SYSTEM.format(max=MAX_CHARS),
                                           max_output_tokens=max_output_tokens(model)),
    )
    u = resp.usage_metadata
    _record_usage(model, u.prompt_token_count or 0, u.candidates_token_count or 0,
                  u.thoughts_token_count or 0)
    return resp.text or ""


# ---------- billing guard: per-day call cap + token log (memory/llm_usage.json) ----------
USAGE_PATH = ROOT / "memory" / "llm_usage.json"


def _usage():
    try:
        return json.loads(USAGE_PATH.read_text())
    except Exception:
        return {}


def _today():
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%d")


def calls_today():
    return sum(m.get("calls", 0) for m in _usage().get(_today(), {}).values())


def _record_usage(model, inp, out, think):
    u = _usage()
    m = u.setdefault(_today(), {}).setdefault(model, {"calls": 0, "in": 0, "out": 0, "think": 0})
    m["calls"] += 1; m["in"] += inp; m["out"] += out; m["think"] += think
    USAGE_PATH.parent.mkdir(exist_ok=True)
    USAGE_PATH.write_text(json.dumps(u, indent=1))


async def _anthropic(ask):
    resp = await _get_client("anthropic").beta.messages.create(
        model=llm_model("anthropic"),
        max_tokens=1024,
        output_config={"effort": CFG.get("llm_effort", "low")},
        betas=["server-side-fallback-2026-07-01"],
        extra_body={"fallbacks": "default"},                  # retry on a fallback model if a request is refused
                                                              # (extra_body: older SDKs have no `fallbacks` arg)
        system=SYSTEM.format(max=MAX_CHARS),
        messages=[{"role": "user", "content": ask}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("llm refusal")
    return " ".join(b.text for b in resp.content if b.type == "text")


async def llm_text(kind, persona, context=None, recent=(), model=None):
    provider = llm_provider()
    ask = _ask(kind, persona, context, recent)
    text = (await (_gemini(ask, model) if provider == "gemini" else _anthropic(ask))).strip().strip('"')
    if not text:
        raise RuntimeError(f"empty {provider} text")
    return text[:MAX_CHARS]


# ------------------------------------------------------------------ entry point
async def get_text(kind, persona, context=None, recent=(), rng=None, timeout_s=None, model=None):
    """Returns (text, source, error). source: 'llm:<model>' | 'bank' | 'bank_fallback'. Marks the text as used.
    timeout_s caps the LLM wait (replies are written mid-burst, so they get a short cap)."""
    err = None
    if llm_enabled() and calls_today() >= CFG.get("llm_max_calls_per_day", 60):
        err = "daily llm call cap reached"                    # billing guard: bank text for the rest of the day
    elif llm_enabled():
        try:
            text = await asyncio.wait_for(llm_text(kind, persona, context, recent, model),
                                          timeout_s or CFG.get("llm_timeout_s", 20))
            if _h(text) not in _load_used():
                _mark_used(text)
                prov = llm_provider()
                route = f"@{gemini_route()}" if prov == "gemini" else ""
                return text, f"llm:{llm_model(prov, model if prov == 'gemini' else None)}{route}", None
            err = "llm repeated an earlier text"
        except Exception as e:
            err = f"{type(e).__name__}: {str(e)[:120]}"
    text = bank_text(kind, persona.get("interests", ()), rng)
    _mark_used(text)
    return text, ("bank_fallback" if err else "bank"), err


if __name__ == "__main__":                                    # preview: python content.py
    r = random.Random(1)
    for _ in range(6):
        print("post :", bank_text("post", ["cloud", "automation", "latency"], r, used=set()))
    for _ in range(3):
        print("reply:", bank_text("reply", rng=r, used=set()))
    n = len({_h(_bank_post(r, list(TOPICS))) for _ in range(20000)})
    print(f"llm provider: {llm_provider()} | distinct posts in 20k draws: {n}")
