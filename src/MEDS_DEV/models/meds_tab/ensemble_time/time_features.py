"""Per-label time features for meds_tab/ensemble_time (study only).

For each label shard ``<split>/<shard>.parquet`` of ``--labels``, reads the same data shard of ``--data-dir`` and adds,
for each row, from the subject's own events at or before the prediction time:

- ``tf_days_since_first_event``: days since the subject's first timed event;
- ``tf_days_since_first_admission``: days since the subject's first ``HOSPITAL_ADMISSION`` (INSPIRE anchors every
  subject's timeline at their own first admission, so this is the time since the start of follow-up);
- ``tf_age_years``: years since ``MEDS_BIRTH``.

Each value is stored plus one (so that 0 is never an implicit sparse zero); a missing one is 0. Rows keep their
order, so the tabularized matrix rows still match.
"""

import argparse
from pathlib import Path

import polars as pl

COLUMNS = ["tf_days_since_first_event", "tf_days_since_first_admission", "tf_age_years"]
DAY_US = 86_400 * 1_000_000


def features(labels: pl.DataFrame, data_fp: Path) -> pl.DataFrame:
    subjects = labels["subject_id"].unique()
    events = (
        pl.scan_parquet(data_fp)
        .select("subject_id", "time", "code")
        .filter(pl.col("subject_id").is_in(subjects.implode()) & pl.col("time").is_not_null())
        .with_columns(pl.col("subject_id").cast(pl.Int64), pl.col("time").cast(pl.Datetime("us")))
    )
    firsts = (
        events.group_by("subject_id")
        .agg(
            pl.col("time").min().alias("first_event"),
            pl.col("time").filter(pl.col("code").str.starts_with("HOSPITAL_ADMISSION")).min().alias("first_adm"),
            pl.col("time").filter(pl.col("code") == "MEDS_BIRTH").min().alias("birth"),
        )
        .collect()
    )
    pt = pl.col("prediction_time").cast(pl.Datetime("us"))

    def days(col):
        d = (pt - pl.col(col)).dt.total_microseconds() / DAY_US
        return pl.when(pl.col(col).is_not_null() & (pl.col(col) <= pt)).then(d + 1.0).otherwise(0.0)

    out = labels.with_columns(pl.col("subject_id").cast(pl.Int64)).join(
        firsts, on="subject_id", how="left", maintain_order="left"
    )
    return out.with_columns(
        days("first_event").alias(COLUMNS[0]),
        days("first_adm").alias(COLUMNS[1]),
        (days("birth") / 365.25).alias(COLUMNS[2]),
    ).drop("first_event", "first_adm", "birth")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--labels", type=Path, required=True)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    files = sorted(args.labels.rglob("*.parquet"))
    if not files:
        raise SystemExit(f"No label files under {args.labels}")
    for fp in files:
        rel = fp.relative_to(args.labels)
        data_fp = args.data_dir / rel
        if not data_fp.is_file():
            raise SystemExit(f"No data shard {data_fp} for labels {fp}")
        labels = pl.read_parquet(fp)
        out = features(labels, data_fp)
        if out.height != labels.height:
            raise SystemExit(f"{fp}: {labels.height} rows became {out.height}")
        out_fp = args.out / rel
        out_fp.parent.mkdir(parents=True, exist_ok=True)
        out.write_parquet(out_fp)
    print(f"time features added to {len(files)} label shards")


if __name__ == "__main__":
    main()
