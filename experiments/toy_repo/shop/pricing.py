from shop import config


def base_price(item):
    return item["price_cents"]


def discount(item):
    if item.get("category") == "book":
        return 100
    return 0


def price(item):
    net = base_price(item) - discount(item)
    return net + int(net * config.tax_rate())
