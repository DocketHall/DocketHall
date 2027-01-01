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

/**
 * Every form keeps its values with React Hook Form, through `useAppForm`. It
 *
 * - sends once at a time, and says what went wrong at the top of the form;
 * - tells unsavedChanges.ts what was typed and not saved, so that leaving asks first;
 * - takes newer values from the server without losing any typing;
 * - knows what was changed, and what those fields held before (`changes`, `opened`).
 *
 *     const form = useAppForm({
 *       values: { title: post.title, pinned: post.pinned },
 *       record: post.id,
 *       send: (values, { changes, opened }) => (
 *         api(`/api/blog/posts/${post.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened })
 *       ),
 *       done: () => refresh('/api/blog'),
 *     });
 *     <Form of={form}>
 *       <Field label="Title" required><input {...form.register('title')} /></Field>
 *       <label><input type="checkbox" {...form.register('pinned')} /> Pinned</label>
 *       <BusyButton type="submit" busy={form.busy}>Save</BusyButton>
 *     </Form>
 *
 * A part that is drawn from a value reads it with `useWatch({ control: form.control, name: 'title' })`.
 */

import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { useForm } from 'react-hook-form';
import type { DefaultValues, FieldValues, Path, PathValue, UseFormRegister } from 'react-hook-form';
import { changedRecordFields, openedAfterRefresh } from './recordForm.js';
import { useUnsavedChanges } from './unsavedChanges.js';

/** For `send` to return when nothing was sent, as when a question was answered with No. What was typed stays unsaved. */
export const NOT_SENT = Symbol('not sent');

export interface Sent<T> {
  /** Only the fields that differ from the saved ones. */
  changes: Partial<T>;
  /** What the fields held when the person opened them, for `opened` of the request. */
  opened: T;
}

interface AppFormOptions<T, Answer> {
  /** What is saved now, or the blank form. Newer values replace every field that has no typing in it. */
  values: T;
  /** Which record this is. Another one starts afresh. */
  record?: string | number | null;
  /**
   * After it was sent, start again: for a form that adds things. With `values`, or with what this function makes of
   * what was sent, such as the same contact details.
   */
  blankAfter?: boolean | ((sent: T) => T);
  /** The address the page keeps this form under; see useUnsavedChanges. */
  within?: string;
  /** False when what is typed here is never worth a question, such as a number to look up. */
  guarded?: boolean;
  /** Sends the form, and does nothing else. What it throws is shown as `error`. */
  send: (values: T, sent: Sent<T>) => Promise<Answer | typeof NOT_SENT>;
  /** Once it is saved: refresh, close, say so. The form counts as saved, or is blank, by then. */
  done?: (answer: Answer, values: T) => unknown;
}

/**
 * Connect a field without writing what it holds already. The library writes the value of every field as it is drawn,
 * blank ones too. When a dialog opens on such a field, VoiceOver then starts again at the field, and one time in five
 * it never says the name of the dialog.
 */
function connectQuietly(el: unknown, connect: () => void) {
  if (!(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement)) return connect();
  const own = Object.getOwnPropertyDescriptor(el, 'value'); // React keeps one on each field
  const { get, set } = own ?? Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), 'value')!;
  Object.defineProperty(el, 'value', {
    configurable: true,
    get,
    set(value: unknown) { if (String(value ?? '') !== get!.call(el)) set!.call(el, value); },
  });
  try {
    connect();
  } finally {
    if (own) Object.defineProperty(el, 'value', own);
    else delete (el as { value?: string }).value;
  }
}

export type AppForm<T extends FieldValues> = ReturnType<typeof useAppForm<T, unknown>>;

