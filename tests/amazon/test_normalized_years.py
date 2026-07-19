from datetime import date
from unittest.mock import patch

from ynamazon.amazon_transactions import AmazonTransactionRetriever


def test_normalized_years_none_returns_string_year():
    mock_current_year = 2024

    with patch("ynamazon.amazon_transactions.date", autospec=True) as mock_date:
        mock_date.today.return_value.year = mock_current_year
        result = AmazonTransactionRetriever._normalized_years(None)

    assert result == [str(mock_current_year)]
    assert isinstance(result[0], str)
