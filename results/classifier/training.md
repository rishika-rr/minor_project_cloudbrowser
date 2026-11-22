# Classifier v1: training report

## mouse model (boosting)
- held-out AUC: {'forest': 0.998, 'boosting': 0.998, 'logistic': 0.995}
- threshold (95% of held-out human windows pass): 0.004
- naive-bot windows caught (held-out): 99.5%
- volunteer windows wrongly flagged (held-out): V1 0%, V2 5%, V4 0%

## full model (logistic)
- held-out AUC: {'forest': 0.991, 'boosting': 0.996, 'logistic': 1.0}
- threshold (95% of held-out human windows pass): 0.025
- naive-bot windows caught (held-out): 100.0%
- volunteer windows wrongly flagged (held-out): V1 5%, V2 5%, V4 7%

Frozen: meta.json sha 8df360d364c4