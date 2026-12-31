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

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CouncilPage from '../CouncilPage.jsx';
import { ToastProvider } from '../../../core/toast.jsx';
import { addressNow, backTo, goTo } from '../../../test/editAddress.js';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const sent = (method) => mockApi.mock.calls
  .filter(([, opts]) => opts?.method === method)
  .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
const CATEGORIES = [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }];
const agendas = [
  { id: 1, title: 'March Meeting', body: 'City Council', meeting_date: '2020-03-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
  { id: 2, title: 'April Meeting', body: 'City Council', meeting_date: '2099-04-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
];
let routes;

beforeEach(() => {
  mockApi.mockReset();
  routes = {
    'GET /api/agendas': () => agendas,
    'GET /api/agendas/preferences': () => ({
      bodies: ['City Council'], sections: ['Consent'], categories: CATEGORIES, posting_notice_hours: 72,
      meeting_time: 'half past six', city_name: 'Testville', include_page_numbers: true,
    }),
  };
  mockApi.mockImplementation(async (path, opts = {}) => {
    const route = routes[`${opts.method || 'GET'} ${path}`];
    return route ? route(opts) : [];
  });
});

afterEach(() => { vi.useRealTimers(); });

/** The pop-up notice speaks the success, so the line on screen has no role of its own. */
async function expectSpoken(line, notice) {
  expect(screen.getByText(line, { selector: '.ok-msg' })).not.toHaveAttribute('role');
  await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent(notice));
}

describe('council submissions', () => {
  it('keeps a saved item open for retrying failed attachments, without submitting it again', async () => {
    let fail = true;
    routes['POST /api/agendas/council/submissions'] = () => ({ id: 7, status: 'pending' });
    routes['POST /api/agendas/council/submissions/7/documents'] = ({ body }) => {
      if (fail && body.get('file').name === 'b.pdf') throw new Error('Too large');
      return {};
    };
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    await screen.findByText('No submissions yet.');
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant' } });
    fireEvent.change(document.getElementById('cs-files'), { target: { files: [new File(['a'], 'a.pdf'), new File(['b'], 'b.pdf')] } });
    const form = document.getElementById('council-submit-form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(await screen.findByText(/item was saved.*"b\.pdf": Too large/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove a.pdf' })).not.toBeInTheDocument();
    fail = false;
    mockApi.mockClear();
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await screen.findByText('Proposed agenda item updated.');
    await expectSpoken('Proposed agenda item updated.', 'Submission updated');
    expect(sent('POST').map(([path]) => path)).toEqual(['/api/agendas/council/submissions/7/documents']);
    expect(sent('PATCH')).toEqual([]);
  });

  it('speaks that a new item was submitted', async () => {
    routes['POST /api/agendas/council/submissions'] = () => ({ id: 7, status: 'pending' });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    await screen.findByText('No submissions yet.');
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant' } });
    fireEvent.submit(document.getElementById('council-submit-form'));
    await screen.findByText('Agenda item submitted for staff review.');
    await expectSpoken('Agenda item submitted for staff review.', 'Submitted to staff');
  });

  it('sends only the edited fields and keeps a target that is no longer open', async () => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{
      id: 7, title: 'Trail grant', status: 'pending', target_agenda_id: 99, target_agenda_title: 'Old meeting', documents: [],
    }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit submission Trail grant' }));
    expect(screen.getByLabelText(/Requested Agenda/)).toHaveValue('99');
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant 2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(sent('PATCH')).toEqual([['/api/agendas/council/submissions/7', { title: 'Trail grant 2' }]]));
  });

  it.each([[{ section: 'New Business' }, true], [{}, false]])('opens the other details only for a proposal that has some (%o)', async (fields, open) => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{ id: 7, title: 'Trail grant', status: 'pending', documents: [], ...fields }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit submission Trail grant' }));
    expect(document.getElementById('cs-section').closest('details').open).toBe(open);
  });

  it('asks for a date only when the meeting is not in the list, and never for a meeting and another day', async () => {
    routes['GET /api/agendas/council/targets'] = () => [{ id: 2, title: 'April Meeting', body: 'City Council', meeting_date: '2099-04-01' }];
    routes['POST /api/agendas/council/submissions'] = () => ({ id: 7, status: 'pending' });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    await screen.findByRole('option', { name: '1 Apr 2099 · April Meeting (City Council)' });
    const choose = (value) => fireEvent.change(screen.getByLabelText(/Requested Agenda/), { target: { value } });
    const submit = () => fireEvent.submit(document.getElementById('council-submit-form'));
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant' } });
    expect(screen.queryByLabelText(/Requested Meeting Date/)).not.toBeInTheDocument();
    choose('other');
    fireEvent.change(screen.getByLabelText(/Requested Meeting Date/), { target: { value: '2099-05-06' } });
    fireEvent.change(screen.getByLabelText(/Timing Note/), { target: { value: 'After the audit' } });
    choose('2');
    choose('other');
    expect(screen.getByLabelText(/Requested Meeting Date/)).toHaveValue('');
    fireEvent.change(screen.getByLabelText(/Timing Note/), { target: { value: 'In spring' } });
    submit();
    await waitFor(() => expect(sent('POST')).toHaveLength(1));
    expect(sent('POST')[0][1]).toMatchObject({ target_agenda_id: null, target_date: null, target_note: 'In spring' });
  });

  it('opens a saved date again', async () => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{ id: 7, title: 'Trail grant', status: 'pending', target_date: '2099-05-06', documents: [] }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit submission Trail grant' }));
    expect(screen.getByLabelText(/Requested Meeting Date/)).toHaveValue('2099-05-06');
  });

  it.each([
    [{ accepted_agenda_title: 'April Meeting', accepted_agenda_date: '2099-04-01' }, 'Added to April Meeting, 1 Apr 2099'],
    [{ accepted_agenda_title: null }, 'Accepted. Staff are keeping it for a later meeting.'],
  ])('says where an accepted item is now (%o)', async (fields, line) => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{ id: 7, title: 'Trail grant', status: 'accepted', documents: [], ...fields }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    expect(await screen.findByText(line)).toBeInTheDocument();
    expect(screen.queryByText('Awaiting staff review')).not.toBeInTheDocument();
  });

  const withFile = (fields) => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{
      id: 7, title: 'Trail grant', documents: [{ id: 3, title: 'Map', filename: 'map.pdf', approval_status: 'approved' }], ...fields,
    }];
  };

  it.each([['pending', 0], ['accepted', 1]])('calls a file approved only once its proposal is decided (%s)', async (status, badges) => {
    withFile({ status });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    await screen.findByRole('link', { name: /map\.pdf/ });
    expect(screen.queryAllByText('approved')).toHaveLength(badges);
  });

  it('opens a file, and removes one from a proposal that waits', async () => {
    withFile({ status: 'pending' });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    expect(await screen.findByRole('link', { name: /map\.pdf/ })).toHaveAttribute('href', '/api/agendas/council/submissions/7/documents/3/download');
    fireEvent.click(screen.getByRole('button', { name: 'Remove map.pdf from Trail grant' }));
    await waitFor(() => expect(sent('DELETE')).toEqual([['/api/agendas/council/submissions/7/documents/3', undefined]]));
  });

  it('does not say that a proposal declined without a reason still waits', async () => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [{ id: 8, title: 'Trail grant', status: 'declined', review_note: '', documents: [] }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    expect(await screen.findByText('Staff gave no reason')).toBeInTheDocument();
    expect(screen.queryByText('Awaiting staff review')).not.toBeInTheDocument();
  });

  it('shows why a late file was declined', async () => {
    const file = { id: 3, title: 'Map', filename: 'map.pdf', approval_status: 'declined', review_note: 'Too blurry to read.' };
    withFile({ status: 'accepted', documents: [file, { ...file, id: 4, filename: 'plan.pdf', review_note: '' }] });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    expect(await screen.findAllByText(/Reason:/)).toHaveLength(1);
    expect(screen.getByText(/Reason: Too blurry to read\./)).toHaveTextContent('map.pdf');
  });

  it('says that the agenda item was removed, and takes no more files', async () => {
    withFile({ status: 'accepted', accepted_agenda_title: 'April Meeting', item_removed: true });
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    expect(await screen.findByText('Item removed')).toBeInTheDocument();
    expect(screen.queryByText(/Added to/)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Add Attachment/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Remove map/ })).not.toBeInTheDocument();
  });
});

