# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Compare `data_files.collect` with the shell pipeline it replaced.

Until the data-loader image went distroless, the Job merged the data files in three steps:

1. `load-internal-plugins` copied the chart's ConfigMap into the plugin volume.
2. Each extension's `/bin/loader` copied its `udm-data-loader` directory into the plugin volume.
3. `process-all.sh` processed `find /join-data -type f | sort`.

The tests run those commands and expect the same files, in the same order, with the same content.
"""

import os
import subprocess
from pathlib import Path

import pytest

from univention.data_loader import data_files

CHART_DATA_FILES = Path(__file__).parents[2] / "helm/stack-data-ums/data-files/default"

# The init container `load-internal-plugins` of job-load-data-ums.yaml before the move.
LOAD_INTERNAL_PLUGINS = """
mkdir -p "$TARGET/udm-data-loader"
cp -RLv --preserve=all "$CONFIG_MAP"/* "$TARGET/udm-data-loader"
"""

# The `loader.sh` of the portal, ox-connector and 2fa-helpdesk extensions, with their paths as variables.
EXTENSION_LOADER = """
for source in "$PLUGINS"/*; do
  plugin_type=$(basename "${source}")
  target="$TARGET/${plugin_type}"
  if [ -d "${target}" ]; then
    cp -av "${source}" "$TARGET"
  else
    echo "SKIP - Plugin type ${plugin_type} not in /target, skipping."
  fi
done
"""

# The walk of process-all.sh; C.UTF-8 was the locale of the old image.
PROCESS_ALL = 'find "$TARGET/udm-data-loader" -type f | LC_ALL=C.UTF-8 sort'

# The udm-data-loader files of the system extensions in nubus-helm and of ox-connector.
EXTENSIONS = {
    "portal": ["01-portal-container.yaml", "01-portal-service-account.yaml", "02-portal-content.yaml"],
    "2fa-helpdesk": ["50_twofa_helpdesk.yaml"],
    "ox-connector": ["30-ox-connector.yaml", "33-umc-policies-default-ox.yaml", "80-ox-configuration.yaml"],
    # Covers what the real extensions do not: replacing a chart file, a subdirectory and a hidden file.
    "custom": ["40-self-service.yaml", "sub/20-nested.yaml", ".hidden.yaml"],
}


def _sh(script, **env):
    return subprocess.run(
        ["sh", "-euc", script],
        env={**os.environ, **{key: str(value) for key, value in env.items()}},
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def _config_map_volume(path, source):
    """Lay out a ConfigMap volume like the kubelet: keys are symlinks into `..data`."""
    timestamped = path / "..2026_12_20_00_00_00.000000000"
    timestamped.mkdir(parents=True)
    for data_file in sorted(source.iterdir()):
        (timestamped / data_file.name).write_bytes(data_file.read_bytes())
        (path / data_file.name).symlink_to(f"..data/{data_file.name}")
    (path / "..data").symlink_to(timestamped.name)
    return path


def _extension_images(path, extensions):
    images = []
    for name, files in extensions.items():
        plugins = path / name / "plugins"
        for relative_name in files:
            data_file = plugins / "udm-data-loader" / relative_name
            data_file.parent.mkdir(parents=True, exist_ok=True)
            data_file.write_text(f"# {name}: {relative_name}\n")
        images.append(plugins)
    return images


def _contents(roots, files):
    """Name each file by its path relative to the root it lies below, and read it."""
    return [
        (
            next(os.path.relpath(data_file, root) for root in roots if Path(data_file).is_relative_to(root)),
            Path(data_file).read_text(),
        )
        for data_file in files
    ]


@pytest.fixture
def config_map(tmp_path):
    return _config_map_volume(tmp_path / "data-files", CHART_DATA_FILES)


@pytest.mark.parametrize(
    "extensions",
    [{}, {name: EXTENSIONS[name] for name in ("portal", "2fa-helpdesk")}, EXTENSIONS],
    ids=["chart-only", "system-extensions", "all-extensions"],
)
def test_loads_the_files_of_the_old_pipeline_in_its_order(tmp_path, config_map, extensions):
    plugin_images = _extension_images(tmp_path / "images", extensions)

    old_target = tmp_path / "old"
    _sh(LOAD_INTERNAL_PLUGINS, TARGET=old_target, CONFIG_MAP=config_map)
    for plugins in plugin_images:
        _sh(EXTENSION_LOADER, TARGET=old_target, PLUGINS=plugins)
    old_files = _sh(PROCESS_ALL, TARGET=old_target).splitlines()

    new_target = tmp_path / "new"
    # The subPath mount of the extension init containers creates this directory.
    (new_target / "udm-data-loader").mkdir(parents=True)
    for plugins in plugin_images:
        _sh(EXTENSION_LOADER, TARGET=new_target, PLUGINS=plugins)
    new_files = data_files.collect([str(config_map), str(new_target / "udm-data-loader")])

    old = _contents([old_target / "udm-data-loader"], old_files)
    new = _contents([config_map, new_target / "udm-data-loader"], new_files)
    assert [name for name, _ in new] == [name for name, _ in old]
    assert new == old
