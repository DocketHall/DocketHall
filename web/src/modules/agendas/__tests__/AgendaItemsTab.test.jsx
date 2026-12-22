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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AgendaItemsTab from '../AgendaItemsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/ConfirmDialog.jsx', () => ({
  confirmAction: vi.fn(() => Promise.resolve(true)),
  useConfirmDialog: () => ({ askConfirm: vi.fn(), confirmDialog: null }),
}));

const item = (id, position, title) => ({ id, position, title, section: '', documents: [] });
const initial = { id: 7, items: [item(1, 1, 'Minutes'), item(2, 2, 'Budget report')] };

function Harness() {
  const [agenda, setAgenda] = useState(initial);
  return (
    <AgendaItemsTab agenda={agenda} agendasList={[]} configuredBodies={[]} configuredSections={[]} onAgendaUpdated={setAgenda} />
  );
}

beforeEach(() => { mockApi.mockReset(); });

afterEach(() => { document.body.replaceChildren(); });

describe('item names, order and errors', () => {
  it('names item actions after their item', () => {
    render(<Harness />);
    for (const name of ['Remove Item: Budget report', 'To Backlog: Budget report', 'Create Todo: Budget report']) {
      expect(screen.getByRole('button', { name })).toBeTruthy();
    }
  });

  it('keeps focus on the reorder button at the edge and announces the new position', async () => {
    mockApi.mockResolvedValue({ id: 7, items: [item(2, 1, 'Budget report'), item(1, 2, 'Minutes')] });
    render(<Harness />);
    const up = screen.getByRole('button', { name: 'Move item "Budget report" up' });
    up.focus();
    fireEvent.click(up);
    await waitFor(() => expect(document.getElementById('cd-announcer-polite').textContent)
      .toBe('Budget report moved to position 1 of 2'));
    const after = screen.getByRole('button', { name: 'Move item "Budget report" up' });
    await waitFor(() => expect(document.activeElement).toBe(after));
    expect(after.getAttribute('aria-disabled')).toBe('true');
    expect(after.disabled).toBe(false);
  });

  it('shows a server error on the form and marks the field', async () => {
    mockApi.mockRejectedValue(Object.assign(new Error('Title is too long'), { detail: [{ loc: ['body', 'title'], msg: 'Too long' }] }));
    render(<Harness />);
    const field = screen.getByLabelText('Item Title (required)');
    fireEvent.change(field, { target: { value: 'x' } });
    fireEvent.submit(field.closest('form'));
    expect((await screen.findByRole('alert')).textContent).toBe('Title is too long');
    await waitFor(() => expect(field.getAttribute('aria-invalid')).toBe('true'));
    expect(document.activeElement).toBe(field);
  });
});
