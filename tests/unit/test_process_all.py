# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Regression tests for the entrypoint of the data-loader image.

Each test runs once against `process-all.sh` and once against its Python port,
with stub commands on `PATH` that record how they were called.
"""

import json
import os
import subprocess
import sys
import textwrap

import pytest

STUB = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json
    import os
    import sys

    name = os.path.basename(sys.argv[0])
    with open(os.environ["STUB_LOG"], "a") as log:
        log.write(json.dumps({"cmd": name, "argv": sys.argv[1:], "env": dict(os.environ)}) + "\\n")
    fail_on = os.environ.get("STUB_FAIL_ON", "")
    if fail_on and fail_on in [name, *sys.argv[1:]]:
        if os.environ["STUB_FAIL_CODE"] == "SIGKILL":
            os.kill(os.getpid(), 9)
        sys.exit(int(os.environ["STUB_FAIL_CODE"]))
    """,
)

# Without a locale, `sort` compares bytes, which is what the image does.
UNSET_VARS = ("UDM_API_USER", "SET_STATUS_FLAG", "LANG", "LANGUAGE")

PARAMS = [
    pytest.param(("bash", "process-all.sh"), id="shell"),
    pytest.param((sys.executable, "process-all.py"), id="python"),
]


class ProcessAll:
    def __init__(self, tmp_path, data_loader_dir, interpreter, script_name):
        self.join_data = tmp_path / "join-data"
        self.join_data.mkdir()
        self.log = tmp_path / "calls.jsonl"
        self.log.touch()

        self.stubs = stubs = tmp_path / "stubs"
        stubs.mkdir()
        for name in ("process-join-data", "reload-udm-rest-api-cache.py"):
            stub = stubs / name
            stub.write_text(STUB)
            stub.chmod(0o755)

        source = (data_loader_dir / script_name).read_text()
        assert "/join-data" in source, f"{script_name} no longer names /join-data"
        self.script = tmp_path / script_name
        self.script.write_text(source.replace("/join-data", str(self.join_data)))
        self.interpreter = interpreter

        self.env = {
            key: value for key, value in os.environ.items() if key not in UNSET_VARS and not key.startswith("LC_")
        }
        self.env["PATH"] = f"{stubs}{os.pathsep}{os.environ['PATH']}"
        self.env["STUB_LOG"] = str(self.log)

    def add_file(self, relative_path, content="---\n"):
        path = self.join_data / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def run(self, *args, **env):
        return subprocess.run(
            [self.interpreter, str(self.script), *args],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
        )

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def summary(self):
        return [(call["cmd"], call["argv"]) for call in self.calls()]

    def processed_files(self):
        return [call["argv"][-1] for call in self.calls() if call["cmd"] == "process-join-data"]


@pytest.fixture(params=PARAMS)
def process_all(request, tmp_path, data_loader_dir):
    interpreter, script_name = request.param
    return ProcessAll(tmp_path, data_loader_dir, interpreter, script_name)


