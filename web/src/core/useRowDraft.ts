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

import { useState } from 'react';

/** What a save answers with when it was refused and says why beside the box, so that the text can be corrected. */
export const KEEP_DRAFT = 'keep';

/**
 * A choice in a row that is not saved yet. It shows the saved value again once it was saved, refused or called off,
 * and when `row` changes, so a list that was loaded again never shows what nobody saved.
 * @param saved What the server has.
 * @param row What a reload replaces: the row itself, or by default only the saved value.
 */
export function useRowDraft<T>(saved: T, row: unknown = saved) {
  const [draft, setDraft] = useState<{ value: T } | null>(null);
  const [seen, setSeen] = useState<unknown>(row);
  if (seen !== row) {
    setSeen(row);
    setDraft(null);
  }
  const value = draft && seen === row ? draft.value : saved;
  return {
    value,
    changed: value !== saved,
    set: (next: T) => setDraft({ value: next }),
    /** Run what saves the choice, or asks first. However it ends, the row shows the saved value. */
    commit: async (save: () => unknown) => {
      let keep = false;
      try {
        keep = (await save()) === KEEP_DRAFT;
      } finally {
        if (!keep) setDraft(null);
      }
    },
  };
}
