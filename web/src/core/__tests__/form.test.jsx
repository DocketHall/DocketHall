/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { useWatch } from 'react-hook-form';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import Form from '../Form.jsx';
import ModalDialog from '../ModalDialog.jsx';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { NOT_SENT, useAppForm } from '../form.js';
import { hasUnsavedChanges } from '../unsavedChanges.js';

const SAVED = { name: 'Oak', on: false, kind: 'a', extra: 'x' };
const send = vi.fn();
let form;

function Fields({ of }) {
  const kind = useWatch({ control: of.control, name: 'kind' });
  return (
    <>
      <input aria-label="Name" {...of.register('name')} />
      <input aria-label="On" type="checkbox" {...of.register('on')} />
      <select aria-label="Kind" {...of.register('kind')}><option value="a">A</option><option value="b">B</option></select>
      {kind === 'b' && <input aria-label="Extra" {...of.register('extra')} />}
    </>
  );
}

function Editor({ values = SAVED, ...options }) {
  form = useAppForm({ values, send, ...options });
  return (
    <main>
      <Form of={form}>
        <Fields of={form} />
        <button type="submit">{form.busy ? 'Saving…' : 'Save'}</button>
        <p>{form.dirty ? 'changed' : 'as saved'}</p>
      </Form>
    </main>
  );
}

const box = (label) => screen.getByLabelText(label);
const type = (label, value) => fireEvent.change(box(label), { target: { value } });
const save = () => act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Save' })); });

beforeEach(() => { send.mockReset(); send.mockResolvedValue(undefined); });

it('sends what was changed, with what it was before, and then counts as saved', async () => {
  render(<Editor />);
  expect(hasUnsavedChanges()).toBe(false);
  type('Name', 'Elm');
  fireEvent.click(box('On'));
  expect(hasUnsavedChanges()).toBe(true);
  expect(await screen.findByText('changed')).toBeInTheDocument();
  await save();
  expect(send).toHaveBeenCalledWith({ ...SAVED, name: 'Elm', on: true }, { changes: { name: 'Elm', on: true }, opened: SAVED });
  expect(hasUnsavedChanges()).toBe(false);
  expect(screen.getByText('as saved')).toBeInTheDocument();
  expect(box('Name')).toHaveValue('Elm');
});

// VoiceOver starts again at a field that is written to as a dialog opens on it, and leaves out the dialog's name.
it('writes to a field as it is drawn only where the field does not hold the value yet', () => {
  const proto = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
  const written = [];
  Object.defineProperty(HTMLInputElement.prototype, 'value', { ...proto, set(value) { written.push([this.name, value]); proto.set.call(this, value); } });
  try {
    render(<Editor values={{ ...SAVED, name: '', kind: 'b', extra: 'y' }} />);
  } finally {
    Object.defineProperty(HTMLInputElement.prototype, 'value', proto);
  }
  expect(written.filter(([name]) => name === 'name')).toEqual([]);
  expect(written).toContainEqual(['extra', 'y']);
  expect(box('Extra')).toHaveValue('y');
  type('Name', 'Elm');
  expect(form.getValues('name')).toBe('Elm');
});

it('takes newer values, but not over what was typed', async () => {
  const { rerender } = render(<Editor />);
  type('Name', 'Elm');
  rerender(<Editor values={{ name: 'Ash', on: true, kind: 'b', extra: 'y' }} />);
  expect(box('Name')).toHaveValue('Elm');
  expect(box('On')).toBeChecked();
  expect(await screen.findByLabelText('Extra')).toHaveValue('y');
  expect(screen.getByText('changed')).toBeInTheDocument();
  // Somebody else changed the name meanwhile: the server is told what this person had before them.
  await save();
  expect(send.mock.calls[0][1]).toMatchObject({ changes: { name: 'Elm' }, opened: { name: 'Oak', on: true } });
});

it('does not count an empty value as a change', () => {
  render(<Editor values={{ ...SAVED, photo: null, latitude: null, note: undefined }} />);
  expect(form.changes()).toEqual({});
  expect(hasUnsavedChanges()).toBe(false);
  act(() => form.set('kind', null));
  expect(form.changes()).toEqual({ kind: null });
});

it('fills in what is known of the person, without counting it as typing', () => {
  const blank = { ...SAVED, name: '', extra: '' };
  const { rerender } = render(<Editor values={blank} />);
  type('Name', 'Pat');
  act(() => form.prefill({ name: 'Patricia', extra: '12 Oak St' }));
  expect(form.getValues()).toMatchObject({ name: 'Pat', extra: '12 Oak St' });
  expect(form.changes()).toEqual({ name: 'Pat' });
  type('Name', '');
  expect(hasUnsavedChanges()).toBe(false);
  // It stays when the page loads its data again, and when the form starts over.
  rerender(<Editor values={{ ...blank, on: true }} />);
  act(() => form.startOver());
  expect(form.getValues()).toMatchObject({ name: '', on: true, extra: '12 Oak St' });
  expect(hasUnsavedChanges()).toBe(false);
});

