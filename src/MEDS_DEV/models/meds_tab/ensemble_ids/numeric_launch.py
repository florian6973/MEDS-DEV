"""meds-tab-model (MEDS-Tab 0.7.4) with numeric columns of the label files appended to every row (study only).

``MEDS_TAB_EXTRA_COLUMNS`` (comma-separated) names label-file columns appended, in order, as static columns (slot
-1: every tree may use them), as ../../meds_tab/pooled_cancer_typed/typed_launch.py appends its one-hot types. Row i of
a shard's matrix is row i of its label file (tabularization keeps label-file order). Needs
``data_loading_params.cache_matrices=False``.

Usage: python numeric_launch.py <meds-tab-model arguments>
"""

import os
from pathlib import Path

import numpy as np
import polars as pl
import scipy.sparse as sp

from MEDS_tabular_automl import medsboost_model
from MEDS_tabular_automl.scripts import launch_model
from MEDS_tabular_automl.tabular_dataset import TabularDataset

COLUMNS = [c for c in os.environ["MEDS_TAB_EXTRA_COLUMNS"].split(",") if c]

_get_shard_by_index = TabularDataset._get_shard_by_index
_column_slots = medsboost_model.column_slots


def get_shard_by_index(self, idx):
    X, y = _get_shard_by_index(self, idx)
    label_fp = (Path(self.cfg.path.input_label_dir) / self.split / self._data_shards[idx]).with_suffix(".parquet")
    extra = pl.read_parquet(label_fp, columns=COLUMNS).fill_null(0.0).to_numpy().astype(X.dtype)
    if extra.shape[0] != X.shape[0]:
        raise ValueError(f"{label_fp}: {extra.shape[0]} label rows but {X.shape[0]} matrix rows")
    return sp.hstack([X, sp.csc_matrix(extra)], format="csc"), y


def column_slots(it):
    return np.concatenate([_column_slots(it), np.full(len(COLUMNS), -1, dtype=np.int32)])


def get_data_from_matrix_cache(self):
    raise RuntimeError("numeric_launch needs data_loading_params.cache_matrices=False")


TabularDataset._get_shard_by_index = get_shard_by_index
TabularDataset._get_data_from_matrix_cache = get_data_from_matrix_cache
medsboost_model.column_slots = column_slots

if __name__ == "__main__":
    launch_model.main()
