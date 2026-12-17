"""Symbol-level analysis for Python files (the basis of R2 freshness).

A "symbol" is a top-level function, class, method (Class.method), a simple
top-level assignment (NAME) or the catch-all "<module>" for other top-level
statements (imports, if-blocks, ...). Each symbol gets a hash of its AST, so:

  * comments, blank lines and formatting do not change a hash
  * docstrings are ignored
  * renaming a variable inside a function DOES change the hash
"""
from __future__ import annotations

import ast
import copy
import hashlib
from typing import Optional

MODULE_SYMBOL = "<module>"


def _h(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _strip_docstring(node):
    body = getattr(node, "body", None)
    if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
            and isinstance(getattr(body[0], "value", None), ast.Constant)
            and isinstance(body[0].value.value, str)):
        node = copy.copy(node)
        node.body = body[1:] or [ast.Pass()]
    return node


def _dump(node) -> str:
    return ast.dump(_strip_docstring(node), annotate_fields=False, include_attributes=False)


def parse_symbols(source: str) -> Optional[dict[str, str]]:
    """Return {symbol name: hash} or None if the source is not valid Python."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    out: dict[str, str] = {}
    other: list[str] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = _h(_dump(node))
        elif isinstance(node, ast.ClassDef):
            methods = [n for n in node.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            for m in methods:
                out[f"{node.name}.{m.name}"] = _h(_dump(m))
            shell = ast.ClassDef(name=node.name, bases=node.bases, keywords=node.keywords,
                                 body=[n for n in node.body if n not in methods] or [ast.Pass()],
                                 decorator_list=node.decorator_list, type_params=getattr(node, "type_params", []))
            out[node.name] = _h(_dump(shell))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if len(targets) == 1 and isinstance(targets[0], ast.Name):
                out[targets[0].id] = _h(_dump(node))
            else:
                other.append(_dump(node))
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            continue                                   # module docstring
        else:
            other.append(_dump(node))
    if other:
        out[MODULE_SYMBOL] = _h("|".join(other))
    return out


def ast_hash(source: str) -> Optional[str]:
    """Hash of the whole normalised file, or None if it does not parse."""
    syms = parse_symbols(source)
    if syms is None:
        return None
    return _h(repr(sorted(syms.items())))


def changed_symbols(old: str, new: str) -> Optional[set[str]]:
    """Symbols that were added, removed or modified. None = cannot tell (a side is not valid Python)."""
    a, b = parse_symbols(old), parse_symbols(new)
    if a is None or b is None:
        return None
    return {s for s in set(a) | set(b) if a.get(s) != b.get(s)}
