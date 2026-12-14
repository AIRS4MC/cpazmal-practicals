# CPAZMaL practicals - SAR time series of the Mont-Blanc cryosphere

Two hands-on Jupyter sessions (2 x 75 min) on **PAZ X-band SAR time series** of the Mont-Blanc massif
([CPAZMaL dataset](https://huggingface.co/datasets/musmb/CPAZMaL)):

1. **Part 1 - data exploration**: HDF5, interactive maps, `rasterio`, SAR statistics, melt signatures, wet-snow mapping.
2. **Part 2 - machine learning**: leak-free splits, model comparison, confusion matrix, ROC / PR curves, calibration,
   random-forest importances, time-series classification, Gaussian mixtures.

Everything runs in a Docker container: **you only need Docker and Git**. The Python environment, the notebooks' kernel and the
dataset (1.5 GB, downloaded automatically) are handled for you.

## 1. What you need

- **Docker**: Docker Desktop (Windows, macOS; on Windows enable the WSL2 backend) or Docker Engine with the Compose plugin (Linux).
  Check with `docker --version` and `docker compose version`.
- **Git** to download this repository.
- About **8 GB of free disk space**, **4 GB of RAM** available to Docker, and an internet connection for the first start.

## 2. Install and start (first time)

### Linux / macOS (terminal)

```bash
git clone https://github.com/your-org/cpazmal-practicals.git
cd cpazmal-practicals
printf "HOST_UID=%s\nHOST_GID=%s\n" "$(id -u)" "$(id -g)" > .env     # Linux only, once (skip on macOS)
docker compose up --build
```

### Windows (PowerShell)

```powershell
git clone https://github.com/your-org/cpazmal-practicals.git
cd cpazmal-practicals
docker compose up --build
```

(Start Docker Desktop first. For faster files, clone inside your WSL2 Linux home folder and use the Linux commands there.)

**What happens, and how long it takes.** The first start takes **5 to 10 minutes**: Docker builds the image, then downloads the dataset
into the `data/` folder and prepares a few caches. Leave the terminal open. When it prints

```
CPAZMaL practicals are ready.
Browser (JupyterLab):  http://127.0.0.1:8888/lab/tree/notebooks?token=cpazmal
```

open that address in your browser (<http://127.0.0.1:8888/lab/tree/notebooks?token=cpazmal>) and start with
`01_data_exploration.ipynb`, then `02_machine_learning.ipynb`.

## 3. Working with the notebooks

- Fill in the cells with `...`, run them, and answer the questions in the *Your answer* cells (double-click, type, run).
- Stuck? Under every exercise open the **collapsed hints one at a time**; under every question, open *Elements of an answer* once
  you have written your own.
- Your notebooks are saved in the `notebooks/` folder of this repository (on your machine): they are kept when you stop Docker.
- Bonus sections are optional; do them if you have time.

## 4. Everyday commands

| I want to... | Linux / macOS / Windows |
|---|---|
| start again (seconds) | `docker compose up` |
| stop | press `Ctrl+C` in the terminal, then `docker compose down` |
| start in the background | `docker compose up -d` (then `docker compose logs lab` shows the address) |
| get a newer version of the practicals | `git pull` then `docker compose up --build` |
| run the self-tests | `docker compose run --rm lab check` |
| remove the image and container | `docker compose down --rmi all` |

The dataset and caches live in `data/`; delete its content (keep `.gitkeep`) to free the 1.5 GB.

## 5. If something goes wrong

| Symptom | What to do |
|---|---|
| `docker: command not found` / cannot connect to the Docker daemon | start Docker Desktop (or `sudo systemctl start docker` on Linux) |
| `permission denied` on Linux when running docker | add yourself to the `docker` group (`sudo usermod -aG docker $USER`, then log in again) |
| `port is already allocated` | add the line `JUPYTER_PORT=8890` to the file `.env` (create it if needed) and use `http://127.0.0.1:8890/...` |
| files in `data/` or `notebooks/` cannot be written (Linux) | run the `printf ... > .env` line of section 2, then `docker compose up --build` |
| the download is interrupted | run `docker compose up` again: it resumes |
| maps have no background | the container has no internet access; points are still drawn |
| VS Code instead of the browser | see [`docs/ADVANCED.md`](docs/ADVANCED.md) |

More help (VS Code, offline use, more fixes): [`docs/ADVANCED.md`](docs/ADVANCED.md).

## Without Docker (advanced)

`./setup.sh` (Linux, macOS, Git Bash) or `.\setup.ps1` (Windows PowerShell) installs the same environment with
[uv](https://docs.astral.sh/uv/) on your machine, downloads the data and runs self-tests; then `uv run jupyter lab notebooks`.

## Credits

Dataset: M. Gallet, S. Kaushik, C. Lin-Kwong-Chon, L. Ravanel, E. Trouve, *CPAZMaL: a new dataset of X-band SAR time series in
the French Alps for machine learning* (Apache-2.0; <https://huggingface.co/datasets/musmb/CPAZMaL>, DOI 10.57967/hf/7306).
PAZ images provided by INTA (project AO-001-051).
