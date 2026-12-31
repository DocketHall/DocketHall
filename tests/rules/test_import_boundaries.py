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


"""No new import cycles, no imports of a higher layer, and no imports of another feature's routes or private functions.

Imports inside functions count. A feature is a module or package directly under ``app``.
``import_cycles.txt`` and ``private_imports.txt`` beside this file list what already breaks those
rules. Delete a line when you fix it; never add one. The layers and routes have no exceptions.
"""

import ast
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"
RULES = REPO / "tests" / "rules"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)

# Lowest first. A module or package directly under ``app`` may import its own layer and the layers before it.
# docs/ARCHITECTURE.md says what belongs in each.
LAYERS = {
    "core": """
        answers ask_first audit audit_names bounded_types child_process civic_time contact_answers crypto csv_utils dates db document_privacy document_privacy_worker
        email_addresses env
        external_search facility_answers field_errors http_client images key_masks locks metrics migration money observability page_reader paging performance_groups phone_numbers picture_process picture_worker read_deadline render_limits rental_modes request_memory
        rows saved_secrets search_words separate_process server_tables slugs stand_ins storage tenancy tenant_state text_to_cents text_to_dates tool_call two_editors unique_names untrusted_text web_addresses words writes
    """,
    "services": """
        announcements auth body_guard confirm_pages email_layout feature_gate file_use integration_queries integrations job_runs lookup_guard mail mail_server module_answers module_checks module_parts module_queries module_switches newsletter_digest_layout newsletter_digests notification_items offers outbox
        payable payment_links payment_receipts pdf pdf_accessibility positions public_limits public_names rate_limit receipts registry registry_models registry_routes reserve_links residency saved_contact site_settings
        stripe_api subscriptions subscriptions_models told tool_helpers user_queries webhook_delivery webhooks
    """,
    "features": """
        branding branding_models docs docs_models payments sla
    """,
    "app": """
        ai_assistant audit_routes background backup city_modules main main_models mcp middleware migrations modules
        my_account new_city notifications residency_routes search search_models sign_in sso sso_models sso_oidc startup updates upgrade_check users worker
    """,
}
LAYER_OF = {name: rank for rank, names in enumerate(LAYERS.values()) for name in names.split()}


@cache
def _modules():
    """Every module under app, by dotted name, as (syntax tree, is a package)."""
    found = {}
    for path in APP.rglob("*.py"):
        parts = path.relative_to(APP.parent).with_suffix("").parts
        package = parts[-1] == "__init__"
        found[".".join(parts[:-1] if package else parts)] = (ast.parse(path.read_text(encoding="utf-8")), package)
    return found


def _runtime_nodes(tree):
    """Walk a module, leaving out imports that only a type checker sees."""
    stack = [tree]
    while stack:
        node = stack.pop()
        yield node
        if isinstance(node, ast.If) and ast.unparse(node.test).endswith("TYPE_CHECKING"):
            stack.extend(node.orelse)
        else:
            stack.extend(ast.iter_child_nodes(node))


def _source(module, node):
    """The absolute module named by a ``from ... import`` statement in ``module``."""
    if not node.level:
        return node.module
    parts = module.split(".")
    keep = len(parts) - node.level + _modules()[module][1]
    return ".".join(parts[:keep] + ([node.module] if node.module else []))


def _imports(module):
    """(imported module, name or None) for each import of our own code in ``module``."""
    modules = _modules()
    for node in _runtime_nodes(modules[module][0]):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name in modules:
                    yield alias.name, None
        elif isinstance(node, ast.ImportFrom):
            source = _source(module, node)
            for alias in node.names:
                if f"{source}.{alias.name}" in modules:
                    yield f"{source}.{alias.name}", None
                elif source in modules:
                    yield source, alias.name


def _is_function(module, name, seen=()):
    """Whether ``name`` in ``module`` is a function, following re-exports."""
    if module in seen or module not in _modules():
        return False
    tree = _modules()[module][0]
    if any(isinstance(node, FUNCTIONS) and node.name == name for node in tree.body):
        return True
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if (alias.asname or alias.name) == name or alias.name == "*":
                    original = name if alias.name == "*" else alias.name
                    if _is_function(_source(module, node), original, (*seen, module)):
                        return True
    return False


def _reachable(graph, start):
    seen, stack = set(), [start]
    while stack:
        for nxt in graph[stack.pop()]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)
    return seen


def _cyclic_imports():
    """Every import that is part of a cycle: the imported module leads back to the importer."""
    graph = {module: {target for target, _ in _imports(module) if target != module} for module in _modules()}
    reach = {module: _reachable(graph, module) for module in graph}
    return {f"{module} -> {target}" for module, targets in graph.items() for target in targets if module in reach[target]}


