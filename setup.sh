#!/usr/bin/env bash
# One-shot installer for the CPAZMaL winter-school practicals.
# Works on Linux, macOS and Windows (Git Bash / WSL). Native Windows users can use setup.ps1.
#
#   ./setup.sh                      install everything, download the data (1.5 GB), run the checks
#   ./setup.sh --data-from /usb     copy CPAZMaL.hdf5 from a folder or file instead of downloading
#   ./setup.sh --full-test          also execute the solution notebooks (a few minutes)
#   ./setup.sh --skip-data          do not download the dataset
#   ./setup.sh --skip-tests         do not run the self-test battery
#   ./setup.sh --verify-hash        check the SHA-256 of the dataset
#   ./setup.sh --env-only           only create the environment and register the Jupyter kernel (used by the Docker image)
set -euo pipefail
cd "$(dirname "$0")"

DATA_FROM=""
SKIP_DATA=0
SKIP_TESTS=0
FULL_TEST=0
VERIFY_HASH=0
ENV_ONLY=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --data-from)   DATA_FROM="${2:?--data-from needs a path}"; shift 2 ;;
        --skip-data)   SKIP_DATA=1; shift ;;
        --skip-tests)  SKIP_TESTS=1; shift ;;
        --full-test)   FULL_TEST=1; shift ;;
        --verify-hash) VERIFY_HASH=1; shift ;;
        --env-only)    ENV_ONLY=1; shift ;;
        -h|--help)     sed -n '2,13p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1 (try --help)" >&2; exit 2 ;;
    esac
done

say() { printf '\n==> %s\n' "$*"; }

# Generous timeouts for slow connections (uv downloads Python and wheels).
export UV_HTTP_TIMEOUT="${UV_HTTP_TIMEOUT:-300}"
export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"

# 1. uv ----------------------------------------------------------------------
if ! command -v uv >/dev/null 2>&1; then
    say "Installing uv (Python package manager)"
    case "$(uname -s)" in
        MINGW*|MSYS*|CYGWIN*)
            powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
            export PATH="$(cygpath "$USERPROFILE" 2>/dev/null || echo "$HOME")/.local/bin:$PATH" ;;
        *)
            if command -v curl >/dev/null 2>&1; then
                curl -LsSf https://astral.sh/uv/install.sh | sh
            elif command -v wget >/dev/null 2>&1; then
                wget -qO- https://astral.sh/uv/install.sh | sh
            else
                echo "Neither curl nor wget found. Install uv manually: https://docs.astral.sh/uv/" >&2
                exit 1
            fi ;;
    esac
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
fi
command -v uv >/dev/null 2>&1 || { echo "uv is installed but not on PATH. Open a new terminal and re-run." >&2; exit 1; }
say "Using $(uv --version)"

# 2. Virtual environment (Python 3.11 is fetched automatically if missing) ----------
say "Creating the virtual environment (.venv, or \$UV_PROJECT_ENVIRONMENT) and installing the locked dependencies"
if ! uv sync --frozen; then
    # In the Docker image the lock file is the reference: never resolve new versions silently.
    if [[ "${CPAZMAL_DOCKER:-0}" == "1" ]]; then
        echo "Locked install failed inside the image: update uv.lock (uv lock) and rebuild." >&2
        exit 1
    fi
    echo "(locked install failed, retrying with a fresh resolution; versions may differ from uv.lock)"
    uv sync
fi

if [[ "$ENV_ONLY" -eq 1 ]]; then
    say "Registering the Jupyter kernel"
    uv run --frozen cpazmal-setup kernel
    say "Environment ready (no data, no tests)."
    exit 0
fi

# 3. Dataset, caches and self-tests ------------------------------------------
ARGS=(all)
[[ -n "$DATA_FROM" ]] && ARGS+=(--from "$DATA_FROM")
[[ "$SKIP_DATA" -eq 1 ]] && ARGS+=(--skip-data)
[[ "$FULL_TEST" -eq 1 ]] && ARGS+=(--full)
[[ "$VERIFY_HASH" -eq 1 ]] && ARGS+=(--verify-hash)

if [[ "$SKIP_TESTS" -eq 1 ]]; then
    if [[ "$SKIP_DATA" -eq 0 ]]; then
        say "Downloading the dataset"
        DL=(download)
        [[ -n "$DATA_FROM" ]] && DL+=(--from "$DATA_FROM")
        [[ "$VERIFY_HASH" -eq 1 ]] && DL+=(--verify-hash)
        uv run cpazmal-setup "${DL[@]}"
    fi
else
    say "Dataset and self-test battery"
    uv run cpazmal-setup "${ARGS[@]}"
fi

NB=notebooks/student; [[ -d "$NB" ]] || NB=notebooks
say "Done. Start the practicals with:   uv run jupyter lab $NB"
