# meds_tab/pooled_cancer_typed

Study variant (not for upstream): as `meds_tab/pooled_cancer_any`, but the cohorts are stacked (one row per cohort,
subject and discharge, with that cohort's label) and every row gets a one-hot cancer-type feature, appended by
`typed_launch.py` (a wrapper around meds-tab-model 0.7.4). Held-out rows are the run task's with its own type, so the
run task must be one of the 11 pooled cohorts.
