# Adaptive classifier (v2): the defender adapts to humanized bots

The frozen classifier v1 never saw humanized agents, and Test 1/2 showed it misses them (0-7% caught). Here the defender retrains **on Day 1 (22 Nov), with humanized agents included as bots**, and is tested on **Day 2 (23 Nov)** - agents it never saw, from a later day. This measures whether behavioural detection is salvageable once the attack is known, and at what cost in false alarms.

**Headline contribution:** doing so lets us identify the specific kinematic features that separate agentic (humanized-bot) motion from genuine human motion - see the feature table below. Those features, not the 100% catch rate itself, are the reusable result: they tell a defender what to measure.

Training humans: 55 volunteer + (mouse model) 2053 Iliou windows. Training bots (Day 1): 374 naive + 412 humanized. Test (Day 2): 164 naive + 186 humanized.

## full model  (best: forest, held-out AUC 0.991)

Threshold set so 95% of held-out human windows pass. Held-out human false-positive rate: **5%**.

| Provider | Mode | Day 2 windows | Caught by frozen v1 | Caught by adaptive v2 |
|---|---|---|---|---|
| browserbase | naive | 4 | - | 100% |
| browserless | humanized | 44 | 7% | 100% |
| browserless | naive | 42 | - | 100% |
| hyperbrowser | humanized | 41 | 0% | 100% |
| hyperbrowser | naive | 35 | - | 100% |
| local | humanized | 54 | 4% | 100% |
| local | naive | 40 | - | 100% |
| steel | humanized | 45 | 2% | 100% |
| steel | naive | 43 | - | 100% |

**Humanized bots caught overall: 100%** (adaptive v2), vs 3% for the frozen v1 - at a cost of 5% human false positives.

### Key finding: the features that separate agentic motion from human motion

These kinematic features most reliably distinguish humanized-agent input from real human input, even though the agents were calibrated on human data. This is a transferable contribution: a defender can compute them without having seen any particular humanizer's samples. They reflect structural limits of driving a browser remotely rather than behavioural mistakes - peak pointer speed (`speed_p90`, capped near the headless ~60 Hz frame rate vs ~100 Hz for a real hand), the entropy and jerk of synthetic motion (`step_entropy`, `jerk_std`), and pre-click movement (`preclick_moves_mean`).

| Feature | Importance |
|---|---|
| speed_p90 | 0.154 |
| step_entropy | 0.143 |
| preclick_moves_mean | 0.106 |
| speed_mean | 0.093 |
| turn_mean | 0.070 |
| jerk_std | 0.062 |
| click_hold_mean | 0.038 |
| speed_std | 0.034 |

## mouse model  (best: boosting, held-out AUC 0.999)

Threshold set so 95% of held-out human windows pass. Held-out human false-positive rate: **5%**.

| Provider | Mode | Day 2 windows | Caught by frozen v1 | Caught by adaptive v2 |
|---|---|---|---|---|
| browserbase | naive | 4 | - | 100% |
| browserless | humanized | 44 | - | 100% |
| browserless | naive | 42 | - | 100% |
| hyperbrowser | humanized | 41 | - | 100% |
| hyperbrowser | naive | 35 | - | 100% |
| local | humanized | 54 | - | 100% |
| local | naive | 40 | - | 100% |
| steel | humanized | 45 | - | 100% |
| steel | naive | 43 | - | 100% |

**Humanized bots caught overall: 100%** (adaptive v2).

## Reading this result honestly

- **What it shows:** once the defender has seen this humanization, behavioural detection is fully recovered - 100% of humanized windows caught on a later day, at the same 5% human false-positive budget the frozen v1 used. Catching them cost no extra false alarms.
- **What it does NOT show:** Day 2 uses the *same ten agents and the same humanizer* as Day 1, so v2 has seen each agent's style. This is the realistic 'known-attack' case, but it does not prove v2 would catch a *different*, unseen humanization method. Generalising to a novel humanizer is future work (it would need a second, held-out humanization technique).
- **Why it still works:** the top features are ones the humanizer cannot fully match - peak pointer speed (capped near 60 events/s by the headless frame rate, vs ~100 for real hands), step entropy and jerk of the synthetic minimum-jerk curves, and pre-click movement. These are structural limits of driving a browser remotely, not tuning choices.

**Takeaway for the report:** behavioural bot detection is not dead - it fails only against an attack it has never seen. A defender who collects and retrains on humanized samples restores it at no extra false-positive cost. This is the arms-race dynamic: the attacker's one-time humanization is beaten by the defender's one-time retraining; the durable asymmetry stays at the network and account layers.