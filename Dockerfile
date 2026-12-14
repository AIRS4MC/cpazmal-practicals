# syntax=docker/dockerfile:1
#
# CPAZMaL winter-school practicals, Linux image.
#
# The Python environment is built by the very same script students would run on their own machine
# (./setup.sh --env-only), but it lives in /opt/venv, OUTSIDE the project folder: the folder can then be
# bind-mounted over /workspace (to keep notebooks and the 1.5 GB dataset on the host) without hiding it.
# The dataset is NOT baked into the image; the entrypoint downloads it once into ./data.
FROM python:3.11-slim-bookworm

ARG USER_UID=1001
ARG USER_GID=1001

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TMPDIR=/var/tmp \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_PREFERENCE=only-system \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_NO_CACHE=1 \
    UV_HTTP_TIMEOUT=300 \
    CPAZMAL_DOCKER=1 \
    VENV=/opt/venv \
    WORKSPACE=/workspace \
    PATH=/opt/venv/bin:/home/student/.local/bin:${PATH}

# libexpat1: needed by the GDAL bundled in the rasterio wheel, absent from the slim base image
# (tini is provided by `init: true` in docker-compose.yml)
RUN apt-get update \
 && apt-get install -y --no-install-recommends ca-certificates libexpat1 \
 && rm -rf /var/lib/apt/lists/*

# Pinned uv binary: setup.sh finds it on PATH and does not download the installer
COPY --from=ghcr.io/astral-sh/uv:0.8.22 /uv /uvx /usr/local/bin/

# Non-root user whose UID/GID match the host user (so files written to ./data belong to you)
RUN groupadd --gid "${USER_GID}" student \
 && useradd --create-home --uid "${USER_UID}" --gid "${USER_GID}" --shell /bin/bash student \
 && mkdir -p /opt/venv /workspace /workspace/data \
 && chown -R "${USER_UID}:${USER_GID}" /opt/venv /workspace

COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/cpazmal-entrypoint
# Windows checkouts may turn line endings into CRLF, which breaks shell scripts: normalise them
RUN sed -i 's/\r$//' /usr/local/bin/cpazmal-entrypoint

USER student
WORKDIR /workspace

# Only what the environment needs, to keep this (slow) layer cached when notebooks change
COPY --chown=student:student pyproject.toml uv.lock .python-version README.md setup.sh ./
COPY --chown=student:student src ./src

# Same script as on a laptop: creates /opt/venv from uv.lock (fails if the lock is stale), registers the kernel
# Then install cpazmal_workshop non-editably into /opt/venv so bind-mounting .:/workspace does not hide it
RUN sed -i 's/\r$//' setup.sh \
 && chmod +x setup.sh \
 && ./setup.sh --env-only \
 && uv pip install --no-deps . \
 && rm -rf /var/tmp/*

# The full project (notebooks, docs, ...) is copied for the case where no bind mount is used
COPY --chown=student:student . .
RUN mkdir -p /workspace/data && chown -R "${USER_UID}:${USER_GID}" /workspace/data

EXPOSE 8888
ENTRYPOINT ["cpazmal-entrypoint"]
CMD ["serve"]
