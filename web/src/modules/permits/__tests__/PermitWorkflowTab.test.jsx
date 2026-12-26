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
import PermitWorkflowTab from '../tabs/PermitWorkflowTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const WORKFLOW = '/api/permits/42/workflow';
const MESSAGES = '/api/permits/42/messages';
const staffUsers = [{ id: 1, username: 'pat', title: 'City Engineer' }, { id: 2, username: 'sam', title: '' }];
const intake = { id: 1, step_name: 'Intake', department: 'Zoning', assigned_to: 'pat', status: 'in_progress', notes: 'Check the setback' };
const planCheck = { id: 2, step_name: 'Plan check', department: '', assigned_to: '', status: 'pending', notes: '' };
const question = { id: 1, sender_username: 'jane', sender_role: 'applicant', body: 'When will it be ready?', is_internal: false, created_at: '2026-04-02T12:00:00Z' };
const note = { ...question, id: 2, sender_username: 'pat', sender_role: 'admin_staff', body: 'Waiting on survey', is_internal: true, created_at: '2026-04-04T12:00:00Z' };
const permit = {
  id: 42,
  workflow_steps: [intake, planCheck],
  messages: [question, note],
  activity_log: [{ id: 1, action: 'Fee -> $50', actor: 'sam', note: 'Quoted', created_at: '2026-04-03T12:00:00Z' }],
};

/** Shows the tab as the permit page does: the saved permit replaces the one on screen. */
function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitWorkflowTab permit={current} onUpdated={setCurrent} {...props} />;
}
const show = async (routes = {}, initial = permit, props = {}) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><Tab initial={initial} isManager staffUsers={staffUsers} {...props} /></ToastProvider>);
  await act(async () => {});
};
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));
const steps = (changed) => ({ ...permit, workflow_steps: [{ ...intake, ...changed }, planCheck] });

beforeEach(() => { mockApi.mockReset(); });

