# meds_tab/pooled_newdx_typed

Study variant (not for upstream): as `meds_tab/pooled_cancer_typed`, over the 49 INSPIRE cohorts of
`new_diagnosis/after_discharge_30d_blackout` (`cohorts.txt`), and trained once per dataset in the shared
`preprocess_data` step, which also scores every cohort's held-out rows with their own type. The task steps only select
the run task's scores (`select_predictions.py`). ACES runs in parallel over (cohort, shard) (`extract_cohorts.py`).
