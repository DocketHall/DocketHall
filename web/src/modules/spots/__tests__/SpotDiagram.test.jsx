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
import SpotDiagram from '../SpotDiagram.jsx';

const groups = [{ id: 1, label: 'Rack 1', pos_row: 1, pos_col: 1, spots: [{ id: 1, label: '1', row: 1, col: 1 }] }];
const describeSpot = () => ({ text: 'open', kind: 'open' });

describe('SpotDiagram pictures', () => {
  it('draws only what the map settings ask for, whatever its names say', () => {
    const look = { scene_above: 'lake', scene_below: 'road', group_style: 'rack' };
    const { container, rerender, getByRole } = render(<SpotDiagram groups={groups} describe={describeSpot} look={look} />);
    expect(getByRole('img', { name: 'The lake and beach are above the spots.' })).toBeTruthy();
    expect(getByRole('img', { name: 'The road is below the spots.' })).toBeTruthy();
    expect(container.querySelector('.spot-group.rack')).not.toBeNull();
    rerender(<SpotDiagram groups={groups} describe={describeSpot} look={{}} />);
    expect(container.querySelector('.spot-shore, .spot-road, .spot-group.rack')).toBeNull();
  });
});
