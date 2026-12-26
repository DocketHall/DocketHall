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

import React, { useState } from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitDocumentsTab from '../tabs/PermitDocumentsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const DOCUMENTS = '/api/permits/42/documents';
const plan = { id: 5, doc_category: 'Design Plans', title: 'Site plan', filename: 'plan.pdf', size_bytes: 2048, uploaded_by: 'jane', revision_round: 2, is_superseded: false };
const permit = { id: 42, status: 'under_review', documents: [plan] };

/** Shows the tab as the permit page does: the saved permit replaces the one on screen. */
function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitDocumentsTab permit={current} onUpdated={setCurrent} {...props} />;
}
const show = async (routes = {}, initial = permit, isManager = true, me = null) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><Tab initial={initial} isManager={isManager} me={me} /></ToastProvider>);
  await act(async () => {});
};
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));

beforeEach(() => { mockApi.mockReset(); });

describe('permit documents', () => {
  it('shows the version, size and sender, and opens the file', async () => {
    await show();
    expect(screen.getByRole('listitem')).toHaveTextContent('Design Plans v2 Site plan (2 KB, by jane)');
    expect(screen.getByRole('link', { name: /^View Site plan/ })).toHaveAttribute('href', `${DOCUMENTS}/5/download`);
  });

  it('uploads each file with the chosen category and round', async () => {
    await show({ [`POST ${DOCUMENTS}`]: permit });
    expect(screen.getByLabelText('Revision Round')).toHaveValue('2');
    fireEvent.change(screen.getByLabelText('Document category'), { target: { value: 'As-Built' } });
    fireEvent.change(screen.getByLabelText('Revision Round'), { target: { value: '3' } });
    const files = [new File(['x'], 'a.pdf'), new File(['y'], 'b.pdf')];
    fireEvent.change(document.getElementById('ws-doc-file-42'), { target: { files } });
    await message('2 document(s) uploaded');
    const sent = apiCalls(mockApi, 'POST', DOCUMENTS).map(([, o]) => Object.fromEntries(o.body));
    expect(sent[0]).toEqual({ file: files[0], doc_category: 'As-Built', revision_round: '3' });
    expect(sent[1].file).toBe(files[1]);
  });

  it('starts the next round when revisions were requested', async () => {
    await show({}, { ...permit, status: 'needs_info' });
    expect(screen.getByLabelText('Revision Round')).toHaveValue('3');
    expect(screen.getByText(/uploads default to Round 3 \(v3\)/)).toBeInTheDocument();
  });

  it('keeps files sent in one reply in the same round, starting with the first', async () => {
    const after = { ...permit, status: 'needs_info', documents: [{ ...plan, revision_round: 1 }] };
    await show({ [`POST ${DOCUMENTS}`]: after }, { ...permit, status: 'needs_info', documents: [] });
    expect(screen.getByLabelText('Revision Round')).toHaveValue('1');
    fireEvent.change(document.getElementById('ws-doc-file-42'), { target: { files: [new File(['x'], 'a.pdf')] } });
    await message('1 document(s) uploaded');
    expect(screen.getByLabelText('Revision Round')).toHaveValue('1');
  });

  it('names a file by the checklist entry it answers', async () => {
    await show({}, { ...permit, documents: [{ ...plan, doc_category: 'Other', checklist_item: 'Site photo' }] });
    expect(screen.getByRole('listitem')).toHaveTextContent('Site photo v2');
  });

  it('marks a document superseded and restores it', async () => {
    let current = plan;
    await show({ [`PATCH ${DOCUMENTS}/5/supersede`]: () => { current = { ...current, is_superseded: !current.is_superseded }; return { ...permit, documents: [current] }; } });
    click('Supersede Site plan');
    fireEvent.click(await screen.findByRole('button', { name: 'Restore Site plan' }));
    expect(await screen.findByRole('button', { name: 'Supersede Site plan' })).toBeInTheDocument();
    expect(apiCalls(mockApi, 'PATCH', `${DOCUMENTS}/5/supersede`)).toHaveLength(2);
  });

  it('removes a document only after confirmation', async () => {
    await show({ [`DELETE ${DOCUMENTS}/5`]: { ...permit, documents: [] } });
    click('Remove Site plan');
    expect(await screen.findByRole('dialog', { name: 'Remove "Site plan"?' })).toHaveTextContent('The file is deleted permanently.');
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(mockApi).not.toHaveBeenCalled();
    click('Remove Site plan');
    await answer('Remove');
    expect(await screen.findByText('No documents uploaded yet.')).toBeInTheDocument();
    expect(apiCalls(mockApi, 'DELETE', `${DOCUMENTS}/5`)).toHaveLength(1);
  });

  it.each([
    ['draft', 'jane', true], ['submitted', 'jane', true], ['needs_info', 'jane', true], ['under_review', 'jane', false], ['issued', 'jane', false],
    ['submitted', 'clerk', false], ['submitted', undefined, false],
  ])('on a %s permit, someone signed in as %s may remove jane\'s document: %s', async (status, username, allowed) => {
    await show({}, { ...permit, status }, false, { username });
    expect(Boolean(screen.queryByRole('button', { name: 'Remove Site plan' }))).toBe(allowed);
    expect(screen.queryByRole('button', { name: 'Supersede Site plan' })).toBeNull();
  });

  it('says why a document could not be removed', async () => {
    await show({ [`DELETE ${DOCUMENTS}/5`]: new Error('Documents cannot be removed') });
    click('Remove Site plan');
    await answer('Remove');
    await message('Documents cannot be removed');
    expect(screen.getByText('Site plan')).toBeInTheDocument();
  });
});

it('asks for a category before a file is chosen', async () => {
  await show();
  const picker = vi.spyOn(document.getElementById('ws-doc-file-42'), 'click');
  expect(screen.getByLabelText('Document category')).toHaveValue('');
  click('+ Upload Document');
  expect(screen.getByRole('alert')).toHaveTextContent('Choose a document category first.');
  expect(picker).not.toHaveBeenCalled();
  fireEvent.change(screen.getByLabelText('Document category'), { target: { value: 'Other' } });
  expect(screen.queryByRole('alert')).toBeNull();
  click('+ Upload Document');
  expect(picker).toHaveBeenCalledTimes(1);
});
