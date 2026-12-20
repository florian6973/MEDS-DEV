# Curiosity, CDSL scaling-study best run (study variant)

`curiosity/small`'s steps with the settings of the best run of the Curiosity isoFLOP study on CDSL (`config.yaml`:
w192 L3, 1.8M non-embedding parameters, 9e15 training FLOPs, about 26 epochs, final tuning loss 0.644), and SGLang
generation. Made to compare zero-shot task performance with `curiosity/small` on CDSL's balanced 20+20 held-out subsets.
It is fitted to CDSL's data values (`vocabulary_size`, `train_windows`) and is not meant for other datasets.
