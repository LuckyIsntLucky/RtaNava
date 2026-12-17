from shop.payment import charge, validate_card


def test_validate_card():
    assert validate_card("1234 5678 9012 3456")
    assert not validate_card("123")


def test_charge_receipt():
    assert charge(1050, "1234567890123456")["receipt"] == "Charged $10.50"
