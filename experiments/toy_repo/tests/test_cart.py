import pytest
from shop.cart import add_item, count, total


def test_total(book, pen):
    assert total([book, pen]) == 990 + 220


def test_count(book):
    assert count(add_item([], book)) == 1


def test_cart_limit(pen):
    cart = []
    for _ in range(5):
        add_item(cart, pen)
    with pytest.raises(ValueError):
        add_item(cart, pen)
