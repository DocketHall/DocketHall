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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { stubFetch } from '../../../test/fetch.js';
import ComplaintsManagePage from '../ComplaintsManagePage.jsx';
import { FeaturesContext } from '../../../core/features.js';
import { ApiError } from '../../../core/http.js';
import { rowAction } from '../../../test/rowMenu.js';
import { refresh } from '../../../core/loaded.js';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

describe('editing cases', () => {
  const me = { username: 'officer', role: 'admin', permissions: ['complaints.manage', 'complaints.view_private'] };
  const make = (id, extra = {}) => ({
    id,
    complaint_number: `COM-2026-00${id}`,
    status: 'investigating',
    enforcement_stage: 'intake',
    ordinance_section: 'Tall Grass',
    subject_property_address: `${id} Oak Ave`,
    conduct_description: `Conduct ${id}`,
    internal_notes: '',
    investigation_report: '',
    citation_amount: '50.00',
    documents: [],
    activity: [],
    messages: [],
    reinspections: [],
    created_at: '2026-12-01T09:00:00Z',
    ...extra,
  });
  let rows;
  let handlers;

  beforeEach(() => {
    rows = [make(11), make(22)];
    handlers = {};
    window.history.replaceState(null, '', '/app/complaints-manage');
    window.confirm = vi.fn(() => true);
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts = {}) => {
      const handler = handlers[`${opts.method || 'GET'} ${path}`];
      if (handler) return handler(opts);
      if (path === '/api/complaints') return { items: rows };
      return {};
    });
  });

  const open = async (id) => {
    fireEvent.click(await screen.findByRole('button', { name: `COM-2026-00${id}` }));
    await screen.findByRole('button', { name: 'Close' });
  };
  const bodies = (method, path) => mockApi.mock.calls
    .filter(([p, o]) => p === path && o?.method === method)
    .map(([, o]) => JSON.parse(o.body));

  it('saves only the fields that were edited', async () => {
    handlers['PATCH /api/complaints/11'] = ({ body }) => ({ ...rows[0], ...JSON.parse(body) });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.change(screen.getByLabelText(/Internal Staff Notes/i), { target: { value: 'Called owner' } });
    fireEvent.click(screen.getByRole('button', { name: /^Save Case/i }));
    await waitFor(() => expect(bodies('PATCH', '/api/complaints/11')).toEqual([{ internal_notes: 'Called owner' }]));
  });

  it.each([
    ['an edited field', /Internal Staff Notes/i],
    ['a reply that was not sent', /Write an update for the complainant/i],
  ])('asks before another case replaces %s, and keeps it when told to stay', async (_what, label) => {
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.change(screen.getByLabelText(label), { target: { value: 'Half-typed' } });
    window.confirm.mockReturnValueOnce(false);
    fireEvent.click(screen.getByRole('button', { name: 'COM-2026-0022' }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(window.location.pathname).toBe('/app/complaints-manage/11');
    expect(screen.getByLabelText(label)).toHaveValue('Half-typed');
    fireEvent.click(screen.getByRole('button', { name: 'COM-2026-0022' }));
    await waitFor(() => expect(window.location.pathname).toBe('/app/complaints-manage/22'));
    expect(screen.getByLabelText(label)).toHaveValue('');
  });

  it('does not carry a typed reply to another complaint', async () => {
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    const reply = () => screen.getByLabelText(/Write an update for the complainant/i);
    fireEvent.change(reply(), { target: { value: 'For the first complainant' } });
    await open(22);
    expect(reply()).toHaveValue('');
  });

  it('keeps unsaved edits when another part of the case is saved', async () => {
    const doc = { id: 5, filename: 'photo.jpg', is_confidential: true };
    rows[0].documents = [doc];
    handlers['PATCH /api/complaints/11/documents/5'] = () => ({
      ...rows[0], status: 'resolved', documents: [{ ...doc, is_confidential: false }],
    });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.change(screen.getByLabelText(/Internal Staff Notes/i), { target: { value: 'Half-typed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make public: photo.jpg' }));
    await screen.findByRole('button', { name: 'Make confidential: photo.jpg' });
    expect(bodies('PATCH', '/api/complaints/11/documents/5')).toEqual([{ is_confidential: false }]);
    expect(screen.getByLabelText(/Internal Staff Notes/i)).toHaveValue('Half-typed');
  });

  it('labels each document and lets staff settle a pending one either way', async () => {
    const pending = { id: 5, filename: 'a.jpg', pending_review: true, is_confidential: false };
    rows[0].documents = [
      pending,
      { id: 6, filename: 'b.jpg', pending_review: false, is_confidential: true },
      { id: 7, filename: 'c.jpg', pending_review: false, is_confidential: false },
    ];
    handlers['PATCH /api/complaints/11/documents/5'] = () => ({
      ...rows[0], documents: [{ ...pending, pending_review: false, is_confidential: true }],
    });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    expect(['Awaiting review', 'Confidential', 'Public'].map((t) => screen.getAllByText(t).length)).toEqual([1, 1, 1]);
    expect(screen.getByRole('button', { name: 'Make public: a.jpg' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Make confidential: a.jpg' }));
    await waitFor(() => expect(screen.queryByText('Awaiting review')).not.toBeInTheDocument());
    expect(bodies('PATCH', '/api/complaints/11/documents/5')).toEqual([{ is_confidential: true }]);
  });

  it('stays closed after a case opened from a link is closed', async () => {
    render(<ComplaintsManagePage me={me} />, { at: '/app/complaints-manage/11' });
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    expect(window.location.pathname).toBe('/app/complaints-manage');
    await act(async () => { refresh(); });
    expect(screen.queryByRole('button', { name: 'Close' })).not.toBeInTheDocument();
  });

  it('opens a reinspection whose case is not in the loaded list', async () => {
    handlers['GET /api/complaints/reinspections/queue'] = () => [{ id: 77, complaint_number: 'COM-2026-0077', status: 'notice_of_violation', enforcement_stage: 'formal_nov' }];
    handlers['GET /api/complaints/77'] = () => make(77);
    render(<ComplaintsManagePage me={me} />);
    fireEvent.click(await screen.findByRole('tab', { name: /Reinspection/i }));
    fireEvent.click(await screen.findByRole('button', { name: /^Open/i }));
    expect(await screen.findByLabelText(/Internal Staff Notes/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/complaints-manage/77');
  });

  it('reports a failed load instead of an empty queue', async () => {
    handlers['GET /api/complaints'] = () => { throw new Error('Service unavailable'); };
    render(<ComplaintsManagePage me={me} />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Service unavailable');
    expect(screen.queryByText(/No complaints match/i)).not.toBeInTheDocument();
    delete handlers['GET /api/complaints'];
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('button', { name: 'COM-2026-0011' })).toBeInTheDocument();
  });

  it('issues one notice of violation for a double click', async () => {
    let finish;
    handlers['POST /api/complaints/11/nov'] = () => new Promise((resolve) => { finish = resolve; });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.click(screen.getByRole('button', { name: /Issue Notice of Violation/i }));
    fireEvent.change(screen.getByLabelText(/Required Compliance Action/i), { target: { value: 'Mow' } });
    const form = screen.getByRole('button', { name: /^Issue This Notice$/i }).closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(bodies('POST', '/api/complaints/11/nov')).toHaveLength(1);
    await act(async () => finish(rows[0]));
  });

  it.each([['14:30', '2026-01-05T14:30'], ['', '2026-01-05']])('sends when the violation happened, with the time "%s"', async (time, sent) => {
    handlers['POST /api/complaints/11/nov'] = () => rows[0];
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.click(screen.getByRole('button', { name: /Issue Notice of Violation/i }));
    expect(screen.getByLabelText(/Date of Violation/i)).toBeRequired();
    fireEvent.change(screen.getByLabelText(/Date of Violation/i), { target: { value: '2026-01-05' } });
    if (time) fireEvent.change(screen.getByLabelText(/Time of Violation/i), { target: { value: time } });
    fireEvent.change(screen.getByLabelText(/Observed Violation/i), { target: { value: 'Tall grass' } });
    fireEvent.change(screen.getByLabelText(/Required Compliance Action/i), { target: { value: 'Mow' } });
    fireEvent.change(screen.getByLabelText(/Compliance Deadline/i), { target: { value: '2026-02-05' } });
    fireEvent.submit(screen.getByRole('button', { name: /^Issue This Notice$/i }).closest('form'));
    await waitFor(() => expect(bodies('POST', '/api/complaints/11/nov')).toEqual([
      { issuing_official: [me.first_name, me.last_name].filter(Boolean).join(' '), violation_datetime: sent, observed_violation: 'Tall grass', required_action: 'Mow', compliance_deadline: '2026-02-05' },
    ]));
  });

  it('ignores an older search result that arrives last', async () => {
    const waiting = {};
    mockApi.mockImplementation((path) => (path.startsWith('/api/complaints?q=')
      ? new Promise((resolve) => { waiting[path.slice(-1)] = resolve; })
      : Promise.resolve(path === '/api/complaints' ? { items: rows } : {})));
    render(<ComplaintsManagePage me={me} />);
    await screen.findByRole('button', { name: 'COM-2026-0011' });
    const search = screen.getByLabelText(/^Search #, property/i);
    fireEvent.change(search, { target: { value: 'a' } });
    await waitFor(() => expect(waiting.a).toBeDefined());
    fireEvent.change(search, { target: { value: 'b' } });
    await waitFor(() => expect(waiting.b).toBeDefined());
    await act(async () => waiting.b({ items: [make(22)] }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'COM-2026-0011' })).not.toBeInTheDocument());
    await act(async () => { waiting.a({ items: [make(11)] }); await new Promise((r) => { setTimeout(r, 10); }); });
    expect(screen.getByRole('button', { name: 'COM-2026-0022' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'COM-2026-0011' })).not.toBeInTheDocument();
  });
});

describe('enforcement', () => {
  const sampleComplaint = {
    id: 33,
    complaint_number: 'COM-2026-0033',
    status: 'submitted',
    enforcement_stage: 'intake',
    intake_channel: 'written',
    subject_property_address: '505 Oak Ave',
    subject_person_name: 'Owner Doe',
    ordinance_section: 'Section 618.030 Tall Grass',
    conduct_description: 'Overgrown weeds in front yard',
    final_resolution: '',
    activity: [],
    messages: [],
    reinspections: [],
    created_at: '2026-12-01T09:00:00Z',
  };

  beforeEach(() => {
    mockApi.mockReset();
  });

  it('selects a complaint, issues a Notice of Violation, and records compliant reinspection', async () => {
    let current = { ...sampleComplaint };

    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/complaints/stats')) {
        return { total: 1, open_count: 1, overdue_nov_count: 0, avg_resolution_days: null };
      }
      if (path.startsWith('/api/complaints/reinspections/queue')) return { items: [] };
      if (path.startsWith('/api/complaints/work-orders')) return { items: [] };
      if (path.startsWith('/api/codification')) return { sections: [] };
      if (path === '/api/complaints') return { items: [current] };
      if (path === '/api/complaints/33/nov' && opts?.method === 'POST') {
        current = { ...current, status: 'notice_of_violation' };
        return current;
      }
      if (path === '/api/complaints/33/reinspections' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        current = {
          ...current,
          status: body.resolve_if_compliant ? 'resolved' : current.status,
          reinspections: [
            {
              id: 1,
              inspect_date: body.inspect_date || '2026-12-10',
              inspector: body.inspector || 'officer',
              outcome: body.outcome,
              notes: body.notes,
            },
          ],
        };
        return current;
      }
      return {};
    });

    render(<ComplaintsManagePage me={{ username: 'officer', first_name: 'Olive', last_name: 'Officer', role: 'admin', permissions: ['complaints.manage', 'complaints.view_private'] }} />);

    await waitFor(() => {
      expect(screen.getByText('COM-2026-0033')).toBeInTheDocument();
    });

    // Select complaint from queue
    fireEvent.click(screen.getByText('COM-2026-0033'));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Issue Notice of Violation/i })).toBeInTheDocument();
    });

    // Open NOV form and submit
    fireEvent.click(screen.getByRole('button', { name: /Issue Notice of Violation/i }));
    fireEvent.change(screen.getByLabelText(/Required Compliance Action/i), {
      target: { value: 'Mow lawn below 6 inches' },
    });
    fireEvent.change(screen.getByLabelText(/Compliance Deadline/i), { target: { value: '2026-12-15' } });
    fireEvent.change(screen.getByLabelText(/Observed Violation/i), { target: { value: 'Tall grass' } });
    fireEvent.change(screen.getByLabelText(/Date of Violation/i), { target: { value: '2026-01-05' } });
    fireEvent.click(screen.getByRole('button', { name: /^Issue This Notice$/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/complaints/33/nov',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});

/* Cases as the server sends them to staff who may see private details. */
const person = { is_anonymous: false, complainant_name: 'Pat Reed', complainant_email: 'pat@home.example', complainant_phone: '555-0100', complainant_address: '9 Birch Ln' };
const makeCase = (over = {}) => ({
  id: 41, complaint_number: 'COM-2026-0041', intake_channel: 'written', status: 'submitted', enforcement_stage: 'intake', assigned_to: '', assisting_agency: 'City Staff',
  subject_property_address: '12 Elm St', subject_person_name: '', ordinance_section: 'Noise', conduct_description: 'Loud music at night', date_observed: '',
  investigation_report: '', internal_notes: '', final_resolution: '', council_meeting_date: '', reinspection_date: '', citation_amount: '', nov_compliance_deadline: '',
  code_section_id: null, linked_code_section: null, reinspections: [], documents: [], activity: [], messages: [], restricted_document_count: 0,
  created_at: '2026-03-02T15:00:00+00:00', ...person, ...over,
});
const other = makeCase({ id: 42, complaint_number: 'COM-2026-0042', subject_property_address: '30 Oak Ave', status: 'resolved' });
const stats = { total: 9, open_count: 4, overdue_nov_count: 2, avg_resolution_days: 6.5 };
const officer = { username: 'sam', first_name: 'Sam', last_name: 'Reed', role: 'non_admin_staff', permissions: ['complaints.manage', 'complaints.work_orders', 'complaints.delete', 'complaints.view_private'] };
const BASE = '/api/complaints';
const CASE = `${BASE}/41`;

const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 5); }); });
const press = (name) => fireEvent.click(rowAction(name));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');
const sent = (method, path) => sentBodies(mockApi, method, path).at(-1);

