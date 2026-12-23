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
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import SpotDiagram, { withoutLakeNote } from '../SpotDiagram.jsx';

const groups = [{ id: 1, label: 'Rack 1', pos_row: 1, pos_col: 1, spots: [{ id: 1, label: '1', row: 1, col: 1 }] }];
const describeSpot = () => ({ text: 'open', kind: 'open' });

describe('SpotDiagram pictures', () => {
  it('draws the shore only when the description puts the lake at the top', () => {
    const { container, rerender } = render(<SpotDiagram groups={groups} describe={describeSpot} description="The lake is at the top of the diagram." />);
    expect(container.querySelector('.spot-shore')).not.toBeNull();
    expect(container.querySelector('.spot-road')).not.toBeNull();
    expect(container.querySelector('.spot-group.rack')).not.toBeNull();
    rerender(<SpotDiagram groups={groups} describe={describeSpot} description="Behind the hall." />);
    expect(container.querySelector('.spot-shore')).toBeNull();
    expect(container.querySelector('.spot-road')).toBeNull();
    expect(withoutLakeNote('The lake is at the top of the diagram.')).toBe('');
    expect(withoutLakeNote('Gate code 12. The lake is at the top of the diagram.')).toBe('Gate code 12.');
  });
});
