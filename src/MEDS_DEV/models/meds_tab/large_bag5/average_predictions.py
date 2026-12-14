"""Averages the predicted probabilities of several models' predictions files over the same label rows.

Usage: python average_predictions.py OUTPUT INPUT [INPUT ...]
"""

import sys

import polars as pl

KEYS = ["subject_id", "prediction_time"]


def main(output: str, inputs: list[str]):
    frames = [pl.read_parquet(path) for path in inputs]
    base = frames[0]
    for path, frame in zip(inputs[1:], frames[1:], strict=True):
        if not frame.select(KEYS).equals(base.select(KEYS)):
            raise ValueError(f"{path} does not hold the same label rows, in the same order, as {inputs[0]}.")
    probability = sum(frame["predicted_boolean_probability"] for frame in frames) / len(frames)
    base.with_columns(
        predicted_boolean_probability=probability, predicted_boolean_value=probability > 0.5
    ).write_parquet(output)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
