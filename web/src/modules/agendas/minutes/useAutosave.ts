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

import { useEffect, useEffectEvent, useRef, useState } from 'react';
import type { FieldValues } from '../../../core/formFields.js';

const PAUSE = 1500;
const midWord = (fields: FieldValues) => Object.values(fields).some((v) => typeof v === 'string' && v !== v.trim());

/**
 * Saves what was changed after a pause, or when the person leaves the form. Text that ends in a space waits until they
 * leave: the server trims it, and the next word would run into the last one. What was refused is not sent again unchanged.
 */
export default function useAutosave(changed: FieldValues, enabled: boolean, save: () => Promise<boolean>) {
  const key = Object.keys(changed).length ? JSON.stringify(changed) : '';
  const refused = useRef('');
  const running = useRef(false);

  const run = useEffectEvent(async () => {
    if (!enabled || !key || running.current || refused.current === key) return;
    running.current = true;
    const sent = key;
    const saved = await save();
    refused.current = saved ? '' : sent;
    running.current = false;
  });

  useEffect(() => {
    if (!enabled || !key) return undefined;
    const timer = setTimeout(() => { if (!midWord(changed)) run(); }, PAUSE);
    return () => clearTimeout(timer);
  // `key` is `changed` in a form that can be compared.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, enabled]);

  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!left) return undefined;
    // A pressed Save button sends the form itself; let it go first.
    const timer = setTimeout(() => run(), 0);
    return () => clearTimeout(timer);
  }, [left]);

  return {
    /** For the form: moving between its own fields is not leaving it. */
    onBlur: (e: { currentTarget: Element; relatedTarget: EventTarget | null }) => {
      // A focus event's target is a node.
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setLeft((n) => n + 1);
    },
  };
}
