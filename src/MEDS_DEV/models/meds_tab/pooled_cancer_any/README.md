# meds_tab/pooled_cancer_any

Study variant (not for upstream): meds_tab/ensemble (medsboost_mix6, no tuning) trained on the union of the INSPIRE
cancer new-diagnosis cohorts (`new_diagnosis/after_discharge_30d_blackout`: bladder, breast, colorectal, kidney,
liver, lung, non-melanoma skin, ovarian, pancreatic, prostate, thyroid), train and tuning splits, with one row per
(subject, discharge) positive if it is positive in any cohort it belongs to. Scored on the run task's held-out
labels. `pool_labels.py` builds the labels for both pooled variants.