/** Open the page on a list of cases. The answers may be changed later. */
async function openPage(cases, routes = {}, { at = '/app/complaints-manage', ...props } = {}) {
  const table = { [BASE]: { items: cases, stats }, ...routes };
  serveApi(mockApi, table);
  render(<ComplaintsManagePage me={officer} {...props} />, { at });
  await settle();
  return table;
}
/** Open the page and the first case. `change` makes a write store and answer a changed case. */
async function openCase(over = {}, routes = {}, props = {}) {
  const c = makeCase(over);
  const table = await openPage([c, other], routes, props);
  press(c.complaint_number);
  await screen.findByRole('heading', { name: c.complaint_number });
  const change = (key, next) => {
    table[key] = () => {
      const updated = { ...c, ...next };
      table[BASE] = { items: [updated, other], stats };
      return updated;
    };
  };
  return { table, change, c };
}

describe('staff work on complaints', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
    window.confirm = vi.fn(() => true);
    window.history.replaceState(null, '', '/app/complaints-manage');
    stubFetch({ '/api/codification/public': { chapters: [{ sections: [{ id: 7, section_number: '10.05', title: 'Noise', summary: 'Quiet after 10' }] }] } });
  });
  afterEach(() => vi.unstubAllGlobals());

  describe('the day it was seen', () => {
    it.each([['2026-05-02', '2026-05-02'], ['', 'Not given']])('is shown to staff ("%s")', async (saved, shown) => {
      await openCase({ date_observed: saved });
      expect(screen.getByText('Date Observed:').parentElement).toHaveTextContent(`Date Observed: ${shown}`);
    });
  });

  describe('who sees private details', () => {
    it('shows the complainant to staff with permission', async () => {
      await openCase();
      expect(screen.getByText('Pat Reed · pat@home.example · 555-0100 · 9 Birch Ln')).toBeInTheDocument();
      expect(screen.queryByText(/^Restricted/)).not.toBeInTheDocument();
    });

    it('says the details are restricted, and that files are hidden, without permission', async () => {
      const hidden = { complainant_name: '', complainant_email: '', complainant_phone: '', complainant_address: '', restricted_document_count: 2 };
      await openCase(hidden, {}, { me: { ...officer, permissions: ['complaints.manage'] } });
      expect(screen.getByText(/permission “View Confidential Complainant Identity & Private Data”/)).toBeInTheDocument();
      expect(screen.queryByText(/No name/)).not.toBeInTheDocument();
      expect(screen.getByText(/2 confidential or unreviewed attachments are hidden/)).toBeInTheDocument();
    });

    it('says when nobody gave a name', async () => {
      await openCase({ is_anonymous: true, complainant_name: '', complainant_email: '', complainant_phone: '', complainant_address: '' });
      expect(screen.getByText('Filed anonymously')).toBeInTheDocument();
    });
  });

  describe('what each permission offers', () => {
    const may = (...permissions) => ({ me: { ...officer, permissions } });
    const order = { id: 8, work_order_number: 'WO-2026-0008', category: 'Streets', location: 'Elm St', status: 'open' };

    it('hides deleting and new work orders from staff who only investigate', async () => {
      const visit = { id: 3, inspect_date: '2026-04-02', outcome: 'in_compliance', inspector: 'Sam', notes: '' };
      const file = { id: 4, filename: 'photo.jpg', doc_category: 'evidence', size_bytes: 10 };
      await openCase({ reinspections: [visit], documents: [file] }, {}, may('complaints.manage'));
      expect(screen.getByText('photo.jpg')).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /^(Delete|Remove reinspection)/ })).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Create Work Order' })).not.toBeInTheDocument();
    });

    it('shows a crew leader the work orders without asking for complaints', async () => {
      await openPage([], { [`${BASE}/work-orders`]: [order] }, { ...may('complaints.work_orders'), at: '/app/complaints-manage/work_orders' });
      expect(await screen.findByText('WO-2026-0008')).toBeInTheDocument();
      expect(apiCalls(mockApi, 'GET', BASE)).toHaveLength(0);
      expect(screen.queryByRole('button', { name: /^Delete/ })).not.toBeInTheDocument();
    });
  });

  describe('the queue', () => {
    it('shows the totals and asks the server for the chosen status and words', async () => {
      const filtered = `${BASE}?q=elm&status=investigating`;
      await openPage([makeCase(), other], { [filtered]: { items: [], stats } });
      const total = (label) => screen.getByText(label).nextElementSibling;
      expect(total('Total Complaints')).toHaveTextContent('9');
      expect(total('Open Cases')).toHaveTextContent('4');
      expect(total('Overdue NOV Deadlines')).toHaveTextContent('2');
      expect(total('Avg. Resolution')).toHaveTextContent('6.5d');
      type('Status Filter', 'investigating');
      type(/^Search #, property/, ' elm ');
      await waitFor(() => expect(apiCalls(mockApi, 'GET', filtered)).toHaveLength(1));
      expect(await screen.findByText('No complaints match the current filters.')).toBeInTheDocument();
    });

    it('reports a case from a link that cannot be opened', async () => {
      await openPage([makeCase()], { [`${BASE}/99`]: new Error('Complaint not found') }, { at: '/app/complaints-manage/99' });
      expect(await screen.findByText('That complaint could not be opened: Complaint not found')).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Try Again' })).toBeInTheDocument();
      expect(screen.queryByRole('button', { name: 'Close' })).not.toBeInTheDocument();
    });
  });

  describe('updating a case', () => {
    it('changes the status and who is working on it', async () => {
      const { change } = await openCase();
      change(`PATCH ${CASE}`, { status: 'investigating', assigned_to: 'lee', assisting_agency: 'Law Enforcement' });
      type('Status', 'investigating');
      type('Assigned Staff', 'lee');
      type('Assisting Agency', 'Law Enforcement');
      press('Save Case');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Complaint updated', 'ok'));
      expect(sent('PATCH', CASE)).toEqual({ status: 'investigating', assigned_to: 'lee', assisting_agency: 'Law Enforcement' });
      const row = screen.getByRole('button', { name: 'COM-2026-0041' }).closest('tr');
      await waitFor(() => expect(within(row).getByText('Investigating')).toBeInTheDocument());
      press('Save Case');
      await waitFor(() => expect(mockToast).toHaveBeenLastCalledWith('No changes to save', 'ok'));
      expect(writes()).toHaveLength(1);
    });

    it('sends every other detail under its own name', async () => {
      await openCase({}, { [`PATCH ${CASE}`]: makeCase() });
      const values = [
        ['Council / Board Meeting Date', '2026-05-04', 'council_meeting_date'], ['Enforcement Stage', 'citation', 'enforcement_stage'],
        ['Next Reinspection Date', '2026-04-20', 'reinspection_date'], ['Citation / Fine Amount', '$150.00', 'citation_amount'],
        [/^Written Investigation Report \(PUBLIC/, 'Visited twice', 'investigation_report'], [/^Internal Staff Notes \(PRIVATE/, 'Owner is away', 'internal_notes'],
        [/^Final Resolution \(PUBLIC/, 'Settled', 'final_resolution'],
      ];
      for (const [label, value] of values) type(label, value);
      press('Save Case');
      await waitFor(() => expect(sent('PATCH', CASE)).toEqual(Object.fromEntries(values.map(([, value, name]) => [name, value]))));
      await settle();
    });

    it('fills in the ordinance when a city code section is linked', async () => {
      await openCase({}, { [`PATCH ${CASE}`]: makeCase() });
      type('Ordinance Section', '§ 10.05 — Noise');
      press('Save Case');
      await waitFor(() => expect(sent('PATCH', CASE)).toEqual({ code_section_id: 7, ordinance_section: '§ 10.05 — Noise' }));
      await settle();
    });

    it('shows a refusal and keeps what was typed', async () => {
      await openCase({}, { [`PATCH ${CASE}`]: new ApiError('Enter an amount such as $150.00, up to $1,000,000', 400, [{ loc: ['body', 'citation_amount'], msg: 'Enter an amount such as $150.00, up to $1,000,000' }]) });
      type('Citation / Fine Amount', 'lots');
      press('Save Case');
      expect(await screen.findByRole('alert')).toHaveTextContent('Citation / Fine Amount: Enter an amount such as $150.00');
      expect(screen.getByLabelText('Citation / Fine Amount')).toBeInvalid();
      expect(screen.getByLabelText('Citation / Fine Amount')).toHaveValue('lots');
      press('COM-2026-0042');
      await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
    });

    it('deletes a case, or says why not', async () => {
      const { table } = await openCase({}, { [`DELETE ${CASE}`]: new Error('Deleting complaints is off in the demo') });
      press('Delete');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Deleting complaints is off in the demo', 'error'));
      expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
      table[`DELETE ${CASE}`] = () => { table[BASE] = { items: [other], stats }; return { deleted: true, id: 41 }; };
      press('Delete');
      await waitFor(() => expect(screen.queryByText('COM-2026-0041')).not.toBeInTheDocument());
      expect(window.location.pathname).toBe('/app/complaints-manage');
    });
  });

  describe('enforcing a case', () => {
    it('saves the property, the person and the ordinance, which a notice needs', async () => {
      const { change } = await openCase();
      type('Property / Location', '9 Oak Ave');
      type('People Involved', 'Lee Owner');
      type('Ordinance Section', 'Sec. 4-2');
      change(`PATCH ${CASE}`, { subject_property_address: '9 Oak Ave', subject_person_name: 'Lee Owner', ordinance_section: 'Sec. 4-2' });
      press('Save Case');
      await waitFor(() => expect(sent('PATCH', CASE)).toEqual({ subject_property_address: '9 Oak Ave', subject_person_name: 'Lee Owner', ordinance_section: 'Sec. 4-2' }));
    });

    it('asks for a resolution only when the case is being closed', async () => {
      await openCase();
      const resolution = () => screen.getByLabelText(/^Final Resolution/);
      expect(resolution()).not.toBeRequired();
      type('Status', 'resolved');
      expect(resolution()).toBeRequired();
      type('Status', 'investigating');
      expect(resolution()).not.toBeRequired();
    });

    it('issues a notice of violation, or keeps the form when refused', async () => {
      const { change, table } = await openCase({}, { [`POST ${CASE}/nov`]: new Error('Compliance deadline cannot exceed 60 days from the Notice date') });
      press('Issue Notice of Violation');
      expect(screen.getByLabelText(/^Issuing Official/)).toHaveValue('Sam Reed');
      press(/^Issue This Notice$/);
      await settle();
      expect(writes()).toEqual([]);
      type(/^Date of Violation/, '2026-01-05');
      type(/^Compliance Deadline/, '2026-04-30');
      type(/^Required Compliance Action/, 'Keep the noise down');
      type(/^Observed Violation/, 'Music heard from the street');
      press(/^Issue This Notice$/);
      expect(await screen.findByRole('alert')).toHaveTextContent('cannot exceed 60 days');
      await settle();
      const blank = [{ type: 'string_too_short', loc: ['body', 'observed_violation'], msg: 'String should have at least 1 character' }];
      table[`POST ${CASE}/nov`] = new ApiError('Observed violation: this is required', 422, blank);
      press(/^Issue This Notice/);
      await waitFor(() => expect(screen.getByLabelText(/^Observed Violation/)).toHaveAttribute('aria-invalid', 'true'));
      expect(screen.getByRole('alert')).toHaveTextContent(/^Observed Violation.*: This is required$/);
      expect(screen.getByLabelText(/^Required Compliance Action/)).toHaveValue('Keep the noise down');
      expect(sent('POST', `${CASE}/nov`)).toMatchObject({ issuing_official: 'Sam Reed', violation_datetime: '2026-01-05', compliance_deadline: '2026-04-30', required_action: 'Keep the noise down' });
      change(`POST ${CASE}/nov`, { status: 'notice_of_violation' });
      press(/^Issue This Notice$/);
      await waitFor(() => expect(screen.getByLabelText('Status')).toHaveValue('notice_of_violation'));
      expect(screen.queryByLabelText(/^Required Compliance Action/)).not.toBeInTheDocument();
      await settle();
    });

    it('keeps a half-written notice while its form is closed', async () => {
      await openCase();
      press('Issue Notice of Violation');
      type(/^Required Compliance Action/, 'Quiet');
      press('Issue Notice of Violation');
      expect(screen.queryByLabelText(/^Required Compliance Action/)).not.toBeInTheDocument();
      press('Issue Notice of Violation');
      expect(screen.getByLabelText(/^Required Compliance Action/)).toHaveValue('Quiet');
    });

    it('shows the stage that a notice sets', async () => {
      const { change } = await openCase();
      expect(within(screen.getByLabelText('Enforcement Stage')).queryByRole('option', { name: /Notice/i })).not.toBeInTheDocument();
      change(`POST ${CASE}/nov`, { status: 'notice_of_violation', enforcement_stage: 'formal_nov' });
      press('Issue Notice of Violation');
      type(/^Date of Violation/, '2026-01-05');
      type(/^Compliance Deadline/, '2026-04-30');
      type(/^Observed Violation/, 'x');
      type(/^Required Compliance Action/, 'Quiet');
      press(/^Issue This Notice$/);
      await waitFor(() => expect(screen.getByLabelText('Enforcement Stage')).toHaveValue('formal_nov'));
      await settle();
    });

    it.each([
      [{ ordinance_section: ' ' }, ['Ordinance Section']],
      [{ subject_property_address: '', subject_person_name: '' }, ['Property / Location, or People Involved']],
      [{ ordinance_section: '', subject_property_address: '' }, ['Ordinance Section', 'Property / Location, or People Involved']],
    ])('says what the case still needs instead of showing the notice form for %o', async (blank, needed) => {
      const { change } = await openCase(blank);
      press('Issue Notice of Violation');
      const said = screen.getByText('This case is not ready for a notice').closest('div');
      expect(within(said).getAllByRole('listitem').map((li) => li.textContent)).toEqual(needed);
      expect(screen.queryByLabelText(/^Issuing Official/)).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /^Issue This Notice$/ })).not.toBeInTheDocument();
      // Saving what was missing brings the form.
      change(`PATCH ${CASE}`, { code_section_id: 3, ordinance_section: '', subject_person_name: 'Sam Owner' });
      type('Ordinance Section', '4-2');
      press('Save Case');
      expect(await screen.findByLabelText(/^Issuing Official/)).toBeInTheDocument();
      expect(screen.queryByText('This case is not ready for a notice')).not.toBeInTheDocument();
      await settle();
    });

    it('offers the notice to print only once it is issued and says what the city saw', async () => {
      const issued = { nov_issued_at: '2026-04-01T15:00:00+00:00', nov_observed_violation: '' };
      const { change, c } = await openCase();
      const link = () => screen.queryByRole('link', { name: /NOV \/ Citation PDF/ });
      expect(link()).not.toBeInTheDocument();
      expect(screen.queryByLabelText(/^Observed Violation/)).not.toBeInTheDocument();
      change(`POST ${CASE}/nov`, issued);
      press('Issue Notice of Violation');
      type(/^Date of Violation/, '2026-01-05');
      type(/^Compliance Deadline/, '2026-04-30');
      type(/^Observed Violation \(required/, 'x');
      type(/^Required Compliance Action/, 'Quiet');
      press(/^Issue This Notice$/);
      // An older notice, without the words: staff add them, and then it can be printed.
      const box = await screen.findByLabelText('Observed Violation (printed on the notice)');
      expect(link()).not.toBeInTheDocument();
      fireEvent.change(box, { target: { value: 'Music heard from the street' } });
      change(`PATCH ${CASE}`, { ...issued, nov_observed_violation: 'Music heard from the street' });
      press('Save Case');
      await waitFor(() => expect(link()).toHaveAttribute('href', `/api/complaints/${c.id}/nov-pdf`));
      expect(sent('PATCH', CASE)).toEqual({ nov_observed_violation: 'Music heard from the street' });
      await settle();
    });

    it('records a compliant visit that settles the case', async () => {
      const { change } = await openCase();
      change(`POST ${CASE}/reinspections`, { status: 'resolved', reinspections: [{ id: 3, inspect_date: '2026-04-02', inspector: 'sam', outcome: 'in_compliance', notes: 'Quiet now' }] });
      type('Inspect date', '2026-04-02');
      type('Outcome', 'in_compliance');
      type('Field observations / notes', 'Quiet now');
      fireEvent.click(screen.getByLabelText('Resolve case'));
      press('Log');
      expect(await screen.findByText(/Quiet now/)).toHaveTextContent('2 Apr 2026 · In Compliance (sam) — Quiet now');
      expect(sent('POST', `${CASE}/reinspections`)).toEqual({ inspect_date: '2026-04-02', inspector: 'sam', outcome: 'in_compliance', notes: 'Quiet now', resolve_if_compliant: true });
      expect(screen.getByLabelText('Status')).toHaveValue('resolved');
      expect(screen.getByLabelText('Field observations / notes')).toHaveValue('');
    });

    it('needs the new date to extend a deadline, and keeps the entry when refused', async () => {
      await openCase({ nov_compliance_deadline: '2026-04-10' }, { [`POST ${CASE}/reinspections`]: new Error('The new deadline must be later') });
      type('Outcome', 'extended');
      expect(screen.getByText(/current: 10 Apr 2026/)).toBeInTheDocument();
      press('Log');
      await settle();
      expect(writes()).toEqual([]);
      type('New compliance deadline (required)', '2026-04-01');
      press('Log');
      expect(await screen.findByRole('alert')).toHaveTextContent('The new deadline must be later');
      expect(screen.getByLabelText('New compliance deadline (required)')).toHaveValue('2026-04-01');
    });

    it('removes a reinspection', async () => {
      const { change } = await openCase({ reinspections: [{ id: 3, inspect_date: '2026-04-02', inspector: 'sam', outcome: 'scheduled', notes: '' }] });
      change(`DELETE ${CASE}/reinspections/3`, { reinspections: [] });
      press('Remove reinspection on 2 Apr 2026');
      await waitFor(() => expect(screen.queryByRole('button', { name: /^Remove reinspection/ })).not.toBeInTheDocument());
      await settle();
    });
  });

  describe('attachments', () => {
    const doc = { id: 5, doc_category: 'evidence', is_confidential: true, pending_review: false, title: 'photo.jpg', filename: 'photo.jpg', size_bytes: 2048 };

    it('uploads a file with its category, as confidential unless the box is cleared', async () => {
      const { change } = await openCase({}, { [`POST ${CASE}/documents`]: new Error('File exceeds 25 MB limit') });
      type('Document category', 'evidence');
      expect(screen.getByLabelText('Confidential (exclude from public log)')).toBeChecked();
      const files = [new File(['x'], 'photo.jpg', { type: 'image/jpeg' })];
      fireEvent.change(screen.getByLabelText('Upload complaint supporting documents'), { target: { files } });
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Not uploaded: "photo.jpg": File exceeds 25 MB limit', 'error'));
      change(`POST ${CASE}/documents`, { documents: [doc] });
      fireEvent.change(screen.getByLabelText('Upload complaint supporting documents'), { target: { files } });
      expect(await screen.findByRole('link', { name: /^photo.jpg/ })).toHaveAttribute('href', '/api/complaints/documents/5/download');
      const form = apiCalls(mockApi, 'POST', `${CASE}/documents`).at(-1)[1].body;
      expect([form.get('doc_category'), form.get('is_confidential'), form.get('title'), form.get('file').name]).toEqual(['evidence', 'true', 'photo.jpg', 'photo.jpg']);
      await settle();
      fireEvent.click(screen.getByLabelText('Confidential (exclude from public log)'));
      fireEvent.change(screen.getByLabelText('Upload complaint supporting documents'), { target: { files } });
      await waitFor(() => expect(apiCalls(mockApi, 'POST', `${CASE}/documents`).at(-1)[1].body.get('is_confidential')).toBe('false'));
      await settle();
    });

    it('names a file that was refused, and goes on with the others', async () => {
      const { table, c } = await openCase();
      table[`POST ${CASE}/documents`] = ({ body }) => {
        if (body.get('file').name === 'old.doc') throw new Error('Save it as DOCX');
        return { ...c, documents: [doc] };
      };
      const files = [new File(['x'], 'old.doc'), new File(['x'], 'photo.jpg')];
      fireEvent.change(screen.getByLabelText('Upload complaint supporting documents'), { target: { files } });
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Not uploaded: "old.doc": Save it as DOCX', 'error'));
      expect(mockToast).toHaveBeenCalledWith('1 document uploaded', 'ok');
      expect(await screen.findByRole('link', { name: /^photo.jpg/ })).toBeInTheDocument();
      await settle();
    });

    it('shows the accessibility problems of a file on the case', async () => {
      const pdf = { ...doc, id: 6, title: 'survey.pdf', filename: 'survey.pdf' };
      await openCase({ documents: [pdf] }, { 'GET /api/complaints/documents/6/accessibility': { problems: ['It has no tags.'] } });
      expect(await screen.findByText('It has no tags.')).toBeInTheDocument();
    });

    it('deletes a file', async () => {
      const { change } = await openCase({ documents: [doc] });
      change(`DELETE ${CASE}/documents/5`, { documents: [] });
      press('Delete document photo.jpg');
      await waitFor(() => expect(screen.queryByRole('link', { name: /^photo.jpg/ })).not.toBeInTheDocument());
      await settle();
    });
  });

  describe('messages', () => {
    const box = /^Write an update for the complainant/;
    const internal = 'Internal note (hidden from resident & public)';

    it('keeps an internal note apart from a message to the resident', async () => {
      const note = { id: 1, sender_username: 'sam', sender_role: 'non_admin_staff', is_internal: true, body: 'Call the owner', created_at: '2026-03-03T15:00:00+00:00' };
      const { change } = await openCase({}, { [`POST ${CASE}/messages`]: new ApiError('This is required', 422, [{ loc: ['body', 'body'], msg: 'This is required' }]) });
      press('Send Message');
      await waitFor(() => expect(screen.getByLabelText(box)).toHaveAttribute('aria-invalid', 'true'));
      change(`POST ${CASE}/messages`, { messages: [note] });
      type(box, ' Call the owner ');
      fireEvent.click(screen.getByLabelText(internal));
      press('Send Message');
      expect(await screen.findByText('sam (Internal Note)')).toBeInTheDocument();
      expect(sent('POST', `${CASE}/messages`)).toEqual({ body: 'Call the owner', is_internal: true });
      expect(screen.getByLabelText(box)).toHaveValue('');
      expect(screen.getByLabelText(internal)).not.toBeChecked();
      await settle();
      type(box, 'We visited today');
      press('Send Message');
      await waitFor(() => expect(sent('POST', `${CASE}/messages`)).toEqual({ body: 'We visited today', is_internal: false }));
      await settle();
    });

    it.each([[true, 'Message sent'], [false, 'Message saved, but nobody was emailed: there is no email address, or email is not set up']])('says whether the person was emailed (%s)', async (emailed, said) => {
      const { change } = await openCase();
      change(`POST ${CASE}/messages`, { complainant_emailed: emailed });
      type(box, 'We visited today');
      press('Send Message');
      await waitFor(() => expect(mockToast).toHaveBeenCalledWith(said, 'ok'));
      await settle();
    });

    it('keeps the text, and that it is internal, when sending fails', async () => {
      await openCase({}, { [`POST ${CASE}/messages`]: new Error('Try later') });
      type(box, 'Call the owner');
      fireEvent.click(screen.getByLabelText(internal));
      press('Send Message');
      expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
      expect(screen.getByLabelText(box)).toHaveValue('Call the owner');
      expect(screen.getByLabelText(internal)).toBeChecked();
    });

    it('does not make the next case start with an internal note or a public file', async () => {
      await openCase();
      fireEvent.click(screen.getByLabelText(internal));
      fireEvent.click(screen.getByLabelText('Confidential (exclude from public log)'));
      press('COM-2026-0042');
      await screen.findByRole('heading', { name: 'COM-2026-0042' });
      expect(screen.getByLabelText(internal)).not.toBeChecked();
      expect(screen.getByLabelText('Confidential (exclude from public log)')).toBeChecked();
    });
  });

  describe('logging a complaint for someone', () => {
    const fill = () => {
      fireEvent.click(screen.getByRole('tab', { name: '+ Log Oral / Staff Complaint' }));
      type('Intake Channel', 'written');
      type('Complainant Name (Confidential)', 'Lee Fox');
      type('Complainant Phone (Confidential)', '555-0102');
      type('Property / Location', '5 Elm St');
      type('Ordinance Section', 'Noise');
      type('Conduct Description (required)', 'Barking dog');
      press('Save Complaint');
    };

    it('saves it and opens the new case', async () => {
      const created = makeCase({ id: 43, complaint_number: 'COM-2026-0043', conduct_description: 'Barking dog' });
      const table = await openPage([makeCase()]);
      table[`POST ${BASE}`] = () => { table[BASE] = { items: [created, makeCase()], stats }; return created; };
      fill();
      expect(await screen.findByRole('heading', { name: 'COM-2026-0043' })).toBeInTheDocument();
      expect(sent('POST', BASE)).toMatchObject({
        intake_channel: 'written', complainant_name: 'Lee Fox', complainant_phone: '555-0102', subject_property_address: '5 Elm St', ordinance_section: 'Noise', conduct_description: 'Barking dog',
      });
      expect(window.location.pathname).toBe('/app/complaints-manage/43');
      await settle();
    });

    it('keeps everything typed when refused', async () => {
      await openPage([makeCase()], { [`POST ${BASE}`]: new Error('Try later') });
      fill();
      expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
      expect(screen.getByLabelText('Complainant Name (Confidential)')).toHaveValue('Lee Fox');
      expect(screen.getByLabelText('Conduct Description (required)')).toHaveValue('Barking dog');
    });
  });

  describe('work orders', () => {
    const WO = `${BASE}/work-orders`;
    const order = { id: 8, work_order_number: 'WO-2026-0008', source_complaint_id: 41, category: 'Other', asset_id: '', location: '12 Elm St', description: 'Fix sign', priority: 'normal', status: 'open', assigned_crew: 'Public Works', estimated_cost: '', completion_notes: '' };

    it('makes one from the open case and shows the list', async () => {
      const { table } = await openCase({}, { [`POST ${WO}`]: new Error('Try later'), [WO]: [order] });
      press('Create Work Order');
      expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
      table[`POST ${WO}`] = order;
      press('Create Work Order');
      expect(await screen.findByText('WO-2026-0008')).toBeInTheDocument();
      expect(sent('POST', WO)).toEqual({
        source_complaint_id: 41, category: 'Other', location: '12 Elm St', description: 'From COM-2026-0041: Loud music at night', assigned_crew: 'Public Works',
      });
      await settle();
    });

    it('shows the ones made already', async () => {
      await openCase({ work_orders: [{ id: 8, work_order_number: 'WO-2026-0008', status: 'in_progress' }] });
      const link = screen.getByRole('link', { name: 'WO-2026-0008' });
      expect(link).toHaveAttribute('href', '/app/complaints-manage/work_orders?edit=order-8');
      expect(link.parentElement).toHaveTextContent('In Progress');
    });

    it('makes one from the longest complaint a resident can send', async () => {
      await openCase({ conduct_description: 'x'.repeat(5000) }, { [`POST ${WO}`]: order, [WO]: [order] });
      press('Create Work Order');
      await screen.findByText('WO-2026-0008');
      const { description } = sent('POST', WO);
      expect(description).toHaveLength(5000);
      expect(description).toMatch(/^From COM-2026-0041: xxx/);
      await settle();
    });

    it('opens the work order that an email links to', async () => {
      await openPage([], { [WO]: [order] }, { at: '/app/complaints-manage/work_orders' });
      await screen.findByText('WO-2026-0008');
      window.history.replaceState(null, '', '/app/complaints-manage/work_orders?edit=order-8');
      fireEvent.popState(window);
      expect(await screen.findByRole('dialog', { name: /WO-2026-0008/ })).toBeInTheDocument();
    });

    it('edits only the details that changed, and keeps them when refused', async () => {
      const table = await openPage([], { [WO]: [order], [`PATCH ${WO}/8`]: new Error('Invalid work order priority') }, { at: '/app/complaints-manage/work_orders' });
      fireEvent.click(await screen.findByRole('button', { name: 'Edit work order WO-2026-0008' }));
      const dialog = within(screen.getByRole('dialog', { name: /WO-2026-0008/ }));
      const values = [['Assigned Crew', 'Night crew'], ['Priority', 'high'], ['Asset ID (optional)', 'SIGN-2'], ['Estimated Cost (optional)', '80'], ['Completion / Staff Notes', 'Bring a ladder']];
      for (const [label, value] of values) fireEvent.change(dialog.getByLabelText(label), { target: { value } });
      fireEvent.click(dialog.getByRole('button', { name: 'Save Details' }));
      expect(await dialog.findByRole('alert')).toHaveTextContent('Invalid work order priority');
      expect(dialog.getByLabelText('Assigned Crew')).toHaveValue('Night crew');
      expect(sent('PATCH', `${WO}/8`)).toEqual({ assigned_crew: 'Night crew', priority: 'high', asset_id: 'SIGN-2', estimated_cost: '80', completion_notes: 'Bring a ladder' });
      table[`PATCH ${WO}/8`] = { ...order, assigned_crew: 'Night crew' };
      for (const [label, value] of [['Priority', 'normal'], ['Asset ID (optional)', ''], ['Estimated Cost (optional)', ''], ['Completion / Staff Notes', '']]) fireEvent.change(dialog.getByLabelText(label), { target: { value } });
      fireEvent.click(dialog.getByRole('button', { name: 'Save Details' }));
      expect(await screen.findByText('Night crew')).toBeInTheDocument();
      expect(sent('PATCH', `${WO}/8`)).toEqual({ assigned_crew: 'Night crew' });
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    });

    it('does not send a cost that is not an amount', async () => {
      await openPage([], { [WO]: [order] }, { at: '/app/complaints-manage/work_orders' });
      fireEvent.click(await screen.findByRole('button', { name: 'Edit work order WO-2026-0008' }));
      const dialog = within(screen.getByRole('dialog', { name: /WO-2026-0008/ }));
      fireEvent.change(dialog.getByLabelText('Estimated Cost (optional)'), { target: { value: 'abc' } });
      fireEvent.click(dialog.getByRole('button', { name: 'Save Details' }));
      expect(await dialog.findByRole('alert')).toHaveTextContent('Enter one amount');
      expect(dialog.getByLabelText('Estimated Cost (optional)')).toHaveAttribute('aria-invalid', 'true');
      expect(sent('PATCH', `${WO}/8`)).toBeUndefined();
    });

    it('changes a status at once and says who was emailed, and deletes', async () => {
      await openPage([], { [WO]: [order], [`PATCH ${WO}/8`]: { ...order, status: 'completed', told: 'pat@example.com was emailed.' }, [`DELETE ${WO}/8`]: { deleted: true, id: 8 } }, { at: '/app/complaints-manage/work_orders' });
      fireEvent.change(await screen.findByLabelText('Status for work order WO-2026-0008'), { target: { value: 'completed' } });
      await waitFor(() => expect(screen.getByLabelText('Status for work order WO-2026-0008')).toHaveValue('completed'));
      expect(sent('PATCH', `${WO}/8`)).toEqual({ status: 'completed' });
      expect(mockToast).toHaveBeenCalledWith('Work order updated. pat@example.com was emailed.', 'ok');
      press('Delete work order WO-2026-0008');
      expect(await screen.findByText('No Public Works work orders yet.')).toBeInTheDocument();
      await settle();
    });
  });
});

