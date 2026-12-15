"""Gradient-boosted trees on MOTOR's frozen representation (motor/emb_gbm, study only).

The same representations, keys and coverage rules as motor/lp's probe (the package's own ``_probe._gather``: the
latest position at or before each prediction time, keys with none dropped from the fit and given the training
prevalence at predict time), with scikit-learn's HistGradientBoostingClassifier in place of the logistic regression.
Fitted on the train split, early-stopped on the tuning split's log-loss, as the probe fits on train only.

    python emb_gbm.py train   --embeddings DIR --labels DIR --out DIR
    python emb_gbm.py predict --embeddings DIR --labels DIR --model DIR --split held_out --out DIR
"""

import argparse
import pickle
from pathlib import Path

import numpy as np
import polars as pl
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import log_loss, roc_auc_score

from motor import _probe

KEYS = ["subject_id", "prediction_time"]


def read_split(labels_dir: Path, split: str) -> pl.DataFrame:
    files = sorted((labels_dir / split).rglob("*.parquet"))
    if not files:
        raise SystemExit(f"No {split} labels under {labels_dir}")
    frame = pl.concat(
        [pl.read_parquet(f, columns=[*KEYS, "boolean_value"]) for f in files], how="vertical_relaxed"
    )
    return frame.with_columns(
        pl.col("subject_id").cast(pl.Int64),
        pl.col("prediction_time").cast(pl.Datetime("us")),
        pl.col("boolean_value").cast(pl.Boolean),
    )


def gather(embeddings: Path, labels: pl.DataFrame, stage: str):
    unique = labels.unique(subset=KEYS, keep="first").sort(KEYS)
    covered, matrix, truth, uncovered, _ = _probe._gather(
        embeddings, unique, policy="asof", stage=stage, unreachable="drop"
    )
    return covered, np.asarray(matrix, dtype=np.float32), truth, uncovered


def train(args):
    _, X, y, unc = gather(args.embeddings, read_split(args.labels, "train"), "train")
    _, Xv, yv, _ = gather(args.embeddings, read_split(args.labels, "tuning"), "tuning")
    print(f"train rows {X.shape[0]} (uncovered dropped {unc.height}), dim {X.shape[1]}; tuning rows {Xv.shape[0]}")
    model = HistGradientBoostingClassifier(
        learning_rate=0.05,
        max_leaf_nodes=15,
        min_samples_leaf=100,
        l2_regularization=1.0,
        max_features=0.5,
        early_stopping=False,
        warm_start=True,
        max_iter=0,
        random_state=0,
    )
    best, best_iter, stall, step = np.inf, 0, 0, 25
    while model.max_iter < 3000 and stall < 6:
        model.set_params(max_iter=model.max_iter + step)
        model.fit(X, y)
        loss = log_loss(yv, model.predict_proba(Xv)[:, 1], labels=[0, 1])
        if loss < best - 1e-6:
            best, best_iter, stall = loss, model.max_iter, 0
        else:
            stall += 1
    final = HistGradientBoostingClassifier(**{**model.get_params(), "warm_start": False, "max_iter": best_iter})
    final.fit(X, y)
    pv = final.predict_proba(Xv)[:, 1]
    print(f"best iterations {best_iter}, tuning log-loss {best:.5f}, tuning AUROC {roc_auc_score(yv, pv):.4f}")
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "model.pkl", "wb") as f:
        pickle.dump({"model": final, "train_prevalence": float(y.mean())}, f)


def predict(args):
    with open(args.model / "model.pkl", "rb") as f:
        fitted = pickle.load(f)
    labels = read_split(args.labels, args.split)
    covered, X, _, uncovered = gather(args.embeddings, labels, args.split)
    scores = covered.select(*KEYS).with_columns(
        pl.Series("predicted_boolean_probability", fitted["model"].predict_proba(X)[:, 1].astype(np.float64))
    )
    if uncovered.height:
        scores = pl.concat(
            [
                scores,
                uncovered.select(*KEYS).with_columns(
                    pl.lit(fitted["train_prevalence"], dtype=pl.Float64).alias("predicted_boolean_probability")
                ),
            ],
            how="vertical_relaxed",
        )
    scores = scores.with_columns(
        pl.col("subject_id").cast(pl.Int64), pl.col("prediction_time").cast(pl.Datetime("us"))
    ).unique(subset=KEYS, keep="first")
    out = labels.join(scores, on=KEYS, how="left", maintain_order="left")
    missing = out["predicted_boolean_probability"].null_count()
    if missing:
        raise SystemExit(f"{missing} {args.split} rows without a prediction")
    out = out.with_columns(
        (pl.col("predicted_boolean_probability") >= 0.5).alias("predicted_boolean_value")
    ).select(*KEYS, "boolean_value", "predicted_boolean_value", "predicted_boolean_probability")
    args.out.mkdir(parents=True, exist_ok=True)
    out.write_parquet(args.out / "predictions.parquet")
    print(f"{args.split}: {out.height} predictions, {uncovered.height} keys at the training prevalence")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["train", "predict"])
    p.add_argument("--embeddings", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--model", type=Path)
    p.add_argument("--split", default="held_out")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    train(args) if args.action == "train" else predict(args)


if __name__ == "__main__":
    main()
