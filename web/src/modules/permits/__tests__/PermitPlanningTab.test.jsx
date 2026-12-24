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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitPlanningTab from '../tabs/PermitPlanningTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const planning = {
  complete_date: '2026-03-02', extended_60_days: false, extension_notice_date: '', zoning_district: 'R-1', neighbor_notice_sent_date: '2026-03-10',
  planning_commission_date: '2026-04-01', public_hearing_date: '2026-04-08', council_hearing_date: '2026-04-20', conditions_of_approval: 'Plant a hedge',
  abutting_owners: [{ name: 'Pat', address: '3 Elm St', parcel_id: '01-3' }],
};
const permit = {
  id: 42,
  planning_data: planning,
  statutory_clock: { started: true, statutory_days: 60, deadline_date: '2026-05-01', days_remaining: 20, urgency: 'ok' },
};
const SAVE = '/api/permits/42';

/** Shows the tab as the permit page does: the saved permit replaces the one on screen. */
function Tab({ initial, isManager }) {
  const [current, setCurrent] = useState(initial);
  return <PermitPlanningTab permit={current} isManager={isManager} onUpdated={setCurrent} />;
}
const show = (initial = permit, isManager = true) => render(<ToastProvider><Tab initial={initial} isManager={isManager} /></ToastProvider>);
const serve = (routes) => serveApi(mockApi, routes);
const saved = (o) => ({ ...permit, planning_data: JSON.parse(o.body).planning_data });
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => { mockApi.mockReset(); });

describe('the statutory review clock', () => {
  const clock = (statutory_clock, isManager) => {
    show({ ...permit, statutory_clock }, isManager);
    return screen.getByText('Statutory Review Clock:').parentElement;
  };

  it.each([
    ['time left', { started: true, statutory_days: 60, deadline_date: '2026-05-01', days_remaining: 20, urgency: 'ok' }, '60-Day Rule · Due May 1, 2026 · 20 day(s) remaining'],
    ['a missed deadline', { started: true, statutory_days: 120, deadline_date: '2026-05-01', days_remaining: -4, urgency: 'overdue' }, '120-Day Rule · Due May 1, 2026 · OVERDUE by 4 day(s)'],
    ['a decided case', { started: true, statutory_days: 60, deadline_date: '2026-05-01', days_remaining: -4, urgency: 'completed' }, 'Due May 1, 2026 · Decision Completed'],
  ])('shows %s', (_, value, text) => {
    expect(clock(value, true)).toHaveTextContent(text);
  });

  it.each([
    ['staff', true, 'Not started — set the Application Complete Date below to start the 60-day statutory review clock.'],
    ['applicants', false, 'Not started — city staff will start the 60-day statutory review clock once the application is marked complete.'],
  ])('tells %s how it starts', (_, isManager, text) => {
    expect(clock({ started: false, statutory_days: 60, deadline_date: '', days_remaining: null, urgency: 'not_started' }, isManager)).toHaveTextContent(text);
  });
});

