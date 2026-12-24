"""Diagnostic (not a benchmark model): why EveryQuery 0.1.4's preprocessing aborts on a dataset.

Prints only aggregate facts (counts, extremes, dtypes, stage names), never rows. Runs EveryQuery's real
preprocess_data in a child process, then reports which MEDS-Transforms stage was running when it died.
The summary is printed last, so it falls in the job's log tail.
"""

import os
import subprocess
import sys
import time
from pathlib import Path

import polars as pl

meds_dir, predicates, step_dir, config = map(Path, sys.argv[1:5])
out = []


def say(line):
    out.append(line)
    print(line, flush=True)


# A. Aggregates over the raw MEDS data, one shard at a time (a subject's events are within one shard).
t0 = time.time()
schemas, agg = set(), dict(rows=0, subjects=0, shards=0, null_time=0, null_code=0, nul_codes=0, nonfinite=0)
ext = dict(min_year=None, max_year=None, max_rows_subject=0, max_rows_shard=0, max_rows_one_time=0, max_code_len=0,
           max_abs_value=0.0, unsorted_subjects=0)
for f in sorted((meds_dir / "data").rglob("*.parquet")):
    lf = pl.scan_parquet(f)
    schemas.add(str(sorted(lf.collect_schema().items())))
    a = lf.select(
        pl.len().alias("n"), pl.col("subject_id").n_unique().alias("s"),
        pl.col("time").is_null().sum().alias("nt"), pl.col("code").is_null().sum().alias("nc"),
        pl.col("code").str.contains("\x00", literal=True).sum().alias("nul"),
        pl.col("code").str.len_bytes().max().alias("cl"),
        pl.col("time").dt.year().min().alias("y0"), pl.col("time").dt.year().max().alias("y1"),
        (~pl.col("numeric_value").cast(pl.Float64).is_finite() & pl.col("numeric_value").is_not_null()).sum().alias("nf"),
        pl.col("numeric_value").cast(pl.Float64).abs().filter(pl.col("numeric_value").cast(pl.Float64).is_finite()).max().alias("mv"),
    ).collect(engine="streaming").row(0, named=True)
    per_subject = lf.group_by("subject_id").agg(
        pl.len().alias("n"),
        (pl.col("time").drop_nulls().diff().dt.total_microseconds() < 0).any().alias("unsorted"),
    ).select(pl.col("n").max(), pl.col("unsorted").sum()).collect(engine="streaming").row(0)
    per_time = lf.group_by("subject_id", "time").len().select(pl.col("len").max()).collect(engine="streaming").item()
    agg["rows"] += a["n"]; agg["subjects"] += a["s"]; agg["shards"] += 1
    agg["null_time"] += a["nt"]; agg["null_code"] += a["nc"]; agg["nul_codes"] += a["nul"] or 0; agg["nonfinite"] += a["nf"] or 0
    for k, v, fn in (("min_year", a["y0"], min), ("max_year", a["y1"], max)):
        if v is not None:
            ext[k] = v if ext[k] is None else fn(ext[k], v)
    ext["max_rows_shard"] = max(ext["max_rows_shard"], a["n"])
    ext["max_rows_subject"] = max(ext["max_rows_subject"], per_subject[0] or 0)
    ext["unsorted_subjects"] += per_subject[1] or 0
    ext["max_rows_one_time"] = max(ext["max_rows_one_time"], per_time or 0)
    ext["max_code_len"] = max(ext["max_code_len"], a["cl"] or 0)
    ext["max_abs_value"] = max(ext["max_abs_value"], a["mv"] or 0.0)
n_codes = pl.scan_parquet(sorted((meds_dir / "data").rglob("*.parquet"))).select(pl.col("code").n_unique()).collect(engine="streaming").item()
birth = pl.scan_parquet(sorted((meds_dir / "data").rglob("*.parquet"))).filter(pl.col("code") == "MEDS_BIRTH").select(pl.len()).collect(engine="streaming").item()
summary_a = [
    f"[diag] polars {pl.__version__}; data scan {time.time() - t0:.0f}s; distinct schemas {len(schemas)}: {sorted(schemas)[0][:300]}",
    f"[diag] totals {agg}; distinct codes {n_codes}; MEDS_BIRTH rows {birth}",
    f"[diag] extremes {ext}",
]

# B. EveryQuery's own preprocess_data, as MEDS-DEV runs it (child process; its abort does not kill us).
env = dict(os.environ, RUST_BACKTRACE="1", POLARS_VERBOSE="0")
t1 = time.time()
cmd = ["everyquery", "preprocess_data", "--profile", "zero_shot_direct", f"external_meds_dir={meds_dir}",
       f"external_predicates_file={predicates}", f"output_data_dir={step_dir}/data", f"config_file={config}"]
log = step_dir / "eq_preprocess.log"
step_dir.mkdir(parents=True, exist_ok=True)
with open(log, "w") as fh:
    rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env).returncode
summary_b = [f"[diag] everyquery preprocess_data rc={rc} after {time.time() - t1:.0f}s"]

# Which stage directories exist (names and shard counts only), and the stage lines of every Hydra log.
for inter in sorted(step_dir.rglob("intermediate")):
    if inter.is_dir():
        stages = [(d.name, sum(1 for _ in d.rglob("*.parquet"))) for d in sorted(inter.iterdir(), key=lambda p: p.stat().st_mtime) if d.is_dir()]
        summary_b.append(f"[diag] stage dirs by mtime (name, parquet files): {stages}")
stage_lines = []
for lg in sorted(step_dir.rglob("*.log"), key=lambda p: p.stat().st_mtime):
    for line in lg.read_text(errors="replace").splitlines():
        if "Running stage" in line:
            stage_lines.append(line.split("] - ")[-1][:200])
summary_b.append(f"[diag] last stage log lines: {stage_lines[-6:]}")
frames = [l.strip()[:200] for l in log.read_text(errors="replace").splitlines()
          if any(k in l for k in ("memory allocation", "panicked", "Error", "at /", "polars", "File \"")) and "INFO" not in l]
summary_b.append(f"[diag] child error/frame lines (last 12): {frames[-12:]}")

print("=" * 30 + " DIAGNOSTIC SUMMARY " + "=" * 30, flush=True)
for line in summary_a + summary_b[:1]:
    print(line[:300], flush=True)
# One short line per item: the log reader truncates long lines.
child = log.read_text(errors="replace").splitlines()
for l in [l for l in child if "Running stage" in l or "stage" in l.lower() and "Running" in l][-6:]:
    print("[diag] stage:", l.split(" - ")[-1][-150:], flush=True)
for l in frames[-14:]:
    print("[diag] frame:", l[-180:], flush=True)
sys.exit(1)  # stop here: this is not a model
