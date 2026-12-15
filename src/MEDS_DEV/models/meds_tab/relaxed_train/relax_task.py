"""Relaxed criteria of a new-diagnosis task, for meds_tab/relaxed_train (study only).

Drops the two exclusions that make a diagnosis "new": the input window's ``<label>_history: (None, 0)`` and the gap
window's ``<label>: (None, 0)``. Everything else (trigger, death exclusion, target window, demographics) is kept, so the
relaxed cohort contains every row of the task plus the patients who already had the outcome, whose label is a later
record of the same code family: the supervision MOTOR's time-to-event pretraining gets for every code it targets.
"""

import sys
from pathlib import Path

import yaml


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    cfg = yaml.safe_load(src.read_text())
    windows = cfg["windows"]
    label = windows["target"]["label"]
    dropped = []
    for window, key in (("input", f"{label}_history"), ("gap", label)):
        has = (windows.get(window) or {}).get("has") or {}
        if key in has:
            del has[key]
            dropped.append(f"{window}.{key}")
    if len(dropped) != 2:
        raise SystemExit(f"{src}: expected input.{label}_history and gap.{label} exclusions, dropped {dropped}")
    for window in ("input", "gap"):
        if windows.get(window, {}).get("has") == {}:
            del windows[window]["has"]
    dst.write_text(yaml.safe_dump(cfg, sort_keys=False))
    print(f"relaxed {src.stem}: dropped {dropped}")


if __name__ == "__main__":
    main()
