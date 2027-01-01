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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { expectNumbersToMatchRows } from '../../../test/filters.js';
import { sentBodies, serveApi } from '../../../test/api.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import SlaEscalationPage from '../SlaEscalationPage.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('SlaEscalationPage', () => {
  it.each([
    [true, /nobody is chosen to get the digest/],
    [false, /outgoing email is not set up/],
  ])('says why a digest with alerts reached nobody (email set up: %s)', async (configured, reason) => {
    serve({
      '/api/notifications/mail-status': { configured },
      '/api/sla/rules': [], '/api/sla/alerts': { summary: { total: 1, overdue: 1, warning: 0, by_rule: {} }, alerts: [] },
      'POST /api/sla/run-digest': { sent: false, recipient_count: 0, overdue_count: 1, warning_count: 0 },
    });
    render(<SlaEscalationPage />);
    const btn = await screen.findByRole('button', { name: /Digest/i });
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringMatching(reason), 'error'));
  });
});

describe('SLA rules', () => {
  const rule = (key, label) => ({ rule_key: key, label, target_days: 10, warning_days: 2, escalation_email: '', auto_escalate: true, enabled: true });
  const foia = rule('foia', 'Records requests');
  const permits = rule('permits', 'Permit reviews');
  const open = async (routes = {}) => {
    serve({ '/api/sla/rules': { rules: [foia, permits] }, '/api/sla/alerts': { summary: {}, alerts: [] }, ...routes });
    render(<SlaEscalationPage />, { at: '/app/sla-rules/rules' });
    return within(await screen.findByRole('form', { name: 'Records requests' }));
  };
  const change = (form, label, value) => fireEvent.change(form.getByLabelText(label), { target: { value } });
  const sent = (key) => sentBodies(mockApi, 'PATCH', `/api/sla/rules/${key}`);

  it('refuses a blank number instead of saving it as zero', async () => {
    const form = await open({ 'PATCH /api/sla/rules/foia': { ...foia, warning_days: 0 } });
    change(form, /Warning Window/, '');
    fireEvent.click(form.getByRole('button', { name: 'Save Records requests' }));
    expect(await form.findByRole('alert')).toHaveTextContent('how many days before the target');
    await waitFor(() => expect(form.getByLabelText(/Warning Window/)).toHaveAttribute('aria-invalid', 'true'));
    expect(sent('foia')).toEqual([]);
    change(form, /Warning Window/, '0');
    fireEvent.click(form.getByRole('button', { name: 'Save Records requests' }));
    await waitFor(() => expect(sent('foia')).toEqual([{ warning_days: 0 }]));
    expect(form.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keeps an unsaved edit in another rule when one rule is saved', async () => {
    const form = await open({ 'PATCH /api/sla/rules/foia': { ...foia, target_days: 5 } });
    const other = within(screen.getByRole('form', { name: 'Permit reviews' }));
    expect(hasUnsavedChanges()).toBe(false);
    change(form, /^Target/, '5');
    change(other, /^Target/, '30');
    fireEvent.click(form.getByRole('button', { name: 'Save Records requests' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Saved Records requests'));
    expect(other.getByLabelText(/^Target/)).toHaveValue(30);
    expect(hasUnsavedChanges()).toBe(true);
    expect(hasUnsavedChanges('/app/sla-rules')).toBe(false);
    change(other, /^Target/, '10');
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('keeps what was typed in a rule while the alerts are shown', async () => {
    const form = await open();
    change(form, /^Target/, '5');
    fireEvent.click(screen.getByRole('tab', { name: /Active Alerts/ }));
    expect(screen.queryByRole('form', { name: 'Records requests' })).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: /SLA Rules/ }));
    expect(within(screen.getByRole('form', { name: 'Records requests' })).getByLabelText(/^Target/)).toHaveValue(5);
  });

  it('shows a refusal by the server inside the rule it is about', async () => {
    const form = await open({ 'PATCH /api/sla/rules/foia': new Error('target_days must be between 1 and 365') });
    change(form, /^Target/, '900');
    fireEvent.click(form.getByRole('button', { name: 'Save Records requests' }));
    expect(await form.findByRole('alert')).toHaveTextContent('between 1 and 365');
    expect(form.getByLabelText(/^Target/)).toHaveValue(900);
  });
});

it('lists as many alerts as each choice says', async () => {
  const alert = (id, severity) => ({ rule_key: 'foia', record_id: id, reference: `R-${id}`, title: 'Minutes', severity, days_remaining: 1, status: 'open', due_date: '2026-12-01' });
  serve({ '/api/sla/rules': [], '/api/sla/alerts': { summary: { total: 3, overdue: 2, warning: 1 }, alerts: [alert(1, 'overdue'), alert(2, 'overdue'), alert(3, 'warning')] } });
  render(<SlaEscalationPage />);
  await screen.findByText('R-1');
  await expectNumbersToMatchRows(screen.getByLabelText('Filter SLA alerts'), () => screen.queryAllByText(/^R-\d$/).length);
});
