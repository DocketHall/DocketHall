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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../test/fetch.js';
import StatusLookup from '../StatusLookup.jsx';
import { useStatusLookup } from '../useStatusLookup.js';

const FIND = 'GET /api/records/requests/public-lookup?request_number=PRR%201';

function Page({ onFound, ...props }) {
  const lookup = useStatusLookup('/api/records/requests/public-lookup', 'request_number', onFound);
  return (
    <>
      <StatusLookup lookup={lookup} label="Request number" hint="On your receipt." kind="records_request_status" about={(f) => f.subject} {...props}>
        {(f) => <p>{f.response_notes}</p>}
      </StatusLookup>
      <button type="button" onClick={() => lookup.lookUp('PRR 1')}>From a link</button>
    </>
  );
}
const box = () => screen.getByLabelText(/^Request number/);
const check = (value) => {
  fireEvent.change(box(), { target: { value } });
  fireEvent.click(screen.getByRole('button', { name: 'Check Status' }));
};

afterEach(() => vi.unstubAllGlobals());

describe('StatusLookup', () => {
  it('says on the field that a number is needed, and asks the server nothing', async () => {
    const calls = serveFetch({});
    render(<Page />);
    check('  ');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter the number you were given.');
    expect(box()).toBeInvalid();
    expect(calls).toHaveLength(0);
  });

  it('reads out the status in words', async () => {
    const onFound = vi.fn();
    serveFetch({ [FIND]: () => reply({ request_number: 'PRR 1', status: 'in_review', subject: 'Budget', response_notes: 'Soon' }) });
    render(<Page onFound={onFound} />);
    check(' PRR 1 ');
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('PRR 1 — Budget In Review'));
    expect(screen.getByRole('status')).toHaveTextContent('Soon');
    expect(onFound).toHaveBeenCalledWith(expect.objectContaining({ status: 'in_review' }));
  });

  it('shows the reason of the server on the field, and drops what was found before', async () => {
    let answer = reply({ request_number: 'PRR 1', status: 'ready' });
    serveFetch({ [FIND]: () => answer });
    render(<Page />);
    fireEvent.click(screen.getByRole('button', { name: 'From a link' }));
    await screen.findByText('Ready for Pickup');
    expect(box()).toHaveValue('PRR 1');
    answer = reply({ detail: 'Too many tries. Wait an hour.' }, 429);
    check('PRR 1');
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many tries. Wait an hour.');
    expect(box()).toHaveAccessibleDescription(/Too many tries/);
    expect(screen.queryByText('Ready for Pickup')).toBeNull();
  });

  it('asks once while an answer is on its way', async () => {
    let send;
    const calls = serveFetch({ [FIND]: () => new Promise((resolve) => { send = () => resolve(reply({ request_number: 'PRR 1', status: 'ready' })); }) });
    render(<Page />);
    check('PRR 1');
    fireEvent.submit(box().closest('form'));
    expect(screen.getByRole('button', { name: 'Checking…' })).toHaveAttribute('aria-disabled', 'true');
    send();
    await screen.findByText('Ready for Pickup');
    expect(calls).toHaveLength(1);
  });
});
