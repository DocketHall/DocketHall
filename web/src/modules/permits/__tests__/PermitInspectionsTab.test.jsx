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
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitInspectionsTab from '../tabs/PermitInspectionsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const INSPECTIONS = '/api/permits/42/inspections';
const DOCUMENTS = '/api/permits/42/documents';
const checklist = [{ item: 'Ties', status: 'pass', note: '' }, { item: 'Anchors', status: 'pending', note: 'Look again' }];
const framing = { id: 1, inspection_type: 'Framing', scheduled_date: '2026-04-02', requested_window: 'AM (8am–12pm)', inspector: 'Pat', result: 'scheduled', notes: 'Gate code 12', checklist };
const permit = { id: 42, status: 'issued', inspections: [framing], documents: [{ id: 5, inspection_id: 1, filename: 'ties.jpg', size_bytes: 2048 }, { id: 6, inspection_id: null, filename: 'plan.pdf', size_bytes: 1 }] };

/** Shows the tab as the permit page does: the saved permit replaces the one on screen. */
function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitInspectionsTab permit={current} onUpdated={setCurrent} {...props} />;
}
const show = async (routes = {}, initial = permit, isManager = true) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><Tab initial={initial} isManager={isManager} /></ToastProvider>);
  await act(async () => {});
};
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
const patched = (o) => {
  const { accept_request: _asked, ...fields } = JSON.parse(o.body);
  return { ...permit, inspections: [{ ...framing, ...fields }] };
};

beforeEach(() => { mockApi.mockReset(); });

describe('naming an inspector', () => {
  const staffUsers = [{ id: 1, username: 'pat' }];

  it.each([['Pat', false], ['Pta', true]])('warns of a name no permit staff have: %s', async (inspector, warned) => {
    serveApi(mockApi, {});
    render(<ToastProvider><Tab initial={{ ...permit, inspections: [{ ...framing, inspector }] }} staffUsers={staffUsers} isManager /></ToastProvider>);
    await act(async () => {});
    expect(Boolean(screen.queryByText(/Nobody who can manage permits has this name/))).toBe(warned);
    expect([...document.querySelectorAll('#permit-inspector-names option')].map((o) => o.value)).toEqual(['pat']);
  });
});

describe('an applicant cancels a visit', () => {
  const open = { ...permit, inspections: [{ ...framing, can_cancel: true }, { ...framing, id: 2, inspection_type: 'Footing', can_cancel: false }] };
  const button = (name) => screen.queryByRole('button', { name: `Cancel inspection ${name}` });

  it('where the server allows it, and says who was emailed', async () => {
    const after = { ...open, inspections: [{ ...framing, result: 'cancelled', can_cancel: false }], told: 'pat@example.com was emailed.' };
    await show({ [`POST ${INSPECTIONS}/1/cancel`]: after }, open, false);
    expect(button('Footing')).toBeNull();
    fireEvent.click(button('Framing'));
    await message('Framing cancelled. pat@example.com was emailed.');
    expect(button('Framing')).toBeNull();
    expect(screen.queryByRole('columnheader', { name: 'Actions' })).toBeNull();
  });

  it('and reads why not when it is refused', async () => {
    await show({ [`POST ${INSPECTIONS}/1/cancel`]: new Error('The day of this inspection has come') }, open, false);
    fireEvent.click(button('Framing'));
    await message('The day of this inspection has come');
    expect(button('Framing')).toBeInTheDocument();
  });
});

describe('scheduling an inspection', () => {
  it('sends the date, window, inspector and notes', async () => {
    await show({ [`POST ${INSPECTIONS}`]: { ...permit, inspections: [framing, { ...framing, id: 2, inspection_type: 'Footing' }] } });
    type('Inspection Type (required)', ' Footing ');
    type('Requested / Scheduled Date', '2026-05-06');
    type('Preferred Window', 'PM (12pm–4pm)');
    type('Inspector', ' Sam ');
    type('Notes', ' Dog in yard ');
    click('Schedule Inspection');
    expect(await screen.findByLabelText('Result of Footing')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', INSPECTIONS)).toEqual([{
      inspection_type: 'Footing', scheduled_date: '2026-05-06', requested_window: 'PM (12pm–4pm)', inspector: 'Sam', notes: 'Dog in yard',
    }]);
    await message('Inspection scheduled with field checklist');
    expect(screen.getByLabelText('Requested / Scheduled Date')).toHaveValue('');
  });

  it('keeps what was typed when it is refused', async () => {
    await show({ [`POST ${INSPECTIONS}`]: new Error('Inspection type is required') });
    type('Notes', 'Dog in yard');
    click('Schedule Inspection');
    expect(await screen.findByRole('alert')).toHaveTextContent('Inspection type is required');
    expect(screen.getByLabelText('Notes')).toHaveValue('Dog in yard');
  });

  it('opens to applicants once the permit is approved', async () => {
    await show({}, { ...permit, status: 'approved' }, false);
    expect(screen.getByRole('button', { name: 'Request Inspection' })).toBeInTheDocument();
    expect(screen.queryByLabelText('Inspector')).toBeNull();
  });

  it('is closed to applicants before that', async () => {
    await show({}, { ...permit, status: 'under_review' }, false);
    expect(screen.queryByRole('button', { name: 'Request Inspection' })).toBeNull();
    expect(screen.getByText(/Self-service inspection scheduling opens once/)).toBeInTheDocument();
  });
});

