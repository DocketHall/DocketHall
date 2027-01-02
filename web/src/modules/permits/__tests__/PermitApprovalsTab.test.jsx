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

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const URL = '/api/permits/42/agency-approvals';
const dnr = { id: 1, agency: 'DNR', is_required: true, received_on: '', approval_number: '', expires_on: '', state: 'awaited' };
const county = { id: 2, agency: 'County', is_required: false, received_on: '2026-04-02', approval_number: 'C-7', expires_on: '2027-04-02', state: 'received' };
const permit = { id: 42, agency_approvals: [dnr, county] };

function Tab({ initial, ...props }) {
  const [current, setCurrent] = useState(initial);
  return <PermitApprovalsTab permit={current} onUpdated={setCurrent} outsideAgencies={['DNR', 'Watershed District']} {...props} />;
}
const show = async (routes = {}, props = {}, initial = permit) => {
  serveApi(mockApi, routes);
  render(<ToastProvider><Tab initial={initial} isManager {...props} /></ToastProvider>);
  await act(async () => {});
};
const row = (name) => screen.getByText(name, { selector: 'strong' }).closest('tr');

beforeEach(() => { mockApi.mockReset(); });

it('says what each agency sent', async () => {
  await show();
  expect(row('DNR')).toHaveTextContent('Not Received Required');
  expect(row('County')).toHaveTextContent('Received');
  expect(row('County')).not.toHaveTextContent('Required');
  expect(row('County')).toHaveTextContent('C-7');
  expect(row('County')).toHaveTextContent('Expires 2 Apr 2027');
  expect(row('DNR')).not.toHaveTextContent('Expires');
});

it('adds an agency, from the list of the city or another', async () => {
  const added = { ...dnr, id: 3, agency: 'Watershed District' };
  await show({ [`POST ${URL}`]: { ...permit, agency_approvals: [dnr, county, added] } });
  const form = within(screen.getByRole('form', { name: 'Add an agency' }));
  expect([...document.querySelectorAll('datalist option')].map((option) => option.value)).toEqual(['DNR', 'Watershed District']);
  fireEvent.change(form.getByLabelText(/Agency \(required\)/), { target: { value: 'Watershed District' } });
  fireEvent.click(form.getByRole('button', { name: 'Add Agency' }));
  await waitFor(() => expect(row('Watershed District')).toBeInTheDocument());
  expect(sentBodies(mockApi, 'POST', URL)).toEqual([{ agency: 'Watershed District', is_required: true, received_on: '', approval_number: '', expires_on: '' }]);
  expect(form.getByLabelText(/Agency \(required\)/)).toHaveValue('');
});

it('sends only what was changed, and closes the form', async () => {
  await show({ [`PATCH ${URL}/1`]: { ...permit, agency_approvals: [{ ...dnr, received_on: '2026-05-01', state: 'received' }, county] } });
  fireEvent.click(screen.getByRole('button', { name: 'Edit the approval of DNR' }));
  const form = within(screen.getByRole('form', { name: 'Edit the approval of DNR' }));
  fireEvent.change(form.getByLabelText('Received'), { target: { value: '2026-05-01' } });
  fireEvent.click(form.getByRole('button', { name: 'Save Approval' }));
  await waitFor(() => expect(row('DNR')).toHaveTextContent('Received'));
  expect(sentBodies(mockApi, 'PATCH', `${URL}/1`)).toEqual([{ received_on: '2026-05-01' }]);
  expect(screen.queryByRole('form', { name: 'Edit the approval of DNR' })).toBeNull();
});

it('leaves the approval as it is on Cancel, and says why one was not removed', async () => {
  await show({ [`DELETE ${URL}/1`]: new Error('Agency approval not found') });
  fireEvent.click(screen.getByRole('button', { name: 'Edit the approval of DNR' }));
  fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
  fireEvent.click(screen.getByRole('button', { name: 'Remove the approval of DNR' }));
  await waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent('Agency approval not found'));
  expect(row('DNR')).toBeInTheDocument();
});

it('removes an agency', async () => {
  await show({ [`DELETE ${URL}/1`]: { ...permit, agency_approvals: [county] } });
  fireEvent.click(screen.getByRole('button', { name: 'Remove the approval of DNR' }));
  await waitFor(() => expect(screen.queryByText('DNR', { selector: 'strong' })).toBeNull());
});

it('shows an applicant the list and nothing to change', async () => {
  await show({}, { isManager: false });
  expect(row('DNR')).toHaveTextContent('Not Received');
  expect(screen.queryByRole('button')).toBeNull();
  expect(screen.queryByRole('form')).toBeNull();
});

it('says so when no agency is needed', async () => {
  await show({}, {}, { id: 42, agency_approvals: [] });
  expect(screen.getByText('No other agency has to approve this permit.')).toBeInTheDocument();
});
