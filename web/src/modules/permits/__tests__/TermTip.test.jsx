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
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import TermTip from '../TermTip.jsx';

describe('TermTip', () => {
  it('TermTip links tooltip via aria-describedby and preserves visible label text', () => {
    render(<TermTip term="Quorum" tip="Minimum number of voting members required to conduct business." />);
    const btn = screen.getByRole('button', { name: 'Quorum' });
    expect(btn).not.toHaveAttribute('aria-describedby');

    fireEvent.click(btn);
    const tooltip = screen.getByRole('tooltip');
    expect(tooltip).toHaveTextContent(/Minimum number of voting members/i);
    expect(btn).toHaveAttribute('aria-describedby', tooltip.id);
  });
});
