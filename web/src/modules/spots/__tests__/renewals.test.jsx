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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import { EMPTY_PERIOD, periodPayload, periodToForm } from '../periodForm.js';
import SpotPicker from '../SpotPicker.jsx';
import SpotRenewals from '../SpotRenewals.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
const toast = vi.fn();
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => toast }));

const URL = '/api/calendar/spots/periods/8/renewals';
const season = { id: 8, name: 'Slips', is_active: true, renewals_open: true, renewals_until: '2031-03-15T00:00' };
const row = { spot_id: 1, spot_label: '1', map_name: 'Dock', buyer_name: 'Pat Lee', buyer_email: 'pat@example.com', buyer_phone: '', seasons: 2, reserved: false };

beforeEach(() => mockApi.mockReset());

it('lists who has renewed and reminds the others', async () => {
  serveApi(mockApi, { [URL]: [row, { ...row, spot_id: 2, spot_label: '2', buyer_name: 'Sam', reserved: true }], [`POST ${URL}/remind`]: { emailed: 1 } });
  render(<SpotRenewals period={season} />);
  expect(await screen.findByText(/1 of 2 reserved/)).toBeInTheDocument();
  expect(screen.getByRole('row', { name: /Dock 1 Pat Lee.*Not yet/ })).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Email those who have not renewed' }));
  await waitFor(() => expect(toast).toHaveBeenCalledWith('Emailed 1 person'));
  expect(apiCalls(mockApi, 'POST', `${URL}/remind`)).toHaveLength(1);
});

it('offers no reminder after the last day', async () => {
  serveApi(mockApi, { [URL]: [row] });
  render(<SpotRenewals period={{ ...season, renewals_open: false }} />);
  expect(await screen.findByText(/The last day to renew was/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /Email those/ })).toBeNull();
});

it('lets only its holder pick a kept spot', () => {
  const spot = (id, state) => ({ id, label: String(id), row: 1, col: id, price_cents: 4000, state });
  const period = { id: 8, name: 'Slips', maps: [{ id: 3, name: 'Dock' }], starts_at: '2031-04-01T00:00', ends_at: '2031-10-31T23:59', price_cents: 4000, on_sale: true };
  const layout = { id: 3, name: 'Dock', description: '', groups: [{ id: 1, label: 'North', pos_row: 1, pos_col: 1, spots: [spot(1, 'kept'), spot(2, 'yours'), spot(3, 'open')] }] };
  render(<SpotPicker periods={[period]} period={period} mapId="3" layout={layout} layoutError="" onRetry={() => {}} picked={new Map()} canBuy onPeriod={() => {}} onMap={() => {}} onToggle={() => {}} />);
  expect(screen.getByRole('button', { name: 'Spot 1 kept, North' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Spot 2 yours, North' })).toBeEnabled();
  fireEvent.click(screen.getByRole('button', { name: 'Show as a list' }));
  expect(screen.getByLabelText('Spot 2 (yours last season)')).toBeEnabled();
  expect(screen.queryByLabelText('Spot 1')).toBeNull();
});

it('sends the renewal settings only with a season to renew from', () => {
  const form = { ...EMPTY_PERIOD, price: '40', renewals_until: '2031-03-15T00:00', renewals_most_seasons: '6' };
  expect(periodPayload({ ...form, renewals_from_id: '7' })).toMatchObject({ renewals_from_id: 7, renewals_until: '2031-03-15T00:00', renewals_most_seasons: 6 });
  expect(periodPayload(form)).toMatchObject({ renewals_from_id: null, renewals_until: '', renewals_most_seasons: 0 });
  expect(periodToForm({ fields: [], price_cents: 4000, renewals_from_id: null }).renewals_from_id).toBe('');
});
