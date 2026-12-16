#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""
Copy the data files from SOURCE into TARGET, like `cp -RLv --preserve=all SOURCE/* TARGET`.

Symlinks are dereferenced, because the kubelet mounts ConfigMap keys as symlinks.
Hidden top-level entries such as the kubelet's `..data` are skipped.
"""

import os
import shutil
import sys


def copy_verbose(source, target):
    print(f"'{source}' -> '{target}'")
    return shutil.copy2(source, target)


def main(source, target):
    os.makedirs(target, exist_ok=True)
    for entry in sorted(os.scandir(source), key=lambda entry: entry.name):
        if entry.name.startswith("."):
            continue
        destination = os.path.join(target, entry.name)
        if entry.is_dir():
            shutil.copytree(
                entry.path,
                destination,
                symlinks=False,
                copy_function=copy_verbose,
                dirs_exist_ok=True,
            )
        else:
            copy_verbose(entry.path, destination)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(f"usage: {sys.argv[0]} SOURCE TARGET")
    main(sys.argv[1], sys.argv[2])
