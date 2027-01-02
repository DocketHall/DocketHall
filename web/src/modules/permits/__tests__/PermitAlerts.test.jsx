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
import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import PermitAlerts from '../workspace/PermitAlerts.jsx';

it('says why a paid permit is not issued yet', () => {
  const permit = { status: 'submitted', payment_status: 'unpaid', missing_documents: ['Plans'] };
  const { rerender } = render(<PermitAlerts permit={permit} tab="documents" setTab={vi.fn()} />);
  expect(screen.queryByText(/payment was received/)).toBeNull();
  rerender(<PermitAlerts permit={{ ...permit, payment_status: 'paid' }} tab="documents" setTab={vi.fn()} />);
  expect(screen.getByText(/payment was received, but the permit is not issued/)).toHaveTextContent('Plans');
});

it('writes the status of a prerequisite in words', () => {
  const permit = { status: 'submitted', unmet_prerequisites: [{ permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'under_review' }] };
  render(<PermitAlerts permit={permit} tab="overview" setTab={vi.fn()} />);
  expect(screen.getByText(/PRM-41/)).toHaveTextContent('Under Review');
  expect(screen.queryByText(/under_review/)).toBeNull();
});

it('tells the applicant which agencies the permit waits for, until it is issued', () => {
  const setTab = vi.fn();
  const permit = { status: 'submitted', outstanding_agencies: ['DNR', 'County (expired)'] };
  const { rerender } = render(<PermitAlerts permit={permit} tab="overview" setTab={setTab} />);
  expect(screen.getByText(/Waiting for other agencies/).parentElement).toHaveTextContent('DNR, County (expired)');
  screen.getByRole('button', { name: 'Go to Approvals & Conditions' }).click();
  expect(setTab).toHaveBeenCalledWith('approvals');
  rerender(<PermitAlerts permit={permit} tab="approvals" setTab={setTab} />);
  expect(screen.queryByRole('button')).toBeNull();
  rerender(<PermitAlerts permit={permit} isManager tab="overview" setTab={setTab} />);
  expect(screen.queryByText(/Waiting for other agencies/)).toBeNull();
  rerender(<PermitAlerts permit={{ ...permit, status: 'issued' }} tab="overview" setTab={setTab} />);
  expect(screen.queryByText(/Waiting for other agencies/)).toBeNull();
});
