"""Install helper and self-test battery for the CPAZMaL practicals.

Usage (normally called by ``setup.sh`` / ``setup.ps1``)::

    uv run cpazmal-setup all            # download data + build caches + run the checks
    uv run cpazmal-setup download       # dataset only
    uv run cpazmal-setup check          # checks only
    uv run cpazmal-setup check --full   # also execute the solution notebooks (a few minutes)

The checks are independent: each prints PASS / FAIL / SKIP with a short explanation and the
exit status is non-zero if any check failed.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import os
import platform
import shutil
import sys
import tempfile
import time
import traceback
from importlib import metadata
from pathlib import Path

from . import data as cwdata

MIN_VERSIONS = {
    "numpy": "1.26",
    "pandas": "2.1",
    "scipy": "1.11",
    "h5py": "3.10",
    "rasterio": "1.3.9",
    "matplotlib": "3.8",
    "plotly": "5.24",
    "scikit-learn": "1.4",
    "huggingface_hub": "0.24",
    "jupyterlab": "4.0",
    "ipykernel": "6.29",
    "nbformat": "5.9",
    "nbclient": "0.10",
}
MIN_FREE_GB = 4.0

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"


# --------------------------------------------------------------------------- #
# Dataset download
# --------------------------------------------------------------------------- #
def _sha256(path: Path, chunk: int = 1 << 24) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def _dataset_ok(path: Path, verify_hash: bool = False) -> tuple[bool, str]:
    size = path.stat().st_size
    if size != cwdata.HDF5_SIZE_BYTES:
        return False, f"size {size} bytes, expected {cwdata.HDF5_SIZE_BYTES}"
    if verify_hash:
        got = _sha256(path)
        if got != cwdata.HDF5_SHA256:
            return (
                False,
                f"sha256 mismatch ({got[:12]}... instead of {cwdata.HDF5_SHA256[:12]}...)",
            )
        return True, "size and sha256 match"
    return True, "size matches"


def free_gb(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9


def ensure_dataset(
    source: Path | None = None, verify_hash: bool = False, retries: int = 3
) -> Path:
    """Make sure the HDF5 file is available and intact, downloading it if needed.

    ``source`` may be a file or a folder (e.g. a USB stick) containing ``CPAZMaL.hdf5``;
    it is copied instead of downloaded, which is the way to go when the venue's network is slow.
    """
    try:
        existing = cwdata.hdf5_path()
    except FileNotFoundError:
        existing = None
    if existing is not None:
        ok, why = _dataset_ok(existing, verify_hash)
        if ok:
            print(f"dataset already present: {existing} ({why})")
            return existing
        print(f"existing file is not usable ({why}); fetching it again")
        existing.unlink()

    target_dir = cwdata.data_dir()
    if free_gb(target_dir) < MIN_FREE_GB:
        raise RuntimeError(f"Less than {MIN_FREE_GB} GB free in {target_dir}")

    if source is not None:
        src = source / "CPAZMaL.hdf5" if source.is_dir() else source
        if not src.is_file():
            alt = source / "dataset" / "CPAZMaL.hdf5"
            if source.is_dir() and alt.is_file():
                src = alt
            else:
                raise FileNotFoundError(f"No CPAZMaL.hdf5 found at {source}")
        dest = target_dir / "CPAZMaL.hdf5"
        print(f"copying {src} -> {dest} ...")
        shutil.copyfile(src, dest)
        ok, why = _dataset_ok(dest, verify_hash)
        if not ok:
            raise RuntimeError(f"Copied file is not valid: {why}")
        return dest

    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    from huggingface_hub import hf_hub_download

    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            print(
                f"downloading {cwdata.HF_REPO_ID}/{cwdata.HF_FILENAME} (1.5 GB), attempt {attempt}/{retries} ..."
            )
            path = Path(
                hf_hub_download(
                    repo_id=cwdata.HF_REPO_ID,
                    repo_type="dataset",
                    filename=cwdata.HF_FILENAME,
                    revision=cwdata.HF_REVISION,
                    local_dir=str(target_dir),
                )
            )
            ok, why = _dataset_ok(path, verify_hash)
            if not ok:
                raise RuntimeError(f"downloaded file is not valid: {why}")
            print(f"dataset ready: {path}")
            return path
        except (
            Exception
        ) as exc:  # network errors vary widely; retry resumes the transfer
            last_error = exc
            print(f"  failed: {exc}")
            time.sleep(3)
    raise RuntimeError(
        "Download failed. Check your connection, or copy the file from a USB stick with\n"
        "  uv run cpazmal-setup download --from /path/to/CPAZMaL.hdf5"
    ) from last_error


# --------------------------------------------------------------------------- #
# Checks
# --------------------------------------------------------------------------- #
def _vtuple(version: str) -> tuple[int, ...]:
    parts = []
    for token in version.replace("-", ".").split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def warm_caches() -> None:
    """Build the two on-disk caches so that nobody waits for them during the session."""
    cwdata.build_patch_dataset(verbose=True)
    with cwdata.open_dataset() as h5:
        ts = cwdata.all_group_timeseries(h5)
    print(f"caches ready in {cwdata.cache_dir()} ({len(ts)} polygon-date series)")


def check_python():
    ok = sys.version_info >= (3, 10)
    detail = f"Python {platform.python_version()} on {platform.system()} {platform.machine()}"
    return (PASS if ok else FAIL), detail


def check_disk():
    gb = free_gb(cwdata.data_dir())
    dataset_present = any(p.is_file() for p in cwdata.hdf5_candidates())
    ok = gb >= 0.5 or dataset_present
    return (PASS if ok else FAIL), f"{gb:.1f} GB free in {cwdata.data_dir()}"


def check_packages():
    problems, shown = [], []
    for name, minimum in MIN_VERSIONS.items():
        try:
            version = metadata.version(name)
        except metadata.PackageNotFoundError:
            problems.append(f"{name} missing")
            continue
        shown.append(f"{name} {version}")
        if _vtuple(version) < _vtuple(minimum):
            problems.append(f"{name} {version} < {minimum}")
    if problems:
        return FAIL, "; ".join(problems)
    return PASS, ", ".join(shown)


def check_dataset_file():
    path = cwdata.hdf5_path()
    ok, why = _dataset_ok(path)
    return (PASS if ok else FAIL), f"{path} ({why})"


def check_dataset_content():
    with cwdata.open_dataset() as h5:
        inv = cwdata.inventory(h5)
        assert len(inv) == 70, f"{len(inv)} polygons instead of 70"
        counts = inv["class"].value_counts().to_dict()
        expected = {
            "ABL": 7,
            "ACC": 9,
            "FOR": 9,
            "HAG": 7,
            "ICA": 9,
            "LAC": 9,
            "PLA": 9,
            "ROC": 9,
            "STUDY": 2,
        }
        assert counts == expected, f"class counts differ: {counts}"
        shapes = cwdata.describe_hierarchy(h5, "ABL001")
        assert shapes["ASC/HH"] == (338, 580, 52), shapes
        assert shapes["DSC/HV"] == (338, 580, 30), shapes
        tr = cwdata.get_transform(h5, "ARGTOP", "ASC", "HH")
        assert abs(tr.a - 2.6949e-05) < 1e-8 and tr.e < 0, tr
        st = cwdata.read_stack(
            h5, "ABL001", "ASC", "HH", start="2020-01-01", end="2020-01-31"
        )
        import numpy as np

        assert st["images"].shape[2] == 2 and float(np.nanmin(st["images"])) > 0
    return (
        PASS,
        "70 polygons, 9 classes, expected shapes, geotransform and dates readable",
    )


def check_rasterio():
    import numpy as np
    import rasterio
    from rasterio.warp import Resampling, calculate_default_transform, reproject

    with cwdata.open_dataset() as h5:
        st = cwdata.read_stack(
            h5, "ARGTOP", "ASC", "HH", start="2020-08-06", end="2020-08-06", step=8
        )
    db = cwdata.to_db(st["images"][:, :, 0]).astype("float32")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "check.tif"
        profile = dict(
            driver="GTiff",
            height=db.shape[0],
            width=db.shape[1],
            count=1,
            dtype="float32",
            crs="EPSG:4326",
            transform=st["transform"],
            nodata=np.nan,
            compress="deflate",
        )
        with rasterio.open(path, "w", **profile) as dst:
            dst.write(db, 1)
        with rasterio.open(path) as src:
            back = src.read(1)
            assert np.allclose(back, db, equal_nan=True)
            assert src.crs.to_epsg() == 4326
            tr, w, h = calculate_default_transform(
                src.crs,
                "EPSG:32632",
                src.width,
                src.height,
                *src.bounds,
                resolution=24.0,
            )
            out = np.full((h, w), np.nan, dtype="float32")
            reproject(
                rasterio.band(src, 1),
                out,
                dst_transform=tr,
                dst_crs="EPSG:32632",
                resampling=Resampling.bilinear,
                dst_nodata=np.nan,
            )
            assert np.isfinite(out).any()
    return (
        PASS,
        f"rasterio {rasterio.__version__} (GDAL {rasterio.__gdal_version__}): GeoTIFF round-trip and UTM reprojection OK",
    )


def check_plotly():
    import plotly
    import plotly.express as px

    with cwdata.open_dataset() as h5:
        inv = cwdata.inventory(h5)
    from .plots import map_center

    center = map_center(inv)
    fig = px.scatter_map(
        inv,
        lat="lat",
        lon="lon",
        color="class",
        center=center,
        zoom=9,
        map_style="white-bg",
    )
    assert len(fig.data) >= 8
    assert (
        45.5 < fig.layout.map.center.lat < 46.5
        and 6.5 < fig.layout.map.center.lon < 7.5
    ), "map is not centred on the Alps"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "map.html"
        fig.write_html(out, include_plotlyjs=True)
        assert out.stat().st_size > 1_000_000, "plotly.js was not embedded"
    return (
        PASS,
        f"plotly {plotly.__version__}: map figure built and exported (tiles are not tested: no internet needed)",
    )


def check_sklearn():
    import numpy as np
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import StratifiedGroupKFold, cross_val_score

    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, 6))
    y = (X[:, 0] + 0.3 * rng.normal(size=300) > 0).astype(int)
    groups = np.repeat(np.arange(30), 10)
    score = cross_val_score(
        RandomForestClassifier(n_estimators=20, random_state=0, n_jobs=1),
        X,
        y,
        groups=groups,
        cv=StratifiedGroupKFold(3, shuffle=True, random_state=0),
    ).mean()
    assert score > 0.7, score
    return PASS, f"grouped cross-validation works (toy accuracy {score:.2f})"


def check_patch_dataset():
    import numpy as np

    from . import ml

    t0 = time.time()
    d = cwdata.build_patch_dataset(verbose=False)
    X, y, g = d["X"], d["y"], d["groups"]
    assert X.shape[1:] == (8, 8, 21, 2), X.shape
    assert not np.isnan(X).any(), "NaN in patches"
    assert len(X) > 15000, len(X)
    keep = np.isin(y, cwdata.MAIN_CLASSES)
    for seed in range(6):
        tr, te = ml.polygon_split(y[keep], g[keep], seed=seed)
        ml.assert_class_presence(y[keep], tr, te, g[keep], min_polygons=2)
    return (
        PASS,
        f"{len(X)} patches {X.shape[1:]} ready; every class has >= 2 polygons in train and test for seeds 0-5 ({time.time() - t0:.0f} s)",
    )


KERNEL_NAME = "cpazmal"
KERNEL_DISPLAY = "Python 3 (CPAZMaL workshop)"


def register_kernel() -> str:
    """Install a dedicated Jupyter kernel inside the virtual environment.

    The notebooks point to this kernel, so they cannot accidentally run in another
    Python that happens to define a user-level ``python3`` kernel. The kernel lives in
    ``.venv/share/jupyter/kernels``; re-run the setup if the folder is moved.
    """
    from ipykernel.kernelspec import install

    return str(
        install(
            user=False,
            kernel_name=KERNEL_NAME,
            display_name=KERNEL_DISPLAY,
            prefix=sys.prefix,
        )
    )


def check_timeseries_cache():
    t0 = time.time()
    with cwdata.open_dataset() as h5:
        ts = cwdata.all_group_timeseries(h5)
    assert ts["group"].nunique() == 68, ts["group"].nunique()
    assert {"ASC", "DSC"} == set(ts["orbit"]) and {"HH", "HV"} == set(ts["pol"])
    return PASS, f"{len(ts)} polygon-date series ready ({time.time() - t0:.0f} s)"


def check_jupyter():
    import ipykernel  # noqa: F401
    from jupyter_client.kernelspec import KernelSpecManager

    where = register_kernel()
    specs = KernelSpecManager().find_kernel_specs()
    assert KERNEL_NAME in specs, (
        f"kernel '{KERNEL_NAME}' not found after installation; found {list(specs)}"
    )
    return (
        PASS,
        f"JupyterLab {metadata.version('jupyterlab')}, kernel '{KERNEL_NAME}' registered in {where}",
    )


def _notebook_dir(kind: str) -> Path:
    if kind == "student":
        return cwdata.student_notebook_dir()
    return cwdata.project_root() / "notebooks" / kind


def check_notebooks():
    import nbformat

    problems = []
    names = []
    for kind in ("student", "solutions"):
        files = sorted(_notebook_dir(kind).glob("*.ipynb"))
        if kind == "solutions" and not files:
            continue  # student distribution: solutions are not shipped
        if len(files) < 2:
            problems.append(f"{kind}: expected 2 notebooks, found {len(files)}")
        for path in files:
            nb = nbformat.read(path, as_version=4)
            nbformat.validate(nb)
            names.append(f"{kind}/{path.name}")
            for i, cell in enumerate(nb.cells):
                if cell.cell_type != "code":
                    continue
                try:
                    ast.parse(cell.source)
                except SyntaxError as exc:
                    problems.append(f"{kind}/{path.name} cell {i}: {exc.msg}")
                if kind == "student" and (
                    "BEGIN SOLUTION" in cell.source or "END SOLUTION" in cell.source
                ):
                    problems.append(
                        f"{path.name} cell {i}: solution marker left in the student notebook"
                    )
    if problems:
        return FAIL, "; ".join(problems[:5])
    return (
        PASS,
        f"{len(names)} notebooks valid, all code cells parse, no solution marker in student versions",
    )


def check_no_leak():
    from .build_notebooks import check_no_leak as leak

    if not (cwdata.project_root() / "notebooks_src").is_dir():
        return (
            SKIP,
            "student distribution (no notebooks_src folder): nothing to compare",
        )
    problems = []
    for stu in sorted(_notebook_dir("student").glob("*.ipynb")):
        source = cwdata.project_root() / "notebooks_src" / f"{stu.stem}.py"
        if source.exists():
            problems += [f"{stu.name}: {line}" for line in leak(source, stu)]
    if problems:
        return FAIL, "solution code visible in student notebooks: " + " | ".join(
            problems[:3]
        )
    return PASS, "no exercise solution is present in the student notebooks"


def check_execute_solutions():
    from .build_notebooks import execute_notebook

    if not list(_notebook_dir("solutions").glob("*.ipynb")):
        return SKIP, "student distribution: solution notebooks are not shipped"
    times = []
    for sol in sorted(_notebook_dir("solutions").glob("*.ipynb")):
        times.append(f"{sol.name} {execute_notebook(sol, inplace=False):.0f} s")
    return PASS, "executed without error: " + ", ".join(times)


CHECKS = [
    ("python", check_python, False),
    ("disk space", check_disk, False),
    ("packages", check_packages, False),
    ("dataset file", check_dataset_file, False),
    ("dataset content", check_dataset_content, False),
    ("rasterio / GDAL / PROJ", check_rasterio, False),
    ("plotly", check_plotly, False),
    ("scikit-learn", check_sklearn, False),
    ("patch dataset (cache)", check_patch_dataset, False),
    ("time-series table (cache)", check_timeseries_cache, False),
    ("jupyter kernel", check_jupyter, False),
    ("notebooks syntax", check_notebooks, False),
    ("no solution leak", check_no_leak, False),
    ("run solution notebooks", check_execute_solutions, True),
]


def run_checks(full: bool = False) -> int:
    failures = 0
    print("\nSelf-test battery")
    print("-" * 78)
    for name, func, needs_full in CHECKS:
        if needs_full and not full:
            print(
                f"[{SKIP}] {name}: use --full to execute the notebooks (takes a few minutes)"
            )
            continue
        t0 = time.time()
        try:
            status, detail = func()
        except Exception as exc:
            status, detail = FAIL, f"{type(exc).__name__}: {exc}"
            if os.environ.get("CPAZMAL_DEBUG"):
                detail += "\n" + traceback.format_exc()
        failures += status == FAIL
        print(f"[{status}] {name}: {detail} ({time.time() - t0:.1f} s)")
    print("-" * 78)
    if failures:
        print(
            f"{failures} check(s) failed. See the README troubleshooting section; "
            "set CPAZMAL_DEBUG=1 for tracebacks."
        )
    else:
        if os.environ.get("CPAZMAL_DOCKER"):
            print(
                "Everything looks good. Open the JupyterLab URL printed by 'docker compose up'."
            )
        else:
            print(
                f"Everything looks good. Start with:  uv run jupyter lab {cwdata.student_notebook_rel()}"
            )
    return 1 if failures else 0


# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        description="CPAZMaL practicals: data download and self-test"
    )
    parser.add_argument(
        "command",
        nargs="?",
        default="all",
        choices=["all", "download", "check", "kernel", "warmup"],
        help="all = download + warmup + check; kernel = register the Jupyter kernel; "
        "warmup = build the on-disk caches",
    )
    parser.add_argument(
        "--from",
        dest="source",
        type=Path,
        default=None,
        help="copy CPAZMaL.hdf5 from this file/folder (USB stick) instead of downloading",
    )
    parser.add_argument(
        "--verify-hash",
        action="store_true",
        help="check the SHA-256 of the dataset (slower)",
    )
    parser.add_argument(
        "--full", action="store_true", help="also execute the solution notebooks"
    )
    parser.add_argument(
        "--skip-data",
        action="store_true",
        help="with 'all': do not download the dataset",
    )
    args = parser.parse_args(argv)

    if args.command == "kernel":
        print("kernel registered in", register_kernel())
        return 0
    if args.command == "warmup":
        warm_caches()
        return 0
    if args.command in ("all", "download") and not args.skip_data:
        try:
            ensure_dataset(args.source, args.verify_hash)
        except Exception as exc:
            print(f"ERROR: {exc}")
            return 2
    if args.command in ("all", "check"):
        return run_checks(full=args.full)
    return 0


if __name__ == "__main__":
    sys.exit(main())
