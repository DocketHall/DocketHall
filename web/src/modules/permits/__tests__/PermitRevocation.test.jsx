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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../TermTip.jsx', () => ({
  default: ({ term }) => <span>{term}</span>,
}));

const permit = {
  id: 42, permit_number: 'PRM-2026-0042', permit_type_name: 'Fence Permit', permit_use_name: 'Fence', status: 'issued',
  payment_status: 'paid', fee_amount: '$120.00', applicant_name: 'Jane Resident', property_address: '10 Oak St',
  created_at: '2026-12-01T12:00:00Z', purchased: false, revocation_reason: '', revoked_from_status: '',
};
const revoked = { ...permit, status: 'revoked', revocation_reason: 'Built on the wrong lot.', revoked_from_status: 'issued' };

beforeEach(() => {
  mockApi.mockReset();
  serveApi(mockApi, {});
});

function show(p, { onUpdated = vi.fn(), isManager = true } = {}) {
  return render(<ToastProvider><PermitDetailWorkspace permit={p} isManager={isManager} onUpdated={onUpdated} onBack={vi.fn()} /></ToastProvider>);
}

function menu() {
  fireEvent.click(screen.getByRole('button', { name: 'More permit actions' }));
}

const offered = (name) => screen.queryByRole('menuitem', { name });

describe.each([
  ['withdraw', { ...permit, can_withdraw: true }, 'Withdraw Application', 'Withdrew PRM-2026-0042', { ...permit, status: 'withdrawn', can_withdraw: false }],
  ['revoke', permit, 'Revoke Permit', 'Revoked PRM-2026-0042', revoked],
  ['reinstate', revoked, 'Reinstate Permit', 'Reinstated PRM-2026-0042', permit],
])('to %s a permit', (action, start, button, done, result) => {
  it('leaves the question and the reason to the server, and says who was emailed', async () => {
    const answer = { ...result, told: 'jane@example.com was emailed.' };
    serveApi(mockApi, { [`POST /api/permits/42/${action}`]: answer });
    const onUpdated = vi.fn();
    show(start, { onUpdated });
    menu();
    fireEvent.click(offered(button));
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(answer));
    expect(apiCalls(mockApi, 'POST', `/api/permits/42/${action}`)).toHaveLength(1);
    expect(document.body).toHaveTextContent(`${done}. jane@example.com was emailed.`);
  });

  it('changes nothing on the screen when the server refuses', async () => {
    serveApi(mockApi, { [`POST /api/permits/42/${action}`]: () => { throw new Error('Cancelled'); } });
    const onUpdated = vi.fn();
    show(start, { onUpdated });
    menu();
    fireEvent.click(offered(button));
    await waitFor(() => expect(document.body).toHaveTextContent('Cancelled'));
    expect(onUpdated).not.toHaveBeenCalled();
  });
});

describe('which of them is offered', () => {
  it.each([true, false])('withdrawing, when the server says so: %s', (can_withdraw) => {
    show({ ...permit, can_withdraw }, { isManager: false });
    menu();
    expect(Boolean(offered('Withdraw Application'))).toBe(can_withdraw);
  });

  it.each([
    ['an approved permit', { ...permit, status: 'approved' }, true, false],
    ['a closed permit', { ...permit, status: 'closed' }, false, false],
    ['a purchased permit', { ...permit, purchased: true }, false, false],
    ['a permit revoked with its purchase', { ...revoked, revoked_from_status: '' }, false, false],
    ['a permit that staff revoked', revoked, false, true],
  ])('for %s', async (_, p, revoke, reinstate) => {
    show(p);
    menu();
    expect(Boolean(offered('Revoke Permit'))).toBe(revoke);
    expect(Boolean(offered('Reinstate Permit'))).toBe(reinstate);
    await Promise.resolve();
  });

  it('offers an applicant neither, and shows them why the permit was revoked', async () => {
    show(revoked, { isManager: false });
    expect(screen.getByText('This permit is revoked.').parentElement).toHaveTextContent('Reason: Built on the wrong lot.');
    menu();
    expect(offered('Revoke Permit')).not.toBeInTheDocument();
    expect(offered('Reinstate Permit')).not.toBeInTheDocument();
    await Promise.resolve();
  });

  it('keeps the status of a revoked permit from being changed under Review', async () => {
    show(revoked);
    expect(screen.getByLabelText('Status')).toBeDisabled();
    await Promise.resolve();
  });
});
