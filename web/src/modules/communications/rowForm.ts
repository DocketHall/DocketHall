/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** What the lists with one form for adding and changing a row have in common, such as contacts, FAQs and quick links. */

import { useState } from 'react';
import type { FieldValues } from 'react-hook-form';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { changedFields, formPayload } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useEditAddress } from '../../core/useEditAddress.js';
import { useViewFocus } from '../../core/useViewFocus.js';

/** Which row is in the form. It has its own address, `?edit=<kind>-<id>`. */
export function useOpenRow<Row extends { id: number }>(kind: string, rows: Row[], onOpen?: () => void) {
  const [opened, setOpened] = useState<Row | null>(null);
  const open = (row: Row) => { setOpened(row); onOpen?.(); };
  const close = () => setOpened(null);
  const headingRef = useViewFocus(opened?.id ?? null);
  useEditAddress(kind, { rows, editingId: opened?.id, open, close });
  // As it is in the list now. A row that somebody deleted meanwhile stays in the form.
  const row = opened && (rows.find((r) => r.id === opened.id) ?? opened);
  return { row, open, close, headingRef };
}

interface RowFormOptions<T, Row> {
  /** Where rows are added. A row is changed at `<path>/<id>`. */
  path: string;
  /** What to load again after a save. */
  area: string;
  /** The form for a new row. Only these fields are sent. */
  blank: T;
  /** The row being changed, or null while adding one. */
  row: Row | null;
  payloadOf?: (values: T) => object;
  added: string;
  updated: string;
  onClose: () => void;
}

/** The form that adds a row, or saves what was changed in one. */
export function useRowForm<T extends FieldValues, Row extends T & { id: number }>({
  path, area, blank, row, payloadOf = (values) => formPayload(blank, values), added, updated, onClose,
}: RowFormOptions<T, Row>) {
  const showToast = useToast();
  return useAppForm({
    values: row ? Object.fromEntries(Object.keys(blank).map((name) => [name, row[name]])) as T : blank,
    record: row?.id ?? null,
    blankAfter: !row,
    send: async (values, { opened }) => {
      const payload = payloadOf(values);
      if (row) await api(`${path}/${row.id}`, { method: 'PATCH', body: JSON.stringify(changedFields(payload, payloadOf(opened))), opened });
      else await api(path, { method: 'POST', body: JSON.stringify(payload) });
    },
    done: async () => {
      onClose();
      showToast(row ? updated : added, 'ok');
      await refresh(area);
    },
  });
}
