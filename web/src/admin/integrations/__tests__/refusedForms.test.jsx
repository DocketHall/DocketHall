/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, it, vi } from 'vitest';
import { jsonResponse, stubFetch } from '../../../test/fetch.js';
import { BulletinComposer } from '../BulletinComposer.jsx';
import WebhookCreateForm from '../WebhookCreateForm.jsx';

afterEach(() => vi.unstubAllGlobals());

/** Refuses the first request to `address`. Returns what was sent. */
function refuseOnce(address, answer) {
  const sent = [];
  stubFetch({ [address]: (url, opts) => {
    if (opts?.method !== 'POST') return jsonResponse([]);
    sent.push(JSON.parse(opts.body));
    return sent.length === 1 ? jsonResponse({ detail: 'The server said no.' }, 400) : jsonResponse(answer);
  } });
  return sent;
}

it('keeps a webhook that was refused, and is blank once it is made', async () => {
  const sent = refuseOnce('/api/integrations/webhooks', { id: 1, name: 'Zapier', signing_secret: 'whsec_test' });
  render(<WebhookCreateForm eventsCatalog={[{ key: 'bill.paid', label: 'Bill paid' }]} />);
  fireEvent.change(screen.getByLabelText(/^Endpoint Name/), { target: { value: 'Zapier' } });
  fireEvent.change(screen.getByLabelText(/^Target URL/), { target: { value: 'https://hooks.example.com/test' } });
  fireEvent.click(screen.getByLabelText(/^All Events/));
  fireEvent.click(screen.getByLabelText(/^Bill paid/));
  fireEvent.click(screen.getByRole('button', { name: 'Add Outbound Webhook' }));
  expect(await screen.findByText('The server said no.')).toBeInTheDocument();
  expect(screen.getByLabelText(/^Endpoint Name/)).toHaveValue('Zapier');
  expect(screen.getByLabelText(/^Bill paid/)).toBeChecked();
  fireEvent.click(screen.getByRole('button', { name: 'Add Outbound Webhook' }));
  expect(await screen.findByText('whsec_test')).toBeInTheDocument();
  expect(sent[1]).toMatchObject({ name: 'Zapier', events: ['bill.paid'] });
  expect(screen.getByLabelText(/^Endpoint Name/)).toHaveValue('');
});

it('keeps a bulletin that was refused, and the audience after it is sent', async () => {
  const sent = refuseOnce('/api/subscriptions/bulletin', { recipient_count: 2 });
  render(<BulletinComposer topics={[{ id: 'notices', label: 'Notices' }]} showToast={vi.fn()} />);
  fireEvent.change(screen.getByLabelText('Audience'), { target: { value: 'notices' } });
  fireEvent.change(screen.getByLabelText(/^Subject/), { target: { value: 'Snow' } });
  fireEvent.change(screen.getByLabelText(/^Message/), { target: { value: ' Plows run tonight. ' } });
  const form = screen.getByLabelText('Audience').closest('form');
  fireEvent.submit(form);
  expect(await screen.findByText('The server said no.')).toBeInTheDocument();
  expect(screen.getByLabelText(/^Message/)).toHaveValue(' Plows run tonight. ');
  fireEvent.submit(form);
  expect(await screen.findByText('Bulletin queued for 2 subscribers.')).toBeInTheDocument();
  expect(sent[1]).toEqual({ topic: 'notices', subject: 'Snow', body: 'Plows run tonight.', link_path: '' });
  await waitFor(() => expect(screen.getByLabelText(/^Message/)).toHaveValue(''));
  expect(screen.getByLabelText('Audience')).toHaveValue('notices');
});
