# meds_tab/xtrain_future_admission_1825d

Study variant (not for upstream): meds_tab/ensemble (medsboost_mix6, no tuning) trained on the auxiliary study task study_observation/future_admission_1825d (labels extracted with ACES from aux_task.yaml, at every hospital discharge of the train and tuning splits) and scored on the run task's held-out labels, so its AUROC is that of the auxiliary risk score for the run task's outcome.
