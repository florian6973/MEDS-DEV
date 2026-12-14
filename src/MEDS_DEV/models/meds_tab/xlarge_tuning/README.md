# MEDS-Tab Large Model

Study variant (not for upstream): `meds_tab/xlarge` (90d, 365d and 730d windows added) with medsboost's default
Optuna search: up to 30 trials, stopped once 10 trials bring no tuning-AUROC gain of 0.001, binned cache shared
across trials (meds-tab >= 0.7.3). The best trial by tuning AUROC predicts.

This model runs the MEDS-Tab library (`meds-tab==0.7.4`) with its defaults:

- `meds-tab-tabularize` over every code seen at least 10 times in the training split, with the default time
    windows (2 hours, 12 hours, 1 day, 7 days, 30 days, and the full history) and aggregations
    (`static/present`, `code/count`, `code/recency`, `value/sum`, `value/min`, `value/max`);
- `meds-tab-model`, which trains a single `medsboost` classifier (MEDS-Tab's gradient-boosted trees) with its
    default hyperparameters, without a hyperparameter sweep.

See [`meds_tab/tiny`](../tiny/) for a cheaper variant with fewer codes, windows and aggregations.
