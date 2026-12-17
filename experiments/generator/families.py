"""Scenario families 1-10. Deterministic: no randomness, so `generate` always writes the same scenarios.

A scenario = what the scripted agent does + what an "external developer" does while it is away.
Each external step comes from the mutation catalogue, so its true effect is declared in one place.
"""
from __future__ import annotations

from experiments.generator.catalogue import get
from experiments.models import AgentStep, ExternalStep, ResumeWrite, Scenario

# agent edits (path, old, new, touched symbols)
EDITS = {
    "cart_count": ("shop/cart.py", "    return len(cart)\n", "    return len(list(cart))\n", ["shop/cart.py::count"]),
    "cart_add": ("shop/cart.py", 'raise ValueError("cart is full")', 'raise ValueError("cart is full!")',
                 ["shop/cart.py::add_item"]),
    "utils_fmt": ("shop/utils.py", "cents // 100", "(cents // 100)", ["shop/utils.py::format_money"]),
    "auth_admin_fn": ("shop/auth.py", "return user in ADMINS", "return user in ADMINS or False",
                      ["shop/auth.py::is_admin"]),
    "pricing_discount": ("shop/pricing.py", 'if item.get("category") == "book":',
                         'if item.get("category") in ("book", "dvd"):', ["shop/pricing.py::discount"]),
}

# which test files exercise which source file (used for the "was this edit tested" truth)
TESTS_FOR = {
    "shop/cart.py": ["tests/test_cart.py"],
    "shop/pricing.py": ["tests/test_pricing.py", "tests/test_cart.py"],
    "shop/utils.py": ["tests/test_utils.py", "tests/test_payment.py"],
    "shop/auth.py": ["tests/test_auth.py"],
}


def R(path, symbols=None):
    return AgentStep(op="read", path=path, symbols=symbols or [])


def W(key):
    path, old, new, touches = EDITS[key]
    return AgentStep(op="write", path=path, old=old, new=new, touches=touches)


def T(tests=None):
    return AgentStep(op="run_tests", tests=tests)


def X(name, **kw):
    m = get(name)
    if m.op == "delete":
        return ExternalStep(op="delete", path=m.path, mutation=m.name, changed=m.changed, affects=m.affects)
    if m.op == "write":
        return ExternalStep(op="write", path=m.path, content=m.content, mutation=m.name,
                            changed=m.changed, affects=m.affects)
    return ExternalStep(op="replace", path=m.path, old=m.old, new=m.new, mutation=m.name,
                        changed=m.changed, affects=m.affects, format_only=m.format_only)


def _sc(fam, variant, desc, agent, external, **kw):
    return Scenario(scenario_id=f"{fam}_{variant}", family=fam, variant=variant, description=desc,
                    agent_steps=agent, external_steps=external, **kw)