it('starts afresh for another record', async () => {
  const { rerender } = render(<Editor record={1} />);
  type('Name', 'Elm');
  send.mockRejectedValueOnce(new Error('The name is taken'));
  await save();
  rerender(<Editor record={1} values={{ ...SAVED, on: true }} />);
  expect(screen.getByRole('alert')).toHaveTextContent('The name is taken');
  rerender(<Editor record={2} values={{ ...SAVED, name: 'Fir' }} />);
  expect(box('Name')).toHaveValue('Fir');
  expect(screen.queryByText('The name is taken')).toBeNull();
  expect(hasUnsavedChanges()).toBe(false);
  type('Name', 'Yew');
  expect(form.changes()).toEqual({ name: 'Yew' });
});

it('sends once, and keeps what was typed while it was on its way as unsaved', async () => {
  let done;
  send.mockReturnValue(new Promise((resolve) => { done = resolve; }));
  render(<Editor />);
  type('Name', 'Elm');
  await save();
  expect(screen.getByRole('button', { name: 'Saving…' })).toBeInTheDocument();
  fireEvent.submit(box('Name').form);
  type('Name', 'Elm Street');
  await act(async () => { done(); });
  expect(send).toHaveBeenCalledTimes(1);
  expect(box('Name')).toHaveValue('Elm Street');
  expect(form.changes()).toEqual({ name: 'Elm Street' });
  expect(hasUnsavedChanges()).toBe(true);
});

it('shows what the server tidied once it has been saved', async () => {
  const { rerender } = render(<Editor />);
  const done = () => rerender(<Editor values={{ ...SAVED, name: 'Elm Street' }} />);
  rerender(<Editor done={done} />);
  type('Name', 'ELM ST');
  await save();
  expect(box('Name')).toHaveValue('Elm Street');
  expect(hasUnsavedChanges()).toBe(false);
});

it('keeps the typing when it could not be sent, or was not', async () => {
  render(<Editor />);
  type('Name', 'Elm');
  send.mockRejectedValueOnce(new Error('The name is taken'));
  await save();
  expect(screen.getByRole('alert')).toHaveTextContent('The name is taken');
  expect(hasUnsavedChanges()).toBe(true);
  send.mockResolvedValueOnce(NOT_SENT);
  await save();
  expect(screen.queryByText('The name is taken')).toBeNull();
  expect(form.changes()).toEqual({ name: 'Elm' });
});

it('is blank again after adding, and can be started over', async () => {
  send.mockResolvedValue('answer');
  const done = vi.fn(() => expect(box('Name')).toHaveValue(''));
  render(<Editor blankAfter values={{ ...SAVED, name: '' }} done={done} />);
  type('Name', 'Elm');
  await save();
  expect(done).toHaveBeenCalledWith('answer', { ...SAVED, name: 'Elm' });
  expect(box('Name')).toHaveValue('');
  type('Name', 'Ash');
  act(() => form.startOver());
  expect(box('Name')).toHaveValue('');
  type('Name', 'Yew');
  expect(form.getValues('name')).toBe('Yew');
});

it('is asked about by the dialog around it', async () => {
  const onClose = vi.fn();
  render(<><ModalDialog title="Edit tree" onClose={onClose}><Editor /></ModalDialog><ConfirmDialogHost /></>);
  type('Name', 'Elm');
  fireEvent.keyDown(box('Name'), { key: 'Escape' });
  fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
  await waitFor(() => expect(onClose).toHaveBeenCalled());
});

let refreshNotes;
function Notes() {
  const [saved, setSaved] = useState({ notes: 'one two', other: 'a' });
  refreshNotes = setSaved;
  const form = useAppForm({ values: saved, send: async () => {} });
  return <Form of={form}><textarea aria-label="Notes" {...form.register('notes')} /></Form>;
}

it('leaves the caret where the person types when newer values arrive', async () => {
  render(<Notes />);
  const box = screen.getByLabelText('Notes');
  box.focus();
  fireEvent.change(box, { target: { value: 'one X two' } });
  box.setSelectionRange(5, 5);
  await act(async () => refreshNotes({ notes: 'one two', other: 'b' }));
  expect(box).toHaveValue('one X two');
  expect(box.selectionStart).toBe(5);
});

it('starts the next one with what is kept of the last, at once and after starting over', async () => {
  function Requests() {
    const form = useAppForm({ values: { email: '', subject: '' }, blankAfter: (sent) => ({ ...sent, subject: '' }), send: async () => {} });
    return (
      <Form of={form}>
        <input aria-label="Email" {...form.register('email')} />
        <input aria-label="Subject" {...form.register('subject')} />
        <button type="button" onClick={form.startOver}>Start over</button>
      </Form>
    );
  }
  render(<Requests />);
  fireEvent.change(box('Email'), { target: { value: 'pat@example.com' } });
  fireEvent.change(box('Subject'), { target: { value: 'Bids' } });
  fireEvent.submit(box('Subject').form);
  await waitFor(() => expect(box('Subject')).toHaveValue(''));
  expect(box('Email')).toHaveValue('pat@example.com');
  expect(hasUnsavedChanges()).toBe(false);
  fireEvent.change(box('Subject'), { target: { value: 'Minutes' } });
  fireEvent.click(screen.getByRole('button', { name: 'Start over' }));
  expect([box('Email').value, box('Subject').value]).toEqual(['pat@example.com', '']);
});
