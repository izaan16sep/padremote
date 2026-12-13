from __future__ import annotations

import ast
import operator
import os
from pathlib import Path


class Launcher:
    def start_menu_shortcuts(
        self, directories: tuple[Path, ...] | None = None
    ) -> dict[str, str]:
        if directories is None:
            roots = (
                os.environ.get("APPDATA"),
                os.environ.get("PROGRAMDATA"),
            )
            directories = tuple(
                Path(root) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                for root in roots if root
            )
        entries: dict[str, str] = {}
        for directory in directories:
            try:
                paths = sorted(
                    (
                        path for path in directory.rglob("*.lnk")
                        if path.is_file() and not path.is_symlink()
                    ),
                    key=lambda path: path.name.casefold(),
                )
            except OSError:
                continue
            for path in paths:
                entries.setdefault(path.stem, str(path))
                if len(entries) >= 200:
                    return entries
        return entries

    def search(self, query: str, app_targets: dict[str, str]) -> list[tuple[str, str]]:
        needle = query.strip().lower()
        if not needle:
            return []
        return [(name, target) for name, target in app_targets.items()
                if needle in name.lower()]

    def calculate(self, expression: str) -> float | int | None:
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError:
            return None
        allowed = {
            ast.Expression: lambda node: node.body,
            ast.BinOp: lambda node: None,
            ast.Constant: lambda node: node.value if isinstance(node.value, (int, float)) else None,
            ast.Add: lambda node: operator.add,
            ast.Sub: lambda node: operator.sub,
            ast.Mult: lambda node: operator.mul,
            ast.Div: lambda node: operator.truediv,
        }
        return self._eval(tree.body, allowed)

    def _eval(self, node, allowed: dict):
        if isinstance(node, ast.Constant):
            return allowed[ast.Constant](node)
        if isinstance(node, ast.BinOp) and isinstance(
            node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)
        ):
            left = self._eval(node.left, allowed)
            right = self._eval(node.right, allowed)
            if left is None or right is None:
                return None
            operation = allowed[type(node.op)](node)
            return operation(left, right)
        return None
