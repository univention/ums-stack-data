#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2023-2025 Univention GmbH


import logging
from importlib import resources
from typing import Annotated

import typer
import yaml

from univention.admin.rest.client import UDM

from . import data_files, process_template, udm_cache

log = logging.getLogger("app")

STATUS_FLAG_FILE = "set-data-loader-status-flag.yaml"


cli_app = typer.Typer(pretty_exceptions_enable=False)


@cli_app.command()
def main(
    paths: Annotated[
        list[str],
        typer.Argument(
            help=(
                "Data files and directories to process. "
                "The files below all directories run in the order of their relative names, "
                "and a later path replaces a file of the same name from an earlier one."
            ),
        ),
    ],
    udm_api_url: Annotated[
        str,
        typer.Option(
            envvar="UDM_API_URL",
            help="URL to the UDM Rest API",
        ),
    ],
    udm_api_user: Annotated[
        str,
        typer.Option(
            envvar="UDM_API_USER",
            help="Username to use when connecting to the UDM Rest API",
        ),
    ],
    udm_api_password_file: Annotated[
        str,
        typer.Option(
            envvar="UDM_API_PASSWORD_FILE",
            help="File containing the password to connect to the UDM Rest API",
        ),
    ],
    log_context: Annotated[
        bool,
        typer.Option(help="Log the context values. This may log out sensitive data."),
    ] = False,
    log_template: Annotated[
        bool,
        typer.Option(
            help="Log the rendered template. This may log out sensitive data.",
        ),
    ] = False,
    template_context: Annotated[
        list[str] | None,
        typer.Option(help="Load the template context from this YAML file."),
    ] = None,
    template_extension: Annotated[
        str | None,
        typer.Option(
            help="Restrict template processing to a specific filename extension",
        ),
    ] = None,
    reload_udm_rest_api_cache: Annotated[
        bool,
        typer.Option(help="Reload the users/user module cache of every UDM REST API pod after the data files."),
    ] = False,
    udm_api_port: Annotated[
        str | None,
        typer.Option(envvar="UDM_API_PORT", help="Port of the UDM REST API pods, for the cache reload"),
    ] = None,
    set_status_flag: Annotated[
        bool,
        typer.Option(envvar="SET_STATUS_FLAG", help="Mark the data as loaded in LDAP after all other steps."),
    ] = False,
):
    logging.basicConfig(level=logging.INFO)
    log.setLevel(logging.DEBUG)

    context = load_and_merge_contexts(template_context) if template_context else {}
    if log_context:
        log.debug("Merged context\n%s", yaml.safe_dump(context))

    if reload_udm_rest_api_cache and not udm_api_port:
        raise typer.BadParameter("--reload-udm-rest-api-cache needs --udm-api-port or UDM_API_PORT")

    udm = _connect_to_udm(udm_api_url, udm_api_user, udm_api_password_file)

    def process(filename):
        process_template.run(
            udm,
            filename,
            template_context=context,
            template_extension=template_extension,
            log_template=log_template,
        )

    for filename in data_files.collect(paths):
        process(filename)

    if reload_udm_rest_api_cache:
        log.info("Reloading the users/user module cache of the UDM REST API to pick up extended attributes")
        udm_api_password = read_from_file(udm_api_password_file).strip()
        udm_cache.reload(udm_api_url, udm_api_port, udm_api_user, udm_api_password)

    if set_status_flag:
        log.info("Setting the data-loader status flag")
        with resources.as_file(resources.files(__package__) / STATUS_FLAG_FILE) as status_flag_file:
            process(str(status_flag_file))


def read_from_file(filename):
    with open(filename) as input_file:
        content = input_file.read()
    return content


def load_and_merge_contexts(filenames: list[str]) -> dict:
    contexts = [load_context(filename) for filename in filenames]
    result = {}
    for context in contexts:
        deep_merge(result, context)
    return result


def load_context(filename):
    log.info("Reading context from file %s", filename)
    content = read_from_file(filename)
    return yaml.safe_load(content)


def deep_merge(target, source):
    for key, value in source.items():
        if isinstance(value, dict):
            sub_target = target.setdefault(key, {})
            deep_merge(sub_target, value)
        else:
            target[key] = value


def _connect_to_udm(udm_api_url, udm_api_user, udm_api_password_file):
    log.info("Connecting to UDM API at URL %s", udm_api_url)
    udm_api_password = read_from_file(udm_api_password_file)
    udm = UDM.http(udm_api_url, udm_api_user, udm_api_password)
    return udm


def run():
    cli_app(standalone_mode=False)


if __name__ == "__main__":
    run()
