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

/** Whether an uploaded file is a PDF, by its type or its name. */
export function isPdf(file) {
  return file.content_type === 'application/pdf' || /\.pdf$/i.test(file.filename || '');
}


import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ComplaintDetail from '../public/ComplaintDetail.jsx';

describe('a public complaint', () => {
  it('offers an accessible version of each PDF, and of no picture', () => {
    const documents = [{ id: 8, filename: 'report.pdf' }, { id: 9, filename: 'yard.jpg', content_type: 'image/jpeg' }];
    render(<ComplaintDetail complaint={{ complaint_number: 'COM-2026-0003', status: 'resolved', documents }} onClose={() => {}} />);
    expect(screen.getAllByRole('button', { name: /Request an accessible version/ }).map((b) => b.textContent))
      .toEqual(['Request an accessible version of report.pdf (complaint COM-2026-0003)']);
  });
});
