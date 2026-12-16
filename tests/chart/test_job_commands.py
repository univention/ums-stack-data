# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

import os

import pytest
from pytest_helm.utils import load_yaml

SHELLS = {"sh", "bash", "dash", "ash"}


def _repository(image):
    return image.split("@")[0].rsplit(":", 1)[0]


def _container(result, name, section="initContainers"):
    job = result.get_resource(kind="Job")
    containers = job.findone(f"spec.template.spec.{section}")
    return next(container for container in containers if container["name"] == name)


def test_no_container_in_the_data_loader_image_runs_a_shell(chart):
    # The distroless data-loader image has no shell.
    values = load_yaml(
        """
        stackDataUms:
          dependencyUdmApiWait: true
        extensions:
          - name: "stub-extension"
            image:
              registry: "stub-registry"
              repository: "stub-repository"
              tag: "stub-tag"
        systemExtensions:
          - name: "stub-system-extension"
            image:
              registry: "stub-registry"
              repository: "stub-system-repository"
              tag: "stub-tag"
        """,
    )
    result = chart.helm_template(values)
    job = result.get_resource(kind="Job")
    data_loader_image = _repository(_container(result, "main", section="containers")["image"])
    containers = [
        container
        for section in ("initContainers", "containers")
        for container in job.findone(f"spec.template.spec.{section}")
        if _repository(container["image"]) == data_loader_image
    ]

    assert {container["name"] for container in containers} == {
        "load-internal-plugins",
        "wait-for-udm-rest-api",
        "main",
    }
    for container in containers:
        argv = container.get("command", []) + container.get("args", [])
        assert argv, f'Container "{container["name"]}" relies on the image entrypoint'
        assert os.path.basename(argv[0]) not in SHELLS, f'Container "{container["name"]}" runs {argv}'
        assert "-c" not in argv, f'Container "{container["name"]}" runs {argv}'


@pytest.mark.parametrize(
    ("log_context", "log_template", "flags"),
    [
        (False, False, []),
        (True, False, ["--log-context"]),
        (False, True, ["--log-template"]),
        (True, True, ["--log-context", "--log-template"]),
    ],
)
def test_main_container_passes_the_log_flags(chart, log_context, log_template, flags):
    values = {"stackDataUms": {"logContext": log_context, "logTemplate": log_template}}
    result = chart.helm_template(values)
    container = _container(result, "main", section="containers")
    argv = container["command"] + container.get("args", [])
    start = argv.index("--template-context")
    assert argv[start:] == ["--template-context", "/template-context/context.yaml", *flags]
