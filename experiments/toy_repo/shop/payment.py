from shop.utils import format_money


def validate_card(number):
    digits = [int(c) for c in number if c.isdigit()]
    return len(digits) == 16


def charge(amount_cents, card):
    if not validate_card(card):
        return {"ok": False, "error": "bad card"}
    return {"ok": True, "receipt": "Charged " + format_money(amount_cents)}
