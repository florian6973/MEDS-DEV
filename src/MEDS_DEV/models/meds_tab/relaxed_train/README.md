# meds_tab/relaxed_train

Study variant (not for upstream): `meds_tab/ensemble` trained on the run task with its new-diagnosis exclusions
relaxed (`relax_task.py`), so prevalent patients' later records of the outcome add positives, then scored on the
run task's own held-out labels. The tabular analogue of MOTOR's time-to-event pretraining targets.
