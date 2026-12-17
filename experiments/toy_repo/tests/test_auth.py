from shop.auth import is_admin, login


def test_login():
    assert login("bob", "secret")
    assert not login("bob", "nope")


def test_admin():
    assert is_admin("alice")
    assert not is_admin("bob")
