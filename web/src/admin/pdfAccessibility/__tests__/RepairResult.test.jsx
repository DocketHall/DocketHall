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
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import RepairResult from '../RepairResult.jsx';

describe('a repair that saved nothing', () => {
  it('says why, and not that no page needed text recognition', () => {
    const result = { changed: false, title: 'Notice', actions_taken: ['The scan of page(s) 1 is sideways.'] };
    render(<RepairResult repairResult={result} setRepairResult={() => {}} />);
    expect(screen.getByText('The scan of page(s) 1 is sideways.')).toBeTruthy();
    expect(screen.queryByText(/no page needed text recognition/)).toBeNull();
  });
});