describe('a proposal being edited', () => {
  const proposal = { id: 7, title: 'Trail grant', status: 'pending', documents: [] };
  const show = async () => {
    routes['GET /api/agendas/council/submissions?mine=true'] = () => [proposal, { ...proposal, id: 8, title: 'Old', status: 'accepted' }];
    render(<ToastProvider><CouncilPage /></ToastProvider>);
    await screen.findByText('Trail grant');
  };
  const heading = () => screen.queryByRole('heading', { name: 'Edit Proposed Agenda Item' });
  afterEach(() => goTo('/'));

  it('opens again after a reload, and closes on Back', async () => {
    goTo('/app/council-submit?edit=proposal-7');
    await show();
    await waitFor(() => expect(heading()).toBeInTheDocument());
    expect(screen.getByLabelText('Item Title (required)')).toHaveValue('Trail grant');
    backTo('/app/council-submit');
    await waitFor(() => expect(heading()).toBeNull());
    expect(screen.getByLabelText('Item Title (required)')).toHaveValue('');
  });

  it('puts the row in the address', async () => {
    goTo('/app/council-submit');
    await show();
    fireEvent.click(rowAction('Edit submission Trail grant'));
    expect(heading()).toBeInTheDocument();
    expect(addressNow()).toBe('/app/council-submit?edit=proposal-7');
  });

  it.each([['decided', 8], ['gone', 99]])('stays closed for one that is %s', async (_, id) => {
    goTo(`/app/council-submit?edit=proposal-${id}`);
    await show();
    expect(heading()).toBeNull();
  });
});
