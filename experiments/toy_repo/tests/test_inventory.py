from shop.inventory import in_stock


def test_in_stock():
    assert in_stock("A1")
    assert not in_stock("B2")
