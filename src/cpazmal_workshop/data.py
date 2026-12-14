"""Data access helpers for the CPAZMaL practicals.

The dataset is a single HDF5 file organised as
``data/{group}/{ASC|DSC}/{HH|HV}/{images,masks,timestamps,angles_incidence,...}``.
Images are stored as linear backscatter intensity (float32, ``(H, W, T)``) with
``-999`` as no-data value; masks are int8 (``-127`` outside the polygon, ``0`` no
distortion, ``1`` layover, ``2`` shadow, ``3`` layover + shadow).

Class names follow the paper (Gallet et al., GRSL) -- NOT the Hugging Face card,
which expands several acronyms incorrectly.
"""

from __future__ import annotations

import os
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from affine import Affine

HF_REPO_ID = "musmb/CPAZMaL"
HF_FILENAME = "dataset/CPAZMaL.hdf5"
# Revision of the Hugging Face dataset the practicals were written and tested on.
HF_REVISION = "642e8c0f82ec94016e56b33241677f5b8d4df228"
HDF5_SIZE_BYTES = 1_509_579_244
HDF5_SHA256 = "a3e58d77bf5473f8c409e06ba11c4a956cf2a0dcd7e2108e845d0ede84a9dc94"

NODATA = -999.0

# acronym -> (full name, category, colour)
CLASS_INFO: dict[str, tuple[str, str, str]] = {
    "ABL": ("Ablation zone", "Glacial", "#08519c"),
    "ACC": ("Accumulation zone", "Glacial", "#6baed6"),
    "HAG": ("Hanging glacier", "Glacial", "#756bb1"),
    "ICA": ("Ice apron", "Glacial", "#bcbddc"),
    "FOR": ("Forest", "Natural", "#238b45"),
    "PLA": ("Low vegetation, shrubs", "Natural", "#a1d99b"),
    "ROC": ("Rock, bare soil", "Natural", "#a65628"),
    "LAC": ("Lake", "Natural", "#17becf"),
    "STUDY": ("Study area (unlabelled)", "Study", "#7f7f7f"),
}
CLASS_COLORS = {k: v[2] for k, v in CLASS_INFO.items()}
CLASS_ORDER = ["ABL", "ACC", "HAG", "ICA", "FOR", "PLA", "ROC", "LAC"]
# The five classes with enough polygons for a reliable group-wise evaluation
# (the same subset as scenarios S3/S4 of the paper).
MAIN_CLASSES = ["ABL", "ACC", "FOR", "PLA", "ROC"]

MONT_BLANC_SUMMIT = (45.8326, 6.8652)  # (lat, lon)