def _private_imports():
    return {
        f"{module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if name and name.startswith("_") and not name.startswith("__")
        and _feature(module) != _feature(target) and _is_function(target, name)
    }


def _feature(module):
    """The module or package directly under ``app`` that ``module`` belongs to; "" for ``app`` itself."""
    return ".".join(module.split(".")[1:2])


def _layer_violations():
    """Imports of a higher layer, and imports that make packages of one layer depend on each other in a loop."""
    crossing = [
        (module, target, _feature(module), _feature(target))
        for module in _modules()
        for target, _ in _imports(module)
        if _feature(module) != _feature(target)
    ]
    same_layer = {name: set() for name in LAYER_OF}
    for _, _, source, target in crossing:
        if LAYER_OF[source] == LAYER_OF[target]:
            same_layer[source].add(target)
    reach = {name: _reachable(same_layer, name) for name in same_layer}
    return {
        f"{module} -> {target}"
        for module, target, source, imported in crossing
        if LAYER_OF[imported] > LAYER_OF[source] or (imported in same_layer[source] and source in reach[imported])
    }


def _compare(found, baseline, problem):
    listed = set((RULES / baseline).read_text(encoding="utf-8").split("\n")) - {""}
    new = "".join(f"\n  {line}" for line in sorted(found - listed))
    assert not new, f"{problem}{new}"
    fixed = "".join(f"\n  {line}" for line in sorted(listed - found))
    assert not fixed, f"No longer true, so delete from tests/rules/{baseline}:{fixed}"


def test_no_new_import_cycles():
    _compare(
        _cyclic_imports(),
        "import_cycles.txt",
        "These imports make a new cycle (moving the import into a function does not break it):",
    )


def test_every_package_has_one_layer():
    placed = [name for names in LAYERS.values() for name in names.split()]
    assert len(placed) == len(set(placed)), "A name is in two layers"
    present = {_feature(module) for module in _modules()} - {""}
    assert present == set(placed), (
        f"Add to LAYERS: {sorted(present - set(placed))}. Remove from LAYERS: {sorted(set(placed) - present)}"
    )


def test_imports_follow_the_layers():
    broken = "".join(f"\n  {line}" for line in sorted(_layer_violations()))
    assert not broken, (
        "These import a higher layer, or make packages in one layer depend on each other in a loop "
        f"(move the shared code down, or pass it in from above):{broken}"
    )


def test_no_new_imports_of_another_features_private_functions():
    _compare(
        _private_imports(),
        "private_imports.txt",
        "These import another feature's private function. Rename it without the underscore if it is meant to be shared:",
    )


def _is_route(node):
    return isinstance(node, FUNCTIONS) and any(
        isinstance(mark, ast.Call)
        and isinstance(mark.func, ast.Attribute)
        and mark.func.attr in {"get", "post", "put", "patch", "delete"}
        and "router" in ast.unparse(mark.func.value)
        for mark in node.decorator_list
    )


def test_no_imports_of_another_features_routes():
    routes = {f"{module}.{node.name}" for module, (tree, _) in _modules().items() for node in tree.body if _is_route(node)}
    assert routes, "No routes were found, so this checked nothing"
    found = "".join(
        f"\n  {module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if f"{target}.{name}" in routes and _feature(module) != _feature(target)
    )
    assert not found, f"These import a route. Move its work into a function that both can call:{found}"


def _is_route_file(module):
    return module.rpartition(".")[2] == "routes" or module.endswith("_routes")


def test_a_route_file_gives_away_only_its_router():
    """What a route does for others, such as the assistant, is in a module both can call."""
    assert any(_is_route_file(module) for module in _modules()), "No route files were found, so this checked nothing"
    found = "".join(
        f"\n  {module} -> {target}.{name}"
        for module in _modules()
        for target, name in _imports(module)
        if name and _is_route_file(target) and not name.endswith("router")
    )
    assert not found, f"Move these out of the route file, to the module that has its rules:{found}"


def _module_folder(module):
    """``app.modules.<folder>`` for code in a module's own folder, else ""."""
    parts = module.split(".")
    if parts[1:2] != ["modules"] or len(parts) < 3 or not _modules()[".".join(parts[:3])][1]:
        return ""
    return ".".join(parts[:3])


def test_module_folders_stand_alone():
    """So a module can be added or removed without touching anything else."""
    found = "".join(
        f"\n  {module} -> {target}"
        for module in _modules()
        for target, _ in _imports(module)
        if _module_folder(target) and _module_folder(module) != _module_folder(target)
    )
    assert not found, f"Only a module's own folder may import from it. Supply what others need through CivicModule:{found}"
