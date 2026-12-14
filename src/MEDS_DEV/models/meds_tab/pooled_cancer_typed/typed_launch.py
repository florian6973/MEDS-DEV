"""meds-tab-model (MEDS-Tab 0.7.4) with one-hot columns of the label files' ``cancer_type`` appended to every row.

Study only (meds_tab/pooled_cancer_typed). Each label file's rows are tabularized in file order, duplicates
included, so row i of a shard's matrix is row i of its label file: the type of each row is read from there and
appended as ``MEDS_TAB_POOL_TYPES`` static columns (slot -1, so every tree may use them). Every split goes through
``TabularDataset._get_shard_by_index`` with ``stream_binned`` (medsboost's default) and
``data_loading_params.cache_matrices=False``, which the model step sets.

Usage: python typed_launch.py <meds-tab-model arguments>
"""

import os

import numpy as np
import polars as pl
import scipy.sparse as sp

from MEDS_tabular_automl import medsboost_model
from MEDS_tabular_automl.scripts import launch_model
from MEDS_tabular_automl.tabular_dataset import TabularDataset

TYPE_COL = "cancer_type"
N_TYPES = int(os.environ["MEDS_TAB_POOL_TYPES"])

_get_shard_by_index = TabularDataset._get_shard_by_index
_column_slots = medsboost_model.column_slots


def get_shard_by_index(self, idx):
    X, y = _get_shard_by_index(self, idx)
    from pathlib import Path

    label_fp = (Path(self.cfg.path.input_label_dir) / self.split / self._data_shards[idx]).with_suffix(
        ".parquet"
    )
    types = pl.read_parquet(label_fp, columns=[TYPE_COL])[TYPE_COL].to_numpy().astype(np.int64)
    if len(types) != X.shape[0]:
        raise ValueError(f"{label_fp}: {len(types)} label rows but {X.shape[0]} matrix rows")
    if len(types) and (types.min() < 0 or types.max() >= N_TYPES):
        raise ValueError(f"{label_fp}: {TYPE_COL} outside [0, {N_TYPES})")
    onehot = sp.csc_matrix(
        (np.ones(len(types), dtype=X.dtype), (np.arange(len(types)), types)), shape=(len(types), N_TYPES)
    )
    return sp.hstack([X, onehot], format="csc"), y


def column_slots(it):
    return np.concatenate([_column_slots(it), np.full(N_TYPES, -1, dtype=np.int32)])


def get_data_from_matrix_cache(self):
    raise RuntimeError("typed_launch needs data_loading_params.cache_matrices=False")


TabularDataset._get_shard_by_index = get_shard_by_index
TabularDataset._get_data_from_matrix_cache = get_data_from_matrix_cache
medsboost_model.column_slots = column_slots

if __name__ == "__main__":
    launch_model.main()