def project_root() -> Path:
    """Root of the practical folder (override with ``CPAZMAL_ROOT``)."""
    env = os.environ.get("CPAZMAL_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Folder holding the HDF5 file and the caches (override with ``CPAZMAL_DATA``)."""
    env = os.environ.get("CPAZMAL_DATA")
    return Path(env).expanduser().resolve() if env else project_root() / "data"


def student_notebook_dir() -> Path:
    """Folder of the student notebooks: ``notebooks/student`` (instructor layout) or ``notebooks`` (student repository)."""
    nested = project_root() / "notebooks" / "student"
    return nested if nested.is_dir() else project_root() / "notebooks"


def student_notebook_rel() -> str:
    """Same folder as a POSIX path relative to the project root (for messages and URLs)."""
    return student_notebook_dir().relative_to(project_root()).as_posix()


def cache_dir() -> Path:
    path = data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def export_dir() -> Path:
    path = data_dir() / "export"
    path.mkdir(parents=True, exist_ok=True)
    return path


def hdf5_candidates() -> list[Path]:
    env = os.environ.get("CPAZMAL_HDF5")
    out = [Path(env).expanduser()] if env else []
    d = data_dir()
    out += [
        d / "CPAZMaL.hdf5",
        d / "dataset" / "CPAZMaL.hdf5",
        d / "DATASET" / "CPAZMaL.hdf5",
    ]
    return out


def hdf5_path() -> Path:
    """Locate the dataset file or raise an explicit, actionable error."""
    for cand in hdf5_candidates():
        if cand.is_file():
            return cand
    raise FileNotFoundError(
        "CPAZMaL.hdf5 not found. Looked in:\n  "
        + "\n  ".join(str(c) for c in hdf5_candidates())
        + "\nRun './setup.sh' (Linux/macOS/Git Bash) or '.\\setup.ps1' (Windows) "
        "to download it, or set CPAZMAL_HDF5 to its location."
    )


def open_dataset(path: str | Path | None = None) -> h5py.File:
    """Open the HDF5 file read-only. Remember to close it (or use ``with``)."""
    return h5py.File(path or hdf5_path(), "r")


# --------------------------------------------------------------------------- #
# Inventory
# --------------------------------------------------------------------------- #
def inventory(h5: h5py.File) -> pd.DataFrame:
    """One row per group (polygon): class, location, topography, raster sizes."""
    rows = []
    for name in sorted(h5["data"]):
        grp = h5["data"][name]
        a = grp.attrs
        row = {
            "group": name,
            "class": str(a["class"]),
            "lat": float(a["latitude"]),
            "lon": float(a["longitude"]),
            "elevation_m": float(a["elevation"]),
            "slope_deg": float(a["slope"]),
            "aspect_deg": float(a["orientation"]),
        }
        ref = grp["ASC"]["HH"]["images"].shape
        row["height_px"], row["width_px"] = int(ref[0]), int(ref[1])
        for orbit in ("ASC", "DSC"):
            for pol in ("HH", "HV"):
                n = 0
                if orbit in grp and pol in grp[orbit]:
                    n = int(grp[orbit][pol]["images"].shape[2])
                row[f"n_{orbit}_{pol}"] = n
        rows.append(row)
    return pd.DataFrame(rows)


def describe_hierarchy(h5: h5py.File, group: str) -> dict[str, tuple[int, ...]]:
    """``{'ASC/HH': (H, W, T), ...}`` for one group."""
    out = {}
    for orbit in h5["data"][group]:
        for pol in h5["data"][group][orbit]:
            out[f"{orbit}/{pol}"] = tuple(h5["data"][group][orbit][pol]["images"].shape)
    return out


# --------------------------------------------------------------------------- #
# Reading rasters
# --------------------------------------------------------------------------- #
def read_dates(h5: h5py.File, group: str, orbit: str, pol: str) -> pd.DatetimeIndex:
    raw = h5["data"][group][orbit][pol]["timestamps"][:]
    return pd.to_datetime([t.decode() for t in raw], format="%Y%m%d")


def get_transform(h5: h5py.File, group: str, orbit: str, pol: str) -> Affine:
    """Affine transform (pixel -> lon/lat, EPSG:4326) stored with the images.

    The 9-element ``geo_transform`` attribute is in rasterio ``Affine`` order
    ``(a, b, c, d, e, f)``, i.e. ``x = a*col + b*row + c`` and ``y = d*col + e*row + f``.
    """
    gt = h5["data"][group][orbit][pol].attrs["geo_transform"]
    return Affine(*[float(v) for v in gt[:6]])


def clean_intensity(arr: np.ndarray) -> np.ndarray:
    """Return float32 intensity with no-data and non-physical values set to NaN.

    Besides the exact no-data value (-999), bilinear resampling leaves a thin
    ring of pixels with values in ]-999, 0] along polygon borders. Intensity
    must be strictly positive, so everything ``<= 0`` is invalid.
    """
    arr = np.asarray(arr, dtype=np.float32)
    return np.where(np.isfinite(arr) & (arr > 0), arr, np.nan).astype(np.float32)


def to_db(intensity: np.ndarray) -> np.ndarray:
    """Linear intensity -> decibels (NaN-safe)."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return 10.0 * np.log10(intensity)


def read_stack(
    h5: h5py.File,
    group: str,
    orbit: str,
    pol: str,
    start: str | None = None,
    end: str | None = None,
    step: int = 1,
    clean: bool = True,
    with_masks: bool = False,
) -> dict:
    """Read a (sub-)stack of one group.

    Parameters
    ----------
    start, end : ISO dates (inclusive) to select acquisitions. The HDF5 chunks
        hold one date each, so selecting dates is cheap; selecting a spatial
        stride (``step``) is not (the full date is still decompressed).
    step : spatial sub-sampling factor (use it for huge groups such as ARGTOP).
    clean : replace no-data / non-positive values by NaN.
    """
    node = h5["data"][group][orbit][pol]
    dates = read_dates(h5, group, orbit, pol)
    keep = np.ones(len(dates), dtype=bool)
    if start is not None:
        keep &= dates >= pd.Timestamp(start)
    if end is not None:
        keep &= dates <= pd.Timestamp(end)
    idx = np.flatnonzero(keep)
    if idx.size == 0:
        raise ValueError(
            f"No acquisition between {start} and {end} for {group}/{orbit}/{pol}"
        )
    # h5py needs increasing indices; fancy indexing along the last axis is OK.
    images = node["images"][:, :, idx]
    if step > 1:
        images = images[::step, ::step]
    out = {
        "images": clean_intensity(images) if clean else images,
        "dates": dates[idx],
        "incidence": node["angles_incidence"][:][idx],
        "transform": get_transform(h5, group, orbit, pol) * Affine.scale(step, step),
    }
    if with_masks:
        masks = node["masks"][:, :, idx]
        out["masks"] = masks[::step, ::step] if step > 1 else masks
    return out


def group_timeseries(
    h5: h5py.File, group: str, orbit: str, pol: str, max_mask: int = 0
) -> pd.DataFrame:
    """Spatially averaged backscatter of one polygon for every acquisition.

    The average is taken on the *linear* intensity over valid pixels whose
    distortion mask is ``<= max_mask`` (0 = no layover/shadow), then converted
    to dB: averaging dB values directly would be biased (Jensen's inequality).
    """
    node = h5["data"][group][orbit][pol]
    dates = read_dates(h5, group, orbit, pol)
    images = node["images"]
    masks = node["masks"]
    mean_lin = np.full(len(dates), np.nan)
    n_valid = np.zeros(len(dates), dtype=int)
    for k in range(len(dates)):
        img = clean_intensity(images[:, :, k])
        ok = np.isfinite(img) & (masks[:, :, k] >= 0) & (masks[:, :, k] <= max_mask)
        n_valid[k] = int(ok.sum())
        if n_valid[k] > 0:
            mean_lin[k] = float(img[ok].mean())
    return pd.DataFrame(
        {
            "date": dates,
            "mean_intensity": mean_lin,
            "mean_db": to_db(mean_lin),
            "n_valid": n_valid,
            "group": group,
            "orbit": orbit,
            "pol": pol,
            "incidence": node["angles_incidence"][:],
        }
    )


def all_group_timeseries(
    h5: h5py.File, inv: pd.DataFrame | None = None, use_cache: bool = True
) -> pd.DataFrame:
    """Time series of every labelled polygon, orbit and polarisation (cached on disk).

    Takes 20-60 s the first time. Groups that lack an orbit/polarisation are skipped.
    """
    from tqdm.auto import tqdm

    cache = cache_dir() / "group_timeseries.pkl"
    if use_cache and cache.is_file():
        return pd.read_pickle(cache)
    inv = inventory(h5) if inv is None else inv
    labelled = inv[inv["class"] != "STUDY"]
    parts = []
    for _, row in tqdm(labelled.iterrows(), total=len(labelled), desc="polygons"):
        for orbit in ("ASC", "DSC"):
            for pol in ("HH", "HV"):
                node = h5["data"][row["group"]]
                if orbit in node and pol in node[orbit]:
                    part = group_timeseries(h5, row["group"], orbit, pol)
                    part["class"] = row["class"]
                    parts.append(part)
    table = pd.concat(parts, ignore_index=True)
    if use_cache:
        table.to_pickle(cache)
    return table


def season_of(month: int) -> str:
    """Seasons used in the paper's histograms (Fig. 7)."""
    if month <= 3:
        return "winter (Jan-Mar)"
    if month <= 6:
        return "spring (Apr-Jun)"
    if month <= 9:
        return "summer (Jul-Sep)"
    return "autumn (Oct-Dec)"


# --------------------------------------------------------------------------- #
# Patch dataset for machine learning
# --------------------------------------------------------------------------- #
def build_patch_dataset(
    h5: h5py.File | None = None,
    win: int = 8,
    year: int = 2020,
    orbit: str = "ASC",
    max_mask: int = 1,
    groups: list[str] | None = None,
    use_cache: bool = True,
    verbose: bool = True,
) -> dict:
    """Cut labelled polygons into non-overlapping ``win x win`` dual-pol patches.

    A patch is kept if, for every acquisition of ``year`` where HH and HV are both
    available, all its pixels are inside the polygon, strictly positive and have a
    distortion mask ``<= max_mask`` (default 1: layover tolerated, shadow rejected,
    as in the paper). Groups without dual-pol data in that orbit are skipped.

    Returns a dict with
    ``X`` (N, win, win, T, 2) float32 in dB, last axis = (HH, HV), ``y`` class acronyms,
    ``groups`` polygon names, ``dates`` (T,), ``lon``/``lat`` of patch centres.
    """
    cache = cache_dir() / f"patches_{orbit}_{year}_w{win}_m{max_mask}.npz"
    if use_cache and groups is None and cache.is_file():
        with np.load(cache, allow_pickle=False) as z:
            return {
                "X": z["X"].astype(np.float32),
                "y": z["y"],
                "groups": z["groups"],
                "dates": pd.to_datetime(z["dates"]),
                "lon": z["lon"],
                "lat": z["lat"],
            }

    own = h5 is None
    if own:
        h5 = open_dataset()
    try:
        names = groups or sorted(h5["data"])
        xs, ys, gs, lons, lats = [], [], [], [], []
        dates_ref = None
        for name in names:
            grp = h5["data"][name]
            label = str(grp.attrs["class"])
            if label == "STUDY" or orbit not in grp or "HV" not in grp[orbit]:
                continue
            hh, hv = grp[orbit]["HH"], grp[orbit]["HV"]
            d_hh = read_dates(h5, name, orbit, "HH")
            d_hv = read_dates(h5, name, orbit, "HV")
            common = d_hh.intersection(d_hv)
            common = common[common.year == year]
            if len(common) == 0:
                continue
            i_hh = [d_hh.get_loc(d) for d in common]
            i_hv = [d_hv.get_loc(d) for d in common]
            if dates_ref is None:
                dates_ref = common
            elif not dates_ref.equals(common):
                continue  # keep one common time axis for the whole table
            height = min(hh["images"].shape[0], hv["images"].shape[0])
            width = min(hh["images"].shape[1], hv["images"].shape[1])
            a = clean_intensity(hh["images"][:height, :width, i_hh])
            b = clean_intensity(hv["images"][:height, :width, i_hv])
            m = np.maximum(
                hh["masks"][:height, :width, i_hh], hv["masks"][:height, :width, i_hv]
            )
            ok_px = np.isfinite(a).all(axis=2) & np.isfinite(b).all(axis=2)
            ok_px &= (m >= 0).all(axis=2) & (m <= max_mask).all(axis=2)
            tr = get_transform(h5, name, orbit, "HH")
            for r in range(0, height - win + 1, win):
                for c in range(0, width - win + 1, win):
                    if not ok_px[r : r + win, c : c + win].all():
                        continue
                    pa = to_db(a[r : r + win, c : c + win])
                    pb = to_db(b[r : r + win, c : c + win])
                    xs.append(np.stack([pa, pb], axis=-1))
                    ys.append(label)
                    gs.append(name)
                    lon, lat = tr * (c + win / 2, r + win / 2)
                    lons.append(lon)
                    lats.append(lat)
    finally:
        if own:
            h5.close()

    result = {
        "X": np.asarray(xs, dtype=np.float32),
        "y": np.asarray(ys),
        "groups": np.asarray(gs),
        "dates": dates_ref,
        "lon": np.asarray(lons),
        "lat": np.asarray(lats),
    }
    if verbose:
        print(f"{len(ys)} patches of {win}x{win} px, {len(dates_ref)} dual-pol dates")
    if use_cache and groups is None:
        # Store dB values as float16 (~0.03 dB precision) to keep the cache small, and
        # return the same rounded values so first and later calls are identical.
        result["X"] = result["X"].astype(np.float16).astype(np.float32)
        np.savez_compressed(
            cache,
            X=result["X"].astype(np.float16),
            y=result["y"],
            groups=result["groups"],
            dates=result["dates"].values.astype("datetime64[ns]"),
            lon=result["lon"],
            lat=result["lat"],
        )
    return result