def test_succeeds_and_prints_the_header(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert f"Load data scripts from {process_all.join_data}:" in result.stdout


def test_processes_regular_files_sorted_by_full_path_bytes(process_all):
    for name in ("b.yaml", "a.yaml", "B.yaml", "a/z.yaml", "a-b.yaml", "10-x.yaml", "9-y.yaml", "sub/dir/c.yaml"):
        process_all.add_file(name)

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    root = process_all.join_data
    assert process_all.processed_files() == [
        f"{root}/10-x.yaml",
        f"{root}/9-y.yaml",
        f"{root}/B.yaml",
        f"{root}/a-b.yaml",
        f"{root}/a.yaml",
        f"{root}/a/z.yaml",
        f"{root}/b.yaml",
        f"{root}/sub/dir/c.yaml",
    ]


def test_skips_symlinked_files_and_directories(process_all):
    real = process_all.add_file("real.yaml")
    real_dir = process_all.add_file("dir/inner.yaml").parent
    (process_all.join_data / "link.yaml").symlink_to(real)
    (process_all.join_data / "linked-dir").symlink_to(real_dir)

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    root = process_all.join_data
    assert process_all.processed_files() == [f"{root}/dir/inner.yaml", f"{root}/real.yaml"]


def test_processes_hidden_files_and_files_in_hidden_directories(process_all):
    process_all.add_file(".hidden.yaml")
    process_all.add_file("..2026_12_16_09_00_00.123/data.yaml")

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    root = process_all.join_data
    assert process_all.processed_files() == [
        f"{root}/..2026_12_16_09_00_00.123/data.yaml",
        f"{root}/.hidden.yaml",
    ]


def test_passes_its_arguments_to_every_process_join_data_call(process_all):
    process_all.add_file("a.yaml")
    process_all.add_file("b.yaml")
    args = ["--template-context", "/template-context/context.yaml", "--log-context", "--log-template"]

    result = process_all.run(*args, SET_STATUS_FLAG="true")

    assert result.returncode == 0, result.stdout + result.stderr
    root = process_all.join_data
    assert process_all.summary() == [
        ("process-join-data", [*args, f"{root}/a.yaml"]),
        ("process-join-data", [*args, f"{root}/b.yaml"]),
        ("process-join-data", [*args, "set-data-loader-status-flag.yaml"]),
    ]


def test_passes_its_environment_to_the_children(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run(UDM_API_USER="cn=admin", SET_STATUS_FLAG="true", STUB_MARKER="marker-value")

    assert result.returncode == 0, result.stdout + result.stderr
    calls = process_all.calls()
    assert len(calls) == 3
    for call in calls:
        assert call["env"]["STUB_MARKER"] == "marker-value"
        assert call["env"]["UDM_API_USER"] == "cn=admin"


def test_empty_join_data_runs_only_the_reload_and_the_status_flag(process_all):
    result = process_all.run("--flag", UDM_API_USER="cn=admin", SET_STATUS_FLAG="true")

    assert result.returncode == 0, result.stdout + result.stderr
    assert process_all.summary() == [
        ("reload-udm-rest-api-cache.py", []),
        ("process-join-data", ["--flag", "set-data-loader-status-flag.yaml"]),
    ]


def test_skips_the_cache_reload_when_udm_api_user_is_unset(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert [cmd for cmd, _ in process_all.summary()] == ["process-join-data"]


@pytest.mark.parametrize("user", ["cn=admin", ""], ids=["set", "empty"])
def test_reloads_the_cache_after_the_data_files_when_udm_api_user_is_set(process_all, user):
    # `[ ! -v UDM_API_USER ]` tests for an unset variable, so an empty one reloads too.
    process_all.add_file("a.yaml")

    result = process_all.run(UDM_API_USER=user)

    assert result.returncode == 0, result.stdout + result.stderr
    assert process_all.summary() == [
        ("process-join-data", [f"{process_all.join_data}/a.yaml"]),
        ("reload-udm-rest-api-cache.py", []),
    ]


def test_sets_the_status_flag_last_when_set_status_flag_is_true(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run(UDM_API_USER="cn=admin", SET_STATUS_FLAG="true")

    assert result.returncode == 0, result.stdout + result.stderr
    assert process_all.summary() == [
        ("process-join-data", [f"{process_all.join_data}/a.yaml"]),
        ("reload-udm-rest-api-cache.py", []),
        ("process-join-data", ["set-data-loader-status-flag.yaml"]),
    ]


@pytest.mark.parametrize("flag", [None, "", "false", "True", "TRUE", "1", "yes", " true"])
def test_skips_the_status_flag_unless_set_status_flag_is_exactly_true(process_all, flag):
    process_all.add_file("a.yaml")
    env = {} if flag is None else {"SET_STATUS_FLAG": flag}

    result = process_all.run(**env)

    assert result.returncode == 0, result.stdout + result.stderr
    assert process_all.processed_files() == [f"{process_all.join_data}/a.yaml"]


def test_failing_data_file_stops_the_run_with_its_exit_code(process_all):
    process_all.add_file("a.yaml")
    failing = process_all.add_file("b.yaml")
    process_all.add_file("c.yaml")

    result = process_all.run(
        UDM_API_USER="cn=admin",
        SET_STATUS_FLAG="true",
        STUB_FAIL_ON=str(failing),
        STUB_FAIL_CODE="3",
    )

    assert result.returncode == 3
    root = process_all.join_data
    assert process_all.summary() == [
        ("process-join-data", [f"{root}/a.yaml"]),
        ("process-join-data", [f"{root}/b.yaml"]),
    ]


def test_failing_cache_reload_stops_the_run_with_its_exit_code(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run(
        UDM_API_USER="cn=admin",
        SET_STATUS_FLAG="true",
        STUB_FAIL_ON="reload-udm-rest-api-cache.py",
        STUB_FAIL_CODE="4",
    )

    assert result.returncode == 4
    assert [cmd for cmd, _ in process_all.summary()] == ["process-join-data", "reload-udm-rest-api-cache.py"]


def test_missing_cache_reload_script_stops_the_run(process_all):
    process_all.add_file("a.yaml")
    (process_all.stubs / "reload-udm-rest-api-cache.py").unlink()

    result = process_all.run(UDM_API_USER="cn=admin", SET_STATUS_FLAG="true")

    assert result.returncode != 0
    assert process_all.summary() == [("process-join-data", [f"{process_all.join_data}/a.yaml"])]


def test_child_killed_by_a_signal_stops_the_run_with_128_plus_the_signal(process_all):
    failing = process_all.add_file("a.yaml")
    process_all.add_file("b.yaml")

    result = process_all.run(
        UDM_API_USER="cn=admin",
        SET_STATUS_FLAG="true",
        STUB_FAIL_ON=str(failing),
        STUB_FAIL_CODE="SIGKILL",
    )

    assert result.returncode == 137
    assert process_all.summary() == [("process-join-data", [str(failing)])]


def test_failing_status_flag_fails_the_run_with_its_exit_code(process_all):
    process_all.add_file("a.yaml")

    result = process_all.run(
        SET_STATUS_FLAG="true",
        STUB_FAIL_ON="set-data-loader-status-flag.yaml",
        STUB_FAIL_CODE="5",
    )

    assert result.returncode == 5


@pytest.mark.parametrize(
    "process_all",
    [
        pytest.param(
            PARAMS[0].values[0],
            id="shell",
            marks=pytest.mark.xfail(strict=True, reason="the for loop over `find` output splits file names at spaces"),
        ),
        PARAMS[1],
    ],
    indirect=True,
)
def test_processes_a_file_name_with_spaces_as_one_file(process_all):
    process_all.add_file("my data file.yaml")

    result = process_all.run()

    assert result.returncode == 0, result.stdout + result.stderr
    assert process_all.processed_files() == [f"{process_all.join_data}/my data file.yaml"]
