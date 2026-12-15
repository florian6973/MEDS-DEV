"""Labels of every pooled cohort on every shard, with ACES, several calls at a time.

One ``aces-cli`` call per (cohort, shard), with the cohort task's own criteria file and the dataset's predicates, as
``meds-dev-task`` extracts a task's labels; the output of shard ``<split>/<n>`` of cohort ``c`` is
``<out>/<c>/<split>/<n>.parquet``. Any failed call fails the step (after the others finish).
"""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data-dir", type=Path, required=True)
    p.add_argument("--task-dir", type=Path, required=True)
    p.add_argument("--predicates", type=Path, required=True)
    p.add_argument("--cohorts-file", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=8)
    args = p.parse_args()

    cohorts = [line.strip() for line in args.cohorts_file.read_text().splitlines() if line.strip()]
    shards = sorted(str(fp.relative_to(args.data_dir).with_suffix("")) for fp in args.data_dir.rglob("*.parquet"))
    if not shards:
        raise SystemExit(f"No shards under {args.data_dir}")
    for c in cohorts:
        if not (args.task_dir / f"{c}.yaml").is_file():
            raise SystemExit(f"No task criteria for cohort {c} in {args.task_dir}")

    def run(job):
        cohort, shard = job
        out_fp = args.out / cohort / f"{shard}.parquet"
        if out_fp.is_file():
            return 0
        cmd = [
            "aces-cli",
            f"cohort_name={cohort}",
            "data=sharded",
            "data.standard=meds",
            f"data.root={args.data_dir}",
            f"data.shard={shard}",
            f"config_path={args.task_dir / cohort}.yaml",
            f"predicates_path={args.predicates}",
            f"output_filepath={out_fp}",
            f"log_dir={args.out / '.logs' / cohort / shard}",
        ]
        r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        if r.returncode != 0:
            print(f"aces-cli failed for {cohort} {shard} (exit {r.returncode})", flush=True)
            print(r.stderr[-2000:], flush=True)
        return r.returncode

    jobs = [(c, s) for c in cohorts for s in shards]
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        codes = list(pool.map(run, jobs))
    failed = sum(1 for c in codes if c != 0)
    print(f"aces: {len(jobs) - failed} of {len(jobs)} (cohort, shard) extractions done", flush=True)
    if failed:
        raise SystemExit(f"{failed} ACES extractions failed")


if __name__ == "__main__":
    main()
