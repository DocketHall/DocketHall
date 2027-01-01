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
import { useWatch } from 'react-hook-form';
import type { FieldValues } from 'react-hook-form';
import type { AppForm } from '../../../core/form.js';

const PAUSE = 1500;
const midWord = (fields: object) => Object.values(fields).some((v) => typeof v === 'string' && v !== v.trim());

/**
 * Saves what was changed after a pause, or when the person leaves the form. Text that ends in a space waits until they
 * leave: the server trims it, and the next word would run into the last one. What was refused is not sent again unchanged.
 */
export default function useAutosave<T extends FieldValues>(form: AppForm<T>, enabled: boolean) {
  const typed = JSON.stringify(useWatch({ control: form.control }));
  const refused = useRef('');
  /** What a press on Save sent, until it is known whether it was refused. */
  const pressed = useRef('');
  /** The last error came without a press, so it leaves the focus alone. */
  const [byItself, setByItself] = useState(false);

  /** Whether what was changed is saved now. */
  const save = async (alone = false) => {
    const sent = JSON.stringify(form.changes());
    setByItself(alone);
    await form.submit();
    const saved = JSON.stringify(form.changes()) !== sent;
    refused.current = saved ? '' : sent;
    return saved;
  };

  const run = useEffectEvent(async () => {
    const changed = form.changes();
    const key = JSON.stringify(changed);
    if (!enabled || form.busy || !Object.keys(changed).length || refused.current === key) return;
    await save(true);
  });

  // Sent again, it would take away the message that the person is reading, and the focus with it.
  useEffect(() => {
    if (!form.error || !pressed.current) return;
    refused.current = pressed.current;
    pressed.current = '';
  }, [form.error]);

  const runAfterPause = useEffectEvent(() => { if (!midWord(form.changes())) void run(); });

  useEffect(() => {
    if (!enabled) return undefined;
    const timer = setTimeout(() => runAfterPause(), PAUSE);
    return () => clearTimeout(timer);
  }, [typed, enabled, form.busy]);

  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!left) return undefined;
    // A pressed Save button sends the form itself; let it go first.
    const timer = setTimeout(() => run(), 0);
    return () => clearTimeout(timer);
  }, [left]);

  return {
    byItself,
    save,
    /** For the form: moving between its own fields is not leaving it. */
    onBlur: (e: { currentTarget: Element; relatedTarget: EventTarget | null }) => {
      // A focus event's target is a node.
      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setLeft((n) => n + 1);
    },
    /** For the form: a press on Save. */
    onSubmitCapture: () => {
      pressed.current = JSON.stringify(form.changes());
      setByItself(false);
    },
    /** Say what went wrong with something else that a button of the form does. */
    fail: (error: unknown) => {
      setByItself(false);
      form.setError(error);
    },
  };
}