describe('switched-off work orders', () => {
  beforeEach(() => {
    window.history.replaceState(null, '', '/app/complaints-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path) => (path === '/api/complaints' ? { items: [] } : []));
  });

  it('falls back to the queue without asking for work orders', async () => {
    render(
      <FeaturesContext.Provider value={{ complaints: { work_orders: false } }}>
        <ComplaintsManagePage me={{ role: 'admin', permissions: ['complaints.manage', 'complaints.work_orders'] }} />
      </FeaturesContext.Provider>, { at: '/app/complaints-manage/work_orders' });
    expect(await screen.findByRole('tab', { name: /Complaint Queue/ })).toHaveAttribute('aria-selected', 'true');
    expect(screen.queryByRole('heading', { name: 'Work Orders' })).not.toBeInTheDocument();
    expect(mockApi.mock.calls.some(([path]) => path.startsWith('/api/complaints/work-orders'))).toBe(false);
  });
});

describe('the complaint queue list', () => {
  it('says what each complaint is about and how old it is', async () => {
    const received = new Date(Date.now() - 12 * 24 * 60 * 60 * 1000).toISOString();
    const long = `Trailer parked on the front lawn ${'and more '.repeat(20)}`;
    await openPage([
      makeCase({ id: 61, complaint_number: 'COM-2026-0061', conduct_description: 'Barking dog every night', created_at: received }),
      makeCase({ id: 62, complaint_number: 'COM-2026-0062', conduct_description: long }),
    ]);
    const row = (await screen.findByText('Barking dog every night')).closest('tr');
    expect(row).toHaveTextContent('12d ago');
    expect(screen.getByText(/^Trailer parked on the front lawn.*…$/).textContent.length).toBeLessThanOrEqual(90);
  });
});
