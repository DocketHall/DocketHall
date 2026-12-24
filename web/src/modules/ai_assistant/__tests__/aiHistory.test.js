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

import { describe, expect, it } from 'vitest';
import { aiHistoryPayload } from '../aiHistory.js';

describe('assistant history', () => {
  it('stays within what the server accepts', () => {
    const long = Array.from({ length: 30 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', text: `${i} ${'x'.repeat(3000)}` }));
    const out = aiHistoryPayload([...long, { role: 'assistant', text: '' }, { role: 'assistant', text: 'failed', isError: true }]);
    expect(out).toHaveLength(20);
    expect(out.every((m) => m.text.length <= 2000)).toBe(true);
    expect(out.at(-1)).toMatchObject({ role: 'model', text: expect.stringMatching(/^29 /) });
  });
});
