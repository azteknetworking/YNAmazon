"""Tests for the non-interactive settings additions: env var names and defaults."""

import os
from unittest.mock import patch

from ynamazon.main import ProcessSummary
from ynamazon.settings import Settings

REQUIRED_ENV = {
    "ynab_api_key": "test-ynab-key",
    "ynab_budget_id": "test-budget-id",
    "amazon_user": "test@example.com",
    "amazon_password": "test-password",
}


def _build_settings(**extra_env: str) -> Settings:
    env = {**REQUIRED_ENV, **extra_env}
    with patch.dict(os.environ, env, clear=False):
        return Settings(_env_file=None)  # pyright: ignore[reportCallIssue]


def test_match_date_tolerance_days_defaults_to_3():
    settings = _build_settings()
    assert settings.match_date_tolerance_days == 3


def test_assume_yes_defaults_to_false():
    settings = _build_settings()
    assert settings.assume_yes is False


def test_assume_yes_env_var_is_yna_assume_yes():
    settings = _build_settings(YNA_ASSUME_YES="true")
    assert settings.assume_yes is True


def test_dry_run_defaults_to_false():
    settings = _build_settings()
    assert settings.dry_run is False


def test_dry_run_env_var_is_yna_dry_run():
    settings = _build_settings(YNA_DRY_RUN="true")
    assert settings.dry_run is True


def test_log_file_defaults_to_none():
    settings = _build_settings()
    assert settings.log_file is None


def test_log_file_env_var_is_yna_log_file():
    settings = _build_settings(YNA_LOG_FILE="/var/log/ynamazon.log")
    assert settings.log_file == "/var/log/ynamazon.log"


def test_ynab_payee_name_defaults_to_amazon():
    settings = _build_settings()
    assert settings.ynab_payee_name == "Amazon"


def test_ynab_payee_name_env_var_override():
    settings = _build_settings(YNAB_PAYEE_NAME="Amazon.com")
    assert settings.ynab_payee_name == "Amazon.com"


def test_yna_processed_flag_color_defaults_to_green():
    settings = _build_settings()
    assert settings.yna_processed_flag_color == "green"


def test_yna_processed_flag_color_env_var_override():
    settings = _build_settings(YNA_PROCESSED_FLAG_COLOR="blue")
    assert settings.yna_processed_flag_color == "blue"


def test_old_payee_flip_settings_are_still_accepted():
    """Old payee-flip env vars must still parse without error (legacy .env files)."""
    settings = _build_settings(
        YNAB_PAYEE_NAME_TO_BE_PROCESSED="Amazon - Needs Memo",
        YNAB_PAYEE_NAME_PROCESSING_COMPLETED="Amazon",
    )
    assert settings.ynab_payee_name_to_be_processed == "Amazon - Needs Memo"
    assert settings.ynab_payee_name_processing_completed == "Amazon"


def test_process_summary_log_format(capsys):
    """The end-of-run summary line must match `matched=N updated=N skipped_no_match=N skipped_date=N`."""
    import io

    from loguru import logger

    summary = ProcessSummary(matched=3, updated=2, skipped_no_match=1, skipped_date=4)

    buffer = io.StringIO()
    sink_id = logger.add(buffer, format="{message}")
    try:
        summary.log_summary()
    finally:
        logger.remove(sink_id)

    output = buffer.getvalue()
    assert "matched=3 updated=2 skipped_no_match=1 skipped_date=4" in output
