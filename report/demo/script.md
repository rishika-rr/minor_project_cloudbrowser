# Demo video — narration script (one narrator, ~4 min)

## How to record (one single file)
- Read the whole script **in one recording**, top to bottom. Save it as `report/demo/audio/narration.m4a` (any
  format works: `.m4a` from a phone, `.mp3`, `.wav`).
- Between segments (at each `S1`, `S2`, … heading) stay **silent for about 3 seconds** — count "one, two, three" in
  your head. The build script cuts the file at the 8 longest pauses, so short hesitations inside a segment are fine.
- If you stumble, pause briefly, then re-read that sentence. Keep any such pause **shorter** than the 3-second gaps.
- Quiet room, phone 15–20 cm from your mouth, speak a little slower than normal, and smile slightly — it is audible.
- Then run `python report/demo/build_video.py`. It prints where it cut each segment; if a cut looks wrong, put the 8
  cut times (e.g. `0:21.5`, one per line) in `report/demo/audio/markers.txt` and run it again.
- You do **not** need to match any timings: each segment's video is stretched to the length of your reading.
- **Bold** words are the ones to stress. Numbers are written the way they should be spoken.

---

### S1 — Title (≈15 s)
*On screen: title card.*

Hello. I'm Rishika Rai, presenting for our team — Tejas Kaur, Payal Jindal, Owais Raza Khan and myself — group
fifty-one, guided by Dr. Manish Kumar. We compared **cloud browsers** for automated social-media agents, and tested
whether those agents can beat **bot detection**.

### S2 — The problem (≈20 s)
*On screen: study overview figure.*

Cloud browsers rent out real Chrome browsers that a program can drive from anywhere. Add a large language model, and
human-looking bots become **cheap**. So we ran our own private Mastodon server and compared three kinds of accounts:
**real volunteers**, **scripted bots**, and **LLM-driven agents** that imitate the volunteers.

### S3 — The system (≈25 s)
*On screen: architecture diagram, zooming through the numbered flows.*

Here is one experiment. Our harness asks a provider for a browser and drives it over the Chrome DevTools Protocol.
The browser uses Mastodon on our Azure server, and confirmation e-mails land in Mailpit. In every page, a small
recorder sends mouse, scroll and typing **timings** to our collector, and after the test evenings we run the detector and
classifier offline.

### S4 — Live: Workload A registration (≈30 s)
*On screen: five browsers registering an account at the same time.*

Workload A is a registration benchmark. Five browsers run the **identical** script at the same moment: open the
sign-up form, fill it in, verify the e-mail and log in. The local browser is done in about **nine seconds**; the cloud
browsers take from **forty-seven** to **eighty-three**. In our one-at-a-time benchmark runs, the cloud medians were
thirty-five to forty-two seconds, against three point three locally.

### S5 — Why cloud, and which provider (≈35 s)
*On screen: phase breakdown, scaling (CPU and RAM), success rates, evaluation matrix.*

A major cause is network round trips: about a third of a second each, and every browser action needs several. So why
use the cloud at all? Because local browsers hit a **wall**. Each one needs about three hundred and seventy-five
megabytes of memory, and at sixteen sessions our laptop reached ninety-seven percent CPU and ninety-five percent RAM,
while throughput **fell**. The cloud removes that load. In our main runs **reliability** separated the providers, and
Browserbase and Browserless come out closest to the top of our evaluation matrix.

### S6 — Live: scripted bot versus LLM-driven agent (≈30 s)
*On screen: scripted bot on the left, LLM-driven agent on the right, then recorded pointer paths.*

Workload B runs scripted and LLM-driven agents every evening. On the left, a **scripted bot**; on the right, an
**LLM-driven agent**, starting with the same task. The bot jumps straight onto each button and favourites a post in a
tenth of a second, and here it keeps repeating. The agent moves in **curved paths** with small corrections, scrolls
like a trackpad and types key by key, using timings from our volunteers, and **Gemini** writes its post.

### S7 — Live: the detector (≈28 s)
*On screen: terminal running the detector and classifier, then detection by layer.*

Now the detector: thirteen fixed rules over the **browser**, the **network** and **behaviour**, plus a classifier that
scores windows of up to forty-five seconds of input. Every scripted bot is detected. The LLM-driven agents mostly pass
the behaviour rules, and the first classifier flags under **four percent** of their windows each evening. But the
cloud browser's **fingerprint** and **datacentre** address still expose most of them.

### S8 — Key finding: what behaviour still reveals (≈35 s)
*On screen: the classifier across four evenings, the discriminative features, humanizer v3 versus humans.*

Behaviour gave us our key finding. Retrained once on these agents, the classifier caught about **ninety-nine percent** of
their windows on evenings it had never seen, and showed us **which features** matter: peak pointer speed, the variety of step
lengths, the movements just before a click, and how the path turns. Our strongest humanizer added tremor, corrections
and hovering, and the features we measured **barely moved**.

### S9 — Conclusion (≈20 s)
*On screen: answers to the research questions, then thank-you card.*

To conclude: cloud browsers trade speed for scale, and LLM-driven agents can pass behaviour rules built for simple
bots. But we identified the behavioural features that gave our agents away, and together with browser and network
signals, they give defenders a **concrete** starting point to catch them. Thank you.
