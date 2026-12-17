from shop import constants
from shop.pricing import price


def add_item(cart, item):
    if len(cart) >= constants.MAX_ITEMS:
        raise ValueError("cart is full")
    cart.append(item)
    return cart


def total(cart):
    return sum(price(i) for i in cart)


def count(cart):
    return len(cart)
