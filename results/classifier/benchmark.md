# Benchmark against Iliou et al. 2021 (mouse movements only)

Data: Iliou et al., Web Bot Detection Dataset (CC BY-NC-SA). Session score = mean of its 45-s window scores.

## A. Their own setting and split (bots of the tested kind ARE in training; session threshold 0.5)

| Dataset | Model | Session accuracy | Bots caught | Humans passed | Paper (mouse module) |
|---|---|---|---|---|---|
| D1 | forest | 1.00 | 100% | 100% | 1.00 |
| D1 | boosting | 1.00 | 100% | 100% | 1.00 |
| D1 | logistic | 1.00 | 100% | 100% | 1.00 |
| D1 | novelty | 0.50 | 0% | 100% | 1.00 |
| D1 | boost+novelty | 1.00 | 100% | 100% | 1.00 |
| D2 | forest | 1.00 | 100% | 100% | 0.93 |
| D2 | boosting | 1.00 | 100% | 100% | 0.93 |
| D2 | logistic | 1.00 | 100% | 100% | 0.93 |
| D2 | novelty | 0.50 | 0% | 100% | 0.93 |
| D2 | boost+novelty | 1.00 | 100% | 100% | 0.93 |

## B. Unseen humanlike bots (trained on humans vs SIMPLE bots only; the paper does not test this)

Threshold: 95% of held-out human sessions pass (grouped out-of-fold on the training set).

| Model | Test humans flagged | Simple bots caught | UNSEEN humanlike bots caught | Phase 2 (new users, new site) humans flagged | P2 simple caught | P2 humanlike caught |
|---|---|---|---|---|---|---|
| forest | 7% (n=15) | 100% (n=15) | 100% (n=15) | 97% (n=59) | 100% (n=120) | 100% (n=120) |
| boosting | 0% (n=15) | 100% (n=15) | 0% (n=15) | 71% (n=59) | 100% (n=120) | 6% (n=120) |
| logistic | 7% (n=15) | 100% (n=15) | 100% (n=15) | 73% (n=59) | 100% (n=120) | 90% (n=120) |
| novelty | 13% (n=15) | 100% (n=15) | 100% (n=15) | 100% (n=59) | 100% (n=120) | 100% (n=120) |
| boost+novelty | 13% (n=15) | 100% (n=15) | 100% (n=15) | 100% (n=59) | 100% (n=120) | 100% (n=120) |
