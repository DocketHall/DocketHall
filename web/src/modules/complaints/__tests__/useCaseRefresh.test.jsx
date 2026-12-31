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

import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { useAppForm } from '../../../core/form.js';
import { caseToForm } from '../manage/caseForms.js';
import { useCaseRefresh } from '../manage/useCaseRefresh.js';
import { useCaseSelection } from '../manage/useCaseSelection.js';

const made = (status) => ({ id: 7, complaint_number: 'CMP-7', status, assigned_to: '', conduct_description: 'Grass' });

describe('useCaseRefresh', () => {
  it('takes over what the server has now, and never an older list or what is typed', () => {
    const saved = made('investigating');
    const { result, rerender } = renderHook(({ queue }) => {
      const selection = useCaseSelection();
      useCaseRefresh({ queue, applyCase: selection.applyCase, selectedIdRef: selection.selectedIdRef });
      const form = useAppForm({ values: caseToForm(selection.selected ?? saved), record: saved.id, send: async () => {} });
      return { ...selection, form };
    }, { initialProps: { queue: { items: [saved], current: true } } });
    act(() => {
      result.current.selectedIdRef.current = 7;
      result.current.setSelected(saved);
    });
    act(() => result.current.form.set('assigned_to', 'lee'));
    const older = [made('submitted')];
    rerender({ queue: { items: older, current: false } });
    expect(result.current.selected.status).toBe('investigating');
    rerender({ queue: { items: [made('resolved')], current: true } });
    expect(result.current.selected.status).toBe('resolved');
    expect(result.current.form.getValues()).toMatchObject({ status: 'resolved', assigned_to: 'lee' });
  });
});
