# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Rules for the backend source as a whole: it compiles, and star imports hide no private name."""

import ast
import compileall
import glob
import os
import unittest

from tests.support.paths import REPO

ROOT_2 = str(REPO)

API_APP = os.path.join(ROOT_2, "api", "app")


class PythonSourceTests(unittest.TestCase):
    def test_python_compileall(self):
        ok = compileall.compile_dir(API_APP, quiet=1)
        self.assertTrue(ok, "Python compileall failed for api/app")

    def test_no_undefined_private_names_with_star_imports(self):  # noqa: C901, PLR0912
        """Ensure `_`-prefixed names in modules using `import *` are explicitly imported or in `__all__`."""
        def _star_exported_private_names(file_path, imp_node):
            if not imp_node.module:
                return set()
            base_dir = os.path.dirname(file_path)
            for _ in range(max(0, imp_node.level - 1)):
                base_dir = os.path.dirname(base_dir)
            mod_rel = imp_node.module.replace(".", os.sep)
            for cand in (
                os.path.join(base_dir, mod_rel + ".py"),
                os.path.join(base_dir, mod_rel, "__init__.py"),
            ):
                if not os.path.isfile(cand):
                    continue
                with open(cand, encoding="utf-8") as mf:
                    mod_tree = ast.parse(mf.read(), cand)
                for stmt in mod_tree.body:
                    if isinstance(stmt, ast.Assign) and any(
                        isinstance(t, ast.Name) and t.id == "__all__" for t in stmt.targets
                    ) and isinstance(stmt.value, (ast.List, ast.Tuple)):
                        return {
                            elt.value
                            for elt in stmt.value.elts
                            if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                        }
            return set()

        missing = []
        for path in sorted(glob.glob(os.path.join(API_APP, "**", "*.py"), recursive=True)):
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read(), path)
            star_imports = [
                n for n in ast.walk(tree)
                if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names)
            ]
            if not star_imports:
                continue
            defined = set(dir(__builtins__))
            for imp in star_imports:
                defined.update(_star_exported_private_names(path, imp))
            for n in ast.walk(tree):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defined.add(n.name)
                    for arg in n.args.posonlyargs + n.args.args + n.args.kwonlyargs:
                        defined.add(arg.arg)
                    if n.args.vararg:
                        defined.add(n.args.vararg.arg)
                    if n.args.kwarg:
                        defined.add(n.args.kwarg.arg)
                elif isinstance(n, ast.ClassDef):
                    defined.add(n.name)
                elif isinstance(n, (ast.Import, ast.ImportFrom)):
                    for a in n.names:
                        if a.name != "*":
                            defined.add(a.asname or a.name.split(".")[0])
                elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                    defined.add(n.id)
                elif isinstance(n, ast.ExceptHandler) and n.name:
                    defined.add(n.name)
                elif isinstance(n, ast.Global):
                    defined.update(n.names)
            for n in ast.walk(tree):
                if (
                    isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)
                    and n.id.startswith("_") and not n.id.startswith("__") and n.id not in defined
                ):
                    missing.append((os.path.relpath(path, ROOT_2), n.lineno, n.id))
        self.assertEqual(missing, [], f"Undefined private names (missed by import *): {missing}")
