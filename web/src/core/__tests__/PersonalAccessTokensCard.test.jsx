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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import PersonalAccessTokensCard from '../myAccount/PersonalAccessTokensCard.jsx';
import { ToastProvider } from '../toast.jsx';
import { jsonResponse, serveFetch } from '../../test/fetch.js';

describe('PersonalAccessTokensCard', () => {
  const originalFetch = global.fetch;

  beforeEach(() => {
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    global.fetch = originalFetch;
  });

  it('lists tokens, creates a scoped read-only token, and reveals the secret once', async () => {
    let created = false;
    global.fetch = vi.fn(async (url, opts = {}) => {
      if (url === '/api/my-account/tokens' && (!opts.method || opts.method === 'GET')) {
        return jsonResponse({
          tokens: created
            ? [
                {
                  id: 2,
                  name: 'MCP Client',
                  token_prefix: 'dh_pat_abc1234',
                  scopes: ['agendas.view'],
                  access_mode: 'read',
                  status: 'active',
                  created_at: '2026-12-28T10:00:00Z',
                  expires_at: '2027-03-28T10:00:00Z',
                  last_used_at: null,
                  last_used_ip: '',
                  revoked_at: null,
                },
              ]
            : [],
          available_scopes: [
            { key: 'agendas.view', label: 'View Agendas' },
            { key: 'permits.manage', label: 'Manage Permits' },
          ],
          max_tokens: 10,
          default_expiry_days: 90,
          max_expiry_days: 365,
        });
      }
      if (url === '/api/my-account/tokens' && opts.method === 'POST') {
        created = true;
        const body = JSON.parse(opts.body);
        expect(body).toEqual({
          name: 'MCP Client',
          scopes: ['agendas.view'],
          access_mode: 'read',
          expires_in_days: 90,
        });
        return jsonResponse(
          {
            token: {
              id: 2,
              name: 'MCP Client',
              token_prefix: 'dh_pat_abc1234',
              scopes: ['agendas.view'],
              access_mode: 'read',
              status: 'active',
              created_at: '2026-12-28T10:00:00Z',
              expires_at: '2027-03-28T10:00:00Z',
              last_used_at: null,
              last_used_ip: '',
              revoked_at: null,
            },
            secret: 'dh_pat_abc1234_secretvalue',
          },
          201,
        );
      }
      return jsonResponse({ detail: 'Not found' }, 404);
    });

    render(
      <ToastProvider>
        <PersonalAccessTokensCard />
      </ToastProvider>,
    );

    expect(await screen.findByText('You have no personal access tokens yet.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    fireEvent.change(screen.getByLabelText(/Token name/i), { target: { value: 'MCP Client' } });
    fireEvent.click(screen.getByLabelText('View Agendas'));
    fireEvent.click(screen.getAllByRole('button', { name: 'Create Token' })[0]);

    expect(await screen.findByText('dh_pat_abc1234_secretvalue')).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText('MCP Client')).toBeInTheDocument();
    });
  });

  const token = (fields) => ({
    id: 1, name: 'Script', token_prefix: 'dh_pat_1', scopes: ['agendas.view'], access_mode: 'read', status: 'active',
    created_at: '2026-01-01T10:00:00Z', expires_at: '2027-01-01T10:00:00Z', last_used_at: null, last_used_ip: '', revoked_at: null, ...fields,
  });
  const URL = '/api/my-account/tokens';

  function show(tokens, routes = {}) {
    const answers = {
      [`GET ${URL}`]: () => jsonResponse({ tokens, available_scopes: [{ key: 'agendas.view', label: 'View Agendas' }], max_tokens: 10, default_expiry_days: 90, max_expiry_days: 365 }),
      ...routes,
    };
    const calls = serveFetch(answers);
    render(<ToastProvider><PersonalAccessTokensCard /></ToastProvider>);
    return { calls, answers, sent: () => calls.filter(({ key }) => key !== `GET ${URL}`) };
  }
  const row = async (name) => within((await screen.findByText(name)).closest('tr'));

  it('says what each token may do and whether it still works, and revokes only one that does', async () => {
    show([
      token({ name: 'Working' }),
      token({ id: 2, name: 'Writer', access_mode: 'read_write', last_used_at: '2026-02-03T10:00:00Z' }),
      token({ id: 3, name: 'Old', status: 'expired' }),
      token({ id: 4, name: 'Stopped', status: 'revoked', expires_at: null }),
    ]);
    const working = await row('Working');
    expect(working.getByText('Read-only')).toBeInTheDocument();
    expect(working.getByText('Never')).toBeInTheDocument();
    expect(working.getByText('Active')).toBeInTheDocument();
    const writer = await row('Writer');
    expect(writer.getByText('Read & write')).toBeInTheDocument();
    expect(writer.queryByText('Never')).toBeNull();
    expect((await row('Old')).getByText('Expired')).toBeInTheDocument();
    expect((await row('Stopped')).getByText('Revoked')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: /^Revoke / }).map((button) => button.getAttribute('aria-label') || button.textContent)).toEqual(
      ['Revoke All', 'Revoke Working', 'Revoke Writer'],
    );
    expect(screen.queryByText('You have no personal access tokens yet.')).toBeNull();
  });

  it('offers to revoke all only while one works', async () => {
    show([token({ status: 'expired' })]);
    await screen.findByText('Expired');
    expect(screen.queryByRole('button', { name: /Revoke/ })).toBeNull();
  });

  it('revokes the token that was pressed, and only its button waits', async () => {
    let finish;
    const { sent } = show([token({}), token({ id: 2, name: 'Phone' })], { [`DELETE ${URL}/2`]: () => new Promise((resolve) => { finish = () => resolve(jsonResponse({ ok: true })); }) });
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke Phone' }));
    await waitFor(() => expect(finish).toBeDefined());
    expect(screen.getByRole('button', { name: 'Revoke Phone' })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Revoke Script' })).not.toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('button', { name: 'Revoke All' })).not.toHaveAttribute('aria-disabled', 'true');
    finish();
    expect(await screen.findByText('Revoked Phone')).toBeInTheDocument();
    expect(sent().map(({ key }) => key)).toEqual([`DELETE ${URL}/2`]);
  });

  it('revokes them all with one press', async () => {
    const { sent } = show([token({})], { [`POST ${URL}/revoke-all`]: () => jsonResponse({ ok: true }) });
    fireEvent.click(await screen.findByRole('button', { name: 'Revoke All' }));
    expect(await screen.findByText('All active tokens revoked')).toBeInTheDocument();
    expect(sent().map(({ key }) => key)).toEqual([`POST ${URL}/revoke-all`]);
  });

  it('asks for a name and a permission before it makes one', async () => {
    const { sent } = show([]);
    await screen.findByText('You have no personal access tokens yet.');
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    expect(screen.queryByText('You have no personal access tokens yet.')).toBeNull();
    fireEvent.change(screen.getByLabelText(/Token name/), { target: { value: '  ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a name for this token.');
    fireEvent.change(screen.getByLabelText(/Token name/), { target: { value: 'Script' } });
    const scope = screen.getByLabelText('View Agendas');
    fireEvent.click(scope);
    fireEvent.click(scope);
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Choose at least one permission scope.'));
    expect(sent()).toEqual([]);
  });

  it('makes a token with the access and the time that were chosen, and closes the form', async () => {
    const { sent } = show([], { [`POST ${URL}`]: () => jsonResponse({ token: token({}), secret: 'dh_pat_1_secret' }, 201) });
    await screen.findByText('You have no personal access tokens yet.');
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    fireEvent.change(screen.getByLabelText(/Token name/), { target: { value: 'Script' } });
    fireEvent.change(screen.getByLabelText('Access mode'), { target: { value: 'read_write' } });
    fireEvent.change(screen.getByLabelText('Expiration'), { target: { value: '30' } });
    fireEvent.click(screen.getByLabelText('View Agendas'));
    fireEvent.click(screen.getByRole('button', { name: 'Create Token' }));
    expect(await screen.findByText('dh_pat_1_secret')).toBeInTheDocument();
    expect(JSON.parse(sent()[0].body)).toEqual({ name: 'Script', scopes: ['agendas.view'], access_mode: 'read_write', expires_in_days: 30 });
    expect(screen.queryByLabelText(/Token name/)).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: 'Done' }));
    expect(screen.queryByText('dh_pat_1_secret')).toBeNull();
  });

  it('tries again when the tokens cannot be loaded', async () => {
    const { answers } = show([], { [`GET ${URL}`]: () => jsonResponse({ detail: 'Try later' }, 500) });
    expect(await screen.findByText(/Try later/)).toBeInTheDocument();
    expect(screen.queryByText('You have no personal access tokens yet.')).toBeNull();
    answers[`GET ${URL}`] = () => jsonResponse({ tokens: [token({})], available_scopes: [] });
    fireEvent.click(screen.getByRole('button', { name: /Try again|Retry/i }));
    expect(await screen.findByText('Script')).toBeInTheDocument();
    expect(screen.queryByText(/Try later/)).toBeNull();
  });
});
