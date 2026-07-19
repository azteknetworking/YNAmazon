from unittest.mock import MagicMock

import pytest
from amazonorders.session import AmazonSession

from ynamazon.amazon_transactions import AmazonConfig, AmazonTransactionRetriever
from ynamazon.exceptions import AmazonAuthError


def _build_retriever(mock_session: AmazonSession) -> AmazonTransactionRetriever:
    amazon_config = MagicMock(spec=AmazonConfig)
    amazon_config.amazon_session.return_value = mock_session

    return AmazonTransactionRetriever(amazon_config=amazon_config)


def test_session_raises_auth_error_when_not_authenticated():
    mock_session = MagicMock(spec=AmazonSession)
    mock_session.is_authenticated = False

    retriever = _build_retriever(mock_session)

    with pytest.raises(AmazonAuthError):
        retriever._session()

    mock_session.login.assert_called_once()


def test_session_returns_session_when_authenticated():
    mock_session = MagicMock(spec=AmazonSession)
    mock_session.is_authenticated = True

    retriever = _build_retriever(mock_session)

    result = retriever._session()

    assert result is mock_session
