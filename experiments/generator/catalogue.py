"""Mutation catalogue: a fixed list of edits to the toy repo, each with DECLARED semantics.

This is the "predefined mutation catalogue" used for ground truth. Every entry says
  - which exact text to replace,
  - which symbols really change (file::symbol),
  - which tests are semantically affected (declared by hand, then sanity-checked in tests),
  - whether the edit is format-only (no semantic change).
Truth therefore measures consistency with these declared semantics, not real-world truth.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Mutation(BaseModel):
    name: str
    path: str
    old: Optional[str] = None
    new: Optional[str] = None
    content: Optional[str] = None          # new-file content
    op: str = "replace"                    # replace | write | delete
    changed: list[str] = Field(default_factory=list)
    affects: list[str] = Field(default_factory=list)   # test node ids (declared)
    format_only: bool = False


T = "tests/"
CART = [T + "test_cart.py::test_total"]
PRICING_ALL = [T + "test_pricing.py::test_price_includes_tax", T + "test_cart.py::test_total"]

MUTATIONS: dict[str, Mutation] = {m.name: m for m in [
    Mutation(name="tax_rate", path="shop/config.py", old="return 0.10", new="return 0.12",
             changed=["shop/config.py::tax_rate"], affects=PRICING_ALL),
    Mutation(name="discount_value", path="shop/pricing.py", old="return 100", new="return 150",
             changed=["shop/pricing.py::discount"],
             affects=[T + "test_pricing.py::test_book_discount", T + "test_pricing.py::test_price_includes_tax",
                      T + "test_cart.py::test_total"]),
    Mutation(name="base_price_body", path="shop/pricing.py", old='return item["price_cents"]',
             new='return item["price_cents"] + 1', changed=["shop/pricing.py::base_price"],
             affects=[T + "test_pricing.py::test_base_price", T + "test_pricing.py::test_price_includes_tax",
                      T + "test_cart.py::test_total"]),
    Mutation(name="pricing_comment", path="shop/pricing.py", old="def base_price(item):",
             new="# the price before discounts\ndef base_price(item):", format_only=True),
    Mutation(name="pricing_blank_lines", path="shop/pricing.py", old="\n\ndef discount(item):",
             new="\n\n\n\ndef discount(item):", format_only=True),
    Mutation(name="auth_admins", path="shop/auth.py", old='ADMINS = {"alice"}', new='ADMINS = {"alice", "bob"}',
             changed=["shop/auth.py::ADMINS"], affects=[T + "test_auth.py::test_admin"]),
    Mutation(name="auth_password", path="shop/auth.py", old='"bob": "secret"', new='"bob": "s3cret"',
             changed=["shop/auth.py::USERS"], affects=[T + "test_auth.py::test_login"]),
    Mutation(name="utils_format", path="shop/utils.py", old='"${:d}.{:02d}"', new='"${:d},{:02d}"',
             changed=["shop/utils.py::format_money"],
             affects=[T + "test_utils.py::test_format_money", T + "test_payment.py::test_charge_receipt"]),
    Mutation(name="inventory_stock", path="shop/inventory.py", old='"A1": 3', new='"A1": 0',
             changed=["shop/inventory.py::STOCK"], affects=[T + "test_inventory.py::test_in_stock"]),
    Mutation(name="payment_card_len", path="shop/payment.py", old="== 16", new="== 15",
             changed=["shop/payment.py::validate_card"],
             affects=[T + "test_payment.py::test_validate_card", T + "test_payment.py::test_charge_receipt"]),
    # global-dependency mutation: constants are only used at import time
    Mutation(name="constants_max_items", path="shop/constants.py", old="MAX_ITEMS = 5", new="MAX_ITEMS = 3",
             changed=["shop/constants.py::MAX_ITEMS"], affects=[T + "test_cart.py::test_cart_limit"]),
    # fixture change: tests use fixtures from conftest
    Mutation(name="conftest_pen_price", path="tests/conftest.py", old='"price_cents": 200', new='"price_cents": 250',
             changed=["tests/conftest.py::pen"],
             affects=[T + "test_pricing.py::test_base_price", T + "test_cart.py::test_total",
                      T + "test_cart.py::test_cart_limit"]),
    # blind spot: coverage.py cannot see a non-Python data file
    Mutation(name="loyalty_json", path="shop/loyalty.json", old='"gold": 3', new='"gold": 4',
             changed=["shop/loyalty.json::<file>"], affects=[T + "test_loyalty.py::test_gold_multiplier"]),
    Mutation(name="notes_edit", path="docs/notes.md", old="Notes for developers.", new="Notes for developers. Updated."),
    Mutation(name="new_file", path="shop/shipping.py", op="write",
             content="def shipping_cents(weight):\n    return 500 + 10 * weight\n"),
    Mutation(name="delete_inventory", path="shop/inventory.py", op="delete",
             changed=["shop/inventory.py::<file>"], affects=[T + "test_inventory.py::test_in_stock"]),
]}


def get(name: str) -> Mutation:
    return MUTATIONS[name]
