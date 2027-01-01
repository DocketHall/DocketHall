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

"""The features a city can turn off, found by looking in this folder.

A module is either ``<id>_module.py`` here, for a feature whose code is elsewhere under ``app``, or a folder
``<id>/`` that holds everything the feature needs on the server. Each has a ``MODULE``. Adding one needs no
change to any other file: docs/ARCHITECTURE.md lists what it can supply.
"""
from collections.abc import Iterable
from importlib import import_module
import pkgutil

from ..registry import module_checks
from ..registry import CivicModule, register_module

_SUFFIX = "_module"


def find_modules(folders: Iterable[str] = __path__) -> list[CivicModule]:
    """Every module in ``folders``, in menu order. The folders must be on this package's path."""
    found: dict[str, CivicModule] = {}
    for info in pkgutil.iter_modules(folders):
        if not info.ispkg and not info.name.endswith(_SUFFIX):
            continue
        module: CivicModule = import_module(f"{__name__}.{info.name}").MODULE
        expected = info.name if info.ispkg else info.name.removesuffix(_SUFFIX)
        if module.id != expected:
            raise RuntimeError(f"The module in modules/{info.name} must have the id {expected!r}, not {module.id!r}")
        if module.id in found:
            raise RuntimeError(f"Two modules have the id {module.id!r}")
        found[module.id] = module
    return sorted(found.values(), key=lambda m: (m.position, m.id))


def register_builtin_modules() -> None:
    modules = find_modules()
    module_checks.check(modules)
    for module in modules:
        register_module(module)
