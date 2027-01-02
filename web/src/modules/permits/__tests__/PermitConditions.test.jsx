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
import { beforeEach, expect, it, vi } from 'vitest';
import { sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitApprovalsTab from '../tabs/PermitApprovalsTab.jsx';
import CloseoutNotice from '../workspace/CloseoutNotice.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const URL = '/api/permits/42/conditions';
const hedge = { id: 1, kind: 'condition', description: 'Plant a hedge', hold_step: 'issued', met_on: '', document_number: '', state: 'open' };
const deed = { id: 2, kind: 'recording', description: 'Deed restriction', hold_step: 'closed', met_on: '2026-04-02', document_number: 'A-9', state: 'met' };
const permit = { id: 42, conditions: [hedge, deed] };

function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitApprovalsTab permit={current} onUpdated={setCurrent} outsideAgencies={[]} {...props} />;
}
const show = async (routes = {}, props = {}, initial = permit) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><Tab initial={initial} isManager {...props} /></ToastProvider>);
  await act(async () => {});
};
const row = (text) => screen.getByText(text, { selector: 'span' }).closest('tr');
const fill = (form, label, value) => fireEvent.change(form.getByLabelText(label), { target: { value } });

beforeEach(() => { mockApi.mockReset(); });

it('says what is needed when, and what came of it', async () => {
  await show();
  expect(row('Plant a hedge')).toHaveTextContent('Before the permit is issued');
  expect(row('Plant a hedge')).toHaveTextContent('Not Met');
  expect(row('Deed restriction')).toHaveTextContent('Document to Record with the County');
  expect(row('Deed restriction')).toHaveTextContent('Recorded');
  expect(row('Deed restriction')).toHaveTextContent('Document A-9');
});

it('asks for a document number only for a document to record', async () => {
  const plat = { ...deed, id: 3, description: 'Plat' };
  await show({ [`POST ${URL}`]: { ...permit, conditions: [hedge, deed, plat] } });
  const form = within(screen.getByRole('form', { name: 'Add a condition' }));
  expect(form.queryByLabelText('Document Number')).toBeNull();
  fill(form, 'Kind', 'recording');
  fill(form, /Document \(required\)/, 'Plat');
  fill(form, 'Needed', 'closed');
  fill(form, 'Recorded On', '2026-04-02');
  fill(form, 'Document Number', 'A-9');
  fireEvent.click(form.getByRole('button', { name: 'Add Condition' }));
  await waitFor(() => expect(row('Plat')).toBeInTheDocument());
  expect(sentBodies(mockApi, 'POST', URL)).toEqual([{ kind: 'recording', description: 'Plat', hold_step: 'closed', met_on: '2026-04-02', document_number: 'A-9' }]);
});

it('marks a condition met', async () => {
  await show({ [`PATCH ${URL}/1`]: { ...permit, conditions: [{ ...hedge, met_on: '2026-05-01', state: 'met' }, deed] } });
  fireEvent.click(screen.getByRole('button', { name: 'Edit condition 1' }));
  const form = within(screen.getByRole('form', { name: 'Edit this condition' }));
  fill(form, 'Met On', '2026-05-01');
  fireEvent.click(form.getByRole('button', { name: 'Save Condition' }));
  await waitFor(() => expect(row('Plant a hedge')).not.toHaveTextContent('Not Met'));
  expect(sentBodies(mockApi, 'PATCH', `${URL}/1`)).toEqual([{ met_on: '2026-05-01' }]);
});

it('removes a condition, or says why not', async () => {
  let refuse = true;
  await show({ [`DELETE ${URL}/1`]: () => { if (refuse) throw new Error('Condition not found'); return { ...permit, conditions: [deed] }; } });
  fireEvent.click(screen.getByRole('button', { name: 'Edit condition 1' }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  fireEvent.click(screen.getByRole('button', { name: 'Remove condition 1' }));
  await waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent('Condition not found'));
  refuse = false;
  fireEvent.click(screen.getByRole('button', { name: 'Remove condition 1' }));
  await waitFor(() => expect(screen.queryByText('Plant a hedge')).toBeNull());
});

it('shows an applicant only the lists that have something', async () => {
  await show({}, { isManager: false });
  expect(screen.getByRole('heading', { name: 'Conditions and Recorded Documents' })).toBeInTheDocument();
  expect(screen.queryByRole('heading', { name: 'Approvals of Other Agencies' })).toBeNull();
  expect(screen.queryByRole('button')).toBeNull();
});

it('names the conditions that are not met where the permit is closed', () => {
  render(<ToastProvider><CloseoutNotice permit={{ ...permit, conditions_before_closing: ['Plant a hedge'] }} onUpdated={vi.fn()} /></ToastProvider>);
  expect(screen.getByText('Conditions not met: Plant a hedge.')).toBeInTheDocument();
  expect(screen.queryByText(/Ready for Closeout/)).toBeNull();
});
