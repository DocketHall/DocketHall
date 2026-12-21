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
import CitationsContestsTab from '../CitationsContestsTab.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

const CITATION = { id: 1, reference_number: 'CIT-1', payer_name: 'Pat', amount_due: '$1,050.00', dispute_status: 'contested', dispute_notes: '' };

describe('CitationsContestsTab', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockResolvedValue([CITATION]);
  });

  it('shows the fine and sends an adjusted amount only when it changed', async () => {
    render(<CitationsContestsTab />);
    expect(await screen.findByText('$1050.00')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Review/ }));
    expect(screen.getByLabelText(/Adjusted Fine Amount/)).toHaveValue(1050);
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/1', {
      method: 'PATCH', body: JSON.stringify({ dispute_status: 'upheld', dispute_notes: '' }),
    }));
  });

  it('asks the server for the chosen dispute status', async () => {
    render(<CitationsContestsTab />);
    await screen.findByText('CIT-1');
    fireEvent.change(screen.getByLabelText('Filter contested citations'), { target: { value: 'resolved' } });
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills?bill_type=citation&dispute_status=resolved&limit=200'));
  });

  it('shows a load failure with a retry', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable'));
    render(<CitationsContestsTab />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('No citations match this filter.')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('CIT-1')).toBeInTheDocument();
  });
});
