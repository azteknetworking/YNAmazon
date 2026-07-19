"""Tests for loguru configuration: stderr default + optional file sink via YNA_LOG_FILE."""

from unittest.mock import patch

import ynamazon.main as main_module
from ynamazon.main import configure_logging


def _reset_configured_state():
    main_module._configured_log_file = main_module._UNCONFIGURED


def test_configure_logging_adds_file_sink_when_log_file_given(tmp_path):
    _reset_configured_state()
    log_file = str(tmp_path / "ynamazon.log")

    with patch("ynamazon.main.logger") as mock_logger:
        configure_logging(log_file=log_file)

    mock_logger.add.assert_called_once()
    args, _kwargs = mock_logger.add.call_args
    assert args[0] == log_file

    _reset_configured_state()


def test_configure_logging_no_file_sink_when_no_log_file():
    _reset_configured_state()

    with patch("ynamazon.main.logger") as mock_logger:
        configure_logging(log_file=None)

    mock_logger.add.assert_not_called()

    _reset_configured_state()


def test_configure_logging_is_idempotent_for_same_file(tmp_path):
    _reset_configured_state()
    log_file = str(tmp_path / "ynamazon.log")

    with patch("ynamazon.main.logger") as mock_logger:
        configure_logging(log_file=log_file)
        configure_logging(log_file=log_file)

    mock_logger.add.assert_called_once()

    _reset_configured_state()


def test_configure_logging_falls_back_to_settings_log_file():
    _reset_configured_state()

    with (
        patch("ynamazon.main.logger") as mock_logger,
        patch("ynamazon.main.settings") as mock_settings,
    ):
        mock_settings.log_file = "/tmp/from-settings.log"
        configure_logging()

    mock_logger.add.assert_called_once()
    args, _kwargs = mock_logger.add.call_args
    assert args[0] == "/tmp/from-settings.log"

    _reset_configured_state()
