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
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../api.js';
import FormError from '../FormError.jsx';
import { ToastProvider, useToast } from '../toast.jsx';

const question = (over = {}) => ({
  key: 'overpayment', seen: 'a1', title: 'Record an overpayment on bill U-1?', because: ['$20.00 is more than the $10.00 still owed.'],
  button: 'Record overpayment', danger: false, reason: '', min_reason: 8, max_reason: 500, ...over,
});
const answer = (status, body) => new Response(JSON.stringify(body), { status });
const asks = (q) => answer(409, { detail: q.title, question: q });
const sentAnswers = () => fetch.mock.calls.map(([, init]) => {
  const header = new Headers(init.headers).get('X-Confirmed');
  return header && JSON.parse(decodeURIComponent(header));
});
const pay = () => api('/api/pay', { method: 'POST', body: { amount: '20' } });

describe('a question from the server', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn());
    render(<ToastProvider />);
  });
  afterEach(() => vi.unstubAllGlobals());

  it('is shown, and the same request is sent again with the answer', async () => {
    fetch.mockResolvedValueOnce(asks(question())).mockResolvedValueOnce(answer(200, { ok: true }));
    const paid = pay();
    const dialog = await screen.findByRole('dialog', { name: 'Record an overpayment on bill U-1?' });
    expect(dialog).toHaveTextContent('$20.00 is more than the $10.00 still owed.');
    fireEvent.click(within(dialog).getByRole('button', { name: 'Record overpayment' }));
    expect(await paid).toEqual({ ok: true });
    expect(sentAnswers()).toEqual([null, { overpayment: { seen: 'a1', reason: '' } }]);
    expect(fetch.mock.calls[1][1].body).toBe(fetch.mock.calls[0][1].body);
  });

  it('sends nothing more when the person decides against it', async () => {
    fetch.mockResolvedValueOnce(asks(question()));
    const paid = pay().catch((err) => err);
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    expect(await paid).toMatchObject({ name: 'NotConfirmed', message: 'Cancelled. Nothing was changed.', status: 0 });
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('leaves no error behind when the person decides against it', async () => {
    fetch.mockImplementation(async () => asks(question()));
    function Form() {
      const showToast = useToast();
      const [error, setError] = useState(null);
      const send = () => pay().catch((err) => { setError(err); showToast(err.message, 'error'); });
      return <form><FormError error={error} /><button type="button" onClick={send}>Pay</button></form>;
    }
    cleanup();
    render(<ToastProvider><Form /></ToastProvider>);
    fireEvent.click(screen.getByRole('button', { name: 'Pay' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.queryByRole('alert')).toBeNull();
    expect(screen.queryByText(/Nothing was changed/)).toBeNull();
    // What really went wrong is still shown.
    fetch.mockImplementation(async () => answer(500, { detail: 'The printer is on fire' }));
    fireEvent.click(screen.getByRole('button', { name: 'Pay' }));
    expect((await screen.findAllByText(/printer is on fire/)).length).toBe(2);
  });

  it('wants a written reason, and lists everything in the way', async () => {
    fetch.mockResolvedValueOnce(asks(question({ reason: 'Reason for issuing anyway', because: ['A fee is unpaid.', 'A step is open.'], danger: true })))
      .mockResolvedValueOnce(answer(200, {}));
    const paid = pay();
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getAllByRole('listitem').map((li) => li.textContent)).toEqual(['A fee is unpaid.', 'A step is open.']);
    const box = within(dialog).getByLabelText(/Reason for issuing anyway/);
    const go = within(dialog).getByRole('button', { name: 'Record overpayment' });
    fireEvent.change(box, { target: { value: 'ok       ' } });
    fireEvent.click(go);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(box.validationMessage).toBe('Write at least 8 characters.');
    fireEvent.change(box, { target: { value: ' Café owner’s emergency ' } });
    fireEvent.click(go);
    await paid;
    expect(sentAnswers()[1]).toEqual({ overpayment: { seen: 'a1', reason: 'Café owner’s emergency' } });
  });

  it('is asked again when it changed, and answers to other questions are kept', async () => {
    fetch.mockResolvedValueOnce(asks(question()))
      .mockResolvedValueOnce(asks(question({ key: 'email', seen: 'b1', title: 'Email 5 people?', button: 'Email them' })))
      .mockResolvedValueOnce(asks(question({ key: 'email', seen: 'b2', title: 'Email 50 people?', button: 'Email them' })))
      .mockResolvedValueOnce(answer(200, {}));
    const paid = pay();
    fireEvent.click(await screen.findByRole('button', { name: 'Record overpayment' }));
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Email 5 people?' })).getByRole('button', { name: 'Email them' }));
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Email 50 people?' })).getByRole('button', { name: 'Email them' }));
    await paid;
    expect(sentAnswers()[3]).toEqual({ overpayment: { seen: 'a1', reason: '' }, email: { seen: 'b2', reason: '' } });
  });

  it('is asked once for the requests that are parts of one action', async () => {
    fetch.mockResolvedValueOnce(asks(question())).mockImplementation(async () => answer(200, {}));
    const answers = {};
    const part = () => api('/api/import', { method: 'POST', body: {}, answers });
    const first = part();
    fireEvent.click(await screen.findByRole('button', { name: 'Record overpayment' }));
    await first;
    await part();
    expect(sentAnswers()).toEqual([null, { overpayment: { seen: 'a1', reason: '' } }, { overpayment: { seen: 'a1', reason: '' } }]);
    await pay();
    expect(sentAnswers()[3]).toBeNull();
  });

  it('waits its turn while another question is open, and both actions go on', async () => {
    fetch.mockImplementation(async (url, init) => {
      const name = url.split('/').pop();
      return new Headers(init.headers).get('X-Confirmed') ? answer(200, { done: name }) : asks(question({ title: 'Go on?', because: [name] }));
    });
    const one = api('/api/one', { method: 'DELETE' });
    const first = await screen.findByRole('dialog');
    const two = api('/api/two', { method: 'DELETE' });
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    await new Promise((resolve) => { setTimeout(resolve, 0); });
    expect(first).toHaveTextContent('one');
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    fireEvent.click(screen.getByRole('button', { name: 'Record overpayment' }));
    expect(await one).toEqual({ done: 'one' });
    expect(await screen.findByRole('dialog')).toHaveTextContent('two');
    fireEvent.click(screen.getByRole('button', { name: 'Record overpayment' }));
    expect(await two).toEqual({ done: 'two' });
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('is not needed for an ordinary refusal', async () => {
    fetch.mockResolvedValueOnce(answer(409, { detail: 'This bill is paid.' }));
    await expect(pay()).rejects.toThrow('This bill is paid.');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });
});
