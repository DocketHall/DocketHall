/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import { render, screen, waitFor } from '@testing-library/react';
import React from 'react';
import { describe, expect, it } from 'vitest';
import { formatMoney } from '../api.js';
import DataTable from '../DataTable.jsx';

const table = (rows) => (
  <DataTable aria-label="Permits">
    <thead><tr><th>Permit #</th><th>Status</th><th>Actions</th></tr></thead>
    <tbody>
      {rows.map((r) => <tr key={r}><td>{r}</td><td>Issued</td><td>Open</td></tr>)}
      <tr><td colSpan={3}>End of list</td></tr>
    </tbody>
  </DataTable>
);

describe('DataTable', () => {
  it('labels every cell with its column, including rows added later', async () => {
    const { rerender } = render(table(['P-1']));
    expect(screen.getByRole('table', { name: 'Permits' })).toHaveClass('responsive-cards');
    expect(screen.getByText('P-1')).toHaveAttribute('data-label', 'Permit #');
    expect(screen.getByText('End of list')).not.toHaveAttribute('data-label');
    rerender(table(['P-1', 'P-2']));
    await waitFor(() => expect(screen.getByText('P-2')).toHaveAttribute('data-label', 'Permit #'));
  });
});

describe('formatMoney', () => {
  it('always shows a thousands separator and two decimals', () => {
    expect([1234.5, '65', 0, -3, null].map(formatMoney)).toEqual(['$1,234.50', '$65.00', '$0.00', '-$3.00', '$0.00']);
  });
});
