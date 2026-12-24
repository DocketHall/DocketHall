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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, stubFetch } from '../../../test/fetch.js';
import { PrintMailCard, StripePaymentsCard } from '../IntegrationsCards.jsx';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('StripePaymentsCard', () => {
  it('marks the Stripe field the server rejected', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url, opts = {}) => (opts.method === 'PUT'
      ? reply({ detail: [{ loc: ['body', 'secret_key'], msg: 'Key is not valid' }] }, 422)
      : reply({ has_secret_key: false }))));
    render(<StripePaymentsCard showToast={() => {}} />);
    const save = await screen.findByRole('button', { name: 'Save & Validate Stripe' });
    await waitFor(() => expect(save.getAttribute('aria-disabled')).toBeNull());
    fireEvent.click(save);
    expect((await screen.findByRole('alert')).textContent).toBe('Stripe Secret Key (sk_test_... or sk_live_...): Key is not valid');
    await waitFor(() => expect(screen.getByLabelText(/Stripe Secret Key/).getAttribute('aria-invalid')).toBe('true'));
  });
});

describe('PrintMailCard', () => {
  it('asks for the API key again when the print vendor address changes', async () => {
    stubFetch({ '/api/integrations/print-mail': { enabled: true, vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', has_api_key: true, api_key_masked: '••••1234' } });
    render(<PrintMailCard showToast={() => {}} />);
    const key = await screen.findByLabelText(/^API Key \(saved/);
    const url = screen.getByLabelText('API Endpoint URL');
    fireEvent.change(url, { target: { value: 'https://api.lob.com/v2/letters' } });
    expect(key).not.toBeRequired();
    fireEvent.change(url, { target: { value: 'https://mail.example.com/letters' } });
    expect(key).toBeRequired();
    expect(key).toHaveAccessibleDescription(/Enter the API key again/);
  });
});
