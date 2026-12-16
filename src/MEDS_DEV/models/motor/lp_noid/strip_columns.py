"""A copy of a MEDS dataset with only the MEDS core columns (motor/lp_noid, study only).

Keeps subject_id, time, code, numeric_value and text_value in every data shard, and the metadata as is. MOTOR's
tokenizer turns every other event column (INSPIRE: hadm_id, operation_id) into value tokens; this removes them.

    python strip_columns.py <meds_dir> <out_dir>
"""

import shutil
import sys
from pathlib import Path

import polars as pl

KEEP = ["subject_id", "time", "code", "numeric_value", "text_value"]


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src / "metadata", dst / "metadata")
    files = sorted((src / "data").rglob("*.parquet"))
    dropped = set()
    for fp in files:
        names = pl.read_parquet_schema(fp).names()
        dropped |= set(names) - set(KEEP)
        out = dst / fp.relative_to(src)
        out.parent.mkdir(parents=True, exist_ok=True)
        pl.scan_parquet(fp).select([c for c in KEEP if c in names]).sink_parquet(out)
    print(f"{len(files)} shards copied; columns dropped: {sorted(dropped)}")


if __name__ == "__main__":
    main()
