"""Reference implementations of the pipeline-critical exercises.

The student notebooks mention them in commented "stuck?" lines, so that a participant blocked
on one exercise can load a working version and keep going with the following sections.
"""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pandas as pd

from .data import to_db

RANDOM_STATE = 0


def class_timeseries(ts: pd.DataFrame) -> pd.DataFrame:
    """Part 1, exercise 5.1: class mean in linear intensity, then dB."""
    out = ts.groupby(["class", "orbit", "pol", "date"], as_index=False)[
        "mean_intensity"
    ].mean()
    out["db"] = to_db(out["mean_intensity"])
    return out


def make_features(X: np.ndarray, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Part 2, exercise 2: (N, 8, 8, T, 2) dB patches -> 2*T + 12 + 2 features."""
    lin = 10 ** (X / 10)
    hh_t = to_db(lin[..., 0].mean(axis=(1, 2)))
    hv_t = to_db(lin[..., 1].mean(axis=(1, 2)))
    xpr_t = hv_t - hh_t
    feats = {}
    for t, d in enumerate(dates):
        feats[f"HH_{d:%m%d}"] = hh_t[:, t]
    for t, d in enumerate(dates):
        feats[f"HV_{d:%m%d}"] = hv_t[:, t]
    for name, series in (("HH", hh_t), ("HV", hv_t), ("XPR", xpr_t)):
        feats[f"{name}_mean"] = series.mean(axis=1)
        feats[f"{name}_std"] = series.std(axis=1)
        feats[f"{name}_min"] = series.min(axis=1)
        feats[f"{name}_max"] = series.max(axis=1)
    feats["HH_texture"] = X[..., 0].std(axis=(1, 2)).mean(axis=1)
    feats["HV_texture"] = X[..., 1].std(axis=(1, 2)).mean(axis=1)
    return pd.DataFrame(feats)


def model_zoo(random_state: int = RANDOM_STATE) -> dict:
    """Part 2, exercise 4.1: the seven models of the comparison."""
    from sklearn.dummy import DummyClassifier
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import GaussianNB
    from sklearn.neighbors import KNeighborsClassifier
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC

    forest = dict(
        n_estimators=200,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        n_jobs=-1,
        random_state=random_state,
    )
    return {
        "Dummy (prior)": DummyClassifier(strategy="prior"),
        "Gaussian NB": GaussianNB(),
        "Logistic regression": make_pipeline(
            StandardScaler(), LogisticRegression(max_iter=500)
        ),
        "kNN (k=15)": make_pipeline(
            StandardScaler(), KNeighborsClassifier(n_neighbors=15)
        ),
        "SVM (RBF)": make_pipeline(
            StandardScaler(), SVC(kernel="rbf", C=1.0, gamma="scale")
        ),
        "Random forest": RandomForestClassifier(**forest),
        "Extra trees": ExtraTreesClassifier(**forest),
    }


def reliability_table(y_idx, proba, n_bins: int = 10) -> pd.DataFrame:
    """Part 2, exercise 6.1: top-label reliability diagram data."""
    conf = proba.max(axis=1)
    correct = proba.argmax(axis=1) == y_idx
    edges = np.linspace(0, 1, n_bins + 1)
    rows = []
    for lo, hi in pairwise(edges):
        sel = (conf > lo) & (conf <= hi)
        if sel.any():
            rows.append(
                {
                    "confidence": conf[sel].mean(),
                    "accuracy": correct[sel].mean(),
                    "count": int(sel.sum()),
                }
            )
    return pd.DataFrame(rows)


def permutation(model, X_test, y_test, random_state: int = RANDOM_STATE):
    """Part 2, exercise 7.1: permutation importance on the held-out polygons."""
    from sklearn.inspection import permutation_importance

    return permutation_importance(
        model,
        X_test,
        y_test,
        scoring="balanced_accuracy",
        n_repeats=5,
        random_state=random_state,
        n_jobs=-1,
    )


def grid_search(forest, Xc, yc, gc, inner_cv):
    """Part 2, exercise 4.2: grouped grid search of the random forest."""
    from sklearn.model_selection import GridSearchCV

    param_grid = {"min_samples_leaf": [1, 5, 20], "max_features": ["sqrt", 0.3]}
    search = GridSearchCV(forest, param_grid, cv=inner_cv, scoring="balanced_accuracy")
    return search.fit(Xc, yc, groups=gc)
