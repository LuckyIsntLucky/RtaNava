from changeguard.snapshot import diff_snapshots, normalise_bytes, take_snapshot
from changeguard.symbols import ast_hash, changed_symbols


def test_format_and_docstring_changes_are_not_symbol_changes():
    old = 'def f():\n    """doc"""\n    return 1\n'
    new = '# note\ndef f():\n    """other doc"""\n\n    return 1\n'
    assert changed_symbols(old, new) == set()


def test_body_change_is_detected():
    assert changed_symbols("def f():\n    return 1\n", "def f():\n    return 2\n") == {"f"}


def test_method_change_names_class_and_method():
    old = "class C:\n    def m(self):\n        return 1\n"
    new = "class C:\n    def m(self):\n        return 2\n"
    assert changed_symbols(old, new) == {"C.m"}


def test_invalid_source_returns_none():
    assert changed_symbols("def f(:\n", "def f():\n    pass\n") is None
    assert ast_hash("def f(:\n") is None


def test_crlf_is_normalised():
    assert normalise_bytes(b"a\r\nb\r\n") == b"a\nb\n"


def test_snapshot_diff_finds_added_modified_deleted(toy):
    before = take_snapshot(toy)
    (toy / "shop" / "config.py").write_text("def tax_rate():\n    return 0.5\n", encoding="utf-8")
    (toy / "shop" / "new.py").write_text("X = 1\n", encoding="utf-8")
    (toy / "shop" / "auth.py").unlink()
    diff = diff_snapshots(before, take_snapshot(toy))
    assert diff == {"shop/config.py": "modified", "shop/new.py": "added", "shop/auth.py": "deleted"}


def test_snapshot_ignores_tool_folders(toy):
    (toy / ".changeguard").mkdir()
    (toy / ".changeguard" / "x.db").write_text("x")
    (toy / "__pycache__").mkdir()
    (toy / "__pycache__" / "a.pyc").write_text("x")
    assert not [p for p in take_snapshot(toy).files if p.startswith((".changeguard", "__pycache__"))]