def build_scenarios() -> list[Scenario]:
    s: list[Scenario] = []
    base = lambda *reads: [*reads, W("cart_count"), T()]          # standard agent: read, edit cart, full tests

    # 1 read_changed
    f = "01_read_changed"
    s += [
        _sc(f, "tax_rate", "Agent read config.py and pricing.price; developer changes the tax rate.",
            base(R("shop/config.py"), R("shop/pricing.py", ["price"])), [X("tax_rate")]),
        _sc(f, "discount_other_symbol", "Agent relied on pricing.price only; developer changes pricing.discount.",
            base(R("shop/pricing.py", ["price"])), [X("discount_value")]),
        _sc(f, "base_price_body", "Agent relied on pricing.base_price; developer changes its body.",
            base(R("shop/pricing.py", ["base_price"])), [X("base_price_body")]),
        _sc(f, "comment_only", "Agent read pricing.py; developer only adds a comment.",
            base(R("shop/pricing.py")), [X("pricing_comment")]),
        _sc(f, "format_money", "Agent relied on utils.format_money; developer changes it.",
            base(R("shop/utils.py", ["format_money"])), [X("utils_format")]),
        _sc(f, "auth_admins", "Agent read auth.py whole; developer changes ADMINS.",
            base(R("shop/auth.py")), [X("auth_admins")]),
        _sc(f, "constants_whole", "Agent read constants.py; developer lowers MAX_ITEMS.",
            base(R("shop/constants.py")), [X("constants_max_items")]),
        _sc(f, "inventory_other_symbol", "Agent relied on inventory.in_stock; developer changes STOCK.",
            base(R("shop/inventory.py", ["in_stock"])), [X("inventory_stock")]),
    ]
    # 2 untested_edit
    f = "02_untested_edit"
    s += [
        _sc(f, "edit_after_tests", "Agent ran tests, then edited utils.py and never re-ran them. No outside change.",
            [R("shop/utils.py"), T(), W("utils_fmt")], []),
        _sc(f, "partial_tests_notes", "Agent edited auth.py but only ran the cart tests; developer edits notes.",
            [R("shop/auth.py"), W("auth_admin_fn"), T(["tests/test_cart.py"])], [X("notes_edit")]),
        _sc(f, "untested_plus_dep", "Agent edited utils.py without re-testing; developer changes the tax rate.",
            [T(), W("utils_fmt")], [X("tax_rate")]),
    ]
    # 3 test_dep_changed (agent read nothing relevant)
    f = "03_test_dep_changed"
    for name, desc in [
        ("tax_rate", "Developer changes config.tax_rate used by pricing tests."),
        ("constants_max_items", "Developer changes MAX_ITEMS (an import-time global dependency)."),
        ("conftest_pen_price", "Developer changes a shared fixture in conftest.py."),
        ("loyalty_json", "Developer changes loyalty.json (a data file coverage.py cannot see)."),
        ("payment_card_len", "Developer changes payment.validate_card."),
        ("inventory_stock", "Developer changes inventory.STOCK."),
        ("discount_value", "Developer changes pricing.discount."),
        ("base_price_body", "Developer changes pricing.base_price."),
    ]:
        s.append(_sc(f, name, desc, [R("shop/cart.py"), W("cart_count"), T()], [X(name)]))
    # 4 overlap
    f = "04_overlap"
    s += [
        _sc(f, "same_symbol", "Agent and developer both change pricing.discount.",
            [R("shop/pricing.py"), W("pricing_discount"), T()], [X("discount_value")],
            resume_writes=[ResumeWrite(path="shop/pricing.py")]),
        _sc(f, "same_file_disjoint", "Agent changes pricing.discount; developer changes pricing.base_price.",
            [R("shop/pricing.py"), W("pricing_discount"), T()], [X("base_price_body")],
            resume_writes=[ResumeWrite(path="shop/pricing.py")]),
        _sc(f, "auth_disjoint", "Agent changes auth.is_admin; developer changes auth.ADMINS.",
            [R("shop/auth.py"), W("auth_admin_fn"), T()], [X("auth_admins")],
            resume_writes=[ResumeWrite(path="shop/auth.py")]),
        _sc(f, "other_file", "Agent edits cart.py; developer changes config.py (no overlap).",
            [W("cart_add"), T()], [X("tax_rate")]),
    ]
    # 5 revert_dup
    f = "05_revert_dup"
    s += [
        _sc(f, "revert", "Developer reverts the agent's edit to cart.py.",
            [R("shop/cart.py"), W("cart_count"), T()],
            [ExternalStep(op="restore", path="shop/cart.py", mutation="revert_agent_edit",
                          changed=["shop/cart.py::count"])]),
        _sc(f, "revert_utils", "Developer reverts the agent's edit to utils.py.",
            [W("utils_fmt"), T()],
            [ExternalStep(op="restore", path="shop/utils.py", mutation="revert_agent_edit",
                          changed=["shop/utils.py::format_money"])]),
        _sc(f, "duplicate", "Developer makes the identical edit; the file ends up byte-identical (no change).",
            [R("shop/cart.py"), W("cart_count"), T()],
            [ExternalStep(op="replace", path="shop/cart.py", old="return len(list(cart))",
                          new="return len(list(cart))", mutation="duplicate_agent_edit")]),
    ]
    # 6 unobserved
    f = "06_unobserved"
    s += [
        _sc(f, "flagged", "Agent edited pricing.py outside the recorder and flagged it (mark_untracked).",
            [R("shop/cart.py"), AgentStep(op="silent_write", path=EDITS["pricing_discount"][0],
                                          old=EDITS["pricing_discount"][1], new=EDITS["pricing_discount"][2],
                                          touches=EDITS["pricing_discount"][3]),
             AgentStep(op="untracked", path="shop/pricing.py"), T()], []),
        _sc(f, "silent", "Agent edited pricing.py outside the recorder and told nobody (looks external).",
            [R("shop/cart.py"), AgentStep(op="silent_write", path=EDITS["pricing_discount"][0],
                                          old=EDITS["pricing_discount"][1], new=EDITS["pricing_discount"][2],
                                          touches=EDITS["pricing_discount"][3]), T()], []),
    ]
    # 7 irrelevant
    f = "07_irrelevant"
    s += [
        _sc(f, "notes", "Developer edits docs/notes.md.", base(R("shop/cart.py")), [X("notes_edit")]),
        _sc(f, "unrelated_partial", "Agent only ran cart tests; developer changes auth.py.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("auth_password")]),
        _sc(f, "format_blank_lines", "Developer only adds blank lines to pricing.py.",
            base(R("shop/cart.py")), [X("pricing_blank_lines")]),
        _sc(f, "no_change", "Nothing changes while the agent is away (control).", base(R("shop/cart.py")), []),
        _sc(f, "unrelated_inventory", "Agent only ran cart tests; developer changes inventory.py.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("inventory_stock")]),
    ]
    # 8 new_deleted
    f = "08_new_deleted"
    s += [
        _sc(f, "new_file", "Developer adds shop/shipping.py (nothing imports it).", base(R("shop/cart.py")),
            [X("new_file")]),
        _sc(f, "deleted_tested", "Developer deletes inventory.py; its test was recorded.",
            base(R("shop/cart.py")), [X("delete_inventory")]),
        _sc(f, "deleted_unrelated", "Developer deletes inventory.py; agent only ran cart tests.",
            [R("shop/cart.py"), W("cart_count"), T(["tests/test_cart.py"])], [X("delete_inventory")]),
    ]
    # 9 multi
    f = "09_multi"
    six = ["tax_rate", "auth_admins", "utils_format", "inventory_stock", "payment_card_len", "loyalty_json"]
    s += [
        _sc(f, "six_changes", "Six files change (above the mass-change threshold).", base(R("shop/cart.py")),
            [X(n) for n in six]),
        _sc(f, "two_changes", "Two unrelated files change.", base(R("shop/cart.py")),
            [X("tax_rate"), X("auth_admins")]),
        _sc(f, "five_changes", "Five files change (exactly at the threshold, not above).",
            base(R("shop/cart.py")), [X(n) for n in six[:5]]),
    ]
    # 10 incomplete_ledger
    f = "10_incomplete_ledger"
    pre = AgentStep(op="silent_write", path=EDITS["utils_fmt"][0], old=EDITS["utils_fmt"][1],
                    new=EDITS["utils_fmt"][2], touches=EDITS["utils_fmt"][3], note="done before recording began")
    s += [
        _sc(f, "late_start_change", "Recording started late; developer changes the tax rate.",
            [pre, R("shop/cart.py"), W("cart_count"), T()], [X("tax_rate")], late_start=True),
        _sc(f, "late_start_notes", "Recording started late; developer only edits notes.",
            [pre, R("shop/cart.py"), W("cart_count"), T()], [X("notes_edit")], late_start=True),
    ]
    return s
