"""A copy of a MEDS dataset with parts removed, for the motor/ft_ablate_* study variants (study only).

Keeps the MEDS core columns (subject_id, time, code, numeric_value, text_value) plus the --keep-columns ones. Options:
  --keep-columns X,Y    also keep these non-core columns (e.g. hadm_id,operation_id)
  --drop-untimed-codes X  drop the untimed (static) rows of these codes
  --drop-prefixes A,B   drop events whose code's first "/"-separated segment is one of A, B
  --drop-values         set numeric_value and text_value to null (codes and times only)
  --day-times           floor every event time to its day (00:00), removing time-of-day and within-day order

    python ablate_data.py <meds_dir> <out_dir> [options]
"""

import argparse
import shutil
from pathlib import Path

import polars as pl

KEEP = ["subject_id", "time", "code", "numeric_value", "text_value"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("src", type=Path)
    p.add_argument("dst", type=Path)
    p.add_argument("--drop-prefixes", default="")
    p.add_argument("--drop-values", action="store_true")
    p.add_argument("--day-times", action="store_true")
    p.add_argument("--keep-columns", default="")
    p.add_argument("--drop-untimed-codes", default="", help="drop the untimed (static) rows of these codes, e.g. VITALDB_CASE_ID")
    a = p.parse_args()
    prefixes = [x for x in a.drop_prefixes.split(",") if x]
    keep = KEEP + [x for x in a.keep_columns.split(",") if x]
    if a.dst.exists():
        shutil.rmtree(a.dst)
    shutil.copytree(a.src / "metadata", a.dst / "metadata")
    files = sorted((a.src / "data").rglob("*.parquet"))
    kept = dropped = 0
    for fp in files:
        names = pl.read_parquet_schema(fp).names()
        missing = [c for c in keep[len(KEEP):] if c not in names]
        if missing:
            raise SystemExit(f"{fp}: no column(s) {missing}")
        lf = pl.scan_parquet(fp).select([c for c in keep if c in names])
        if "numeric_value" not in names:
            lf = lf.with_columns(pl.lit(None, dtype=pl.Float32).alias("numeric_value"))
        if "text_value" not in names:
            lf = lf.with_columns(pl.lit(None, dtype=pl.String).alias("text_value"))
        n0 = pl.scan_parquet(fp).select(pl.len()).collect().item()
        if prefixes:
            lf = lf.filter(~pl.col("code").str.split("/").list.first().is_in(prefixes))
        untimed = [x for x in a.drop_untimed_codes.split(",") if x]
        if untimed:
            lf = lf.filter(~(pl.col("time").is_null() & pl.col("code").is_in(untimed)))
        if a.drop_values:
            lf = lf.with_columns(
                pl.lit(None, dtype=pl.Float32).alias("numeric_value"), pl.lit(None, dtype=pl.String).alias("text_value")
            )
        if a.day_times:
            lf = lf.with_columns(pl.col("time").dt.truncate("1d"))
        df = lf.select(keep).sort("subject_id", "time", maintain_order=True).collect()
        kept += df.height
        dropped += n0 - df.height
        out = a.dst / fp.relative_to(a.src)
        out.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(out)
    print(f"{len(files)} shards; events kept {kept}, dropped {dropped}; prefixes {prefixes}, "
          f"drop_values {a.drop_values}, day_times {a.day_times}, kept {keep}")


if __name__ == "__main__":
    main()
