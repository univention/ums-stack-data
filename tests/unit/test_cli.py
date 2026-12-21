# SPDX-License-Identifier: AGPL-3.0-only
# SPDX-FileCopyrightText: 2024-2025 Univention GmbH

import logging
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from univention.data_loader import cli

runner = CliRunner()


DEFAULT_ENV = {
    "UDM_API_URL": "stub_url",
    "UDM_API_USER": "stub_user",
    "UDM_API_PASSWORD_FILE": "stub_password",
}


stub_context = {"stub_name": "stub_value"}
stub_context2 = {"stub_name2": "stub_value2"}

udm_api_url = "stub_udm_api_url"
udm_api_user = "stub_udm_api_user"
udm_api_password = "stub_udm_api_password"
udm_api_password_file = "stub_udm_api_password_file"


def test_shows_help_information():
    result = runner.invoke(cli.cli_app, ["--help"])
    assert result.exit_code == 0


@patch("univention.data_loader.cli.process_template.run")
@patch("univention.data_loader.cli._connect_to_udm")
class TestCliArguments:
    def test_accepts_filename_as_argument(self, mock_udm, mock_run):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml"],
            env=DEFAULT_ENV,
        )

        mock_run.assert_called_once()
        assert mock_run.call_args[0][1] == "examples/example-data.yaml"
        assert result.exit_code == 0

    def test_accepts_template_extension_as_option(self, mock_udm, mock_run):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml", "--template-extension", ".j2"],
            env=DEFAULT_ENV,
        )

        assert mock_run.call_args.kwargs["template_extension"] == ".j2"
        assert result.exit_code == 0

    @patch("univention.data_loader.cli.load_context", return_value=stub_context)
    def test_accepts_template_context_as_option(
        self,
        mock_load_context,
        mock_udm,
        mock_run,
    ):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml", "--template-context", "context.yaml"],
            env=DEFAULT_ENV,
        )

        mock_load_context.assert_called_once_with("context.yaml")
        assert mock_run.call_args.kwargs["template_context"] == stub_context
        assert result.exit_code == 0

    @patch(
        "univention.data_loader.cli.load_context",
        side_effect=[stub_context, stub_context2],
    )
    def test_accepts_multiple_template_context_options(
        self,
        mock_load_context,
        mock_udm,
        mock_run,
    ):
        result = runner.invoke(
            cli.cli_app,
            [
                "examples/example-data.yaml",
                "--template-context",
                "context.yaml",
                "--template-context",
                "context2.yaml",
            ],
            env=DEFAULT_ENV,
        )

        expected_context = stub_context | stub_context2
        assert mock_run.call_args.kwargs["template_context"] == expected_context
        assert result.exit_code == 0


@patch("univention.data_loader.cli._connect_to_udm")
@patch(
    "univention.data_loader.cli.load_context",
    side_effect=[stub_context, stub_context2],
)
class TestLogging:
    def test_does_not_log_context_by_default(self, mock_load_context, mock_udm, caplog):
        with caplog.at_level(logging.DEBUG, logger="app"):
            result = runner.invoke(
                cli.cli_app,
                [
                    "examples/example-data.yaml",
                    "--template-context",
                    "context.yaml",
                    "--template-context",
                    "context2.yaml",
                ],
                env=DEFAULT_ENV,
            )

        assert "Merged context" not in caplog.text
        assert result.exit_code == 0

    def test_allows_to_log_the_context(self, mock_load_context, mock_udm, caplog):
        with caplog.at_level(logging.DEBUG, logger="app"):
            result = runner.invoke(
                cli.cli_app,
                [
                    "examples/example-data.yaml",
                    "--log-context",
                    "--template-context",
                    "context.yaml",
                    "--template-context",
                    "context2.yaml",
                ],
                env=DEFAULT_ENV,
            )

        assert "Merged context" in caplog.text
        assert result.exit_code == 0


@patch("univention.data_loader.cli._connect_to_udm")
@patch("univention.data_loader.cli.load_context", return_value=stub_context)
class TestContextRendering:
    def test_does_not_log_the_rendered_template_by_default(
        self,
        mock_load_context,
        mock_udm,
        caplog,
    ):
        with caplog.at_level(logging.DEBUG, logger="app"):
            result = runner.invoke(
                cli.cli_app,
                [
                    "examples/example-data.yaml",
                    "--template-context",
                    "context.yaml",
                ],
                env=DEFAULT_ENV,
            )

        assert "Rendered template" not in caplog.text
        assert result.exit_code == 0

    def test_allows_to_log_the_rendered_template(
        self,
        mock_load_context,
        mock_udm,
        caplog,
    ):
        with caplog.at_level(logging.DEBUG, logger="app"):
            result = runner.invoke(
                cli.cli_app,
                [
                    "examples/example-data.yaml",
                    "--log-template",
                    "--template-context",
                    "context.yaml",
                ],
                env=DEFAULT_ENV,
            )

        assert "Rendered template" in caplog.text
        assert result.exit_code == 0


