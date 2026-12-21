# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Compare the Job's pod spec with a reviewed snapshot.

After a deliberate change, rewrite the snapshots and review their diff:

    UPDATE_SNAPSHOTS=1 pytest tests/chart/test_job_snapshot.py
"""

import io
import json
import os
from pathlib import Path

import pytest
from pytest_helm.utils import load_yaml
from ruamel.yaml import YAML

SNAPSHOTS = Path(__file__).parent / "snapshots"

CASES = {
    "default": "{}",
    "extensions": """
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
    "no-udm-api-wait": """
        stackDataUms:
          dependencyUdmApiWait: false
        """,
}


@pytest.mark.parametrize("case", CASES)
def test_job_pod_spec_matches_the_snapshot(chart, case):
    result = chart.helm_template(load_yaml(CASES[case]))
    # Only the pod spec: the labels carry the chart version, which every release changes.
    pod_spec = json.loads(json.dumps(result.get_resource(kind="Job").findone("spec.template.spec")))
    stream = io.StringIO()
    YAML().dump(pod_spec, stream)
    rendered = stream.getvalue()
    snapshot = SNAPSHOTS / f"job-{case}.yaml"

    if os.environ.get("UPDATE_SNAPSHOTS") == "1":
        snapshot.parent.mkdir(exist_ok=True)
        snapshot.write_text(rendered)

    assert rendered == snapshot.read_text()
