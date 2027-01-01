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
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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
const asNumbers = (planning) => Object.fromEntries(
  Object.entries(planning).map(([name, value]) => [name, name.startsWith('decision_days') && value !== '' ? Number(value) : value]),
);
const saved = (o) => ({ ...permit, planning_data: asNumbers(JSON.parse(o.body).planning_data) });
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));

beforeEach(() => { mockApi.mockReset(); });

describe('the deadline to decide', () => {
  const clock = (statutory_clock, isManager) => {
    show({ ...permit, statutory_clock }, isManager);
    return screen.getByText('Decision Deadline:').parentElement;
  };
  const running = { applies: true, started: true, counted_from: 'complete', start_date: '2026-03-02', statutory_days: 60, deadline_date: '2026-05-01', days_remaining: 20, urgency: 'ok' };

  it.each([
    ['time left', running, '1 May 2026 · 20 days left · 60 days from 2 Mar 2026, the day the application was complete.'],
    ['a missed deadline', { ...running, extended: true, statutory_days: 120, days_remaining: -4, urgency: 'overdue' }, 'Overdue by 4 days · 120 days, extended, from 2 Mar 2026'],
    ['a decided case', { ...running, days_remaining: -4, urgency: 'completed' }, '1 May 2026 · Decided'],
    ['a case counted from its submission', { ...running, counted_from: 'submitted' }, 'the day it was submitted, until the city finds it complete.'],
    ['a draft', { applies: true, started: false, days_allowed: 60, urgency: 'not_started' }, '60 days, once the application is submitted.'],
    ['none', { applies: false, started: false, urgency: 'not_started' }, 'None. Set one for this permit below'],
  ])('shows %s', (_, value, text) => {
    expect(clock(value, true)).toHaveTextContent(text);
  });

  it('gives an applicant no date while it can still move', () => {
    const box = clock({ ...running, days_allowed: 60, counted_from: 'submitted' }, false);
    expect(box).toHaveTextContent('60 days, once the city finds the application complete.');
    expect(box).not.toHaveTextContent('1 May 2026');
  });

  it('tells an applicant when there is none', () => {
    expect(clock({ applies: false, started: false, urgency: 'not_started' }, false)).toHaveTextContent('Decision Deadline: None for this permit.');
  });

  it('takes the permit\'s own days as typed, and says what blank means', async () => {
    serve({ [`PATCH ${SAVE}`]: saved });
    show({ ...permit, planning_data: { ...planning, decision_days: 0 }, statutory_clock: { ...running, type_days: 60, type_days_extended: 120 } });
    expect(screen.getByLabelText('Days to Decide on This Permit')).toHaveValue('0');
    expect(screen.getByText('Leave blank for the 60 days of its permit type. 0 means no deadline.')).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'Extension Notice Sent (120 Days in Total)' })).toBeInTheDocument();
    type('Days to Decide on This Permit', '90');
    type('Total Days if Extended', '150');
    expect(screen.getByRole('checkbox', { name: 'Extension Notice Sent (150 Days in Total)' })).toBeInTheDocument();
    click('Save Planning & Zoning');
    await message('Planning & Zoning details saved');
    expect(sentBodies(mockApi, 'PATCH', SAVE)).toEqual([{ planning_data: { decision_days: '90', decision_days_extended: '150' } }]);
  });

  it.each([['decision_days', 'Days to Decide on This Permit'], ['decision_days_extended', 'Total Days if Extended']])('marks %s when it is refused', async (name, label) => {
    serve({ [`PATCH ${SAVE}`]: Object.assign(new Error('Enter a whole number'), { detail: [{ loc: ['body', name], msg: 'Enter a whole number' }] }) });
    show();
    type(label, 'soon');
    click('Save Planning & Zoning');
    await screen.findByRole('alert');
    expect(screen.getByLabelText(label)).toBeInvalid();
  });
});

describe('planning case details', () => {
  it('sends what was changed and leaves the rest of the case alone', async () => {
    serve({ [`PATCH ${SAVE}`]: saved });
    show({ ...permit, planning_data: { ...planning, agenda_backlog_id: 9 } });
    type('Application Complete Date (Starts the Days to Decide)', '2026-03-05');
    type('Zoning District', 'R-2');
    type('Abutting Neighbor Notice Sent', '2026-03-11');
    type('Planning Commission Date', '2026-04-02');
    type('Public Hearing Date', '2026-04-09');
    type('City Council Action Date', '2026-04-21');
    type('Hearing Time', '18:30');
    type('Hearing Place', 'Town Hall');
    type('Send Written Comments To', 'PO Box 1');
    type('Conditions of Approval / Findings', 'Plant two hedges');
    fireEvent.click(screen.getByRole('checkbox', { name: /Extension Notice Sent/ }));
    type('Extension Notice Date', '2026-04-15');
    click('Save Planning & Zoning');
    await message('Planning & Zoning details saved');
    expect(sentBodies(mockApi, 'PATCH', SAVE)).toEqual([{
      planning_data: {
        complete_date: '2026-03-05', extended_60_days: true, extension_notice_date: '2026-04-15', zoning_district: 'R-2', neighbor_notice_sent_date: '2026-03-11',
        planning_commission_date: '2026-04-02', public_hearing_date: '2026-04-09', council_hearing_date: '2026-04-21', conditions_of_approval: 'Plant two hedges',
        hearing_time: '18:30', hearing_place: 'Town Hall', hearing_comments_to: 'PO Box 1',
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
    expect(screen.getByText('Application Complete Date:').parentElement).toHaveTextContent('2 Mar 2026');
    expect(screen.getByText('Planning Commission Date:').parentElement).toHaveTextContent('1 Apr 2026');
    expect(screen.getByText('Public Hearing Date:').parentElement).toHaveTextContent('8 Apr 2026');
    expect(screen.getByText('City Council Date:').parentElement).toHaveTextContent('20 Apr 2026');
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
    await waitFor(() => expect(screen.getByLabelText('Owner Name')).toHaveValue(''));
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
