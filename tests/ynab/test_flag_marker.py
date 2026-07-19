"""Tests for the flag-based processed marker that replaces the payee-flip mechanism.

Selection: a transaction is selectable iff payee name == settings.ynab_payee_name
AND flag_color is null. This is enforced client-side (the YNAB API cannot query
by flag).

Completion: writing a memo also sets flag_color to settings.yna_processed_flag_color
in the same update, and never touches payee_id.
"""

from unittest.mock import MagicMock, patch

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from ynab.models.payee import Payee
from ynab.models.transaction_flag_color import TransactionFlagColor

from ynamazon.exceptions import YnabSetupError
from ynamazon.ynab_transactions import (
    TempYnabTransaction,
    TempYnabTransactions,
    get_ynab_transactions,
    update_ynab_transaction,
)


class PayeeFactory(ModelFactory[Payee]): ...


class TranFactory(ModelFactory[TempYnabTransaction]): ...


def _payee(name: str) -> Payee:
    payee = PayeeFactory.build()
    payee.name = name
    return payee


def _tran(*, payee_name: str, flag_color=None, approved: bool = False) -> TempYnabTransaction:
    tran = TranFactory.build(
        type="transaction", debt_transaction_type=None, approved=approved, flag_color=flag_color
    )
    tran.payee_name = payee_name
    return tran


class TestFlagBasedSelection:
    @patch("ynamazon.ynab_transactions.TempYnabTransactions.get_by_payee")
    @patch("ynamazon.ynab_transactions.Payees.get_by_budget")
    @patch("ynamazon.ynab_transactions.settings")
    def test_unflagged_transaction_with_matching_payee_is_selected(
        self, mock_settings, mock_get_by_budget, mock_get_by_payee
    ):
        mock_settings.ynab_payee_name = "Amazon"
        amazon_payee = _payee("Amazon")
        mock_payees = MagicMock()
        mock_payees.get_named_payee.return_value = amazon_payee
        mock_get_by_budget.return_value = mock_payees

        tran = _tran(payee_name="Amazon", flag_color=None)
        mock_get_by_payee.return_value = TempYnabTransactions(root=[tran])

        result, payee = get_ynab_transactions(configuration=MagicMock(), budget_id="budget-id")

        assert len(result) == 1
        assert result[0].id == tran.id
        assert payee.name == "Amazon"

    @pytest.mark.parametrize("flag_color", [c for c in TransactionFlagColor])
    @patch("ynamazon.ynab_transactions.TempYnabTransactions.get_by_payee")
    @patch("ynamazon.ynab_transactions.Payees.get_by_budget")
    @patch("ynamazon.ynab_transactions.settings")
    def test_any_flag_color_excludes_the_transaction(
        self, mock_settings, mock_get_by_budget, mock_get_by_payee, flag_color
    ):
        mock_settings.ynab_payee_name = "Amazon"
        amazon_payee = _payee("Amazon")
        mock_payees = MagicMock()
        mock_payees.get_named_payee.return_value = amazon_payee
        mock_get_by_budget.return_value = mock_payees

        tran = _tran(payee_name="Amazon", flag_color=flag_color)
        mock_get_by_payee.return_value = TempYnabTransactions(root=[tran])

        result, _ = get_ynab_transactions(configuration=MagicMock(), budget_id="budget-id")

        assert len(result) == 0

    @patch("ynamazon.ynab_transactions.TempYnabTransactions.get_by_payee")
    @patch("ynamazon.ynab_transactions.Payees.get_by_budget")
    @patch("ynamazon.ynab_transactions.settings")
    def test_mismatched_payee_name_excludes_the_transaction(
        self, mock_settings, mock_get_by_budget, mock_get_by_payee
    ):
        mock_settings.ynab_payee_name = "Amazon"
        amazon_payee = _payee("Amazon")
        mock_payees = MagicMock()
        mock_payees.get_named_payee.return_value = amazon_payee
        mock_get_by_budget.return_value = mock_payees

        # Defensive client-side check: even though the transaction was fetched
        # via the "Amazon" payee's ID, its (stale/mismatched) payee_name must
        # still be checked against settings.ynab_payee_name.
        tran = _tran(payee_name="Amazon - Needs Memo", flag_color=None)
        mock_get_by_payee.return_value = TempYnabTransactions(root=[tran])

        result, _ = get_ynab_transactions(configuration=MagicMock(), budget_id="budget-id")

        assert len(result) == 0

    @patch("ynamazon.ynab_transactions.TempYnabTransactions.get_by_payee")
    @patch("ynamazon.ynab_transactions.Payees.get_by_budget")
    @patch("ynamazon.ynab_transactions.settings")
    def test_selection_no_longer_uses_needs_memo_payee(
        self, mock_settings, mock_get_by_budget, mock_get_by_payee
    ):
        """Only the legacy 'Needs Memo' payee exists; lookup must fail.

        Selection now targets settings.ynab_payee_name ('Amazon'), not the old
        payee-flip 'to be processed' payee.
        """
        mock_settings.ynab_payee_name = "Amazon"
        needs_memo_payee = _payee("Amazon - Needs Memo")
        mock_payees = MagicMock()
        mock_payees.get_named_payee.side_effect = (
            lambda name: needs_memo_payee if name == "Amazon - Needs Memo" else None
        )
        mock_get_by_budget.return_value = mock_payees

        with pytest.raises(YnabSetupError):
            get_ynab_transactions(configuration=MagicMock(), budget_id="budget-id")


class TestFlagBasedCompletion:
    @patch("ynamazon.ynab_transactions.TransactionsApi")
    @patch("ynamazon.ynab_transactions.ApiClient")
    @patch("ynamazon.ynab_transactions.settings")
    def test_update_sets_memo_and_flag_color_without_touching_payee(
        self, mock_settings, mock_api_client_cls, mock_transactions_api_cls
    ):
        mock_settings.yna_processed_flag_color = "green"
        tran = _tran(payee_name="Amazon", flag_color=None)
        original_payee_id = tran.payee_id

        update_ynab_transaction(
            transaction=tran,
            memo="Widget from Amazon",
            configuration=MagicMock(),
            budget_id="budget-id",
        )

        mock_update_call = mock_transactions_api_cls.return_value.update_transaction
        mock_update_call.assert_called_once()
        _, kwargs = mock_update_call.call_args
        data = kwargs["data"]

        assert data.transaction.memo == "Widget from Amazon"
        assert data.transaction.flag_color == TransactionFlagColor.GREEN
        assert data.transaction.payee_id == original_payee_id

    @patch("ynamazon.ynab_transactions.TransactionsApi")
    @patch("ynamazon.ynab_transactions.ApiClient")
    @patch("ynamazon.ynab_transactions.settings")
    def test_update_flag_color_setting_is_configurable(
        self, mock_settings, mock_api_client_cls, mock_transactions_api_cls
    ):
        mock_settings.yna_processed_flag_color = "blue"
        tran = _tran(payee_name="Amazon", flag_color=None)

        update_ynab_transaction(
            transaction=tran,
            memo="Widget from Amazon",
            configuration=MagicMock(),
            budget_id="budget-id",
        )

        mock_update_call = mock_transactions_api_cls.return_value.update_transaction
        _, kwargs = mock_update_call.call_args
        assert kwargs["data"].transaction.flag_color == TransactionFlagColor.BLUE

    def test_update_ynab_transaction_no_longer_accepts_payee_id(self):
        """The write scope is memo + flag_color only; payee_id must not be a param."""
        import inspect

        params = inspect.signature(update_ynab_transaction).parameters
        assert "payee_id" not in params
