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
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import { ToastProvider } from '../../../core/toast.jsx';
import ProgramsManageTab from '../ProgramsManageTab.jsx';
import { findRowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('rosters and registration', () => {
  const program = (id, over = {}) => ({ id, title: `Program ${id}`, category: 'Camp', start_date: '2099-01-01', capacity: 10, enrolled_count: 1, waitlist_count: 0, fee_text: 'Free', status: 'open', is_public: true, ...over });
  let failRoster;
  let patchResult;
  const patches = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH').map(([, o]) => JSON.parse(o.body));

  beforeEach(() => {
    failRoster = false;
    patchResult = {};
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return patchResult;
      if (path.startsWith('/api/calendar/programs?')) return [program(1), program(2, { capacity: 0 })];
      if (failRoster) throw new Error('Server unavailable');
      if (path.startsWith('/api/calendar/programs/1/')) {
        return [{ id: 5, registration_number: 'REG-5', participant_name: 'First participant', notes: 'Carries an inhaler', status: 'confirmed', payment_status: 'unpaid', fee_text: 'Free', total_cents: 0 }];
      }
      return [];
    });
    render(<ToastProvider><ProgramsManageTab /></ToastProvider>);
  });

  it('shows participant notes on the roster', async () => {
    fireEvent.click(await screen.findByRole('button', { name: /^Roster .*Program 1$/ }));
    expect(await screen.findByText('Carries an inhaler')).toBeInTheDocument();
  });

  it('opens the roster that the address names', async () => {
    cleanup();
    window.history.replaceState(null, '', '/app/calendar-manage/programs?edit=roster-1');
    render(<ToastProvider><ProgramsManageTab /></ToastProvider>);
    expect(await screen.findByText('Carries an inhaler')).toBeInTheDocument();
    window.history.replaceState(null, '', '/');
  });

  it('says what the server answered about a new status and who was emailed', async () => {
    patchResult = { told: 'sam@example.com was emailed.', promoted_registration_number: 'REG-6' };
    fireEvent.click(await screen.findByRole('button', { name: /^Roster .*Program 1$/ }));
    fireEvent.change(await screen.findByLabelText('Status for First participant'), { target: { value: 'cancelled' } });
    expect(await screen.findByText('Registration updated. sam@example.com was emailed. REG-6 got the place from the waitlist.')).toBeInTheDocument();
    expect(patches()).toEqual([{ status: 'cancelled' }]);
  });

  it('never shows one roster under another program', async () => {
    fireEvent.click(await screen.findByRole('button', { name: /^Roster .*Program 1$/ }));
    await screen.findByText('First participant');
    failRoster = true;
    fireEvent.click(screen.getByRole('button', { name: /^Roster .*Program 2$/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('First participant')).toBeNull();
  });

  it('opens unlimited registration only when that is chosen', async () => {
    fireEvent.click(await findRowAction('Edit program Program 1'));
    fireEvent.change(screen.getByLabelText('Capacity (required)'), { target: { value: '' } });
    fireEvent.submit(screen.getByRole('button', { name: 'Save Changes' }).closest('form'));
    expect(await screen.findByText(/Enter a capacity of at least 1/)).toBeInTheDocument();
    expect(patches()).toEqual([]);
    fireEvent.click(screen.getByLabelText('No limit'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(patches()).toEqual([{ capacity: 0 }]));
    // As the server sent it, not as the form shows it.
    expect(mockApi.mock.calls.find(([, o]) => o?.method === 'PATCH')[1].opened).toEqual(program(1));
  });

  it('keeps a category that is not offered any more, and the typing when it is refused', async () => {
    cleanup();
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) throw new Error('Try later');
      return path.startsWith('/api/calendar/programs?') ? [program(3, { category: 'Quilting' })] : answer(path, opts);
    });
    render(<ToastProvider><ProgramsManageTab /></ToastProvider>);
    fireEvent.click(await findRowAction('Edit program Program 3'));
    expect(screen.getByLabelText('Category')).toHaveValue('Quilting');
    fireEvent.change(screen.getByLabelText('Location'), { target: { value: 'Gym' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText('Location')).toHaveValue('Gym');
    expect(patches()).toEqual([{ location: 'Gym' }]);
  });

  it('names the people confirmed from the waitlist when capacity goes up', async () => {
    patchResult = { promoted_registration_numbers: ['REG-8', 'REG-9'] };
    fireEvent.click(await findRowAction('Edit program Program 1'));
    fireEvent.change(screen.getByLabelText('Capacity (required)'), { target: { value: '12' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    expect(await screen.findByText(/REG-8, REG-9/)).toBeInTheDocument();
    expect(patches()).toEqual([{ capacity: 12 }]);
  });
});

describe('creating a program', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('ProgramsManageTab sends valid JSON when creating a program', async () => {
    const { api: realApi } = await vi.importActual('../../../core/api.js');
    mockApi.mockImplementation(realApi);
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/calendar/programs' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse([]);
      }
      if (url === '/api/calendar/programs' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, title: 'Swim Lessons' }, 201);
      }
      return jsonResponse({});
    });

    render(<ProgramsManageTab />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Youth Soccer Clinic'), { target: { value: 'Swim Lessons' } });
    const dateInputs = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dateInputs[0], { target: { value: '2026-12-20' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Program' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/calendar/programs' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ title: 'Swim Lessons' });
    });
  });
});
