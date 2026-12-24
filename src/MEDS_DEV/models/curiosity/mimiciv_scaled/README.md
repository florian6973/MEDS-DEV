# Curiosity, MIMIC-IV scaling-study best run (study variant)

`curiosity/small`'s steps with the settings of the best run of the Curiosity isoFLOP study on MIMIC-IV (`config.yaml`:
w512 L8, 34M non-embedding parameters, 1e18 training FLOPs, about 1.3 epochs, final tuning loss 0.828; the
compute-optimal size the 1e16-3e17 slices predicted for 1e18), and SGLang generation. Made to score zero-shot task
performance on MIMIC-IV's balanced 20+20 held-out subsets, next to the supervised models. It is fitted to MIMIC-IV's
data values (`vocabulary_size`, `train_windows`) and is not meant for other datasets. Uses meds-algorithm-curiosity
0.1.10, which trains identically to 0.1.9 but stores the training sequences at preprocess_data instead of rebuilding
them in pretrain.
