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
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import PermitDetailWorkspace from '../PermitDetailWorkspace.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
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
  return render(<PermitDetailWorkspace permit={p} isManager={isManager} onUpdated={onUpdated} onBack={vi.fn()} />);
}

function menu() {
  fireEvent.click(screen.getByRole('button', { name: 'More permit actions' }));
}

const offered = (name) => screen.queryByRole('menuitem', { name });

describe.each([
  ['revoke', permit, 'Revoke Permit', 'Revoke permit PRM-2026-0042?', 'Reason for Revocation (required)', 'Enter a reason for revoking the permit.', revoked],
  ['reinstate', revoked, 'Reinstate Permit', 'Reinstate permit PRM-2026-0042?', 'Reason for Reinstatement (required)', 'Enter a reason for reinstating the permit.', permit],
])('to %s a permit', (action, start, button, title, label, missing, result) => {
  it('asks for a reason, then sends it', async () => {
    serveApi(mockApi, { [`POST /api/permits/42/${action}`]: result });
    const onUpdated = vi.fn();
    show(start, { onUpdated });
    menu();
    fireEvent.click(offered(button));
    const dialog = screen.getByRole('dialog', { name: title });
    const reason = within(dialog).getByLabelText(label);
    expect(reason).toHaveAccessibleDescription(/\S/);
    expect(reason).toHaveAttribute('aria-required', 'true');

    fireEvent.change(reason, { target: { value: '   ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: button }));
    expect(within(dialog).getByRole('alert')).toHaveTextContent(missing);
    expect(apiCalls(mockApi, 'POST', `/api/permits/42/${action}`)).toHaveLength(0);

    fireEvent.change(reason, { target: { value: ' Wrong lot. ' } });
    fireEvent.click(within(dialog).getByRole('button', { name: button }));
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith(result));
    expect(sentBodies(mockApi, 'POST', `/api/permits/42/${action}`)).toEqual([{ reason: 'Wrong lot.' }]);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('changes nothing when cancelled', async () => {
    show(start);
    menu();
    fireEvent.click(offered(button));
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(apiCalls(mockApi, 'POST', `/api/permits/42/${action}`)).toHaveLength(0);
    await Promise.resolve();
  });
});

describe('which of the two is offered', () => {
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