export function useAppForm<T extends FieldValues, Answer>({
  values, record = null, blankAfter = false, within = '', guarded = true, send, done,
}: AppFormOptions<T, Answer>) {
  const { register: connect, control, getValues, setValue, reset, formState } = useForm<T>({ defaultValues: values as DefaultValues<T> });
  const { isDirty: dirty } = formState;
  const [register] = useState((): UseFormRegister<T> => (name, options) => {
    const field = connect(name, options);
    return { ...field, ref: (el: unknown) => connectQuietly(el, () => field.ref(el)) };
  });
  const element = useRef<HTMLFormElement>(null);
  const [attach] = useState(() => (el: HTMLFormElement | null) => { element.current = el; });
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const sending = useRef(false);
  /** `saved` is what counts as unchanged; `opened` is what a field with typing in it held when it was opened. */
  const held = useRef({ record, saved: values, opened: values });
  const latest = useRef(values);
  /** What `blankAfter` made to start again with, until `values` change. */
  const next = useRef<T | null>(null);
  /** What was filled in for the person; see `prefill`. */
  const known = useRef<Partial<T>>({});
  const valuesJson = JSON.stringify(values);

  /**
   * Take `next` as the saved values and put `typed` on top. The one place that resets: without `keepFieldsRef`
   * the React Compiler, which does not call `register` again, would leave the old text in the fields.
   */
  const startFrom = (next: T, typed: Partial<T> = {}) => {
    const putCaretBack = caretIn(element.current);
    reset(next, { keepFieldsRef: true });
    for (const [name, value] of Object.entries(typed)) {
      setValue(name as Path<T>, value as PathValue<T, Path<T>>, { shouldDirty: true });
    }
    putCaretBack();
  };

  const withKnown = (next: T): T => ({ ...next, ...blanksOf(next, known.current) });

  const takeNewer = useRef<(next: T) => void>(() => {});
  useEffect(() => {
    latest.current = values;
    takeNewer.current = (newer) => {
      next.current = null;
      const { record: before, saved, opened } = held.current;
      const form = getValues();
      const same = before === record;
      if (!same) known.current = {};
      const now = withKnown(newer);
      held.current = { record, saved: now, opened: same ? openedAfterRefresh(form, saved, opened, now) : now };
      startFrom(now, same ? changedRecordFields(form, saved) : {});
      if (!same) setError(null);
    };
  });
  const first = useRef(true);
  useEffect(() => {
    if (first.current) first.current = false;
    else takeNewer.current(latest.current);
  }, [record, valuesJson]);

  const changes = () => changedRecordFields(getValues(), held.current.saved);

  /** Put back what is saved, or the blank form. */
  const startOver = () => {
    const saved = withKnown(next.current ?? latest.current);
    held.current = { record, saved, opened: saved };
    setError(null);
    startFrom(saved);
  };

  const prefill = (more: Partial<T>) => {
    const { saved, opened } = held.current;
    const typed = changedRecordFields(getValues(), saved);
    const blanks = blanksOf(getValues(), more);
    for (const name of Object.keys(typed)) delete blanks[name];
    if (!Object.keys(blanks).length) return;
    known.current = { ...known.current, ...blanks };
    held.current = { ...held.current, saved: { ...saved, ...blanks }, opened: { ...opened, ...blanks } };
    startFrom(held.current.saved, typed);
  };

  const keepAsSaved = (sent: T) => {
    const typedSince = changedRecordFields(getValues(), sent);
    held.current = { ...held.current, saved: sent, opened: sent };
    startFrom(sent, typedSince);
  };

  useUnsavedChanges(() => guarded && Object.keys(changes()).length > 0, { within, discard: startOver, form: element });

  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setError(null);
    const sent = structuredCopy(getValues());
    const { record: sentRecord, opened } = held.current;
    try {
      const answer = await send(sent, { changes: changes(), opened });
      if (answer === NOT_SENT) return;
      if (sentRecord === held.current.record) {
        // What was typed while it was on its way is not saved yet.
        if (typeof blankAfter === 'function') next.current = blankAfter(sent);
        if (blankAfter) startOver();
        else keepAsSaved(sent);
      }
      await done?.(answer, sent);
    } catch (err) {
      setError(err);
    } finally {
      sending.current = false;
      setBusy(false);
    }
  };

  return {
    /** For the <form>, so that a dialog around it knows whose typing it would lose. */
    attach,
    register,
    control,
    getValues,
    /** Change a field from a button or another field. */
    set: <N extends Path<T>>(name: N, value: PathValue<T, N>) => setValue(name, value, { shouldDirty: true }),
    /** Fill in what is known of the person, such as an address, where they left a field blank. It does not count as typing. */
    prefill,
    submit,
    busy,
    error,
    setError,
    dirty,
    changes,
    startOver,
  };
}

/** Writing a field's text again moves the caret to its end. This puts it back, where the text is still the same. */
function caretIn(form: HTMLFormElement | null) {
  const box = document.activeElement;
  if (!(box instanceof HTMLInputElement || box instanceof HTMLTextAreaElement) || !form?.contains(box)) return () => {};
  const { value, selectionStart, selectionEnd, selectionDirection } = box;
  return () => {
    // Types without a caret, such as email and date, have no selectionStart.
    if (selectionStart === null || box.value !== value) return;
    box.setSelectionRange(selectionStart, selectionEnd, selectionDirection ?? undefined);
  };
}

/** Those of `more` whose field in `values` is empty. */
const blanksOf = <T extends object>(values: T, more: Partial<T>) => (
  Object.fromEntries(Object.entries(more).filter(([name, value]) => value && !values[name as keyof T])) as Partial<T>
);

/** Lists are copied, so that typing on does not change what is being sent. Files stay what they are. */
function structuredCopy<T extends object>(values: T): T {
  return Object.fromEntries(Object.entries(values).map(([name, value]) => (
    [name, Array.isArray(value) ? value.map((item: unknown) => (isPlain(item) ? { ...item } : item)) : value]
  ))) as T;
}

const isPlain = (item: unknown): item is object => Object.prototype.toString.call(item) === '[object Object]';
