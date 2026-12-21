# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2023-2026 Univention GmbH

"""Reload the users/user module cache of every UDM REST API pod, so that new extended attributes show up."""

import logging
from urllib.parse import urlparse

import dns.resolver
import requests

log = logging.getLogger(__name__)

# Seconds per request, so that a hanging pod cannot stall the Job.
REQUEST_TIMEOUT = 30


def reload(udm_api_url: str, udm_api_port: str, udm_api_user: str, udm_api_password: str):
    for ip in _discover_pod_ips(urlparse(udm_api_url).hostname):
        _reload_pod_cache(ip, udm_api_port, udm_api_user, udm_api_password)


def _discover_pod_ips(hostname):
    return [ip.address for ip in dns.resolver.resolve(hostname, "A", search=True)]


def _reload_pod_cache(ip, port, user, password):
    log.info("Refreshing cache for %s", ip)
    response = requests.get(
        f"http://{ip}:{port}/univention/udm/users/user/add",
        auth=(user, password),
        headers={"Accept": "application/json"},
        timeout=REQUEST_TIMEOUT,
    )
    if response.status_code == 200:
        log.info("Cache refreshed")
    else:
        log.error("Failed to refresh cache: %s", response.text)
