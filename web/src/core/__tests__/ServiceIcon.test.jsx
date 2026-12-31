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

import fs from 'node:fs';
import path from 'node:path';
import React from 'react';
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ServiceIcon from '../ServiceIcon.jsx';

const MODULES_DIR = path.resolve(__dirname, '../../../../api/app/modules');
const sources = fs.readdirSync(MODULES_DIR, { recursive: true })
  .map(String)
  .filter((name) => name.endsWith('_module.py') || name.endsWith('__init__.py'))
  .map((name) => fs.readFileSync(path.join(MODULES_DIR, name), 'utf8'));

const moduleIds = sources.flatMap((text) => [...text.matchAll(/^MODULE = CivicModule\(\n {4}id="([^"]+)"/gm)].map((m) => m[1]));
// A menu entry shows its own icon when it names one, and otherwise the icon for its section.
const menuIcons = sources.flatMap((text) => [...text.matchAll(/\{"section": "([^"]+)"[^}]*\}/g)]
  .map((m) => m[0].match(/"icon": "([^"]+)"/)?.[1] || m[1]));

describe('ServiceIcon', () => {
  it('finds the modules and their menu entries', () => {
    expect(moduleIds).toEqual(expect.arrayContaining(['reservations', 'spots']));
    expect(menuIcons).toContain('calendar-manage/reservations');
  });

  it.each([...new Set([...moduleIds, ...menuIcons, 'account', 'workspace', 'help'])])('draws an icon for %s', (id) => {
    const { container } = render(<ServiceIcon id={id} />);
    expect(container.querySelector('svg')).not.toBeNull();
  });
});
