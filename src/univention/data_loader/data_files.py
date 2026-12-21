# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""Collect the data files to process from files and directories."""

import logging
import os

log = logging.getLogger(__name__)

KUBELET_PREFIX = ".."


def collect(paths: list[str]) -> list[str]:
    """
    Return the data files below `paths` in processing order.

    A directory contributes every regular file below it, named by its path relative to the directory.
    Symlinks to files count as files; symlinks to directories are not followed.
    A file contributes itself, named by its base name.
    All files are processed in the byte order of their names, across all paths,
    and a later path replaces a file of the same name from an earlier one.
    """
    files = {}
    for path in paths:
        for name, file_path in _named_files(path):
            if name in files:
                log.info("%s replaces %s", file_path, files[name])
            files[name] = file_path
    return [files[name] for name in sorted(files, key=os.fsencode)]


def _named_files(path):
    if not os.path.isdir(path):
        yield os.path.basename(path), path
        return
    for directory, subdirectories, names in os.walk(path):
        # The kubelet keeps a ConfigMap volume's real files in `..data`; the keys are symlinks into it.
        subdirectories[:] = [name for name in subdirectories if not name.startswith(KUBELET_PREFIX)]
        for name in names:
            file_path = os.path.join(directory, name)
            if not name.startswith(KUBELET_PREFIX) and os.path.isfile(file_path):
                yield os.path.relpath(file_path, path), file_path
