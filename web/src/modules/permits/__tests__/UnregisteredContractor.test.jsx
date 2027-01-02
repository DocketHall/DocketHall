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

import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { api } from '../../../core/api.js';
import UnregisteredContractor from '../workspace/UnregisteredContractor.jsx';

vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: vi.fn() }));

const permit = { id: 4, contractor_name: 'Elm Co', contractor_license: 'BC-77' };
const match = { id: 7, business_name: 'Elm Builders', license_number: 'BC-1', status: 'active', same_license: false };
let found;
let answers;

beforeEach(() => {
  found = { matches: [match], can_register: true };
  answers = {};
  api.mockReset();
  api.mockImplementation(async (url, options) => {
    if (url.endsWith('/contractor-matches')) return found;
    const answer = answers[`${options.method} ${url}`];
    if (answer instanceof Error) throw answer;
    return answer;
  });
});

const show = (over = {}, onUpdated = vi.fn()) => {
  render(<UnregisteredContractor permit={{ ...permit, ...over }} onUpdated={onUpdated} />);
  return onUpdated;
};
const button = (name) => screen.findByRole('button', { name });

describe('a contractor who is not registered', () => {
  it('can be linked to a suggestion', async () => {
    answers['PATCH /api/permits/4'] = { id: 4, contractor_id: 7 };
    const onUpdated = show();
    expect(await screen.findByText(/Same name: Elm Builders \(BC-1\)/)).toBeInTheDocument();
    fireEvent.click(await button('Link Elm Builders (BC-1)'));
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith({ id: 4, contractor_id: 7 }));
    expect(api).toHaveBeenCalledWith('/api/permits/4', expect.objectContaining({ body: '{"contractor_id":7}' }));
  });

  it('can be registered from what was typed', async () => {
    answers['POST /api/permits/4/register-contractor'] = { id: 4, contractor_standing: 'pending' };
    const onUpdated = show();
    fireEvent.click(await button('Register This Contractor'));
    await waitFor(() => expect(onUpdated).toHaveBeenCalledWith({ id: 4, contractor_standing: 'pending' }));
  });

  it('stays as it was when that fails', async () => {
    answers['POST /api/permits/4/register-contractor'] = new Error('Another contractor has this license number');
    const onUpdated = show();
    fireEvent.click(await button('Register This Contractor'));
    await waitFor(async () => expect(await button('Register This Contractor')).toBeEnabled());
    expect(onUpdated).not.toHaveBeenCalled();
  });

  it.each([
    ['the license is registered', () => { found.matches = [{ ...match, same_license: true }]; }, {}],
    ['staff may not manage contractors', () => { found.can_register = false; }, {}],
    ['no license was typed', () => {}, { contractor_license: '' }],
  ])('is not offered for registration when %s', async (_, arrange, over) => {
    arrange();
    show(over);
    await screen.findByText(/Elm Builders/);
    expect(screen.queryByRole('button', { name: 'Register This Contractor' })).toBeNull();
  });

  it('can be invited by email', async () => {
    answers['POST /api/permits/4/invite-contractor'] = { told: 'elm@example.com was emailed.' };
    show();
    fireEvent.click(await button('Email an Invitation'));
    expect(screen.getByLabelText(/Contractor's Email/)).toHaveFocus();
    fireEvent.change(screen.getByLabelText(/Contractor's Email/), { target: { value: 'elm@example.com' } });
    fireEvent.click(await button('Send Invitation'));
    await button('Email an Invitation');
    expect(api).toHaveBeenCalledWith('/api/permits/4/invite-contractor', expect.objectContaining({ body: '{"email":"elm@example.com"}' }));
  });
});
