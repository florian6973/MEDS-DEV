"""Per-label identifier features for meds_tab/ensemble_ids (study only).

For each label shard ``<split>/<shard>.parquet`` of ``--labels``, reads the same data shard and adds, from the
subject's own events at or before the prediction time, the largest value of each identifier column (``hadm_id``,
``operation_id`` in INSPIRE) and the value on the subject's latest such event. MOTOR's tokenizer bins every numeric
event property into value tokens, so it sees these columns; meds-tab does not. Each value is stored plus one (0 =
missing). Rows keep their order.
"""

import argparse
from pathlib import Path

import polars as pl

ID_COLUMNS = ["hadm_id", "operation_id"]


def feature_names():
    return [f"id_{c}_{kind}" for c in ID_COLUMNS for kind in ("max", "last")]


def features(labels: pl.DataFrame, data_fp: Path) -> pl.DataFrame:
    schema = pl.read_parquet_schema(data_fp)
    present = [c for c in ID_COLUMNS if c in schema]
    out = labels.with_columns(pl.col("subject_id").cast(pl.Int64), pl.col("prediction_time").cast(pl.Datetime("us")))
    keys = out.select("subject_id", "prediction_time").unique().sort("subject_id", "prediction_time")
    for c in ID_COLUMNS:
        if c not in present:
            out = out.with_columns(pl.lit(0.0).alias(f"id_{c}_max"), pl.lit(0.0).alias(f"id_{c}_last"))
            continue
        ev = (
            pl.scan_parquet(data_fp)
            .select("subject_id", "time", pl.col(c).cast(pl.Float64, strict=False).alias("v"))
            .filter(
                pl.col("subject_id").is_in(keys["subject_id"].unique().implode())
                & pl.col("time").is_not_null()
                & pl.col("v").is_not_null()
            )
            .with_columns(pl.col("subject_id").cast(pl.Int64), pl.col("time").cast(pl.Datetime("us")))
            .sort("subject_id", "time")
            .with_columns(pl.col("v").cum_max().over("subject_id").alias("vmax"))
            .group_by("subject_id", "time", maintain_order=True)
            .agg(pl.col("v").last().alias("vlast"), pl.col("vmax").last())
            .collect()
        )
        joined = keys.join_asof(
            ev.rename({"time": "prediction_time"}), on="prediction_time", by="subject_id", strategy="backward"
        ).select(
            "subject_id",
            "prediction_time",
            (pl.col("vmax") + 1).fill_null(0.0).alias(f"id_{c}_max"),
            (pl.col("vlast") + 1).fill_null(0.0).alias(f"id_{c}_last"),
        )
        out = out.join(joined, on=["subject_id", "prediction_time"], how="left", maintain_order="left")
    return out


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
        labels = pl.read_parquet(fp)
        out = features(labels, args.data_dir / rel)
        if out.height != labels.height:
            raise SystemExit(f"{fp}: {labels.height} rows became {out.height}")
        (args.out / rel).parent.mkdir(parents=True, exist_ok=True)
        out.write_parquet(args.out / rel)
    print(f"identifier features added to {len(files)} label shards")


if __name__ == "__main__":
    main()
