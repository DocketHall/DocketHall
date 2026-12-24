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
import { documentChecklist, missingDocuments } from '../apply/missingDocuments.js';

const use = {
  requires_plans: true,
  extra_documents: [{ name: 'Drainage Plan', required: true, note: '' }, { name: 'Neighbor Letters', required: false, note: '' }],
};

describe('documentChecklist', () => {
  it('lists the built-in documents and then the ones the city added', () => {
    expect(documentChecklist(use).map((d) => [d.name, d.done])).toEqual([
      ['Design Plans', false], ['Drainage Plan', false], ['Neighbor Letters', false],
    ]);
  });

  it('checks off a document only when a file answers it', () => {
    const done = documentChecklist(use, ['Other'], false, ['drainage plan']).filter((d) => d.done);
    expect(done.map((d) => d.name)).toEqual(['Drainage Plan']);
  });

  it('does not count optional documents as missing', () => {
    expect(missingDocuments(use, ['Design Plans'], false, ['Drainage Plan'])).toEqual([]);
    expect(missingDocuments(use, [], false)).toEqual(['Design Plans', 'Drainage Plan']);
  });
});
