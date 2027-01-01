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
import CivicAppLauncher from '../CivicAppLauncher.jsx';
import { pressEscape } from '../../test/rowMenu.js';

describe('CivicAppLauncher', () => {
  it('CivicAppLauncher opens 9-dots dialog, highlights current route, closes on Escape, and restores focus', () => {
    render(<CivicAppLauncher activeId="permits" />);
    const trigger = screen.getByRole('button', { name: 'City services and apps' });
    expect(trigger).toHaveAttribute('aria-expanded', 'false');
    trigger.focus();
    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute('aria-expanded', 'true');
    const dialog = screen.getByRole('dialog', { name: 'City services and apps' });
    expect(dialog).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Permits' })).toHaveAttribute('aria-current', 'page');

    pressEscape();
    expect(screen.queryByRole('dialog', { name: 'City services and apps' })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);
  });
});
