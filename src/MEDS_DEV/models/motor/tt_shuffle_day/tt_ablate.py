"""Test-time input ablations for a trained MOTOR model (study only; motor/tt_* variants).

``modify``: copy one split of a MEDS dataset (and its metadata) with the split's events changed around the task's
prediction times, read from ``<labels>/<split>``. Every mode keeps hospital admission and discharge events, untimed
(static) events and every event after a prediction time unchanged, and never moves an event from after a prediction
time to at or before it.

  none           unchanged copy (the control: same predict path)
  drop_day       remove the events on the date of a prediction time, before it
  drop_hours H   remove the events in (T - H hours, T) for each prediction time T
  drop_last N    remove the N latest events (rows) before each prediction time
  daytime        set every timed event to 00:00 of its date (order within a date kept)
  shuffle_day    permute the times among the events of each (subject, date), before any prediction time that date

``link``: make a MOTOR data directory whose entries link to a preprocess_data output, except meds_reader.

    python tt_ablate.py modify --dataset-dir D --labels-dir L --split held_out --out OUT --mode drop_hours --value 72
    python tt_ablate.py link --source PREPROCESS_DATA --dest DATA
"""

import argparse
import os
import shutil
from pathlib import Path

import polars as pl

KEEP_PREFIXES = ("HOSPITAL_ADMISSION", "HOSPITAL_DISCHARGE")


def read_label_times(labels_dir: Path, split: str) -> pl.DataFrame:
    files = sorted((labels_dir / split).rglob("*.parquet"))
    if not files:
        raise SystemExit(f"No {split} labels under {labels_dir}")
    return (
        pl.concat([pl.read_parquet(f, columns=["subject_id", "prediction_time"]) for f in files], how="vertical_relaxed")
        .select(pl.col("subject_id").cast(pl.Int64), pl.col("prediction_time").cast(pl.Datetime("us")).alias("T"))
        .unique()
    )


def modify_shard(df: pl.DataFrame, T: pl.DataFrame, mode: str, value: float, seed: int) -> tuple[pl.DataFrame, dict]:
    df = df.with_row_index("_row").with_columns(pl.col("subject_id").cast(pl.Int64), pl.col("time").cast(pl.Datetime("us")))
    protected = pl.col("time").is_null() | pl.any_horizontal([pl.col("code").str.starts_with(p) for p in KEEP_PREFIXES])
    timed = df.filter(~protected).select("_row", "subject_id", "time")
    pairs = timed.join(T, on="subject_id")  # one row per (event, prediction time of its subject)
    if mode == "none":
        return df.drop("_row"), {"rows": df.height, "removed": 0, "retimed": 0}
    if mode in ("drop_day", "drop_hours", "drop_last"):
        if mode == "drop_day":
            hit = pairs.filter((pl.col("time").dt.date() == pl.col("T").dt.date()) & (pl.col("time") < pl.col("T")))
        elif mode == "drop_hours":
            hit = pairs.filter((pl.col("time") > pl.col("T") - pl.duration(minutes=int(value * 60))) & (pl.col("time") < pl.col("T")))
        else:
            hit = (pairs.filter(pl.col("time") < pl.col("T")).sort("subject_id", "T", "time", "_row", descending=[False, False, True, True])
                   .group_by("subject_id", "T", maintain_order=True).head(int(value)))
        drop = hit["_row"].unique()
        out = df.filter(~pl.col("_row").is_in(drop.implode()))
        return out.drop("_row"), {"rows": df.height, "removed": int(drop.len()), "retimed": 0}
    # Events at a time after some prediction time on that same date must not move to or before it.
    after_T_same_day = pairs.filter((pl.col("time").dt.date() == pl.col("T").dt.date()) & (pl.col("time") > pl.col("T")))["_row"].unique()
    movable = (~protected) & ~pl.col("_row").is_in(after_T_same_day.implode())
    if mode == "daytime":
        out = df.with_columns(pl.when(movable).then(pl.col("time").dt.truncate("1d")).otherwise(pl.col("time")).alias("time"))
        n = df.filter(movable & (pl.col("time") != pl.col("time").dt.truncate("1d"))).height
    elif mode == "shuffle_day":
        m = df.filter(movable).select("_row", "subject_id", "time").with_columns(pl.col("time").dt.date().alias("_d"))
        shuffled = m.with_columns(pl.col("time").shuffle(seed=seed).over("subject_id", "_d").alias("_new"))
        out = df.join(shuffled.select("_row", "_new"), on="_row", how="left").with_columns(
            pl.coalesce("_new", "time").alias("time")).drop("_new")
        n = shuffled.filter(pl.col("_new") != pl.col("time")).height
    else:
        raise SystemExit(f"unknown mode {mode}")
    out = out.sort("subject_id", "time", "_row", nulls_last=False)
    return out.drop("_row"), {"rows": df.height, "removed": 0, "retimed": n}


def modify(a):
    T = read_label_times(a.labels_dir, a.split)
    src = a.dataset_dir / "data" / a.split
    shards = sorted(src.rglob("*.parquet"))
    if not shards:
        raise SystemExit(f"No {a.split} shards under {src}")
    shutil.copytree(a.dataset_dir / "metadata", a.out / "metadata", dirs_exist_ok=True)
    tot = {"rows": 0, "removed": 0, "retimed": 0}
    for i, fp in enumerate(shards):
        df = pl.read_parquet(fp)
        out, st = modify_shard(df, T, a.mode, a.value, a.seed + i)
        out = out.cast({c: t for c, t in df.schema.items() if c in out.columns})
        dest = a.out / "data" / a.split / fp.relative_to(src)
        dest.parent.mkdir(parents=True, exist_ok=True)
        out.write_parquet(dest)
        for k in tot:
            tot[k] += st[k]
    labels_with_history_touched = T.height
    print(f"tt_ablate {a.mode} {a.value}: {len(shards)} {a.split} shards, rows {tot['rows']}, removed {tot['removed']}, "
          f"retimed {tot['retimed']}, prediction times {labels_with_history_touched}", flush=True)


def link(a):
    a.dest.mkdir(parents=True, exist_ok=True)
    for entry in a.source.iterdir():
        if entry.name == "meds_reader":
            continue
        target = a.dest / entry.name
        if not target.exists():
            os.symlink(entry.resolve(), target)
    print(f"linked {a.source} into {a.dest} (meds_reader excluded)", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    m = sub.add_parser("modify")
    m.add_argument("--dataset-dir", type=Path, required=True)
    m.add_argument("--labels-dir", type=Path, required=True)
    m.add_argument("--split", default="held_out")
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--mode", required=True, choices=["none", "drop_day", "drop_hours", "drop_last", "daytime", "shuffle_day"])
    m.add_argument("--value", type=float, default=0)
    m.add_argument("--seed", type=int, default=0)
    l = sub.add_parser("link")
    l.add_argument("--source", type=Path, required=True)
    l.add_argument("--dest", type=Path, required=True)
    a = p.parse_args()
    modify(a) if a.action == "modify" else link(a)


if __name__ == "__main__":
    main()
