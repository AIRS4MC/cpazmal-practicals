# Advanced: VS Code, offline use, more fixes

## Use VS Code instead of the browser

The kernel always runs inside the Docker container ("Python 3 (CPAZMaL workshop)"). Two ways to use it from VS Code.

### A. VS Code inside the container (recommended)

1. Install VS Code and the **Dev Containers** extension (`ms-vscode-remote.remote-containers`).
2. Open this repository folder in VS Code (the one containing `.devcontainer/`).
3. `F1` > **Dev Containers: Reopen in Container**. The first time it builds the image, downloads the dataset and runs the
   self-tests (a few minutes; watch the terminal).
4. Open a notebook from `notebooks/`, top right **Select Kernel > Python Environments > `/opt/venv/bin/python`**
   (or *Jupyter Kernel > Python 3 (CPAZMaL workshop)*).

Do not run `docker compose up` at the same time (same container name). To leave: `F1 > Dev Containers: Reopen Folder Locally`.

### B. VS Code on your machine, kernel in Docker

1. Run `docker compose up` and leave it running.
2. In VS Code (with the *Jupyter* extension) open a notebook from the `notebooks/` folder.
3. **Select Kernel > Select Another Kernel... > Existing Jupyter Server... > Enter the URL**, paste

   ```
   http://127.0.0.1:8888/?token=cpazmal
   ```

   then pick the kernel **Python 3 (CPAZMaL workshop)**.

You edit the files on your machine; the cells run in the container.

## Settings (optional `.env` file at the root of the repository)

| Variable | Default | Meaning |
|---|---|---|
| `HOST_UID`, `HOST_GID` | 1000 | owner of the files created in `data/` (Linux: `id -u`, `id -g`; rebuild after changing) |
| `JUPYTER_TOKEN` | `cpazmal` | password in the address |
| `JUPYTER_PORT` | 8888 | port on your machine |

## Offline or slow network

- Copy the file `CPAZMaL.hdf5` (given by your instructor) to `data/CPAZMaL.hdf5` **before** the first start: nothing is downloaded.
- Your instructor can also give you the prebuilt image: `docker load -i cpazmal-workshop-image.tar.gz`, then `docker compose up --no-build`.
- In the first code cell of each notebook set `OFFLINE = True` if there is no internet in the container: figures work, maps are drawn without background tiles.

## Without Compose

```bash
docker build -t cpazmal-workshop --build-arg USER_UID=$(id -u) --build-arg USER_GID=$(id -g) .
docker run --rm -it --init -p 127.0.0.1:8888:8888 -v "$PWD":/workspace cpazmal-workshop
```

PowerShell: `docker build -t cpazmal-workshop .` then
`docker run --rm -it --init -p 127.0.0.1:8888:8888 -v "${PWD}:/workspace" cpazmal-workshop`.

## More fixes

| Symptom | Fix |
|---|---|
| SELinux host (Fedora, RHEL): `Permission denied` in `/workspace` | change the volume to `.:/workspace:z` in `docker-compose.yml` |
| Notebooks very slow, kernel killed | give Docker more memory (4 GB minimum) and CPUs; on Windows keep the repository in WSL2 |
| `exec ... no such file or directory` at start | Windows line endings in a shell script: `git config core.autocrlf false`, clone again, `docker compose build --no-cache` |
| the download keeps failing | copy `CPAZMaL.hdf5` into `data/` by hand (see above); behind a mirror: `docker compose run --rm -e HF_ENDPOINT=https://your-mirror lab download` |
| VS Code does not list the kernel (option B) | check `docker compose ps`; use the address printed by `docker compose logs lab` |
| VS Code stays on "Starting Dev Container" | *View > Output > Dev Containers*: the first start builds the image and downloads the data |
| two containers claim the name `cpazmal-lab` | `docker compose down` |
| `Temporary failure resolving 'deb.debian.org'` while building | the build has no DNS (VPN, firewall): `docker build --network host -t cpazmal-workshop:latest .` then `docker compose up` |