describe('inspection results', () => {
  it('shows the appointment and the progress of its checklist', async () => {
    await show({}, { ...permit, inspections: [{ ...framing, checklist: [...checklist, { item: 'Straps', status: 'fail' }] }] });
    expect(screen.getByLabelText('Date of Framing')).toHaveValue('2026-04-02');
    expect(screen.getByLabelText('Window of Framing')).toHaveValue('AM (8am–12pm)');
    expect(screen.getByRole('button', { name: 'Checklist (1/3, 1 fail)' })).toBeInTheDocument();
    expect(screen.getByLabelText('Inspector of Framing')).toHaveValue('Pat');
  });

  it('saves a result at once', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched });
    type('Result of Framing', 'passed');
    await waitFor(() => expect(screen.getByLabelText('Result of Framing')).toHaveValue('passed'));
    expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([{ result: 'passed' }]);
  });

  it('gives a request to an inspector when the box is left', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched }, { ...permit, inspections: [{ ...framing, inspector: '' }] });
    const box = screen.getByLabelText('Inspector of Framing');
    fireEvent.blur(box);
    fireEvent.change(box, { target: { value: ' Lee ' } });
    fireEvent.blur(box);
    await waitFor(() => expect(screen.getByLabelText('Inspector of Framing')).toHaveValue('Lee'));
    expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([{ inspector: 'Lee' }]);
  });

  it('confirms a request only when staff say so', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched }, { ...permit, inspections: [{ ...framing, state: 'requested', state_words: 'requested, not confirmed' }] });
    expect(screen.getByRole('option', { name: 'Requested' })).toBeInTheDocument();
    click('Confirm Framing visit');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([{ accept_request: true }]));
  });

  it('takes no result before the day of the visit', async () => {
    await show({}, { ...permit, inspections: [{ ...framing, scheduled_date: '2099-01-02' }] });
    expect(screen.getByRole('option', { name: 'Passed' })).toBeDisabled();
  });

  it('tells an applicant that a request still waits for staff', async () => {
    await show({}, { ...permit, inspections: [{ ...framing, state: 'requested', state_words: 'requested, not confirmed' }] }, false);
    expect(screen.getByText('Requested, not confirmed')).toBeInTheDocument();
  });

  it('removes an inspection, and says whether the applicant was emailed', async () => {
    await show({ [`DELETE ${INSPECTIONS}/1`]: { ...permit, inspections: [], told: 'pat@example.com was emailed.' } });
    click('Remove inspection Framing');
    await message('Framing removed. pat@example.com was emailed.');
    expect(await screen.findByText('No inspections scheduled yet.')).toBeInTheDocument();
    expect(apiCalls(mockApi, 'DELETE', `${INSPECTIONS}/1`)).toHaveLength(1);
  });
});