describe('review steps', () => {
  it('Approve Step decides the step under review', async () => {
    await show({ [`PATCH ${WORKFLOW}/1`]: steps({ status: 'approved' }) });
    expect(screen.getByText('Outstanding: Zoning (pat)')).toBeInTheDocument();
    click('Approve Step');
    await message('Workflow step updated to approved');
    expect(sentBodies(mockApi, 'PATCH', `${WORKFLOW}/1`)).toEqual([{ status: 'approved' }]);
    expect(screen.queryByText('Outstanding: Zoning (pat)')).toBeNull();
    expect(screen.getByLabelText('Status of Intake')).toHaveValue('approved');
  });

  it('asks what the applicant must change before requiring revisions', async () => {
    await show({ [`PATCH ${WORKFLOW}/1`]: steps({ status: 'revisions_required' }) });
    click('Revisions Required');
    expect(mockApi).not.toHaveBeenCalled();
    type('What must the applicant change? (required)', ' Show the setback ');
    click('Send Request');
    await message('Changes requested');
    expect(sentBodies(mockApi, 'PATCH', `${WORKFLOW}/1`)).toEqual([{ status: 'revisions_required', applicant_message: 'Show the setback' }]);
    expect(screen.getByLabelText('Status of Intake')).toHaveValue('revisions_required');
  });

  it('says why a decision was refused and leaves the step open', async () => {
    await show({ [`PATCH ${WORKFLOW}/1`]: new Error('Workflow step not found') });
    click('Approve Step');
    expect(await screen.findByRole('alert')).toHaveTextContent('Workflow step not found');
    expect(screen.getByLabelText('Status of Intake')).toHaveValue('in_progress');
    expect(screen.getByRole('button', { name: 'Approve Step' })).not.toHaveAttribute('aria-disabled');
  });

  it('saves a new status or assignee at once', async () => {
    await show({ [`PATCH ${WORKFLOW}/2`]: (o) => ({ ...permit, workflow_steps: [intake, { ...planCheck, ...JSON.parse(o.body) }] }) });
    type('Status of Plan check', 'na');
    await waitFor(() => expect(screen.getByLabelText('Status of Plan check')).toHaveValue('na'));
    await waitFor(() => expect(screen.getByLabelText('Assignee for Plan check')).not.toHaveAttribute('aria-disabled'));
    type('Assignee for Plan check', 'sam');
    await waitFor(() => expect(screen.getByLabelText('Assignee for Plan check')).toHaveValue('sam'));
    expect(sentBodies(mockApi, 'PATCH', `${WORKFLOW}/2`)).toEqual([{ status: 'na' }, { assigned_to: 'sam' }]);
  });

  it('still shows an assignee who is no longer on the staff list', async () => {
    await show({}, steps({ assigned_to: 'lee' }));
    expect(screen.getByLabelText('Assignee for Intake')).toHaveValue('lee');
  });

  it('says why an assignee was refused', async () => {
    await show({ [`PATCH ${WORKFLOW}/2`]: new Error('Permit not found') });
    type('Assignee for Plan check', 'sam');
    expect(await screen.findByRole('alert')).toHaveTextContent('Permit not found');
    expect(screen.getByLabelText('Assignee for Plan check')).toHaveValue('');
  });

  it('saves a note on a step', async () => {
    await show({ [`PATCH ${WORKFLOW}/2`]: (o) => ({ ...permit, workflow_steps: [intake, { ...planCheck, ...JSON.parse(o.body) }] }) });
    click(/^Add note/);
    const input = screen.getByRole('textbox', { name: 'Step notes: Plan check' });
    fireEvent.change(input, { target: { value: 'Needs a stamp' } });
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(await screen.findByRole('button', { name: /^Needs a stamp/ })).toBeInTheDocument();
    expect(sentBodies(mockApi, 'PATCH', `${WORKFLOW}/2`)).toEqual([{ notes: 'Needs a stamp' }]);
  });

  it('adds a step for the department of its assignee', async () => {
    await show({ [`POST ${WORKFLOW}`]: { ...permit, workflow_steps: [intake, planCheck, { ...planCheck, id: 3, step_name: 'Drainage' }] } });
    type('Review Step (required)', ' Drainage ');
    type('Assignee', 'pat');
    click('Add Step');
    expect(await screen.findByLabelText('Status of Drainage')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', WORKFLOW)).toEqual([{ step_name: 'Drainage', department: 'City Engineer', assigned_to: 'pat' }]);
    expect(screen.getByLabelText('Review Step (required)')).toHaveValue('');
  });

  it('keeps a new step when it is refused', async () => {
    await show({ [`POST ${WORKFLOW}`]: new Error('Step name is required') });
    type('Review Step (required)', 'Drainage');
    click('Add Step');
    expect(await screen.findByRole('alert')).toHaveTextContent('Step name is required');
    expect(screen.getByLabelText('Review Step (required)')).toHaveValue('Drainage');
  });

  it('removes a step only after confirmation', async () => {
    await show({ [`DELETE ${WORKFLOW}/2`]: { ...permit, workflow_steps: [intake] } });
    click('Remove workflow step Plan check');
    expect(await screen.findByRole('dialog', { name: 'Remove the review step "Plan check"?' })).toBeInTheDocument();
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(mockApi).not.toHaveBeenCalled();
    click('Remove workflow step Plan check');
    await answer('Remove');
    await waitFor(() => expect(screen.queryByText('Plan check')).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${WORKFLOW}/2`)).toHaveLength(1);
  });

  it('can only be read by applicants', async () => {
    await show({}, permit, { isManager: false, staffUsers: [] });
    expect(within(screen.getByRole('table', { name: 'Permit workflow' })).getAllByRole('row')[1]).toHaveTextContent('IntakeZoningpatin progressCheck the setback');
    expect(screen.getAllByRole('button').map((b) => b.textContent)).toEqual(['Send Message']);
    expect(screen.queryByRole('combobox')).toBeNull();
  });
});

describe('messages', () => {
  const bodies = () => screen.getAllByText(/^(When will it be ready\?|Waiting on survey|Fee -> \$50)$/).map((el) => el.textContent);

  it('mixes the activity log in by date when asked', async () => {
    await show();
    expect(bodies()).toEqual(['When will it be ready?', 'Waiting on survey']);
    expect(screen.getByText('Internal Staff Note')).toBeInTheDocument();
    click('All Activity (3)');
    expect(bodies()).toEqual(['When will it be ready?', 'Fee -> $50', 'Waiting on survey']);
    click('Messages (2)');
    expect(bodies()).toEqual(['When will it be ready?', 'Waiting on survey']);
  });

  it('writes the stored statuses of the activity log in words', async () => {
    const log = [['Status -> under_review', 'needs_info -> under_review'], ['Step -> revisions_required', ''], ['Step -> na', '']]
      .map(([action, words], id) => ({ id, action, actor: 'sam', note: words, created_at: '2026-04-03T12:00:00Z' }));
    await show({}, { ...permit, activity_log: log });
    click('All Activity (5)');
    for (const text of ['Status -> under review', 'Step -> revisions required', 'Step -> not applicable']) expect(screen.getByText(text)).toBeInTheDocument();
    expect(screen.getByText(/needs info -> under review/)).toBeInTheDocument();
  });

  it.each([[true, 'Message sent and emailed to the applicant'], [false, 'not emailed']])('says whether the applicant was emailed: %s', async (emailed, words) => {
    await show({ [`POST ${MESSAGES}`]: { ...permit, message_emailed: emailed } });
    type('Write a message (required)', 'Ready on Friday');
    click('Send Message');
    await waitFor(() => expect(document.body).toHaveTextContent(words));
  });

  it('sends a message the applicant can see, unless it is marked internal', async () => {
    await show({ [`POST ${MESSAGES}`]: permit });
    type('Write a message (required)', ' Ready on Friday ');
    click('Send Message');
    await waitFor(() => expect(screen.getByLabelText('Write a message (required)')).toHaveValue(''));
    const internal = screen.getByRole('checkbox', { name: /^Internal staff-only note/ });
    type('Write a message (required)', 'Call the surveyor');
    fireEvent.click(internal);
    click('Send Message');
    await waitFor(() => expect(sentBodies(mockApi, 'POST', MESSAGES)).toEqual([
      { body: 'Ready on Friday', is_internal: false }, { body: 'Call the surveyor', is_internal: true },
    ]));
    await waitFor(() => expect(internal).not.toBeChecked());
  });

  it('keeps an internal note, still marked internal, when it is refused', async () => {
    await show({ [`POST ${MESSAGES}`]: new Error('Message is too long') });
    type('Write a message (required)', 'Call the surveyor');
    fireEvent.click(screen.getByRole('checkbox', { name: /^Internal staff-only note/ }));
    click('Send Message');
    expect(await screen.findByRole('alert')).toHaveTextContent('Message is too long');
    expect(screen.getByLabelText('Write a message (required)')).toHaveValue('Call the surveyor');
    expect(screen.getByRole('checkbox', { name: /^Internal staff-only note/ })).toBeChecked();
  });

  it('never marks an applicant message internal', async () => {
    await show({ [`POST ${MESSAGES}`]: permit }, permit, { isManager: false });
    expect(screen.queryByRole('checkbox')).toBeNull();
    type('Write a message (required)', 'Thank you');
    click('Send Message');
    await waitFor(() => expect(sentBodies(mockApi, 'POST', MESSAGES)).toEqual([{ body: 'Thank you', is_internal: false }]));
  });
});
