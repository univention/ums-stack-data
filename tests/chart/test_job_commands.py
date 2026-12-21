# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

import os

import pytest
from pytest_helm.utils import load_yaml

SHELLS = {"sh", "bash", "dash", "ash"}


def _repository(image):
    return image.split("@")[0].rsplit(":", 1)[0]


def _main_container(result):
    job = result.get_resource(kind="Job")
    containers = job.findone("spec.template.spec.containers")
    return next(container for container in containers if container["name"] == "main")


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
    data_loader_image = _repository(_main_container(result)["image"])
    containers = [
        container
        for section in ("initContainers", "containers")
        for container in job.findone(f"spec.template.spec.{section}")
        if _repository(container["image"]) == data_loader_image
    ]

    assert {container["name"] for container in containers} == {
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
    container = _main_container(result)
    argv = container["command"] + container.get("args", [])
    start = argv.index("--template-context")
    end = argv.index("--reload-udm-rest-api-cache")
    assert argv[start:end] == ["--template-context", "/template-context/context.yaml", *flags]


@pytest.mark.parametrize("dependency_udm_api_wait", [True, False])
def test_main_container_processes_the_chart_data_before_the_extension_data(chart, dependency_udm_api_wait):
    # A later directory replaces files of the same name, so extensions override the chart's data files.
    values = {"stackDataUms": {"dependencyUdmApiWait": dependency_udm_api_wait}}
    result = chart.helm_template(values)
    container = _main_container(result)
    argv = container["command"] + container.get("args", [])
    mounts = {mount["mountPath"]: mount for mount in container["volumeMounts"]}

    assert argv[-2:] == ["/data-files", "/join-data"]
    assert mounts["/data-files"]["name"] == "data"
    assert mounts["/join-data"]["name"] == "plugin-targets"


def test_extension_init_containers_find_the_data_loader_directory(chart):
    # The extension loaders copy into /target/udm-data-loader only if it exists.
    values = load_yaml(
        """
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
    init_containers = result.get_resource(kind="Job").findone("spec.template.spec.initContainers")
    extension_containers = [container for container in init_containers if container["name"].endswith("-extension")]

    assert len(extension_containers) == 2
    for container in extension_containers:
        mounts = {mount["mountPath"]: mount for mount in container["volumeMounts"]}
        assert mounts["/target/udm-data-loader"]["name"] == "plugin-targets"
        assert mounts["/target/udm-data-loader"]["subPath"] == "udm-data-loader"
