# Curiosity, NWICU scaling-study best run (study variant)

`curiosity/small`'s steps with the settings of the best run so far of the Curiosity isoFLOP study on NWICU
(`config.yaml`: w384 L6, 14M non-embedding parameters, 3e17 training FLOPs, about 14.7 epochs, final tuning loss 1.727),
and SGLang generation. Made to score zero-shot task performance on NWICU's balanced 20+20 held-out subsets, next to
the supervised models. It is fitted to NWICU's data values (`vocabulary_size`, `train_windows`) and is not meant for
other datasets.
