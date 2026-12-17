STOCK = {"A1": 3, "B2": 0}


def in_stock(sku):
    return STOCK.get(sku, 0) > 0
