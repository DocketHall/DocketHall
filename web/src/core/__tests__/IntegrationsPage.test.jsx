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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../test/api.js';
import IntegrationsPage from '../IntegrationsPage.jsx';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../toast.jsx', () => ({ useToast: () => mockToast }));

const serve = (routes) => serveApi(mockApi, routes);
const calls = (method, path) => apiCalls(mockApi, method, path);
const sentBody = (method, path) => sentBodies(mockApi, method, path).at(-1);

beforeEach(() => {
  mockApi.mockReset();
  mockConfirm.mockReset().mockResolvedValue(true);
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('IntegrationsPage', () => {
  const o365 = { enabled: true, tenant_id: 't', client_id: 'c', has_client_secret: true, allowed_domains: '', default_role: 'read_only' };
  const base = {
    '/api/integrations/google-cloud': {}, '/api/integrations/email': {}, '/api/ai/status': {}, '/api/integrations/o365': o365,
    '/api/subscriptions': { topics: [], counts: {}, total: 250, subscribers: [{ id: 9, email: 'r@x.org', topic: 'agendas', topic_label: 'Agendas' }] },
  };

  it('one failed section does not blank the others, and cannot be saved over', async () => {
    serve({ ...base, '/api/integrations/o365': new Error('Lookup failed') });
    render(<IntegrationsPage initialTab="o365" />);
    expect(await screen.findByText(/Lookup failed/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Save/ })).toHaveAttribute('aria-disabled', 'true');
    expect(screen.getByRole('tab', { name: /Subscribers.*\(250\)/ })).toBeInTheDocument();
  });

  it('asks before removing Microsoft sign-in', async () => {
    serve(base);
    mockConfirm.mockResolvedValue(false);
    render(<IntegrationsPage initialTab="o365" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(mockConfirm).toHaveBeenCalled());
    expect(calls('DELETE', '/api/integrations/o365')).toHaveLength(0);
  });

  it('confirms and reports a failed subscriber removal', async () => {
    serve({ ...base, 'DELETE /api/subscriptions/9': new Error('Try later') });
    render(<IntegrationsPage initialTab="subscribers" />);
    fireEvent.click(await screen.findByRole('button', { name: /Remove subscriber r@x.org/ }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Try later', 'error'));
    expect(mockConfirm).toHaveBeenCalledTimes(1);
    expect(screen.getByText('r@x.org')).toBeInTheDocument();
    expect(screen.getByText(/Showing 1 of 250/)).toBeInTheDocument();
  });

  it('hides settings the server would refuse', async () => {
    serve(base);
    render(<IntegrationsPage user={{ role: 'admin', can_manage_infra: false }} />);
    await waitFor(() => expect(calls('GET', '/api/subscriptions')).toHaveLength(1));
    expect(screen.queryByRole('tab', { name: /Webhooks/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('tab', { name: /Print/ })).not.toBeInTheDocument();
  });

  it('switching the mail vendor switches the address, and the webhook secret is sent', async () => {
    const mail = { vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', enabled: false };
    serve({ ...base, '/api/integrations/print-mail': mail, 'PUT /api/integrations/print-mail': mail });
    const { container } = render(<IntegrationsPage initialTab="print_mail" />);
    await waitFor(() => expect(container.querySelector('#mail-api-url')).toHaveValue(mail.api_url));
    fireEvent.change(screen.getByDisplayValue(/Lob/), { target: { value: 'postgrid' } });
    expect(container.querySelector('#mail-api-url')).toHaveValue('https://api.postgrid.com/print-mail/v1/letters');
    fireEvent.change(screen.getByLabelText(/Delivery Webhook Secret/), { target: { value: 'shh' } });
    fireEvent.submit(container.querySelector('#mail-api-url').closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/integrations/print-mail')).toHaveLength(1));
    expect(sentBody('PUT', '/api/integrations/print-mail')).toMatchObject({ vendor: 'postgrid', webhook_secret: 'shh' });
  });
});

describe('saved SMTP password', () => {
  afterEach(() => mockApi.mockReset());

  it('asks for the SMTP password again when the server changes', async () => {
    mockApi.mockImplementation(async (path) => (path === '/api/integrations/email'
      ? { smtp_host: 'smtp.example.com', smtp_port: 587, smtp_username: '', sender_email: 'a@example.com', has_password: true, password_masked: '••••', enabled: true }
      : {}));
    render(<IntegrationsPage user={{ role: 'admin', is_infra_admin: true }} initialTab="email" />);
    const host = await screen.findByDisplayValue('smtp.example.com');
    const password = screen.getByLabelText(/^Replace SMTP Password/);
    expect(password).not.toBeRequired();
    fireEvent.change(host, { target: { value: 'smtp.example.net' } });
    expect(password).toBeRequired();
    expect(password).toHaveAccessibleDescription(/Enter the SMTP password again/);
  });
});
