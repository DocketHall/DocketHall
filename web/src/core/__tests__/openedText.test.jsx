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

import { act, renderHook } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import { api } from '../api.js';
import { mark, openedHeader } from '../openedText.js';
import { rebaseEdit, useRecordEdits, useRecordForm } from '../recordForm.js';

afterEach(() => vi.restoreAllMocks());

describe('what a save says about the record it changes', () => {
  it('is one mark for each text or number, and none for yes/no or for a name that is missing', async () => {
    const fetch = vi.spyOn(globalThis, 'fetch').mockResolvedValue(jsonResponse({}));
    await api('/api/things/1', { method: 'PATCH', body: '{}', opened: { title: 'Paving', size: 4, on: true, gone: undefined, 'Año, 1': 'x' } });
    expect(fetch.mock.calls[0][1].headers['X-Opened']).toBe(`title:${mark('Paving')},size:${mark('4')},A%C3%B1o%2C%201:${mark('x')}`);
    await api('/api/things/1', { method: 'PATCH', body: '{}' });
    expect(fetch.mock.calls[1][1].headers).not.toHaveProperty('X-Opened');
    expect(openedHeader({ on: true })).toEqual({});
  });

  it('has a mark for each line of a list, by its name', () => {
    const marks = (list) => openedHeader({ list })['X-Opened'].split(',').map((part) => decodeURIComponent(part.split(':')[0]));
    const line = { item: 'Ties', status: 'pass' };
    expect(openedHeader({ list: [line, 'Año'] })['X-Opened']).toBe([
      `list:${mark([line, 'Año'])}`, `list%23${mark('Ties')}:${mark(line)}`, `list%23${mark('Año')}:${mark('Año')}`].join(','));
    // The first name that a line has counts. Lines without one, or with the same one, are only compared together.
    expect(marks([{ label: 'Roof', key: 'roof' }, { name: 'Lee', step_name: '' }])).toEqual(['list', `list#${mark('roof')}`, `list#${mark('Lee')}`]);
    for (const list of [[line, line], [line, { up_to: 3 }], [line, null], [line, 4], [line, ['Bolts']], []]) expect(marks(list)).toEqual(['list']);
  });

  it('compares a very long list as one, because the web server refuses a header over 8 KB', () => {
    const header = (count) => openedHeader({ title: 'Paving', list: Array.from({ length: count }, (_, at) => `Line ${at}`) })['X-Opened'];
    expect(header(200).split(',')).toHaveLength(202);
    expect(header(300).split(',').map((part) => part.split(':')[0])).toEqual(['title', 'list']);
    for (const count of [200, 230, 240, 300, 5000]) expect(header(count).length).toBeLessThan(8000);
  });
});

describe('a form that is open while the record is loaded again', () => {
  const start = { title: 'Paving', note: 'Old note' };
  const theirs = { title: 'Paving 2', note: 'Their note' };

  it('says that typed text was opened with the earlier text, and the rest with the new one', () => {
    const { result, rerender } = renderHook(({ values }) => useRecordForm(1, values), { initialProps: { values: start } });
    act(() => result.current.setForm((f) => ({ ...f, note: 'My note' })));
    rerender({ values: theirs });
    expect(result.current.form).toEqual({ title: 'Paving 2', note: 'My note' });
    expect(result.current.opened()).toEqual({ title: 'Paving 2', note: 'Old note' });
    rerender({ values: { ...theirs, note: 'Their later note' } });
    expect(result.current.opened().note).toBe('Old note');
  });

  it('has nothing to ask after a save of its own, or for another record', () => {
    const { result, rerender } = renderHook(({ id, values }) => useRecordForm(id, values), { initialProps: { id: 1, values: start } });
    act(() => result.current.setForm({ ...start, note: 'My note' }));
    act(() => result.current.markSaved());
    act(() => result.current.setForm((f) => ({ ...f, note: 'My second note' })));
    expect(result.current.opened().note).toBe('My note');
    rerender({ id: 1, values: { ...start, note: 'My note' } }); // what the first save answered
    expect(result.current.opened().note).toBe('My note');
    rerender({ id: 2, values: theirs });
    expect(result.current.opened()).toEqual(theirs);
  });

  it('keeps the earlier text of each record while a clerk moves between them', () => {
    const { result, rerender } = renderHook(({ id, saved }) => useRecordEdits(id, saved), { initialProps: { id: 1, saved: start } });
    act(() => result.current.setValues({ note: 'My note' }));
    rerender({ id: 1, saved: theirs });
    expect(result.current.opened).toEqual({ note: 'Old note' });
    act(() => result.current.setValues({ note: 'My longer note' }));
    expect(result.current.opened).toEqual({ note: 'Old note' });
    act(() => { result.current.markSaved({ note: 'My longer note' }); });
    expect(result.current.opened).toEqual({});
  });

  it('counts what was just saved as opened, also where the person went on typing', () => {
    const { opened, ...typed } = rebaseEdit({ base: start, form: { ...start, note: 'My note' } }, { ...start, title: 'Paving 2' });
    expect(opened.note).toBe('Old note');
    // "My note" was sent, and more was typed before the answer came.
    const after = rebaseEdit({ base: typed.base, form: { ...typed.form, note: 'My note and more' }, opened }, { title: 'Paving 2', note: 'My note' }, { note: 'My note' });
    expect(after).toEqual({ base: { title: 'Paving 2', note: 'My note' }, form: { title: 'Paving 2', note: 'My note and more' }, opened: { title: 'Paving 2', note: 'My note' } });
  });

  it('carries it along for a screen that keeps the form itself', () => {
    const typed = { base: start, form: { ...start, note: 'My note' } };
    const once = rebaseEdit(typed, theirs);
    expect(once).toEqual({ base: theirs, form: { title: 'Paving 2', note: 'My note' }, opened: { title: 'Paving 2', note: 'Old note' } });
    expect(rebaseEdit(once, { ...theirs, note: 'Their later note' }).opened.note).toBe('Old note');
  });
});
