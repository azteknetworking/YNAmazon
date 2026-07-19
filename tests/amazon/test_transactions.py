import functools
from datetime import date, timedelta
from typing import TYPE_CHECKING
from unittest.mock import MagicMock, patch

import pytest
from amazonorders.entity.item import Item
from amazonorders.entity.order import Order
from amazonorders.session import AmazonSession
from faker import Faker

from ynamazon.amazon_transactions import (  # type: ignore[import-untyped]
    AmazonConfig,
    AmazonTransactionRetriever,
)

if TYPE_CHECKING:
    from amazonorders.orders import AmazonOrders

fake = Faker()


@pytest.fixture
def mock_session():
    session = MagicMock(spec=AmazonSession)
    session.is_authenticated = True
    return session


@pytest.fixture
def mock_orders():
    order1 = MagicMock(spec=Order)
    order1.order_number = "123"
    order1.order_placed_date = date(2022, 1, 1)
    order1.grand_total = 100.00

    order2 = MagicMock(spec=Order)
    order2.order_number = "456"
    order2.order_placed_date = date(2023, 1, 1)
    order2.grand_total = 200.00

    return [order1, order2]


class FakeItem:
    def __init__(self):
        self.title = fake.sentence()
        self.link = fake.url()
        self.price = fake.random_number(digits=2) + 0.99
        self.seller = "Fake Seller"
        self.condition = "New"
        self.return_eligible_date = date(2023, 1, 1) + timedelta(days=30)
        self.image_link = fake.image_url()
        self.quantity = fake.random_int(min=1, max=5)


def batch_create_items(size: int, **kwargs) -> list[Item]:
    items = []
    for _ in range(size):
        item = MagicMock(spec=Item)
        item.title = fake.sentence()
        item.link = fake.url()
        item.price = fake.random_number(digits=2) + 0.99
        item.seller = "Fake Seller"
        item.condition = "New"
        item.return_eligible_date = date(2023, 1, 1) + timedelta(days=30)
        item.image_link = fake.image_url()
        item.quantity = fake.random_int(min=1, max=5)
        items.append(item)

    return items


@pytest.fixture
def mock_amazon_many_items():
    order = MagicMock(spec=Order)
    order.order_number = "567"
    order.order_placed_date = date(2023, 1, 1)
    order.grand_total = 200.00
    order.items = batch_create_items(size=5)

    return order


def side_effect(year, *, mock_orders: list[Order]) -> Order:
    if year == "2022":
        return [mock_orders[0]]
    elif year == "2023":
        return [mock_orders[1]]
    return []


def _build_retriever(
    mock_session: AmazonSession, order_years: list[str] | None = None
) -> AmazonTransactionRetriever:
    """Build a retriever whose AmazonConfig hands back `mock_session`.

    `AmazonTransactionRetriever._amazon_orders()` (an instance method) replaced the
    old standalone `_fetch_amazon_order_history(session, years)` function these tests
    used to target; this helper adapts the existing test fixtures to the current API.
    """
    amazon_config = MagicMock(spec=AmazonConfig)
    amazon_config.amazon_session.return_value = mock_session

    return AmazonTransactionRetriever(amazon_config=amazon_config, order_years=order_years)


@patch("ynamazon.amazon_transactions.AmazonOrders")
def test_amazon_orders_with_years(
    mock_amazon_orders: "AmazonOrders",
    mock_session: AmazonSession,
    mock_orders: list[Order],
):
    side_effect_year = functools.partial(side_effect, mock_orders=mock_orders)
    mock_amazon_orders.return_value.get_order_history.side_effect = side_effect_year

    retriever = _build_retriever(mock_session, order_years=["2022", "2023"])
    result = retriever._amazon_orders()

    assert len(result) == 2
    assert result[0].order_number == "123"
    assert result[1].order_number == "456"
    mock_amazon_orders.return_value.get_order_history.assert_any_call(year="2022")
    mock_amazon_orders.return_value.get_order_history.assert_any_call(year="2023")


@patch(
    "ynamazon.amazon_transactions.AmazonOrders",
)
def test_amazon_orders_no_years(
    mock_amazon_orders: "AmazonOrders",
    mock_session: AmazonSession,
    mock_orders: list[Order],
):
    side_effect_year = functools.partial(side_effect, mock_orders=mock_orders)
    mock_amazon_orders.return_value.get_order_history.side_effect = side_effect_year

    mock_current_year = 2023

    with patch("ynamazon.amazon_transactions.date", autospec=True) as mock_date:
        mock_date.today.return_value.year = mock_current_year
        retriever = _build_retriever(mock_session, order_years=None)
        result = retriever._amazon_orders()

    assert len(result) == 1
    assert result[0].order_number == "456"
    mock_amazon_orders.return_value.get_order_history.assert_called_once_with(
        year=str(mock_current_year)
    )


# NOTE: the old `test_fetch_amazon_order_history_unauthenticated_session` test targeted
# a standalone `_fetch_amazon_order_history(session, ...)` function that took a
# pre-built session and raised `ValueError("Session must be authenticated.")` itself.
# That function no longer exists: authentication is now validated inside
# `AmazonTransactionRetriever._session()`, which raises `AmazonAuthError` instead (see
# `tests/amazon/test_session_auth.py::test_session_raises_auth_error_when_not_authenticated`).
# Deleted here as genuinely obsolete rather than adapted, since the behavior it checked
# now lives entirely in that other test.


@patch(
    "ynamazon.amazon_transactions.AmazonOrders",
)
def test_amazon_orders_several_items(
    mock_amazon_orders: "AmazonOrders",
    mock_amazon_many_items: Order,
    mock_session: AmazonSession,
):
    mock_amazon_orders.return_value.get_order_history.return_value = [
        mock_amazon_many_items
    ]

    retriever = _build_retriever(mock_session, order_years=["2023"])
    result = retriever._amazon_orders()

    assert len(result) == 1
    assert len(result[0].items) == 5
    assert result[0].order_number == "567"
