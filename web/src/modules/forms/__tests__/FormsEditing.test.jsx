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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

import { ToastProvider } from '../../../core/toast.jsx';
import FormsManagePage from '../FormsManagePage.jsx';

const field = (key) => ({ key, section: 'Form Details', label: `Question ${key}`, type: 'text', required: false });
const forms = [
  { id: 1, title: 'Survey', form_kind: 'form', is_public: true, closes_at: '2030-01-01', fields: [field('a'), field('b'), field('c')] },
  { id: 2, title: 'Permit intake', form_kind: 'form', is_public: true, fields: [field('z')] },
];

let failSubmissions;
const patches = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH').map(([path, o]) => [path, JSON.parse(o.body)]);
const show = (props) => render(<ToastProvider><FormsManagePage {...props} /></ToastProvider>);

describe('FormsManagePage editing', () => {
  beforeEach(() => {
    failSubmissions = false;
    window.scrollTo = vi.fn();
    history.replaceState(null, '', '/app/forms-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return {};
      if (path === '/api/forms') return forms;
      if (failSubmissions) throw new Error('Server unavailable');
      if (path.startsWith('/api/forms/1/submissions')) {
        return [{ id: 10, submitter_name: 'Survey resident', status: 'new', responses: { a: 'Yes' }, created_at: '2030-01-01T00:00:00Z' }];
      }
      return [];
    });
  });

  it('updates the right question after an earlier one is removed', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Edit form Survey' }));
    fireEvent.click(screen.getAllByRole('button', { name: /^Edit field:/ })[1]);
    fireEvent.click(screen.getByRole('button', { name: 'Remove question Question a' }));
    fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: 'Renamed b' } });
    fireEvent.click(screen.getByRole('button', { name: 'Update Question' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toHaveLength(1));
    const [path, body] = patches()[0];
    expect(path).toBe('/api/forms/1');
    expect(Object.keys(body)).toEqual(['fields']);
    expect(body.fields.map((f) => [f.key, f.label])).toEqual([['b', 'Renamed b'], ['c', 'Question c']]);
  });

  it('clears only the closing date and leaves the form address after saving', async () => {
    history.replaceState(null, '', '/app/forms-manage/1');
    show({ initialTab: 'create', initialFormId: 1 });
    await screen.findByRole('button', { name: 'Save Form' });
    fireEvent.change(screen.getByLabelText('Closes After Date'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toEqual([['/api/forms/1', { closes_at: null }]]));
    await waitFor(() => expect(location.pathname).toBe('/app/forms-manage'));
  });

  it('never shows one form\'s responses under another title', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Responses for Survey' }));
    expect(await screen.findByText('Survey resident')).toBeInTheDocument();
    expect(screen.getByText('Question a:')).toBeInTheDocument();
    failSubmissions = true;
    fireEvent.click(screen.getByRole('button', { name: 'Responses for Permit intake' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('Survey resident')).toBeNull();
    failSubmissions = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('No submissions yet.')).toBeInTheDocument();
  });

  it('closes the responses and their address together', async () => {
    history.replaceState(null, '', '/app/forms-manage/1/submissions');
    show({ initialTab: 'list', initialFormId: 1, initialView: 'submissions' });
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    expect(location.pathname).toBe('/app/forms-manage');
    expect(screen.queryByText('Survey resident')).toBeNull();
  });
});
