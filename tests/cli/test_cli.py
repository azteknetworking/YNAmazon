from unittest.mock import patch

from typer.testing import CliRunner

from ynamazon.cli.cli import cli

runner = CliRunner()


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_force_refresh_flag_not_passed_to_amazon_config(
    mock_amazon_config, mock_process_transactions
):
    result = runner.invoke(cli, ["ynamazon", "--force-refresh-amazon"])

    assert result.exit_code == 0, result.output
    _, config_kwargs = mock_amazon_config.call_args
    assert "force_refresh_amazon" not in config_kwargs


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_force_refresh_flag_reaches_process_transactions(
    mock_amazon_config, mock_process_transactions
):
    result = runner.invoke(cli, ["ynamazon", "--force-refresh-amazon"])

    assert result.exit_code == 0, result.output
    _, call_kwargs = mock_process_transactions.call_args
    assert call_kwargs["force_refresh_amazon"] is True


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_default_force_refresh_is_false(
    mock_amazon_config, mock_process_transactions
):
    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 0, result.output
    _, call_kwargs = mock_process_transactions.call_args
    assert call_kwargs["force_refresh_amazon"] is False
