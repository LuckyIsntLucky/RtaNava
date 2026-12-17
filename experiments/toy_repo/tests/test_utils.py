from shop.utils import format_money


def test_format_money():
    assert format_money(5) == "$0.05"
