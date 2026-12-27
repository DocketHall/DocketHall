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
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import CsvLink from '../CsvLink.jsx';
import { ToastProvider } from '../toast.jsx';

function answer(headers, body = 'a,b', status = 200) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(body, { status, headers }));
}

function click() {
  render(<ToastProvider><CsvLink className="btn" href="/api/permits/export.csv">Export CSV</CsvLink></ToastProvider>);
  fireEvent.click(screen.getByRole('link', { name: 'Export CSV' }));
}

describe('downloading a spreadsheet', () => {
  let saved;

  beforeEach(() => {
    saved = [];
    URL.createObjectURL = vi.fn(() => 'blob:made');
    URL.revokeObjectURL = vi.fn();
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function click() { saved.push(this.download); });
  });
  afterEach(() => vi.restoreAllMocks());

  it('saves the file under the name the server gives it', async () => {
    answer({ 'Content-Disposition': 'attachment; filename="permits_export.csv"' });
    click();
    expect(await screen.findByText('Spreadsheet downloaded')).toBeInTheDocument();
    expect(saved).toEqual(['permits_export.csv']);
  });

  it('shows what the server says about a file that is cut short', async () => {
    answer({ 'X-File-Note': 'This file is not complete: it stops at 10,000 rows.' });
    click();
    expect(await screen.findByText('This file is not complete: it stops at 10,000 rows.')).toBeInTheDocument();
    expect(screen.queryByText('Spreadsheet downloaded')).not.toBeInTheDocument();
    expect(saved).toEqual(['export.csv']);
  });

  it('says why nothing was downloaded', async () => {
    answer({ 'Content-Type': 'application/json' }, '{"detail": "Program not found"}', 404);
    click();
    expect(await screen.findByText('Program not found')).toBeInTheDocument();
    expect(saved).toEqual([]);
  });
});
