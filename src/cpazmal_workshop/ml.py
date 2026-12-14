"""Machine-learning helpers: group-aware splits, balancing, calibration metrics."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pandas as pd


def class_group_table(y: np.ndarray, groups: np.ndarray) -> pd.DataFrame:
    """Number of patches and of distinct polygons per class."""
    df = pd.DataFrame({"y": y, "g": groups})
    return df.groupby("y").agg(patches=("g", "size"), polygons=("g", "nunique"))


def polygon_split(
    y, groups, test_frac: float = 0.25, seed: int = 0, min_train: int = 2
):
    """Hold out whole polygons for the final test, class by class.

    For every class, ``round(test_frac * n_polygons)`` polygons (at least one, and
    always leaving ``min_train`` polygons for training) are drawn at random and ALL
    their patches go to the test set. Returns ``(train_idx, test_idx)``.
    """
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    groups = np.asarray(groups)
    test_polygons = []
    for cls in np.unique(y):
        polygons = np.unique(groups[y == cls])
        k = max(1, round(test_frac * len(polygons)))
        k = max(1, min(k, len(polygons) - min_train))
        test_polygons += list(rng.choice(polygons, size=k, replace=False))
    is_test = np.isin(groups, test_polygons)
    return np.flatnonzero(~is_test), np.flatnonzero(is_test)


def assert_class_presence(
    y, train_idx, test_idx, groups, min_polygons: int = 1
) -> None:
    """Fail loudly if a class is missing (or has no polygon) in train or test."""
    for name, idx in (("train", train_idx), ("test", test_idx)):
        present = pd.DataFrame({"y": np.asarray(y)[idx], "g": np.asarray(groups)[idx]})
        counts = present.groupby("y")["g"].nunique()
        missing = sorted(set(np.unique(y)) - set(counts.index))
        weak = counts[counts < min_polygons].index.tolist()
        if missing or weak:
            raise AssertionError(
                f"{name}: classes missing {missing}, too few polygons {weak}"
            )
    shared = set(np.asarray(groups)[train_idx]) & set(np.asarray(groups)[test_idx])
    if shared:
        raise AssertionError(
            f"Polygons present in both train and test: {sorted(shared)}"
        )


def cap_per_class(y, max_per_class: int, seed: int = 0) -> np.ndarray:
    """Indices of a random subset with at most ``max_per_class`` samples per class."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    keep = []
    for cls in np.unique(y):
        idx = np.flatnonzero(y == cls)
        if len(idx) > max_per_class:
            idx = rng.choice(idx, size=max_per_class, replace=False)
        keep.append(idx)
    return np.sort(np.concatenate(keep))


def expected_calibration_error(y_true_idx, proba, n_bins: int = 10) -> float:
    """Top-label ECE: weighted gap between confidence and accuracy over bins."""
    conf = proba.max(axis=1)
    pred = proba.argmax(axis=1)
    correct = (pred == y_true_idx).astype(float)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for lo, hi in pairwise(edges):
        sel = (conf > lo) & (conf <= hi)
        if sel.any():
            ece += sel.mean() * abs(correct[sel].mean() - conf[sel].mean())
    return float(ece)


def multiclass_brier(y_true_idx, proba) -> float:
    """Multi-class Brier score (mean over samples of the squared error summed over classes)."""
    onehot = np.eye(proba.shape[1])[np.asarray(y_true_idx)]
    return float(np.mean(np.sum((proba - onehot) ** 2, axis=1)))
