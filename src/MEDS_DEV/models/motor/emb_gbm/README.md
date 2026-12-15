# motor/emb_gbm

Study variant (not for upstream): `motor/lp`'s pretraining and embeddings, read out by gradient-boosted trees
(`emb_gbm.py`, scikit-learn `HistGradientBoostingClassifier`) instead of the logistic-regression probe. Same keys and
coverage rules as the probe (`motor._probe._gather`, as-of, uncovered keys dropped from the fit and given the training
prevalence at predict time).
