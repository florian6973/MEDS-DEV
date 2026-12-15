# motor/lp_nodx

Study variant (not for upstream): `motor/lp` with every `DIAGNOSIS` code removed from MOTOR's pretraining task set
(`config.yaml`: `preprocess.motor_exclude_code_families: [DIAGNOSIS]`; the package expands the family over the fitted
vocabulary into `codes_to_skip`). Diagnoses stay inputs. Otherwise the package's full (`demo_False`) settings.
