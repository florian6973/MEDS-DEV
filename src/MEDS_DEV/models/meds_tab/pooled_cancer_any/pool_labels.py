"""Pooled training labels for the meds_tab/pooled_cancer_* study variants.

The train and tuning labels are the union of the cancer new-diagnosis cohorts in ``--aux-dir``
(``<aux-dir>/<cohort>/<split>/<shard>.parquet``, one ACES output per cohort and shard). The held-out labels are the
run task's own, unchanged, so the variant is scored on exactly the rows of the task.

``--mode any``: one row per (subject_id, prediction_time) of the union, positive if it is positive in any cohort
it belongs to (each cohort keeps its own exclusions and target window).

``--mode typed``: one row per (cohort, row) of every cohort, with ``cancer_type`` = the cohort's index in
``--cohorts``; the held-out rows get the run task's index (``--task-criteria``, which must be one of the cohorts).

``--held-out-from-aux`` (typed mode, meds_tab/pooled_newdx_typed): the held-out labels are pooled from ``--aux-dir``
too, like train and tuning (every cohort's held-out rows, each with its own type), so one model trained once per dataset
scores every cohort; ``--run-labels`` and ``--task-criteria`` are then not used.

``--cohorts`` is a comma-separated list, or ``@<file>`` with one cohort per line.

Every train and tuning shard (and held-out shard with ``--held-out-from-aux``) of ``--data-dir`` gets a label file (empty if no cohort has rows there): tabularization
needs one per data shard.
"""

import argparse
from pathlib import Path

import polars as pl

KEYS = ["subject_id", "prediction_time"]
TYPE_COL = "cancer_type"
POOLED_SPLITS = ("train", "tuning")


def read_labels(fp: Path) -> pl.DataFrame:
    return pl.read_parquet(fp, columns=[*KEYS, "boolean_value"]).with_columns(
        pl.col("subject_id").cast(pl.Int64),
        pl.col("boolean_value").cast(pl.Boolean),
    )


def pool_shard(aux_dir: Path, cohorts: list[str], shard: str, mode: str) -> pl.DataFrame:
    frames = []
    for i, cohort in enumerate(cohorts):
        fp = aux_dir / cohort / f"{shard}.parquet"
        if fp.is_file():
            frames.append(read_labels(fp).with_columns(pl.lit(i, dtype=pl.Int32).alias(TYPE_COL)))
    if not frames:
        df = pl.DataFrame(
            schema={
                "subject_id": pl.Int64,
                "prediction_time": pl.Datetime("us"),
                "boolean_value": pl.Boolean,
                TYPE_COL: pl.Int32,
            }
        )
    else:
        df = pl.concat(frames, how="vertical_relaxed")
    if mode == "any":
        df = (
            df.group_by(KEYS, maintain_order=True)
            .agg(pl.col("boolean_value").any())
            .sort(KEYS, maintain_order=True)
        )
    else:
        df = df.sort([*KEYS, TYPE_COL], maintain_order=True)
    return df


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["any", "typed"], required=True)
    p.add_argument("--aux-dir", type=Path, required=True)
    p.add_argument("--cohorts", required=True, help="Comma-separated cohort names, in type-index order.")
    p.add_argument("--run-labels", type=Path, help="The run task's labels_dir.")
    p.add_argument("--held-out-from-aux", action="store_true", help="Pool the held-out labels too (typed mode).")
    p.add_argument("--task-criteria", type=Path, help="The run task's criteria file (typed mode).")
    p.add_argument("--data-dir", type=Path, required=True, help="The dataset's data directory (its shards).")
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    cohorts = read_cohorts(args.cohorts)
    splits = POOLED_SPLITS
    if args.held_out_from_aux:
        if args.mode != "typed":
            raise SystemExit("--held-out-from-aux needs --mode typed")
        splits = (*POOLED_SPLITS, "held_out")
    elif args.run_labels is None:
        raise SystemExit("--run-labels is required without --held-out-from-aux")
    shards = sorted(
        str(fp.relative_to(args.data_dir).with_suffix(""))
        for split in splits
        for fp in (args.data_dir / split).rglob("*.parquet")
    )
    if not shards:
        raise SystemExit(f"No train/tuning shards under {args.data_dir}")
    labelled = [s for s in shards if any((args.aux_dir / c / f"{s}.parquet").is_file() for c in cohorts)]
    if not labelled:
        raise SystemExit(f"No pooled train/tuning label files under {args.aux_dir}")

    for shard in shards:
        out_fp = args.out / f"{shard}.parquet"
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        pool_shard(args.aux_dir, cohorts, shard, args.mode).write_parquet(out_fp)

    if args.held_out_from_aux:
        print_counts(args.out, splits, args.mode)
        return

    held_out_files = sorted((args.run_labels / "held_out").rglob("*.parquet"))
    if not held_out_files:
        raise SystemExit(f"No held-out labels under {args.run_labels}/held_out")
    if args.mode == "typed":
        if args.task_criteria is None:
            raise SystemExit("--task-criteria is required in typed mode")
        task = args.task_criteria.stem
        if task not in cohorts:
            raise SystemExit(f"The run task {task} is not one of the pooled cohorts: {cohorts}")
        task_type = cohorts.index(task)
    for fp in held_out_files:
        out_fp = args.out / "held_out" / fp.relative_to(args.run_labels / "held_out")
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        df = pl.read_parquet(fp)
        if args.mode == "typed":
            df = df.with_columns(pl.lit(task_type, dtype=pl.Int32).alias(TYPE_COL))
        df.write_parquet(out_fp)

    print_counts(args.out, POOLED_SPLITS, args.mode)


def read_cohorts(spec: str) -> list[str]:
    if spec.startswith("@"):
        return [line.strip() for line in Path(spec[1:]).read_text().splitlines() if line.strip()]
    return [c for c in spec.split(",") if c]


def print_counts(out: Path, splits, mode: str) -> None:
    """Aggregate counts only (no rows)."""
    for split in splits:
        files = sorted((out / split).glob("*.parquet"))
        if files:
            df = pl.concat([pl.read_parquet(f) for f in files], how="vertical_relaxed")
            print(f"pooled {mode} {split}: {df.height} rows, {int(df['boolean_value'].sum())} positive")


if __name__ == "__main__":
    main()