describe('the field checklist', () => {
  const sent = () => sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`).map((b) => b.checklist);

  it('saves a status or a note with the rest of the list unchanged', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched });
    click(/^Checklist \(1\/2\)/);
    type('Status of Anchors', 'fail');
    await waitFor(() => expect(screen.getByLabelText('Status of Anchors')).toHaveValue('fail'));
    const note = screen.getByLabelText('Field note for Ties (optional)');
    fireEvent.blur(note);
    fireEvent.change(note, { target: { value: 'Two missing' } });
    fireEvent.blur(note);
    await waitFor(() => expect(sent()).toHaveLength(2));
    expect(sent()).toEqual([
      [checklist[0], { ...checklist[1], status: 'fail' }],
      [{ ...checklist[0], note: 'Two missing' }, { ...checklist[1], status: 'fail' }],
    ]);
    await act(async () => {});
  });

  it('says what a note held when the person began to type, not what was loaded since', async () => {
    const theirs = { ...permit, inspections: [{ ...framing, checklist: [{ ...checklist[0], note: 'Their note' }, checklist[1]] }] };
    await show({ [`PATCH ${INSPECTIONS}/1`]: (o) => (JSON.parse(o.body).inspector ? theirs : patched(o)) });
    click(/^Checklist/);
    const note = screen.getByLabelText('Field note for Ties (optional)');
    fireEvent.change(note, { target: { value: 'My note' } });
    const inspector = screen.getByLabelText('Inspector of Framing');
    fireEvent.change(inspector, { target: { value: 'Lee' } });
    fireEvent.blur(inspector);
    await act(async () => {});
    fireEvent.blur(note);
    await act(async () => {});
    const [, [, last]] = apiCalls(mockApi, 'PATCH', `${INSPECTIONS}/1`);
    expect(JSON.parse(last.body).checklist[0].note).toBe('My note');
    expect(last.opened.checklist).toEqual(checklist);
  });

  it('adds an item', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched });
    click(/^Checklist/);
    await act(async () => click('Add Item to Framing checklist'));
    expect(mockApi).not.toHaveBeenCalled();
    type('Add custom checklist item (required)', ' Straps ');
    click('Add Item to Framing checklist');
    expect(await screen.findByLabelText('Status of Straps')).toBeInTheDocument();
    expect(sent()).toEqual([[...checklist, { item: 'Straps', status: 'pending', note: '' }]]);
    await waitFor(() => expect(screen.getByLabelText('Add custom checklist item (required)')).toHaveValue(''));
  });

  it('keeps a new item when it is refused, and while the checklist is hidden', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: new Error('The checklist is too long') });
    click(/^Checklist/);
    type('Add custom checklist item (required)', 'Straps');
    click('Add Item to Framing checklist');
    expect(await screen.findByRole('alert')).toHaveTextContent('The checklist is too long');
    click(/^Hide/);
    click(/^Checklist/);
    expect(screen.getByLabelText('Add custom checklist item (required)')).toHaveValue('Straps');
  });

  it('can only be read by applicants', async () => {
    await show({}, permit, false);
    click(/^Checklist/);
    expect(screen.getByText('Anchors').parentElement).toHaveTextContent('AnchorsPending');
    expect(screen.queryByLabelText('Status of Anchors')).toBeNull();
    expect(screen.queryByLabelText('Add custom checklist item (required)')).toBeNull();
    expect(screen.queryByLabelText('Result of Framing')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Remove inspection Framing' })).toBeNull();
  });
});

describe('field photos', () => {
  const file = new File(['x'], 'straps.jpg', { type: 'image/jpeg' });
  const upload = () => fireEvent.change(screen.getByLabelText('+ Upload Field Photo / File'), { target: { files: [file] } });

  it('are attached to their inspection', async () => {
    await show({ [`POST ${DOCUMENTS}`]: { ...permit, documents: [{ id: 7, inspection_id: 1, filename: 'straps.jpg', size_bytes: 1024 }] } });
    click(/^Checklist/);
    expect(screen.getByRole('link', { name: /ties\.jpg \(2 KB\)/ })).toHaveAttribute('href', `${DOCUMENTS}/5/download`);
    expect(screen.queryByRole('link', { name: /plan\.pdf/ })).toBeNull();
    upload();
    expect(await screen.findByRole('link', { name: /straps\.jpg/ })).toBeInTheDocument();
    expect(Object.fromEntries(apiCalls(mockApi, 'POST', DOCUMENTS)[0][1].body)).toEqual({
      file, doc_category: 'Inspection Photo', title: 'Framing: straps.jpg', inspection_id: '1',
    });
    await message('Field photo attached to inspection');
  });

  it('say why they were refused', async () => {
    await show({ [`POST ${DOCUMENTS}`]: new Error('File type not allowed') });
    click(/^Checklist/);
    upload();
    expect(await screen.findByRole('alert')).toHaveTextContent('File type not allowed');
  });
});

describe('a visit that did not pass', () => {
  const initial = (notes) => ({ ...permit, inspections: [{ ...framing, notes }] });

  it.each([
    ['', 'Studs too far apart'],
    ['From the applicant: Gate is locked', 'Studs too far apart\nFrom the applicant: Gate is locked'],
  ])('asks for the reason before saving, keeping the note %j', async (notes, saved) => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched }, initial(notes));
    type('Result of Framing', 'failed');
    fireEvent.change(await screen.findByLabelText(/^Reason/), { target: { value: 'Studs too far apart' } });
    await answer('Save and Email');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([{ result: 'failed', notes: saved }]));
  });

  it('saves nothing when the question is cancelled', async () => {
    await show({}, initial(''));
    type('Result of Framing', 'partial');
    await answer('Cancel');
    expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([]);
  });

  it('does not ask when a reason is already recorded', async () => {
    await show({ [`PATCH ${INSPECTIONS}/1`]: patched }, initial('Studs too far apart'));
    type('Result of Framing', 'failed');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${INSPECTIONS}/1`)).toEqual([{ result: 'failed' }]));
  });
});
