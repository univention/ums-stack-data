#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

"""Process every data file below /join-data, then reload the UDM REST API cache and set the status flag."""

import os
import shutil
import stat
import subprocess
import sys

JOIN_DATA = "/join-data"
STATUS_FLAG_FILE = "set-data-loader-status-flag.yaml"


def run(argv):
    sys.stdout.flush()
    returncode = subprocess.run(argv, check=False).returncode
    if returncode < 0:
        # Report a child killed by a signal like the shell: 128 + signal number.
        returncode = 128 - returncode
    if returncode != 0:
        sys.exit(returncode)


def list_directory(path):
    for entry in sorted(os.scandir(path), key=lambda entry: os.fsencode(entry.name)):
        info = entry.stat(follow_symlinks=False)
        target = f" -> {os.readlink(entry.path)}" if entry.is_symlink() else ""
        print(f"{stat.filemode(info.st_mode)} {info.st_size:>8} {entry.name}{target}")


def data_files(root):
    """Regular files below root, symlinks excluded, in the byte order of `find | sort`."""
    files = []
    for directory, _, names in os.walk(root):
        for name in names:
            path = os.path.join(directory, name)
            if stat.S_ISREG(os.lstat(path).st_mode):
                files.append(path)
    return sorted(files, key=os.fsencode)


def main(args):
    print(f"Load data scripts from {JOIN_DATA}:")
    list_directory(JOIN_DATA)

    for data_file in data_files(JOIN_DATA):
        print()
        run(["process-join-data", *args, data_file])

    if "UDM_API_USER" not in os.environ:
        print("Not forcing cache reload for users/user module UDM REST API because UDM_API_USER is unset")
    else:
        print("Forcing cache reload for users/user module UDM REST API to reload extended_attributes")
        reload_script = shutil.which("reload-udm-rest-api-cache.py")
        if reload_script is None:
            sys.exit("reload-udm-rest-api-cache.py not found on PATH")
        # The image has no /usr/bin/env for the script's shebang.
        run([sys.executable, reload_script])

    if os.environ.get("SET_STATUS_FLAG", "false") == "true":
        print("Set data-loader status flag")
        run(["process-join-data", *args, STATUS_FLAG_FILE])


if __name__ == "__main__":
    main(sys.argv[1:])
