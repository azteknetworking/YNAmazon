from unittest.mock import patch

from typer.testing import CliRunner

from ynamazon.cli.cli import cli
from ynamazon.exceptions import AmazonAuthError, YnabSetupError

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


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_yes_flag_reaches_process_transactions(mock_amazon_config, mock_process_transactions):
    result = runner.invoke(cli, ["ynamazon", "--yes"])

    assert result.exit_code == 0, result.output
    _, call_kwargs = mock_process_transactions.call_args
    assert call_kwargs["assume_yes"] is True


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_dry_run_flag_reaches_process_transactions(
    mock_amazon_config, mock_process_transactions
):
    result = runner.invoke(cli, ["ynamazon", "--dry-run"])

    assert result.exit_code == 0, result.output
    _, call_kwargs = mock_process_transactions.call_args
    assert call_kwargs["dry_run"] is True


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_default_yes_and_dry_run_are_none(mock_amazon_config, mock_process_transactions):
    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 0, result.output
    _, call_kwargs = mock_process_transactions.call_args
    assert call_kwargs["assume_yes"] is None
    assert call_kwargs["dry_run"] is None


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_exit_code_1_on_amazon_auth_error(mock_amazon_config, mock_process_transactions):
    mock_process_transactions.side_effect = AmazonAuthError("Failed to authenticate with Amazon.")

    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 1, result.output


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_exit_code_2_on_other_error(mock_amazon_config, mock_process_transactions):
    mock_process_transactions.side_effect = RuntimeError("boom")

    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 2, result.output


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_exit_code_0_on_success(mock_amazon_config, mock_process_transactions):
    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 0, result.output


@patch("ynamazon.cli.cli.process_transactions")
@patch("ynamazon.cli.cli.AmazonConfig")
def test_ynamazon_exit_code_2_on_ynab_setup_error(mock_amazon_config, mock_process_transactions):
    """A misconfigured YNAB setup must not exit 0, or cron alerting never fires."""
    mock_process_transactions.side_effect = YnabSetupError("Configured payee name not found.")

    result = runner.invoke(cli, ["ynamazon"])

    assert result.exit_code == 2, result.output
