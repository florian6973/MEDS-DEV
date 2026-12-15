"""Shared-model scores for one task (meds_tab/pooled_newdx_typed).

``attach``: the shared model's held-out predictions are one row per pooled held-out label row, in the loader's order
(label files of ``<labels>/held_out`` sorted by stem, rows in file order); give each its cohort type and write them.

``select``: the scores of the run task's held-out rows, from the rows of the run task's own type, joined on
(subject_id, prediction_time) with the run task's labels (which stay the labels scored). Every task row must have a
score.
"""

import argparse
from pathlib import Path

import polars as pl

KEYS = ["subject_id", "prediction_time"]
TYPE_COL = "cancer_type"
OUT_COLS = [
    "subject_id",
    "prediction_time",
    "boolean_value",
    "predicted_boolean_value",
    "predicted_boolean_probability",
]


def attach(args):
    files = sorted((args.labels / "held_out").glob("*.parquet"), key=lambda f: f.stem)
    labels = pl.concat([pl.read_parquet(f, columns=[*KEYS, TYPE_COL]) for f in files], how="vertical_relaxed")
    preds = pl.read_parquet(args.predictions)
    if preds.height != labels.height:
        raise SystemExit(f"{preds.height} predictions but {labels.height} pooled held-out label rows")
    same = (preds["subject_id"].cast(pl.Int64) == labels["subject_id"].cast(pl.Int64)).all() and (
        preds["prediction_time"] == labels["prediction_time"]
    ).all()
    if not same:
        raise SystemExit("Predictions are not in the order of the pooled held-out label files")
    preds.with_columns(labels[TYPE_COL]).write_parquet(args.out)
    print(f"attached types to {preds.height} held-out predictions")


def select(args):
    if args.split != "held_out":
        raise SystemExit(f"meds_tab/pooled_newdx_typed only scores the held-out split, not {args.split}")
    cohorts = [line.strip() for line in args.cohorts_file.read_text().splitlines() if line.strip()]
    task = args.task_criteria.stem
    if task not in cohorts:
        raise SystemExit(f"The run task {task} is not one of the pooled cohorts")
    scores = (
        pl.read_parquet(args.predictions)
        .filter(pl.col(TYPE_COL) == cohorts.index(task))
        .select(
            pl.col("subject_id").cast(pl.Int64),
            pl.col("prediction_time").cast(pl.Datetime("us")),
            "predicted_boolean_probability",
        )
        .unique(KEYS, keep="first", maintain_order=True)
    )
    files = sorted((args.labels / "held_out").rglob("*.parquet"))
    if not files:
        raise SystemExit(f"No held-out labels under {args.labels}/held_out")
    labels = pl.concat(
        [
            pl.read_parquet(f, columns=[*KEYS, "boolean_value"]).with_columns(
                pl.col("subject_id").cast(pl.Int64), pl.col("prediction_time").cast(pl.Datetime("us"))
            )
            for f in files
        ],
        how="vertical_relaxed",
    )
    out = labels.join(scores, on=KEYS, how="left", maintain_order="left")
    missing = out["predicted_boolean_probability"].null_count()
    if missing:
        raise SystemExit(f"{missing} of {out.height} task held-out rows have no pooled score")
    out = out.with_columns(
        pl.col("boolean_value").cast(pl.Boolean),
        (pl.col("predicted_boolean_probability") >= 0.5).alias("predicted_boolean_value"),
    ).select(OUT_COLS)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    out.write_parquet(args.out)
    print(f"selected {out.height} held-out scores for {task}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["attach", "select"])
    p.add_argument("--predictions", type=Path, required=True)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cohorts-file", type=Path)
    p.add_argument("--task-criteria", type=Path)
    p.add_argument("--split", default="held_out")
    args = p.parse_args()
    attach(args) if args.action == "attach" else select(args)


if __name__ == "__main__":
    main()
