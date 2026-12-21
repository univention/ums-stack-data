# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

from univention.data_loader import data_files


def _write(path, content="---\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_orders_files_by_relative_name_bytes(tmp_path):
    for name in ("b.yaml", "a.yaml", "B.yaml", "a/z.yaml", "a-b.yaml", "10-x.yaml", "9-y.yaml", "sub/dir/c.yaml"):
        _write(tmp_path / name)

    assert data_files.collect([str(tmp_path)]) == [
        f"{tmp_path}/10-x.yaml",
        f"{tmp_path}/9-y.yaml",
        f"{tmp_path}/B.yaml",
        f"{tmp_path}/a-b.yaml",
        f"{tmp_path}/a.yaml",
        f"{tmp_path}/a/z.yaml",
        f"{tmp_path}/b.yaml",
        f"{tmp_path}/sub/dir/c.yaml",
    ]


def test_interleaves_the_files_of_several_directories(tmp_path):
    chart = tmp_path / "chart"
    extensions = tmp_path / "extensions"
    _write(chart / "10-ldap-server.yaml")
    _write(chart / "35-management-console-module-udm.yaml")
    _write(extensions / "30-ox-connector.yaml")
    _write(extensions / "80-ox-configuration.yaml")

    assert data_files.collect([str(chart), str(extensions)]) == [
        f"{chart}/10-ldap-server.yaml",
        f"{extensions}/30-ox-connector.yaml",
        f"{chart}/35-management-console-module-udm.yaml",
        f"{extensions}/80-ox-configuration.yaml",
    ]


def test_a_later_path_replaces_a_file_of_the_same_name(tmp_path):
    chart = tmp_path / "chart"
    extensions = tmp_path / "extensions"
    _write(chart / "00-first.yaml")
    _write(chart / "40-self-service.yaml")
    _write(extensions / "40-self-service.yaml")

    assert data_files.collect([str(chart), str(extensions)]) == [
        f"{chart}/00-first.yaml",
        f"{extensions}/40-self-service.yaml",
    ]


def test_reads_a_config_map_volume(tmp_path):
    """The kubelet mounts ConfigMap keys as symlinks into `..data`, which links to a timestamped directory."""
    volume = tmp_path / "data-files"
    timestamped = volume / "..2026_12_16_09_00_00.123456789"
    _write(timestamped / "00-first.yaml")
    _write(timestamped / "10-second.yaml")
    (volume / "..data").symlink_to(timestamped.name)
    for name in ("00-first.yaml", "10-second.yaml"):
        (volume / name).symlink_to(f"..data/{name}")

    assert data_files.collect([str(volume)]) == [
        f"{volume}/00-first.yaml",
        f"{volume}/10-second.yaml",
    ]


def test_processes_hidden_files_like_find(tmp_path):
    # process-all.sh ran `find /join-data -type f`, which includes hidden files.
    _write(tmp_path / ".hidden.yaml")
    _write(tmp_path / ".hidden-dir/a.yaml")
    _write(tmp_path / "sub/.hidden.yaml")

    assert data_files.collect([str(tmp_path)]) == [
        f"{tmp_path}/.hidden-dir/a.yaml",
        f"{tmp_path}/.hidden.yaml",
        f"{tmp_path}/sub/.hidden.yaml",
    ]


def test_does_not_follow_directory_symlinks(tmp_path):
    _write(tmp_path / "sub/a.yaml")
    (tmp_path / "sub/loop").symlink_to("..")
    (tmp_path / "linked").symlink_to("sub")

    assert data_files.collect([str(tmp_path)]) == [f"{tmp_path}/sub/a.yaml"]


def test_a_file_argument_is_processed_as_itself(tmp_path):
    single = _write(tmp_path / "single/20-single.yaml")
    directory = tmp_path / "directory"
    _write(directory / "10-first.yaml")
    _write(directory / "30-last.yaml")

    assert data_files.collect([str(single), str(directory)]) == [
        f"{directory}/10-first.yaml",
        str(single),
        f"{directory}/30-last.yaml",
    ]


def test_passes_a_missing_path_on_as_a_file(tmp_path):
    missing = tmp_path / "missing.yaml"

    assert data_files.collect([str(missing)]) == [str(missing)]


def test_an_empty_directory_yields_no_files(tmp_path):
    assert data_files.collect([str(tmp_path)]) == []
