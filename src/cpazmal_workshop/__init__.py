"""Helpers for the CPAZMaL winter-school practicals."""

from . import data, ml, plots, reference
from .data import (
    CLASS_COLORS,
    CLASS_INFO,
    CLASS_ORDER,
    MAIN_CLASSES,
    build_patch_dataset,
    clean_intensity,
    describe_hierarchy,
    group_timeseries,
    hdf5_path,
    inventory,
    open_dataset,
    read_stack,
    season_of,
    to_db,
)

__all__ = [
    "CLASS_COLORS",
    "CLASS_INFO",
    "CLASS_ORDER",
    "MAIN_CLASSES",
    "build_patch_dataset",
    "clean_intensity",
    "data",
    "describe_hierarchy",
    "group_timeseries",
    "hdf5_path",
    "inventory",
    "ml",
    "open_dataset",
    "plots",
    "read_stack",
    "reference",
    "season_of",
    "to_db",
]
