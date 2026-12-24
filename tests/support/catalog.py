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

"""Everything PostgreSQL knows about the tables of one schema, to compare two of them."""

from __future__ import annotations

# Each gives a name and what is there, and takes the schema as %(schema)s.
_QUERIES = {
    "table or view": """
        SELECT relname, concat_ws(' ', 'kind', relkind, 'persistence', relpersistence, 'row security', relrowsecurity,
                                  'options', reloptions::text, 'replica identity', relreplident)
        FROM pg_class WHERE relnamespace = to_regnamespace(%(schema)s) AND relkind IN ('r', 'p', 'v', 'm', 'f')
    """,
    "column": """
        SELECT c.relname || '.' || a.attname,
               concat_ws(' ', format_type(a.atttypid, a.atttypmod), CASE WHEN a.attnotnull THEN 'NOT NULL' END,
                         'DEFAULT ' || pg_get_expr(d.adbin, d.adrelid), 'IDENTITY ' || nullif(a.attidentity::text, ''),
                         'GENERATED ' || nullif(a.attgenerated::text, ''), 'COLLATE ' || nullif(a.attcollation, 0)::regcollation::text)
        FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
        LEFT JOIN pg_attrdef d ON d.adrelid = a.attrelid AND d.adnum = a.attnum
        WHERE c.relnamespace = to_regnamespace(%(schema)s) AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
          AND a.attnum > 0 AND NOT a.attisdropped
    """,
    "constraint": """
        SELECT coalesce(conrelid::regclass::text || '.', '') || conname,
               concat_ws(' ', pg_get_constraintdef(oid), 'deferrable', condeferrable, 'deferred', condeferred,
                         'validated', convalidated)
        FROM pg_constraint WHERE connamespace = to_regnamespace(%(schema)s)
    """,
    "index": """
        SELECT c.relname, concat_ws(' ', pg_get_indexdef(i.indexrelid), 'valid', i.indisvalid, 'at once', i.indimmediate)
        FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid WHERE c.relnamespace = to_regnamespace(%(schema)s)
    """,
    "sequence": """
        SELECT c.relname,
               concat_ws(' ', format_type(s.seqtypid, NULL), 'start', s.seqstart, 'step', s.seqincrement, 'from', s.seqmin,
                         'to', s.seqmax, 'cache', s.seqcache, 'cycle', s.seqcycle,
                         'owned by ' || (SELECT d.refobjid::regclass::text || '.' || a.attname::text FROM pg_depend d
                                         JOIN pg_attribute a ON a.attrelid = d.refobjid AND a.attnum = d.refobjsubid
                                         WHERE d.classid = 'pg_class'::regclass AND d.objid = c.oid
                                           AND d.deptype IN ('a', 'i')))
        FROM pg_sequence s JOIN pg_class c ON c.oid = s.seqrelid WHERE c.relnamespace = to_regnamespace(%(schema)s)
    """,
    "trigger": """
        SELECT c.relname || '.' || t.tgname, concat_ws(' ', pg_get_triggerdef(t.oid), 'enabled', t.tgenabled)
        FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
        WHERE c.relnamespace = to_regnamespace(%(schema)s) AND NOT t.tgisinternal
    """,
    "function": """
        SELECT p.oid::regprocedure::text, coalesce(CASE WHEN p.prokind IN ('f', 'p') THEN pg_get_functiondef(p.oid) END, 'aggregate')
        FROM pg_proc p WHERE p.pronamespace = to_regnamespace(%(schema)s)
    """,
    "type": """
        SELECT typname, typtype::text FROM pg_type
        WHERE typnamespace = to_regnamespace(%(schema)s) AND typtype IN ('d', 'e', 'r')
    """,
}


def read_catalog(conn, schema: str) -> dict[tuple[str, str], str]:
    """What is in the schema: (kind, name) to its definition. The order of a table's columns is left out."""
    with conn.transaction():
        # Names are then given without the schema, except in a few definitions.
        conn.execute("SELECT set_config('search_path', %s, true)", (schema,))
        found = {}
        for kind, query in _QUERIES.items():
            for name, definition in conn.execute(query, {"schema": schema}).fetchall():
                assert (kind, name) not in found, f"Two of these have one name: {kind} {name}"
                found[(kind, name)] = definition.replace(f"{schema}.", "")
        return found


def differences(before: dict, after: dict, names: tuple[str, str]) -> str:
    """Every difference, one on a line, or an empty string."""
    lines = []
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old == new:
            continue
        what = " ".join(key)
        if new is None:
            lines.append(f"{what}: only in {names[0]}: {old}")
        elif old is None:
            lines.append(f"{what}: only in {names[1]}: {new}")
        else:
            lines += [f"{what}:", f"    {names[0]}: {old}", f"    {names[1]}: {new}"]
    return "\n".join(lines)
