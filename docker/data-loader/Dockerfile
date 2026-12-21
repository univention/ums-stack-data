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
COPY --from=build /app/requirements.txt /app/requirements.txt
COPY --from=build /app/.venv /app/.venv

CMD ["process-join-data", "--reload-udm-rest-api-cache", "/join-data"]

# Fails the build if process-join-data cannot start; the base has no shell for a CI job to run them in.
RUN ["process-join-data", "--help"]

###############################################
# Stage 3: testrunner image
FROM build AS test

ENV PYTHONUNBUFFERED=1 \
    PATH=/app/.venv/bin:$PATH

RUN --mount=type=cache,target=/root/.cache \
  uv sync --locked --dev

CMD ["pytest"]
