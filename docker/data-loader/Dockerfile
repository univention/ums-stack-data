# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2024-2025 Univention GmbH

# Inspired by: https://hynek.me/articles/docker-uv/

ARG UCS_BASE_IMAGE_TAG=5.3.0-build.20261210@sha256:35b5929f2327636297e7ad8c52c217aecfdc559998272b92a6b3e3ca574f8cb9
ARG UCS_BASE_IMAGE=gitregistry.knut.univention.de/univention/dev/projects/ucs-base-image/ucs-base-python

ARG UCS_DISTROLESS_IMAGE_TAG=5.3.0-build.20261210@sha256:4d8784734dbf464fd266c58d9b4998c578f7eebeccdb16dbb74aaeebe08b8006
ARG UCS_DISTROLESS_IMAGE=gitregistry.knut.univention.de/univention/dev/projects/ucs-base-image/ucs-distroless-python

###############################################
# Stage 1: build dependencies and software
FROM ${UCS_BASE_IMAGE}:${UCS_BASE_IMAGE_TAG} AS build
SHELL ["/bin/bash", "-uxo", "pipefail", "-c"]

COPY --from=ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PYTHON=python3.13

COPY ./uv.lock \
     ./pyproject.toml \
     /app/

WORKDIR /app
RUN --mount=type=cache,target=/root/.cache \
  uv sync \
    --locked \
    --no-dev \
    --no-install-project && \
  uv export -o ./requirements.txt

# copy source code
COPY ./src /app/src

# The chart mounts the data files on /join-data; the empty directory keeps a run without them working.
RUN uv sync --locked --no-dev --no-editable && \
  mkdir /join-data

###############################################
# Stage 2: final image
#
# Distroless: no shell, so every RUN is exec-form.
# The user 1000 comes from the base image.
FROM ${UCS_DISTROLESS_IMAGE}:${UCS_DISTROLESS_IMAGE_TAG} AS final

ENV PATH=/app/.venv/bin:$PATH

COPY --from=build /join-data /join-data
# The base has no /usr/local/bin; the trailing slash makes COPY create it as a directory.
COPY docker/data-loader/process-all.py \
     docker/data-loader/load-internal-plugins.py \
     docker/data-loader/reload-udm-rest-api-cache.py \
     docker/data-loader/wait-for-udm-rest-api.py \
     /usr/local/bin/
COPY docker/data-loader/set-data-loader-status-flag.yaml /

COPY --from=build /app/requirements.txt /app/requirements.txt
COPY --from=build /app/.venv /app/.venv

# process-all.py passes set-data-loader-status-flag.yaml as a relative path.
WORKDIR /

CMD ["python3.13", "/usr/local/bin/process-all.py"]

# The chart and CMD start these scripts by path, so check that they exist and parse.
# process-all.py starts process-join-data from PATH; the base has no shell for a CI job to run it in.
RUN ["python3.13", "-c", "import ast, subprocess, sys, univention.data_loader.cli; [ast.parse(open(p).read(), p) for p in sys.argv[1:]]; subprocess.run(['process-join-data', '--help'], check=True)", \
     "/usr/local/bin/process-all.py", \
     "/usr/local/bin/load-internal-plugins.py", \
     "/usr/local/bin/reload-udm-rest-api-cache.py", \
     "/usr/local/bin/wait-for-udm-rest-api.py"]

###############################################
# Stage 3: testrunner image
FROM build AS test

ENV PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH

RUN --mount=type=cache,target=/root/.cache \
  uv sync --locked --dev

CMD ["pytest"]
