# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2026 Univention GmbH

from types import SimpleNamespace
from unittest.mock import patch

from univention.data_loader import udm_cache


@patch("univention.data_loader.udm_cache.requests.get")
@patch("univention.data_loader.udm_cache.dns.resolver.resolve")
def test_reloads_every_pod_behind_the_service_name(mock_resolve, mock_get):
    mock_resolve.return_value = [SimpleNamespace(address="10.0.0.1"), SimpleNamespace(address="10.0.0.2")]
    mock_get.return_value = SimpleNamespace(status_code=200, text="")

    udm_cache.reload("http://udm-rest-api:9979/udm/", "9979", "stub_user", "stub_password")

    mock_resolve.assert_called_once_with("udm-rest-api", "A", search=True)
    assert [call.args[0] for call in mock_get.call_args_list] == [
        "http://10.0.0.1:9979/univention/udm/users/user/add",
        "http://10.0.0.2:9979/univention/udm/users/user/add",
    ]
    for call in mock_get.call_args_list:
        assert call.kwargs["auth"] == ("stub_user", "stub_password")
        assert call.kwargs["timeout"] == udm_cache.REQUEST_TIMEOUT
