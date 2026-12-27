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

import { useRef, useState } from 'react';

/** What a save answers with when it was refused and says why beside the box, so that the text can be corrected. */
export const KEEP_DRAFT = 'keep';

interface Draft<T> {
  value: T;
  /** What was saved when the person began. */
  was: T;
  /** Made while an earlier one was being saved, so what that save loads again does not take its place. */
  newer: boolean;
}

/**
 * A choice in a row that is not saved yet. It shows the saved value again once it was saved, refused or called off.
 * What the person typed or chose since then stays.
 * @param saved What the server has.
 * @param row The row itself, for a choice that is forgotten when the list is loaded again. Leave it out for text,
 *   which is kept until it is saved.
 */
export function useRowDraft<T>(saved: T, row?: unknown) {
  const [draft, setDraft] = useState<Draft<T> | null>(null);
  const [seen, setSeen] = useState<unknown>(row);
  const saving = useRef(0);
  const sent = useRef(saved);
  if (seen !== row) {
    setSeen(row);
    setDraft(draft?.newer ? { ...draft, newer: false } : null);
  }
  const value = draft ? draft.value : saved;
  return {
    value,
    /** What was saved when the person began, for `opened` of the request that saves. */
    was: draft ? draft.was : saved,
    changed: value !== saved,
    set: (next: T) => {
      const began = draft && value !== saved ? draft.was : saved;
      // What is typed while an earlier text is being saved takes the place of that text.
      setDraft({ value: next, was: saving.current ? sent.current : began, newer: saving.current > 0 });
    },
    /** Run what saves the choice, or asks first. However it ends, that choice is forgotten; a newer one is not. */
    commit: async (save: () => unknown) => {
      let keep = false;
      sent.current = value;
      saving.current += 1;
      try {
        keep = (await save()) === KEEP_DRAFT;
      } finally {
        saving.current -= 1;
        if (!keep) setDraft((now) => (now === draft ? null : now));
      }
    },
  };
}
