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

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import PermitApprovalsTab from '../tabs/PermitApprovalsTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const URL = '/api/permits/42/as-built/criteria';
const permit = { id: 42, requires_as_built: false, as_built_undecided: true, as_built_criteria: ['Near a setback', 'New foundation'], as_built_criteria_met: [] };

function Tab({ initial, isManager = true }) {
  const [current, setCurrent] = useState(initial);
  return <ToastProvider><PermitApprovalsTab permit={current} onUpdated={setCurrent} outsideAgencies={[]} isManager={isManager} /></ToastProvider>;
}

beforeEach(() => { mockApi.mockReset(); });

it('saves which criteria the project meets', async () => {
  const met = ['New foundation'];
  serveApi(mockApi, { [`PUT ${URL}`]: { ...permit, as_built_undecided: false, requires_as_built: true, as_built_criteria_met: met } });
  render(<Tab initial={permit} />);
  expect(screen.getByText('Not decided yet.')).toBeInTheDocument();
  fireEvent.click(screen.getByLabelText('New foundation'));
  fireEvent.click(screen.getByRole('button', { name: 'Save As-Built Decision' }));
  await waitFor(() => expect(screen.getByText(/needs an as-built drawing before/)).toBeInTheDocument());
  expect(sentBodies(mockApi, 'PUT', URL)).toEqual([{ met }]);
  expect(screen.getByLabelText('New foundation')).toBeChecked();
  expect(screen.getByLabelText('Near a setback')).not.toBeChecked();
});

it('can be saved with none of them', async () => {
  serveApi(mockApi, { [`PUT ${URL}`]: { ...permit, as_built_undecided: false } });
  render(<Tab initial={permit} />);
  fireEvent.click(screen.getByRole('button', { name: 'Save As-Built Decision' }));
  await waitFor(() => expect(screen.getByText('This project needs no as-built drawing.')).toBeInTheDocument());
  expect(sentBodies(mockApi, 'PUT', URL)).toEqual([{ met: [] }]);
});

it('tells the applicant why the drawing is needed', () => {
  render(<Tab isManager={false} initial={{ ...permit, as_built_undecided: false, requires_as_built: true, as_built_criteria_met: ['New foundation'] }} />);
  expect(screen.getByText('New foundation')).toBeInTheDocument();
  expect(screen.queryByRole('checkbox')).toBeNull();
});

it('has nothing to decide for a category without criteria', () => {
  render(<Tab initial={{ ...permit, as_built_criteria: [] }} />);
  expect(screen.queryByRole('heading', { name: 'As-Built Drawing' })).toBeNull();
});
