# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Tests for the copy step of the init container `load-internal-plugins`.

The step copies the keys of a ConfigMap volume into a writable directory,
which the kubelet fills with symlinks the copy has to resolve.
"""

import functools
import os
import stat
import subprocess
import sys

import pytest

MTIME_NS = 1_600_000_000_123_456_789


def copy_with_python(data_loader_dir, source, target):
    script = data_loader_dir / "load-internal-plugins.py"
    assert script.is_file(), f"{script} is missing"
    return subprocess.run(
        [sys.executable, str(script), str(source), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def copy(data_loader_dir):
    return functools.partial(copy_with_python, data_loader_dir)


def _write(path, content, mode, mtime_ns=MTIME_NS):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)
    os.utime(path, ns=(mtime_ns, mtime_ns))


@pytest.fixture
def config_map_volume(tmp_path):
    """
    The layout the kubelet writes for a ConfigMap volume:
    top-level keys are symlinks into `..data`, which links to a timestamped directory.
    """
    volume = tmp_path / "join-data"
    timestamped = volume / "..2026_12_16_09_00_00.123456789"
    _write(timestamped / "00-first.yaml", "first\n", 0o644)
    _write(timestamped / "10-script.sh", "second\n", 0o755)
    _write(timestamped / "20-private.yaml", "third\n", 0o600)
    (volume / "..data").symlink_to(timestamped.name)
    for name in ("00-first.yaml", "10-script.sh", "20-private.yaml"):
        (volume / name).symlink_to(f"..data/{name}")
    return volume


@pytest.fixture
def tree_volume(tmp_path):
    """Nested directories, a symlinked directory and hidden entries at each level."""
    volume = tmp_path / "source"
    elsewhere = tmp_path / "elsewhere"
    _write(volume / "plugins/nested/deeper/module.py", "module\n", 0o640)
    _write(volume / "plugins/.nested-hidden", "hidden\n", 0o644)
    _write(elsewhere / "linked/inside.yaml", "inside\n", 0o604)
    _write(volume / ".hidden-top-level", "skipped\n", 0o644)
    (volume / "linked-dir").symlink_to(elsewhere / "linked")
    return volume


def _tree(root):
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def test_copies_config_map_keys_as_regular_files(copy, config_map_volume, tmp_path):
    target = tmp_path / "target/udm-data-loader"

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree(target) == ["00-first.yaml", "10-script.sh", "20-private.yaml"]
    for name, content in [("00-first.yaml", "first\n"), ("10-script.sh", "second\n"), ("20-private.yaml", "third\n")]:
        copied = target / name
        assert not copied.is_symlink()
        assert copied.is_file()
        assert copied.read_text() == content


def test_preserves_file_modes_and_mtimes(copy, config_map_volume, tmp_path):
    target = tmp_path / "target"

    result = copy(config_map_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    modes = {name: stat.S_IMODE((target / name).stat().st_mode) for name in _tree(target)}
    assert modes == {"00-first.yaml": 0o644, "10-script.sh": 0o755, "20-private.yaml": 0o600}
    for name in modes:
        assert (target / name).stat().st_mtime_ns == MTIME_NS, name


def test_copies_nested_and_symlinked_directories(copy, tree_volume, tmp_path):
    target = tmp_path / "target"

    result = copy(tree_volume, target)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _tree(target) == [
        "linked-dir",
        "linked-dir/inside.yaml",
        "plugins",
        "plugins/.nested-hidden",
        "plugins/nested",
        "plugins/nested/deeper",
        "plugins/nested/deeper/module.py",
    ]
    assert not (target / "linked-dir").is_symlink()
    assert (target / "linked-dir/inside.yaml").read_text() == "inside\n"
    assert (target / "plugins/nested/deeper/module.py").read_text() == "module\n"
