"""Tests for the non-interactive behavior of process_transactions().

Covers: date-tolerance matching, --yes/assume_yes prompt-skipping, dry-run
no-write behavior, and the "skip if memo already set" defensive rule.
"""

from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from polyfactory.factories.pydantic_factory import ModelFactory

from ynamazon.amazon_transactions import AmazonTransactionWithOrderInfo
from ynamazon.main import process_transactions
from ynamazon.ynab_transactions import TempYnabTransaction


class YnabTranFactory(ModelFactory[TempYnabTransaction]): ...


class AmazonTranFactory(ModelFactory[AmazonTransactionWithOrderInfo]): ...


TODAY = date(2026, 1, 15)


def make_ynab_tran(*, var_date: date, amount_decimal: float, memo: str | None = None):
    tran = YnabTranFactory.build(type="transaction", debt_transaction_type=None, flag_color=None)
    tran.var_date = var_date
    # YNAB stores amounts in milliunits; outflows are negative.
    tran.amount = round(amount_decimal * -1000)
    tran.memo = memo
    return tran


def make_amazon_tran(
    *,
    completed_date: date,
    transaction_total: float,
    order_total: float | None = None,
):
    tran = AmazonTranFactory.build(items=[])
    tran.completed_date = completed_date
    tran.transaction_total = transaction_total
    tran.order_total = order_total if order_total is not None else transaction_total
    tran.items = []
    return tran


def _run(
    ynab_tran,
    amazon_tran,
    *,
    assume_yes: bool = False,
    dry_run: bool = False,
    confirm_side_effect=None,
):
    """Runs process_transactions with a single YNAB/Amazon transaction pair mocked in."""
    mock_payee = MagicMock()
    mock_payee.id = "payee-id"

    with (
        patch("ynamazon.main.get_ynab_transactions") as mock_get_ynab,
        patch("ynamazon.main.AmazonTransactionRetriever") as mock_retriever_cls,
        patch("ynamazon.main.update_ynab_transaction") as mock_update,
        patch("ynamazon.main.Confirm") as mock_confirm,
    ):
        mock_get_ynab.return_value = ([ynab_tran], mock_payee)
        mock_retriever_cls.return_value.get_amazon_transactions.return_value = [amazon_tran]
        if confirm_side_effect is not None:
            mock_confirm.ask.side_effect = confirm_side_effect
        else:
            mock_confirm.ask.return_value = True

        summary = process_transactions(
            amazon_config=MagicMock(),
            ynab_config=MagicMock(),
            budget_id="budget-id",
            assume_yes=assume_yes,
            dry_run=dry_run,
        )

    return summary, mock_update, mock_confirm


class TestDateTolerance:
    def test_date_within_tolerance_matches_without_date_prompt(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=2), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran)

        # Only the memo-update prompt should have fired; no date-mismatch prompt.
        assert mock_confirm.ask.call_count == 1
        mock_update.assert_called_once()
        assert summary.matched == 1
        assert summary.updated == 1
        assert summary.skipped_date == 0

    def test_date_exactly_at_tolerance_boundary_matches(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=3), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran)

        assert mock_confirm.ask.call_count == 1
        mock_update.assert_called_once()
        assert summary.skipped_date == 0

    def test_date_outside_tolerance_prompts_when_interactive(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=4), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(
            ynab_tran, amazon_tran, confirm_side_effect=[False]
        )

        mock_confirm.ask.assert_called_once()
        mock_update.assert_not_called()
        assert summary.skipped_date == 1
        assert summary.updated == 0

    def test_date_outside_tolerance_confirmed_by_user_still_updates(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=4), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(
            ynab_tran, amazon_tran, confirm_side_effect=[True, True]
        )

        assert mock_confirm.ask.call_count == 2
        mock_update.assert_called_once()
        assert summary.updated == 1
        assert summary.skipped_date == 0


class TestAssumeYes:
    def test_assume_yes_auto_accepts_within_tolerance_without_prompting(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=1), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran, assume_yes=True)

        mock_confirm.ask.assert_not_called()
        mock_update.assert_called_once()
        assert summary.updated == 1

    def test_assume_yes_skips_outside_tolerance_without_prompting(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(
            completed_date=TODAY + timedelta(days=10), transaction_total=10.00
        )

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran, assume_yes=True)

        mock_confirm.ask.assert_not_called()
        mock_update.assert_not_called()
        assert summary.skipped_date == 1
        assert summary.updated == 0

    def test_assume_yes_skips_memo_prompt(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=10.00)

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran, assume_yes=True)

        mock_confirm.ask.assert_not_called()
        mock_update.assert_called_once()


class TestDryRun:
    def test_dry_run_does_not_write(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=10.00)

        summary, mock_update, mock_confirm = _run(
            ynab_tran, amazon_tran, assume_yes=True, dry_run=True
        )

        mock_update.assert_not_called()
        assert summary.updated == 1

    def test_dry_run_shows_planned_flag_change(self, capsys):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=10.00)

        with patch("ynamazon.main.settings") as mock_settings:
            mock_settings.assume_yes = False
            mock_settings.dry_run = False
            mock_settings.match_date_tolerance_days = 3
            mock_settings.yna_processed_flag_color = "green"
            mock_settings.log_file = None
            summary, mock_update, mock_confirm = _run(
                ynab_tran, amazon_tran, assume_yes=True, dry_run=True
            )

        mock_update.assert_not_called()
        captured = capsys.readouterr()
        assert "green" in captured.out
        assert "flag" in captured.out.lower()


class TestExistingMemoSkip:
    def test_transaction_with_existing_memo_is_skipped(self):
        ynab_tran = make_ynab_tran(
            var_date=TODAY, amount_decimal=10.00, memo="already has a memo"
        )
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=10.00)

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran, assume_yes=True)

        mock_update.assert_not_called()
        assert summary.matched == 1
        assert summary.updated == 0

    def test_transaction_with_existing_memo_still_prompts_in_interactive_mode(self):
        """Without --yes, the existing-memo defensive skip must not apply.

        The original behavior of prompting the user via Confirm.ask is preserved.
        """
        ynab_tran = make_ynab_tran(
            var_date=TODAY, amount_decimal=10.00, memo="already has a memo"
        )
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=10.00)

        summary, mock_update, mock_confirm = _run(
            ynab_tran, amazon_tran, assume_yes=False, confirm_side_effect=[True]
        )

        mock_confirm.ask.assert_called_once()
        mock_update.assert_called_once()
        assert summary.matched == 1
        assert summary.updated == 1


class TestNoMatch:
    def test_no_amazon_match_is_counted(self):
        ynab_tran = make_ynab_tran(var_date=TODAY, amount_decimal=10.00)
        amazon_tran = make_amazon_tran(completed_date=TODAY, transaction_total=99.99)

        summary, mock_update, mock_confirm = _run(ynab_tran, amazon_tran, assume_yes=True)

        mock_update.assert_not_called()
        assert summary.matched == 0
        assert summary.skipped_no_match == 1
