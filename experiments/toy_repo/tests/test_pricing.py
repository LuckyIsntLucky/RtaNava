from shop.pricing import base_price, discount, price


def test_base_price(pen):
    assert base_price(pen) == 200


def test_book_discount(book):
    assert discount(book) == 100


def test_price_includes_tax(book):
    assert price(book) == 990
