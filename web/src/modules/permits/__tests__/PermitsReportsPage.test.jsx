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
import { apiCalls, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitsReportsPage from '../PermitsReportsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const REPORTS = '/api/permits/reports';
const ASSESSOR = `${REPORTS}/assessor?date_field=issued&start_date=&end_date=&status=all`;
const INSPECTOR = `${REPORTS}/inspector?inspector=&status=all&start_date=&end_date=`;
const summary = {
  permits: {
    total: 41, open: 12, issued: 27, avg_turnaround_days: 6.5, total_estimated_value: 1250000,
    by_status: [], by_type: [{ type: 'Building', count: 30 }, { type: 'Fence', count: 11 }],
    by_month: [{ month: '2026-04', count: 18, estimated_value: 0 }, { month: '2026-05', count: 23, estimated_value: 0 }],
    statutory_overdue: 0, statutory_warning: 0,
  },
  revenue: { fees_assessed_cents: 1234567, payments_cents: 1000050, waivers_cents: 0, balance_due_cents: 234517, escrow_held_cents: 50000 },
  inspections: { scheduled: 4, passed: 19, failed: 2, partial: 3 },
  contractors: { total: 16, compliant: 14, blocked: 2, expiring_soon: 7 },
  compliance_programs: { total: 17, overdue: 6, due_soon: 1, ok: 10 },
  code_enforcement: { total: 25, open: 9, overdue: 8 },
};
const config = {
  city_fee_split: 0.6, plan_check_split: 0.8, surcharge_rate: 0.0005, min_surcharge: 1,
  include_contractor_license: false, include_valuation: true, include_city_fee_split: true, include_plan_check: true,
  include_plan_check_split: true, include_surcharge: true, include_paid: true, include_date_finaled: true,
};
const defaults = { ...config, city_fee_split: 0.75, plan_check_split: 0.75 };
const feeRow = {
  permit_number: 'PRM-7', permit_type: 'Building', name: 'Oakridge Builders', contractor_name: 'Oakridge Builders', contractor_license: 'GC-100',
  project_address: '5 Elm St', date_issued: '2026-04-02', date_finaled: '2026-05-06', valuation: 20000, city_fee: 300, city_fee_75: 180,
  plan_check_fee: 100, plan_check_fee_75: 80, surcharge: 10, paid: 410, is_paid: true, paid_mark: 'x',
};
const ledger = {
  city_title: 'Oakridge', year: 2026, quarter: null, period_label: '2026 Annual', config, rows: [feeRow],
  totals: { valuation: 20001, city_fee: 301, city_fee_75: 181, plan_check_fee: 101, plan_check_fee_75: 81, surcharge: 11, paid: 411, total_inspector_fees: 262 },
};
const assessorRow = {
  permit_number: 'PRM-8', file_date: '2026-01-05', status: 'closed', closed_date: '2026-03-04', permit_type: 'Deck', permit_date: '2026-01-09',
  owner_name: 'Pat', owner_address: '6 Elm St', project_value: 8000, project_description: 'New deck', assessment_final_date: '',
};
const inspectorRow = {
  permit_number: 'PRM-9', property_address: '7 Elm St', contact: 'Sam / Oakridge Builders', permit_type: 'Building — Addition', issued_date: '2026-02-03',
  pending_inspections: 'Framing (2026-06-20) [Pat]', as_built_status: 'Pending Submission',
};

const serve = (routes) => serveApi(mockApi, {
  [`${REPORTS}/summary`]: summary,
  [`${REPORTS}/doli?year=2026`]: ledger,
  [ASSESSOR]: { rows: [assessorRow], count: 1, total_project_value: 8500 },
  [INSPECTOR]: { rows: [inspectorRow], count: 1 },
  ...routes,
}, { fallback: {} });
const show = async (props) => {
  render(<ToastProvider><PermitsReportsPage {...props} /></ToastProvider>);
  await screen.findByRole('heading', { name: 'Reports & Revenue' });
};
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const cardOf = (title) => within(screen.getByText(title).closest('.card'));
const section = (title) => within(screen.getByRole('heading', { name: title }).closest('.card'));
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
const choose = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const cells = (row) => within(row).getAllByRole('cell').map((c) => c.textContent);

beforeEach(() => {
  mockApi.mockReset();
  vi.useFakeTimers({ toFake: ['Date'], now: new Date(2026, 5, 15, 12) });
});
afterEach(() => { vi.useRealTimers(); });

describe('the operational summary', () => {
  it('shows the figures from the server', async () => {
    serve({});
    await show();
    expect(cardOf('Total Permits').getByText('41')).toBeInTheDocument();
    expect(cardOf('Total Permits').getByText('12 open · 27 issued/closed')).toBeInTheDocument();
    expect(cardOf('Avg. Review Turnaround').getByText('6.5d')).toBeInTheDocument();
    expect(cardOf('Avg. Review Turnaround').getByText('Est. Value: $1,250,000.00')).toBeInTheDocument();
    expect(cardOf('Fees Collected').getByText('$10,000.50')).toBeInTheDocument();
    expect(cardOf('Fees Collected').getByText('Assessed: $12,345.67')).toBeInTheDocument();
    expect(cardOf('Outstanding Balance').getByText('$2,345.17')).toBeInTheDocument();
    expect(cardOf('Outstanding Balance').getByText('Escrow Held: $500.00')).toBeInTheDocument();
    expect(section('Monthly Permit Volume').getByText('2026-05').parentElement).toHaveTextContent('2026-0523');
    expect(screen.getByRole('row', { name: 'Fence 11' })).toBeInTheDocument();
    const counts = (title) => screen.getByRole('heading', { name: title }).closest('.card').textContent;
    expect(counts('Inspections')).toContain('Scheduled: 4Passed: 19Failed / Partial: 5');
    expect(counts('Contractor Licensing')).toContain('Compliant: 14Blocked / Expired: 2Expiring ≤ 30d: 7');
    expect(counts('Rental & Fire Compliance')).toContain('On Schedule: 10Due ≤ 30d: 1Overdue: 6');
    expect(counts('Code Enforcement')).toContain('Total Cases: 25Open Cases: 9Overdue Deadlines: 8');
    expect(screen.getByRole('link', { name: 'Export Report CSV' })).toHaveAttribute('href', `${REPORTS}/summary.csv`);
  });

  it('says when a city has no permits yet', async () => {
    serve({ [`${REPORTS}/summary`]: { ...summary, permits: { ...summary.permits, total: 0, avg_turnaround_days: null, by_type: [], by_month: [] } } });
    await show();
    expect(cardOf('Avg. Review Turnaround').getByText('—')).toBeInTheDocument();
    expect(screen.getByText('No permit applications recorded yet.')).toBeInTheDocument();
    expect(screen.getByText('No permits recorded yet.')).toBeInTheDocument();
  });

  it('shows why it could not be loaded and loads it on Try Again', async () => {
    let answer = new Error('Database is down');
    serve({ [`${REPORTS}/summary`]: () => answer });
    render(<ToastProvider><PermitsReportsPage /></ToastProvider>);
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
    answer = summary;
    click('Try Again');
    expect(await screen.findByRole('heading', { name: 'Reports & Revenue' })).toBeInTheDocument();
  });

  it('shows new figures on Refresh', async () => {
    let answer = summary;
    serve({ [`${REPORTS}/summary`]: () => answer });
    await show();
    answer = { ...summary, permits: { ...summary.permits, total: 42 } };
    click('Refresh');
    await waitFor(() => expect(cardOf('Total Permits').getByText('42')).toBeInTheDocument());
  });

  it.each([
    ['Open Review Queue', '#permits-review'],
    ['Manage Contractors', '#contractors'],
    ['View Compliance Programs', '#compliance-programs'],
    ['Open Code Enforcement', '#complaints-manage'],
  ])('%s opens its page', async (name, target) => {
    serve({});
    const onNavigate = vi.fn();
    await show({ onNavigate });
    click(name);
    expect(onNavigate).toHaveBeenCalledWith(target);
  });

  it.each([
    [true, 'The digest was not sent, because nobody is chosen to get permit emails. Choose them under Permit Preferences, Email Notifications.'],
    [false, 'The digest was not sent, because outgoing email is not set up.'],
  ])('says why a digest with items reached nobody (email set up: %s)', async (configured, reason) => {
    serve({ '/api/notifications/mail-status': { configured }, [`POST ${REPORTS}/send-daily-digest`]: { sent: false, items: 2 } });
    await show();
    fireEvent.click(screen.getByRole('button', { name: 'Send Daily Digest Now' }));
    await message(reason);
  });

  it('shows code case figures that could not be counted as unavailable', async () => {
    serve({ [`${REPORTS}/summary`]: { ...summary, code_enforcement: { total: null, open: null, overdue: null } } });
    await show();
    expect(screen.getByText('Open Cases:', { exact: false })).toHaveTextContent('Open Cases: Unavailable');
  });

  it('sends the daily digest and says whether there was anything to send', async () => {
    let answer = { sent: true, items: 3 };
    serve({ [`POST ${REPORTS}/send-daily-digest`]: () => answer });
    await show();
    click('Send Daily Digest Now');
    await message('Daily compliance digest sent to staff recipients');
    answer = { sent: false, items: 0 };
    click('Send Daily Digest Now');
    await message('No overdue/expiring items to report');
    answer = new Error('Daily compliance digest was recently sent.');
    click('Send Daily Digest Now');
    await message('Daily compliance digest was recently sent.');
    expect(apiCalls(mockApi, 'POST', `${REPORTS}/send-daily-digest`)).toHaveLength(3);
  });
});

describe('the inspector fee report', () => {
  const table = () => screen.findByRole('table', { name: 'Building Inspector Permit and Fee Report' });

  it('shows each permit, the totals and the share due to the inspector', async () => {
    serve({});
    await show();
    const rows = within(await table()).getAllByRole('row');
    expect(rows.map((r) => r.textContent)[0]).toContain('City Fee60%Plan Ck.80%Surcharge');
    expect(cells(rows[1])).toEqual([
      'PRM-7', 'Building', 'Oakridge Builders', '5 Elm St', '2 Apr 2026', '$20,000.00', '$300.00', '$180.00', '$100.00', '$80.00', '$10.00', 'x', '6 May 2026',
    ]);
    expect(cells(rows[2])).toEqual([
      'Totals (1 permits · 2026 Annual)', '$20,001.00', '$301.00', '$181.00', '$101.00', '$81.00', '$11.00', '$411.00', '',
    ]);
    expect(rows[3]).toHaveTextContent('Total Inspector Fees (City Fee Split + Plan Check Split): $262.00');
  });

  it('shows only the columns the city chose', async () => {
    serve({ [`${REPORTS}/doli?year=2026`]: { ...ledger, config: { ...config, include_contractor_license: true, include_valuation: false, include_plan_check: false, include_paid: false } } });
    await show();
    const [head, row, totals] = within(await table()).getAllByRole('row');
    expect(within(head).getAllByRole('columnheader').map((h) => h.textContent)).toEqual([
      'Permit #', 'Permit Type', 'Name', 'License #', 'Project Address', 'Date Issued', 'City Fee', '60%', 'Surcharge', 'Date Finaled',
    ]);
    expect(cells(row)).toEqual(['PRM-7', 'Building', 'Oakridge Builders', 'GC-100', '5 Elm St', '2 Apr 2026', '$300.00', '$180.00', '$10.00', '6 May 2026']);
    expect(cells(totals)).toEqual(['Totals (1 permits · 2026 Annual)', '$301.00', '$181.00', '$11.00', '']);
  });

  it('loads and downloads the year and quarter that are chosen', async () => {
    serve({ [`${REPORTS}/doli?year=2024&quarter=3`]: { ...ledger, period_label: '2024 Q3', rows: [] } });
    await show();
    expect(screen.getByRole('link', { name: 'Download CSV' })).toHaveAttribute('href', `${REPORTS}/doli.csv?year=2026`);
    choose('Report Year', '2024');
    choose('Report Period', '3');
    expect(await screen.findByText('No issued permits found for 2024 Q3.')).toBeInTheDocument();
    const csv = screen.getByRole('link', { name: 'Download CSV' });
    expect(csv).toHaveAttribute('href', `${REPORTS}/doli.csv?year=2024&quarter=3`);
    expect(section('Building Inspector Permit & Fee Report').getByRole('link', { name: /Export PDF/ }))
      .toHaveAttribute('href', `${REPORTS}/doli.pdf?year=2024&quarter=3`);
  });

  it('shows why it could not be loaded', async () => {
    let answer = new Error('Ledger unavailable');
    serve({ [`${REPORTS}/doli?year=2026`]: () => answer });
    await show();
    expect(await screen.findByRole('alert')).toHaveTextContent('Ledger unavailable');
    expect(screen.queryByText(/No issued permits found/)).not.toBeInTheDocument();
    answer = ledger;
    click('Try Again');
    expect(await table()).toBeInTheDocument();
  });

  it('never shows the rows of one year under another', async () => {
    let answerLate;
    serve({
      [`${REPORTS}/doli?year=2025`]: () => new Promise((resolve) => { answerLate = resolve; }),
      [`${REPORTS}/doli?year=2024`]: new Error('Ledger unavailable'),
    });
    await show();
    await table();
    choose('Report Year', '2025');
    choose('Report Year', '2024');
    expect(await screen.findByRole('alert')).toHaveTextContent('Ledger unavailable');
    await act(async () => { answerLate(ledger); });
    expect(screen.queryByRole('table', { name: 'Building Inspector Permit and Fee Report' })).not.toBeInTheDocument();
  });

  it('saves the settings and shows the report again with them', async () => {
    let saved = config;
    serve({
      [`${REPORTS}/doli?year=2026`]: () => ({ ...ledger, config: saved }),
      [`PUT ${REPORTS}/doli/config`]: (o) => { saved = o.body; return saved; },
    });
    await show();
    await table();
    click('Configure');
    expect(screen.getByLabelText('City Fee Split (0–1)')).toHaveValue(0.6);
    choose('City Fee Split (0–1)', '0.5');
    choose('Plan Check Split (0–1)', '0.4');
    choose('Default Surcharge Rate', '0.001');
    choose('Minimum Surcharge ($)', '2.5');
    fireEvent.click(screen.getByRole('checkbox', { name: 'License #' }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Paid' }));
    click('Save Configuration');
    expect(await screen.findByRole('columnheader', { name: '50%' })).toBeInTheDocument();
    expect(apiCalls(mockApi, 'PUT', `${REPORTS}/doli/config`).map(([, o]) => o.body)).toEqual([{
      ...config, city_fee_split: 0.5, plan_check_split: 0.4, surcharge_rate: 0.001, min_surcharge: 2.5, include_contractor_license: true, include_paid: false,
    }]);
    expect(screen.queryByLabelText('City Fee Split (0–1)')).toBeNull();
    await message('Report configuration saved');
  });

  it('puts the standard settings back', async () => {
    serve({ [`PUT ${REPORTS}/doli/config`]: (o) => o.body });
    await show();
    await table();
    click('Configure');
    click('Reset Defaults');
    await message('Report configuration saved');
    expect(apiCalls(mockApi, 'PUT', `${REPORTS}/doli/config`)[0][1].body).toEqual(defaults);
  });

  it('keeps the settings being edited when saving is refused or the period changes', async () => {
    serve({
      [`PUT ${REPORTS}/doli/config`]: new Error('Input should be less than or equal to 1'),
      [`${REPORTS}/doli?year=2025`]: { ...ledger, year: 2025, period_label: '2025 Annual' },
    });
    await show();
    await table();
    click('Configure');
    choose('City Fee Split (0–1)', '5');
    click('Save Configuration');
    expect(await screen.findByRole('alert')).toHaveTextContent('Input should be less than or equal to 1');
    expect(screen.getByLabelText('City Fee Split (0–1)')).toHaveValue(5);
    choose('Report Year', '2025');
    expect(await screen.findByText('Totals (1 permits · 2025 Annual)')).toBeInTheDocument();
    expect(screen.getByLabelText('City Fee Split (0–1)')).toHaveValue(5);
  });
});

describe('the assessor permit log', () => {
  it('shows the permits and the total value', async () => {
    serve({});
    await show();
    const table = await screen.findByRole('table', { name: 'Assessor Permit Log' });
    const rows = within(table).getAllByRole('row');
    expect(cells(rows[1])).toEqual(['PRM-8', '5 Jan 2026', 'Closed', '4 Mar 2026', 'Deck', '9 Jan 2026', 'Pat', '6 Elm St', '$8,000.00', 'New deck', '—']);
    expect(rows[2]).toHaveTextContent('Total Project Value (1 permits)$8,500.00');
  });

  it('filters the list and both downloads the same way', async () => {
    const query = 'date_field=closed&start_date=2026-01-01&end_date=2026-03-31&status=all_statuses';
    serve({ [`${REPORTS}/assessor?${query}`]: { rows: [{ ...assessorRow, permit_number: 'PRM-88' }], total_project_value: 1 } });
    await show();
    choose('Date Field', 'closed');
    choose('From', '2026-01-01');
    choose('To', '2026-03-31');
    choose('Permit Status', 'all_statuses');
    expect(await screen.findByText('PRM-88')).toBeInTheDocument();
    const card = section('Assessor Permit Log');
    expect(card.getByRole('link', { name: 'Export CSV' })).toHaveAttribute('href', `${REPORTS}/assessor.csv?${query}`);
    expect(card.getByRole('link', { name: /Export PDF/ })).toHaveAttribute('href', `${REPORTS}/assessor.pdf?${query}`);
  });

  it('keeps the newest filter when an older one answers late', async () => {
    let answerLate;
    serve({
      [`${REPORTS}/assessor?date_field=filed&start_date=&end_date=&status=all`]: () => new Promise((resolve) => { answerLate = resolve; }),
      [`${REPORTS}/assessor?date_field=closed&start_date=&end_date=&status=all`]: { rows: [{ ...assessorRow, permit_number: 'PRM-NEW' }] },
    });
    await show();
    choose('Date Field', 'filed');
    choose('Date Field', 'closed');
    expect(await screen.findByText('PRM-NEW')).toBeInTheDocument();
    await act(async () => { answerLate({ rows: [{ ...assessorRow, permit_number: 'PRM-OLD' }] }); });
    expect(screen.queryByText('PRM-OLD')).not.toBeInTheDocument();
  });

  it.each([
    ['assessor', ASSESSOR, { rows: [assessorRow], total_project_value: 1 }],
    ['inspection', INSPECTOR, { rows: [inspectorRow] }],
  ])('says when the %s report leaves permits out', async (_name, url, report) => {
    serve({ [url]: { ...report, cut_short: true } });
    await show();
    expect(await screen.findByText(/This report stops at 1 permits/)).toBeInTheDocument();
  });

  it('says nothing of the kind about a complete report', async () => {
    serve({ [ASSESSOR]: { rows: [assessorRow], total_project_value: 1, cut_short: false } });
    await show();
    expect(screen.queryByText(/This report stops at/)).not.toBeInTheDocument();
  });

  it('says when only the first 25 rows are shown', async () => {
    const rows = Array.from({ length: 26 }, (_, i) => ({ ...assessorRow, permit_number: `A-${i + 1}` }));
    serve({ [ASSESSOR]: { rows, total_project_value: 1 } });
    await show();
    expect(await screen.findByText('A-25')).toBeInTheDocument();
    expect(screen.queryByText('A-26')).toBeNull();
    expect(screen.getByText(/Showing first 25 of 26 rows/)).toBeInTheDocument();
    expect(screen.getByText('Total Project Value (26 permits)')).toBeInTheDocument();
  });

  it('says when nothing matches, and recovers from a failed load', async () => {
    let answer = new Error('Assessor report failed');
    serve({ [ASSESSOR]: () => answer });
    await show();
    const card = section('Assessor Permit Log');
    expect(await card.findByRole('alert')).toHaveTextContent('Assessor report failed');
    answer = { rows: [], total_project_value: 0 };
    fireEvent.click(card.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('No permits match the selected assessor filters.')).toBeInTheDocument();
  });
});

describe('the inspection summary', () => {
  it('shows what is waiting for each permit', async () => {
    serve({});
    await show();
    const table = await screen.findByRole('table', { name: 'Active Building Inspection Summary' });
    expect(cells(within(table).getAllByRole('row')[1])).toEqual([
      'PRM-9', '7 Elm St', 'Sam / Oakridge Builders', 'Building — Addition', '3 Feb 2026', 'Framing (2026-06-20) [Pat]', 'Pending Submission',
    ]);
  });

  it('filters the list and both downloads the same way', async () => {
    const query = 'inspector=Pat&status=as_built_pending&start_date=2026-01-01&end_date=2026-03-31';
    serve({ [`${REPORTS}/inspector?${query}`]: { rows: [{ ...inspectorRow, permit_number: 'PRM-99' }] } });
    await show();
    choose('Assigned Inspector', 'Pat');
    choose('Status Filter', 'as_built_pending');
    choose('From (Optional)', '2026-01-01');
    choose('To (Optional)', '2026-03-31');
    expect(await screen.findByText('PRM-99')).toBeInTheDocument();
    const card = section('Active Building Inspection Summary');
    expect(card.getByRole('link', { name: 'Export CSV' })).toHaveAttribute('href', `${REPORTS}/inspector.csv?${query}`);
    expect(card.getByRole('link', { name: /Export PDF/ })).toHaveAttribute('href', `${REPORTS}/inspector.pdf?${query}`);
  });

  it('keeps the newest filter when an older one answers late', async () => {
    let answerLate;
    serve({
      [`${REPORTS}/inspector?inspector=&status=as_built_pending&start_date=&end_date=`]: () => new Promise((resolve) => { answerLate = resolve; }),
      [`${REPORTS}/inspector?inspector=&status=issued&start_date=&end_date=`]: { rows: [{ ...inspectorRow, permit_number: 'PRM-NEW' }] },
    });
    await show();
    choose('Status Filter', 'as_built_pending');
    choose('Status Filter', 'issued');
    expect(await screen.findByText('PRM-NEW')).toBeInTheDocument();
    await act(async () => { answerLate({ rows: [{ ...inspectorRow, permit_number: 'PRM-OLD' }] }); });
    expect(screen.queryByText('PRM-OLD')).not.toBeInTheDocument();
  });

  it('says when only the first 25 rows are shown', async () => {
    const rows = Array.from({ length: 26 }, (_, i) => ({ ...inspectorRow, permit_number: `I-${i + 1}` }));
    serve({ [INSPECTOR]: { rows } });
    await show();
    expect(await screen.findByText('I-25')).toBeInTheDocument();
    expect(screen.queryByText('I-26')).toBeNull();
    expect(screen.getByText(/Showing first 25 of 26 rows/)).toBeInTheDocument();
  });

  it('says when nothing matches, and recovers from a failed load', async () => {
    let answer = new Error('Inspection report failed');
    serve({ [INSPECTOR]: () => answer });
    await show();
    const card = section('Active Building Inspection Summary');
    expect(await card.findByRole('alert')).toHaveTextContent('Inspection report failed');
    answer = { rows: [] };
    fireEvent.click(card.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('No active permits match the selected inspection filters.')).toBeInTheDocument();
  });
});