@patch("univention.data_loader.cli.UDM")
@patch("univention.data_loader.cli.read_from_file", return_value=udm_api_password)
@patch("univention.data_loader.cli.process_template.run")
class TestUDMConfig:
    def test_allows_to_configure_the_udm_connection_via_cli(
        self,
        mock_run,
        mock_read_from_file,
        mock_udm_client,
    ):
        result = runner.invoke(
            cli.cli_app,
            [
                "examples/example-data.yaml",
                "--udm-api-url",
                udm_api_url,
                "--udm-api-user",
                udm_api_user,
                "--udm-api-password-file",
                udm_api_password_file,
            ],
            catch_exceptions=False,
        )

        mock_read_from_file.assert_called_once_with(udm_api_password_file)
        mock_udm_client.http.assert_called_once_with(
            udm_api_url,
            udm_api_user,
            udm_api_password,
        )
        assert result.exit_code == 0

    def test_configures_udm_connection_based_on_environment_variables(
        self,
        mock_run,
        mock_read_from_file,
        mock_udm_client,
    ):
        env = {
            "UDM_API_URL": udm_api_url,
            "UDM_API_USER": udm_api_user,
            "UDM_API_PASSWORD_FILE": udm_api_password_file,
        }

        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml"],
            catch_exceptions=False,
            env=env,
        )

        mock_read_from_file.assert_called_once_with(udm_api_password_file)
        mock_udm_client.http.assert_called_once_with(
            udm_api_url,
            udm_api_user,
            udm_api_password,
        )
        assert result.exit_code == 0


@patch("univention.data_loader.cli.udm_cache.reload")
@patch("univention.data_loader.cli.read_from_file", return_value="stub_password\n")
@patch("univention.data_loader.cli.process_template.run")
@patch("univention.data_loader.cli._connect_to_udm")
class TestProcessingSteps:
    def _env(self, **extra):
        return {**DEFAULT_ENV, "UDM_API_PORT": "", "SET_STATUS_FLAG": "", **extra}

    def _processed(self, mock_run):
        return [call.args[1] for call in mock_run.call_args_list]

    def test_processes_several_directories_with_one_udm_connection(
        self,
        mock_connect,
        mock_run,
        mock_read,
        mock_reload,
        tmp_path,
    ):
        (tmp_path / "chart").mkdir()
        (tmp_path / "extensions").mkdir()
        (tmp_path / "chart/10-a.yaml").write_text("---\n")
        (tmp_path / "extensions/20-b.yaml").write_text("---\n")

        result = runner.invoke(
            cli.cli_app,
            [str(tmp_path / "chart"), str(tmp_path / "extensions")],
            env=self._env(),
            catch_exceptions=False,
        )

        assert result.exit_code == 0
        mock_connect.assert_called_once()
        assert self._processed(mock_run) == [
            str(tmp_path / "chart/10-a.yaml"),
            str(tmp_path / "extensions/20-b.yaml"),
        ]
        mock_reload.assert_not_called()

    def test_reloads_the_udm_cache_after_the_data_files(self, mock_connect, mock_run, mock_read, mock_reload):
        calls = []
        mock_run.side_effect = lambda udm, filename, **kwargs: calls.append(("run", filename))
        mock_reload.side_effect = lambda *args: calls.append(("reload", args))

        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml", "--reload-udm-rest-api-cache"],
            env=self._env(UDM_API_PORT="9979"),
            catch_exceptions=False,
        )

        assert result.exit_code == 0
        assert calls == [
            ("run", "examples/example-data.yaml"),
            ("reload", ("stub_url", "9979", "stub_user", "stub_password")),
        ]

    def test_refuses_the_cache_reload_without_a_port(self, mock_connect, mock_run, mock_read, mock_reload):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml", "--reload-udm-rest-api-cache"],
            env=self._env(),
        )

        assert result.exit_code != 0
        mock_run.assert_not_called()

    @pytest.mark.parametrize("args, env", [(["--set-status-flag"], {}), ([], {"SET_STATUS_FLAG": "true"})])
    def test_sets_the_status_flag_last(self, mock_connect, mock_run, mock_read, mock_reload, args, env):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml", "--reload-udm-rest-api-cache", *args],
            env=self._env(UDM_API_PORT="9979", **env),
            catch_exceptions=False,
        )

        assert result.exit_code == 0
        processed = self._processed(mock_run)
        assert processed[0] == "examples/example-data.yaml"
        assert processed[1].endswith("/univention/data_loader/set-data-loader-status-flag.yaml")
        assert "ldapBaseDn" in Path(processed[1]).read_text()
        assert len(processed) == 2

    @pytest.mark.parametrize("env", [{}, {"SET_STATUS_FLAG": "false"}])
    def test_skips_the_status_flag_by_default(self, mock_connect, mock_run, mock_read, mock_reload, env):
        result = runner.invoke(
            cli.cli_app,
            ["examples/example-data.yaml"],
            env=self._env(**env),
            catch_exceptions=False,
        )

        assert result.exit_code == 0
        assert self._processed(mock_run) == ["examples/example-data.yaml"]

    def test_a_failing_data_file_stops_the_run(self, mock_connect, mock_run, mock_read, mock_reload, tmp_path):
        for name in ("a.yaml", "b.yaml", "c.yaml"):
            (tmp_path / name).write_text("---\n")
        mock_run.side_effect = [None, RuntimeError("stub failure")]

        result = runner.invoke(
            cli.cli_app,
            [str(tmp_path), "--reload-udm-rest-api-cache", "--set-status-flag"],
            env=self._env(UDM_API_PORT="9979"),
        )

        assert result.exit_code != 0
        assert self._processed(mock_run) == [str(tmp_path / "a.yaml"), str(tmp_path / "b.yaml")]
        mock_reload.assert_not_called()
