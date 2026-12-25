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

import { useEffect, useState } from 'react';
import { api } from '../../../core/api.js';
import { holdFocus } from '../../../core/holdFocus.js';
import { useRecordEdits } from '../../../core/recordForm.js';
import { useToast } from '../../../core/toast.jsx';
import { itemMinutes, trimmed } from '../rollCall.js';

/** The vote and notes being typed for the current item, and saving them. */
export default function useItemRecord({ agenda, items, idx, setIdx, onAgendaUpdated }) {
  const item = items[idx] || null;
  const saved = itemMinutes(item);
  const edits = useRecordEdits(item?.id ?? 'none', saved);
  const { changed, dirtyIds, setValues, markSaved } = edits;
  const values = /** @type {typeof saved} */ (edits.values);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState(null);
  const showToast = useToast();

  const activeItemId = item?.id ?? null;
  useEffect(() => { setSaveError(null); }, [activeItemId]);

  const saveCurrentItem = async (advanceNext = false) => {
    if (!item) return;
    const next = () => { if (advanceNext && idx < items.length - 1) setIdx(idx + 1); };
    if (!Object.keys(changed).length) {
      if (!advanceNext) showToast('No changes to save', 'ok');
      next();
      return;
    }
    // "Save & Next Item" is removed on the last item.
    const restore = holdFocus();
    setSaveError(null);
    setSaving(true);
    try {
      const updated = await api(`/api/agendas/${agenda.id}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify(trimmed(changed)),
      });
      onAgendaUpdated?.(updated);
      markSaved(changed);
      showToast(`Saved vote/action for Item ${item.position}`, 'ok');
      next();
      restore();
    } catch (err) {
      setSaveError(err);
    } finally {
      setSaving(false);
    }
  };

  return { item, activeItemId, values, changed, dirtyIds, setValues, saving, saveError, saveCurrentItem };
}
