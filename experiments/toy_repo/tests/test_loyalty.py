from shop.loyalty import points_multiplier


def test_gold_multiplier():
    assert points_multiplier("gold") == 3