describe('planning case details', () => {
  it('sends the whole case, so that nothing already recorded is lost', async () => {
    serve({ [`PATCH ${SAVE}`]: saved });
    show({ ...permit, planning_data: { ...planning, agenda_backlog_id: 9 } });
    type('Application Complete Date (Starts 60-Day Clock)', '2026-03-05');
    type('Zoning District', 'R-2');
    type('Abutting Neighbor Notice Sent', '2026-03-11');
    type('Planning Commission Date', '2026-04-02');
    type('Public Hearing Date', '2026-04-09');
    type('City Council Action Date', '2026-04-21');
    type('Hearing Time', '18:30');
    type('Hearing Place', 'Town Hall');
    type('Send Written Comments To', 'PO Box 1');
    type('Conditions of Approval / Findings', 'Plant two hedges');
    fireEvent.click(screen.getByRole('checkbox', { name: /60-Day Statutory Extension Notice Sent/ }));
    type('Extension Notice Date', '2026-04-15');
    click('Save Planning & Zoning');
    await message('Planning & Zoning details saved');
    expect(sentBodies(mockApi, 'PATCH', SAVE)).toEqual([{
      planning_data: {
        complete_date: '2026-03-05', extended_60_days: true, extension_notice_date: '2026-04-15', zoning_district: 'R-2', neighbor_notice_sent_date: '2026-03-11',
        planning_commission_date: '2026-04-02', public_hearing_date: '2026-04-09', council_hearing_date: '2026-04-21', conditions_of_approval: 'Plant two hedges',
        hearing_time: '18:30', hearing_place: 'Town Hall', hearing_comments_to: 'PO Box 1',
        abutting_owners: planning.abutting_owners, agenda_backlog_id: 9,
      },
    }]);
  });

  it('shows why saving was refused and keeps what was typed', async () => {
    serve({ [`PATCH ${SAVE}`]: new Error('Complete Date must be YYYY-MM-DD') });
    show();
    type('Conditions of Approval / Findings', 'Long findings');
    click('Save Planning & Zoning');
    expect(await screen.findByRole('alert')).toHaveTextContent('Complete Date must be YYYY-MM-DD');
    expect(screen.getByLabelText('Conditions of Approval / Findings')).toHaveValue('Long findings');
    expect(screen.getByRole('button', { name: 'Save Planning & Zoning' })).not.toHaveAttribute('aria-disabled');
  });

  it('is read-only for people who do not manage permits', () => {
    show(permit, false);
    expect(screen.getByText('Zoning District:').parentElement).toHaveTextContent('Zoning District: R-1');
    expect(screen.getByText('Application Complete Date:').parentElement).toHaveTextContent('Mar 2, 2026');
    expect(screen.getByText('Planning Commission Date:').parentElement).toHaveTextContent('Apr 1, 2026');
    expect(screen.getByText('Public Hearing Date:').parentElement).toHaveTextContent('Apr 8, 2026');
    expect(screen.getByText('City Council Date:').parentElement).toHaveTextContent('Apr 20, 2026');
    expect(screen.getByText('Plant a hedge')).toBeInTheDocument();
    expect(screen.queryByRole('button')).toBeNull();
    expect(screen.queryByRole('textbox')).toBeNull();
  });
});

describe('abutting property owners', () => {
  it('adds and removes neighbors, and saves the list', async () => {
    serve({ [`PATCH ${SAVE}`]: saved });
    show();
    type('Owner Name', 'Sam');
    type('Mailing Address', '4 Elm St');
    type('Parcel ID', '01-4');
    click('+ Add Neighbor');
    expect(screen.getByText('Abutting Property Owners (2)')).toBeInTheDocument();
    expect(screen.getByLabelText('Owner Name')).toHaveValue('');
    click('Remove abutting owner Pat');
    expect(screen.getByText('Abutting Property Owners (1)')).toBeInTheDocument();
    click('Save Planning & Zoning');
    await message('Planning & Zoning details saved');
    expect(sentBodies(mockApi, 'PATCH', SAVE)[0].planning_data.abutting_owners).toEqual([{ name: 'Sam', address: '4 Elm St', parcel_id: '01-4' }]);
  });

  it('needs a name or an address', () => {
    show();
    type('Parcel ID', '01-4');
    click('+ Add Neighbor');
    expect(screen.getByText('Abutting Property Owners (1)')).toBeInTheDocument();
  });

  it('offers the notice letters only once the neighbors are saved', async () => {
    serve({ [`PATCH ${SAVE}`]: saved });
    show({ ...permit, planning_data: { ...planning, abutting_owners: [] } });
    type('Mailing Address', '4 Elm St');
    click('+ Add Neighbor');
    expect(screen.queryByRole('link', { name: /Neighbor Notice Letters/ })).toBeNull();
    click('Save Planning & Zoning');
    expect(await screen.findByRole('link', { name: /Neighbor Notice Letters/ })).toHaveAttribute('href', '/api/permits/42/neighbor-notices-pdf');
  });
});

describe('sending the hearing to the agenda', () => {
  const PUSH = '/api/permits/42/push-to-agenda';

  it('shows the backlog item it created', async () => {
    serve({ [`POST ${PUSH}`]: { ...permit, planning_data: { ...planning, agenda_backlog_id: 31 } } });
    show();
    click('Send Hearing to Agenda Backlog');
    expect(await screen.findByRole('button', { name: 'In Agenda Backlog (#31) — Push Again' })).toBeInTheDocument();
    expect(apiCalls(mockApi, 'POST', PUSH)).toHaveLength(1);
    await message('Hearing item added to Agenda Backlog');
  });

  it('shows why it was refused', async () => {
    serve({ [`POST ${PUSH}`]: new Error('Insufficient permissions: agendas.manage required') });
    show();
    click('Send Hearing to Agenda Backlog');
    expect(await screen.findByRole('alert')).toHaveTextContent('Insufficient permissions: agendas.manage required');
    expect(screen.getByRole('button', { name: 'Send Hearing to Agenda Backlog' })).not.toHaveAttribute('aria-disabled');
  });
});
