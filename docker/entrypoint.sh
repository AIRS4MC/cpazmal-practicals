#!/usr/bin/env bash
# Entrypoint of the CPAZMaL image.
#
#   serve (default)   prepare data + caches, then start JupyterLab on port 8888
#   check [--full]    prepare data + caches, then run the self-test battery
#   download          download the dataset only
#   shell             interactive bash
#   <anything else>   run the command inside the environment (e.g. cpazmal-build-notebooks --execute)
set -euo pipefail

WORKSPACE="${WORKSPACE:-/workspace}"
VENV="${VENV:-/opt/venv}"
PORT="${JUPYTER_INTERNAL_PORT:-8888}"
TOKEN="${JUPYTER_TOKEN:-cpazmal}"
export PATH="$VENV/bin:$PATH"
cd "$WORKSPACE"

prepare() {
    mkdir -p data
    if ! python -c "import cpazmal_workshop.data as d; d.hdf5_path()" >/dev/null 2>&1; then
        echo "==> Dataset not found in ./data: downloading it now (1.5 GB, first run only)."
        echo "    Offline? Copy CPAZMaL.hdf5 into the data/ folder of the project and restart."
        cpazmal-setup download
    fi
    echo "==> Preparing the on-disk caches (first run only, about a minute)"
    cpazmal-setup warmup
}

case "${1:-serve}" in
    serve)
        prepare
        NB="$(python -c "import cpazmal_workshop.data as d; print(d.student_notebook_rel())")"
        cat <<BANNER

  ------------------------------------------------------------------------
  CPAZMaL practicals are ready.

  Browser (JupyterLab):  http://127.0.0.1:${JUPYTER_PORT:-8888}/lab/tree/${NB}?token=${TOKEN}
  VS Code (existing Jupyter server URL):  http://127.0.0.1:${JUPYTER_PORT:-8888}/?token=${TOKEN}
  Kernel to select:      Python 3 (CPAZMaL workshop)
  ------------------------------------------------------------------------

BANNER
        exec jupyter lab \
            --ip=0.0.0.0 --port="$PORT" --no-browser --allow-root \
            --ServerApp.token="$TOKEN" --ServerApp.password="" \
            --ServerApp.root_dir="$WORKSPACE" \
            --ServerApp.allow_remote_access=True
        ;;
    check)
        shift
        prepare
        exec cpazmal-setup check "$@"
        ;;
    download)
        shift
        exec cpazmal-setup download "$@"
        ;;
    shell)
        exec bash
        ;;
    *)
        exec "$@"
        ;;
esac
