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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { NOT_CONFIRMED, NotConfirmed } from '../../../core/http.js';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import IntegrationsPage from '../IntegrationsPage.jsx';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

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

  it('has nothing unsaved until something is changed, and keeps a change when another tab is shown', async () => {
    serve({ ...base, '/api/integrations/email': { smtp_host: 'mail.oakridge.example', smtp_port: 25, has_password: true, enabled: false } });
    render(<IntegrationsPage initialTab="o365" />);
    const tenant = await screen.findByDisplayValue('t');
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.change(tenant, { target: { value: 'other' } });
    expect(hasUnsavedChanges()).toBe(true);
    expect(hasUnsavedChanges('/app/integrations/email')).toBe(false);
    fireEvent.change(tenant, { target: { value: 't' } });
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('confirms and reports a failed subscriber removal', async () => {
    serve({ ...base, 'DELETE /api/subscriptions/9': new Error('Try later') });
    render(<IntegrationsPage initialTab="subscribers" />);
    fireEvent.click(await screen.findByRole('button', { name: /Remove subscriber r@x.org/ }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Try later', 'error'));
    expect(mockConfirm).toHaveBeenCalledTimes(1);
    expect(screen.getByText('r@x.org')).toBeInTheDocument();
    expect(screen.getByText('Showing 1–1 of 250')).toBeInTheDocument();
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

/* What each address answers when everything is set up. The server only ever sends masked secrets. */
const saved = {
  google: { provider: 'google_cloud', enabled: false, has_api_key: true, api_key_masked: 'AIza••••••••9xyz', project_id: 'oakridge-1', validated_at: null, last_status: '' },
  email: { provider: 'gmail_smtp', enabled: true, configured: true, smtp_host: 'smtp.oakridge.example', smtp_port: 2525, smtp_username: 'mailer', sender_email: 'notices@oakridge.example', has_password: true, password_masked: 'abcd••••••••wxyz', validated_at: null, last_status: 'Saved' },
  o365: { enabled: true, tenant_id: 'tenant-1', client_id: 'client-1', has_client_secret: true, allowed_domains: 'oakridge.example', auto_provision: true, default_role: 'read_only', redirect_uri: 'https://oakridge.example/api/auth/o365/callback' },
  ai: {
    configured: true, gemini_configured: true, meta_configured: false, model: 'gemini-3.8-flash', source: 'integrations',
    available_models: ['gemini-3.8-flash', 'gemini-3.8-pro', 'muse-ember-1.1'],
    daily_spend_limit_usd: 5, today_spend_usd: 0.25, today_requests: 3, external_search_urls: ['https://library.oakridge.example/'],
  },
  stripe: { enabled: true, has_secret_key: true, secret_key_masked: 'sk_t••••••••9999', publishable_key: 'pk_test_1', has_webhook_secret: true, currency: 'cad', external_payment_url: '', validated_at: '2026-01-05T15:00:00+00:00', last_status: 'Validated (Test mode: Oakridge)' },
  mail: {
    enabled: true, vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', has_api_key: true, api_key_masked: 'live••••••••7777', has_webhook_secret: true, webhook_secret_masked: 'whse••••••••8888',
    from_name: 'Oakridge', from_address_line1: '1 Elm St', from_city: 'Oakridge', from_state: 'MN', from_zip: '55000', address_placement: 'top_first_page', color: true,
  },
};
const paths = {
  google: '/api/integrations/google-cloud', email: '/api/integrations/email', o365: '/api/integrations/o365', ai: '/api/ai/status',
  stripe: '/api/payments/admin/stripe', mail: '/api/integrations/print-mail', subscribers: '/api/subscriptions',
};
const topics = [{ id: 'agendas', label: 'Agendas', module_id: 'agendas' }, { id: 'records', label: 'Public Records', module_id: 'records' }];
const subscriber = (id, over) => ({ id, email: `r${id}@home.example`, topic: 'agendas', topic_label: 'Agendas', is_active: true, created_at: '2026-01-05T15:00:00+00:00', ...over });

/** Open one tab with everything set up, and wait for its settings. The answers may be changed later. */
async function openTab(tab, routes = {}, props = {}) {
  const table = { [paths.subscribers]: { topics, counts: { agendas: 2 }, subscribers: [], total: 0 } };
  for (const key of ['google', 'email', 'o365', 'ai', 'stripe', 'mail']) table[paths[key]] = saved[key];
  Object.assign(table, routes);
  serve(table);
  render(<IntegrationsPage initialTab={tab} {...props} />);
  await act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0); }); });
  return table;
}
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0); }); });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const openSection = (name) => fireEvent.click(screen.getByRole('tab', { name: new RegExp(name) }));
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');

describe('saved secrets', () => {
  const emailBody = { smtp_host: 'smtp.oakridge.example', smtp_port: 2525, smtp_username: 'mailer', sender_email: 'notices@oakridge.example', enabled: true };
  const googleBody = { project_id: 'oakridge-1', enabled: false, validate_key: true };
  const aiBody = { model: 'gemini-3.8-flash', daily_spend_limit_usd: 5, external_search_urls: ['https://library.oakridge.example/'] };
  const o365Body = { enabled: true, tenant_id: 'tenant-1', client_id: 'client-1', client_secret: '', allowed_domains: 'oakridge.example', auto_provision: true, default_role: 'read_only' };
  const stripeBody = { publishable_key: 'pk_test_1', currency: 'cad', external_payment_url: '', enabled: true, validate_key: true };
  const mailBody = {
    enabled: true, vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', from_name: 'Oakridge', from_address_line1: '1 Elm St',
    from_city: 'Oakridge', from_state: 'MN', from_zip: '55000', address_placement: 'top_first_page', color: true,
  };
  // [tab, address saved to, Save button, secret fields and the names they are sent under, body when nothing is retyped, extra fields sent with a new secret]
  const forms = [
    ['email', paths.email, 'Save Email Settings', [[/^Replace SMTP Password/, 'app_password']], emailBody],
    ['google', paths.google, 'Validate & Save', [[/^Replace Google Cloud API Key/, 'api_key']], googleBody],
    ['gemini', '/api/ai/config', 'Verify & Save', [[/^Replace Gemini API Key/, 'api_key'], [/^Meta AI API Key/, 'meta_api_key']], aiBody],
    ['o365', paths.o365, 'Save Microsoft 365 SSO', [[/^Replace Client Secret/, 'client_secret']], o365Body],
    ['payments', paths.stripe, 'Save & Validate Stripe', [[/^Replace Stripe Secret Key/, 'secret_key'], [/^Replace Webhook Signing Secret/, 'webhook_secret']], stripeBody, { validate_key: true }],
    ['print_mail', paths.mail, 'Save Print & Mail Settings', [[/^API Key/, 'api_key'], [/^Delivery Webhook Secret/, 'webhook_secret']], mailBody],
  ];
  const answerFor = { email: saved.email, google: saved.google, gemini: saved.ai, o365: saved.o365, payments: saved.stripe, print_mail: saved.mail };

  it.each(forms)('%s: saving without retyping a secret leaves it out and keeps the other settings', async (tab, path, button, secrets, body) => {
    await openTab(tab, { [`PUT ${path}`]: answerFor[tab] });
    for (const [label] of secrets) {
      expect(screen.getByLabelText(label)).toHaveValue('');
      expect(screen.getByLabelText(label)).toHaveAttribute('type', 'password');
      type(label, '   ');
    }
    press(button);
    await waitFor(() => expect(calls('PUT', path)).toHaveLength(1));
    expect(sentBody('PUT', path)).toEqual(body);
    await settle();
  });

  it.each(forms)('%s: a new secret is sent once and is not left on the page', async (tab, path, button, secrets, body, extra = {}) => {
    await openTab(tab, { [`PUT ${path}`]: answerFor[tab] });
    const typed = Object.fromEntries(secrets.map(([label, name]) => { type(label, ` new-${name} `); return [name, `new-${name}`]; }));
    press(button);
    await waitFor(() => expect(sentBody('PUT', path)).toEqual({ ...body, ...extra, ...typed }));
    for (const [label] of secrets) await waitFor(() => expect(screen.getByLabelText(label)).toHaveValue(''));
    expect(document.body.innerHTML).not.toMatch(/new-(api_key|app_password|client_secret|secret_key|webhook_secret|meta_api_key)/);
  });

  it.each(forms)('%s: a refusal is shown and nothing typed is lost', async (tab, path, button, secrets) => {
    await openTab(tab, { [`PUT ${path}`]: new Error('That was not accepted.') });
    type(secrets[0][0], 'new-secret');
    press(button);
    expect(await screen.findByRole('alert')).toHaveTextContent('That was not accepted.');
    expect(screen.getByLabelText(secrets[0][0])).toHaveValue('new-secret');
    await waitFor(() => expect(screen.getByRole('button', { name: button })).not.toHaveAttribute('aria-disabled'));
  });

  it('will not send the saved SMTP password to a different server', async () => {
    await openTab('email', { [`PUT ${paths.email}`]: saved.email });
    type(/^SMTP Host/, 'smtp.other.example');
    press('Save Email Settings');
    await settle();
    expect(writes()).toEqual([]);
    type(/^SMTP Password/, 'typed-again');
    press('Save Email Settings');
    await waitFor(() => expect(sentBody('PUT', paths.email)).toEqual({ ...emailBody, smtp_host: 'smtp.other.example', app_password: 'typed-again' }));
    await settle();
  });
});

describe('loading the settings', () => {
  it('can load a failed section again, and then allows saving', async () => {
    const routes = await openTab('o365', { [paths.o365]: new Error('Lookup failed') });
    expect(screen.getByRole('alert')).toHaveTextContent('The saved settings could not be loaded: Lookup failed They cannot be changed yet.');
    press('Save Microsoft 365 SSO');
    await settle();
    expect(writes()).toEqual([]);
    routes[paths.o365] = saved.o365;
    press('Try Again');
    await waitFor(() => expect(screen.getByLabelText('Entra Tenant ID')).toHaveValue('tenant-1'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save Microsoft 365 SSO' })).not.toHaveAttribute('aria-disabled');
  });

  it.each(['google', 'gemini', 'print_mail', 'webhooks'])('does not open %s from its address for someone the server would refuse', async (tab) => {
    await openTab(tab, {}, { user: { role: 'admin', can_manage_infra: false } });
    expect(screen.getByText(/are managed by your hosting provider/)).toBeInTheDocument();
    expect(within(screen.getByRole('tabpanel')).queryAllByRole('button')).toEqual([]);
    expect(screen.queryByRole('heading', { level: 2 })).not.toBeInTheDocument();
  });

  it('shows no email settings or actions to someone the server would refuse', async () => {
    const managed = { provider: 'gmail_smtp', managed: true, enabled: true, configured: true, has_password: true };
    await openTab('email', { [paths.email]: managed }, { user: { role: 'admin', can_manage_infra: false } });
    expect(screen.getByText('Enabled')).toBeInTheDocument();
    expect(within(screen.getByRole('tabpanel')).queryAllByRole('button')).toEqual([]);
    expect(within(screen.getByRole('tabpanel')).queryAllByRole('textbox')).toEqual([]);
  });
});

describe('outgoing email', () => {
  it('sends a test message and shows the answer', async () => {
    const tested = { ...saved.email, last_status: 'Test email sent to pat@oakridge.example.' };
    const routes = await openTab('email', { 'POST /api/integrations/email/test': { ok: true, message: tested.last_status, config: tested } });
    expect(screen.getByRole('button', { name: 'Send Test Email' })).toHaveAttribute('aria-disabled', 'true');
    type('Test Email Recipient', ' pat@oakridge.example ');
    press('Send Test Email');
    // The status first says the email is being sent, so wait for the answer.
    await waitFor(() => expect(screen.getAllByRole('status').map((s) => s.textContent)).toContain('Test email sent to pat@oakridge.example.'));
    expect(sentBody('POST', '/api/integrations/email/test')).toEqual({ to_email: 'pat@oakridge.example' });
    expect(screen.getAllByText(/Test email sent/)).toHaveLength(2);

    routes['POST /api/integrations/email/test'] = new Error('SMTP test failed.');
    press('Send Test Email');
    expect(await screen.findByRole('alert')).toHaveTextContent('SMTP test failed.');
    expect(screen.getByLabelText('Test Email Recipient')).toHaveValue('pat@oakridge.example');
  });

  it('removes the saved settings, and says why when it could not', async () => {
    const empty = { provider: 'gmail_smtp', enabled: false, configured: false, smtp_host: 'smtp.gmail.com', smtp_port: 587, smtp_username: '', sender_email: '', has_password: false, password_masked: '' };
    const routes = await openTab('email', { [`DELETE ${paths.email}`]: new Error('Try later') });
    press('Remove Email Config');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/^SMTP Host/)).toHaveValue('smtp.oakridge.example');
    routes[`DELETE ${paths.email}`] = new NotConfirmed();
    press('Remove Email Config');
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
    expect(screen.queryByText(NOT_CONFIRMED)).not.toBeInTheDocument();
    routes[`DELETE ${paths.email}`] = empty;
    press('Remove Email Config');
    expect(await screen.findByText('Not Configured')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Sender Email/)).toHaveValue('');
    expect(screen.queryByRole('button', { name: 'Remove Email Config' })).not.toBeInTheDocument();
  });

  it('says when a saved server is switched off', async () => {
    await openTab('email', { [paths.email]: { ...saved.email, enabled: false, configured: false } });
    expect(screen.getByText('Configured (Disabled)')).toBeInTheDocument();
    expect(screen.getByLabelText('Enable outgoing email notifications')).not.toBeChecked();
    expect(screen.getByText(saved.email.password_masked)).toBeInTheDocument();
  });
});

describe('Google Cloud', () => {
  const none = { provider: 'google_cloud', enabled: false, has_api_key: false, api_key_masked: '', project_id: '', validated_at: null, last_status: '' };

  it('asks for a key before saving the first time', async () => {
    await openTab('google', { [paths.google]: none });
    expect(screen.getByText('Not Linked')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Test Connection' })).toHaveAttribute('aria-disabled', 'true');
    press('Validate & Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Please enter a Google Cloud API key to link.');
    await waitFor(() => expect(screen.getByLabelText('Google Cloud API Key')).toHaveAttribute('aria-invalid', 'true'));
    expect(writes()).toEqual([]);
  });

  it('tests the saved key, or the one being typed', async () => {
    const path = '/api/integrations/google-cloud/validate';
    const routes = await openTab('google', { [`POST ${path}`]: { valid: true, message: 'Key works.', config: { ...saved.google, last_status: 'Checked today' } } });
    press('Test Connection');
    expect(await screen.findByText('Key works.')).toBeInTheDocument();
    expect(screen.getByText('Checked today')).toBeInTheDocument();
    expect(sentBody('POST', path)).toEqual({ api_key: null });

    routes[`POST ${path}`] = { valid: false, message: 'Key was refused by Google.', config: saved.google };
    type(/^Replace Google Cloud API Key/, 'typed-key');
    press('Test Connection');
    expect(await screen.findByRole('alert')).toHaveTextContent('Key was refused by Google.');
    expect(sentBody('POST', path)).toEqual({ api_key: 'typed-key' });
    expect(screen.queryByText('Key works.')).not.toBeInTheDocument();
    expect(screen.getByLabelText(/^Replace Google Cloud API Key/)).toHaveValue('typed-key');
  });

  it('unlinks the key, and keeps showing it when that failed', async () => {
    const routes = await openTab('google', { [`DELETE ${paths.google}`]: new Error('Try later') });
    press('Unlink Key');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByText('AIza••••••••9xyz')).toBeInTheDocument();
    routes[`DELETE ${paths.google}`] = none;
    type(/^Replace Google Cloud API Key/, 'typed-key');
    press('Unlink Key');
    expect(await screen.findByText('Not Linked')).toBeInTheDocument();
    expect(screen.getByLabelText('Google Cloud API Key')).toHaveValue('');
    expect(screen.queryByText('AIza••••••••9xyz')).not.toBeInTheDocument();
  });
});

describe('AI assistant settings', () => {
  it('asks for a Meta key before switching to a Meta model', async () => {
    await openTab('gemini');
    type('AI Model', 'muse-ember-1.1');
    press('Verify & Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Please enter a Meta AI API key for muse-ember-1.1.');
    await waitFor(() => expect(screen.getByLabelText(/^Meta AI API Key/)).toHaveAttribute('aria-invalid', 'true'));
    expect(writes()).toEqual([]);
  });

  it('asks for a Gemini key when none is saved', async () => {
    await openTab('gemini', { [paths.ai]: { ...saved.ai, configured: false, gemini_configured: false, source: 'none' } });
    expect(screen.getByText('Not Configured')).toBeInTheDocument();
    press('Verify & Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Please enter a Gemini API key.');
    expect(writes()).toEqual([]);
  });

  it('saves the model, spending limit and websites, and tells the rest of the app', async () => {
    const changed = vi.fn();
    window.addEventListener('dockethall:ai-config-changed', changed);
    await openTab('gemini', {
      'PUT /api/ai/config': (opts) => ({ ...JSON.parse(opts.body), configured: true, gemini_configured: true, meta_configured: false, source: 'integrations' }),
    });
    expect(screen.getByText(/Today's estimated spend/)).toHaveTextContent("Today's estimated spend: $0.2500 / $5.00 (3 calls)");
    type('AI Model', 'gemini-3.8-pro');
    type(/^Daily Spend Cap/, '0');
    press('+ Add Website');
    type('External website URL 2', ' https://parks.oakridge.example/ ');
    press('+ Add Website');
    press('Remove external URL https://library.oakridge.example/');
    press('Verify & Save');
    expect(await screen.findByText('Verified and saved (gemini-3.8-pro).')).toBeInTheDocument();
    window.removeEventListener('dockethall:ai-config-changed', changed);
    expect(sentBody('PUT', '/api/ai/config')).toEqual({ model: 'gemini-3.8-pro', daily_spend_limit_usd: 0, external_search_urls: ['https://parks.oakridge.example/'] });
    expect(screen.getByText(/Today's estimated spend/)).toHaveTextContent('(unlimited, 3 calls)');
    expect(screen.queryByLabelText('External website URL 2')).not.toBeInTheDocument();
    expect(changed).toHaveBeenCalledTimes(1);
  });

  it('asks for a spending limit instead of choosing one', async () => {
    await openTab('gemini');
    type(/^Daily Spend Cap/, '');
    press('Verify & Save');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a daily spend cap, or 0 for unlimited.');
    await waitFor(() => expect(screen.getByLabelText(/^Daily Spend Cap/)).toHaveAttribute('aria-invalid', 'true'));
    expect(writes()).toEqual([]);
  });

  it('removes the keys, and says why when it could not', async () => {
    const routes = await openTab('gemini', { 'DELETE /api/ai/config': new Error('Try later') });
    press('Remove Keys');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    routes['DELETE /api/ai/config'] = { configured: false, gemini_configured: false, meta_configured: false, model: 'gemini-3.5-flash-lite', source: 'none' };
    press('Remove Keys');
    expect(await screen.findByText('Not Configured')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove Keys' })).not.toBeInTheDocument();
  });

  it('cannot remove a key that is set on the server itself', async () => {
    await openTab('gemini', { [paths.ai]: { ...saved.ai, source: 'env' } });
    expect(screen.getByText('Environment Variable')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove Keys' })).not.toBeInTheDocument();
  });
});

describe('Microsoft 365 sign-in', () => {
  it('offers a starting role only when accounts are made automatically', async () => {
    await openTab('o365', { [`PUT ${paths.o365}`]: saved.o365 });
    expect(screen.getByText(saved.o365.redirect_uri)).toBeInTheDocument();
    const role = screen.getByLabelText('Default Role for Auto-Provisioned Users');
    expect(within(role).getAllByRole('option').map((o) => o.value)).not.toContain('admin');
    fireEvent.click(screen.getByLabelText(/^Auto-provision new accounts/));
    expect(screen.queryByLabelText('Default Role for Auto-Provisioned Users')).not.toBeInTheDocument();
    press('Save Microsoft 365 SSO');
    expect(await screen.findByText('Microsoft 365 SSO settings saved.')).toBeInTheDocument();
    expect(sentBody('PUT', paths.o365)).toMatchObject({ auto_provision: false });
  });

  it('removes the settings and shows them gone', async () => {
    const routes = await openTab('o365');
    routes[`DELETE ${paths.o365}`] = () => {
      routes[paths.o365] = { enabled: false, tenant_id: '', client_id: '', has_client_secret: false, allowed_domains: '', auto_provision: false, default_role: 'non_admin_staff', redirect_uri: '' };
      return { deleted: true };
    };
    openSection('Google Cloud');
    type(/^Google Cloud Project/, 'typed-elsewhere');
    openSection('Microsoft 365');
    press('Remove');
    expect(await screen.findByText('Microsoft 365 SSO configuration removed.')).toBeInTheDocument();
    expect(screen.getByLabelText('Entra Tenant ID')).toHaveValue('');
    expect(screen.getByText('Optional / Off')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();
    openSection('Google Cloud');
    expect(screen.getByLabelText(/^Google Cloud Project/)).toHaveValue('typed-elsewhere');
  });
});

describe('subscribers and bulletins', () => {
  const first = Array.from({ length: 30 }, (_, i) => subscriber(i + 1));

  it('says when nobody has subscribed, but not when the list failed to load', async () => {
    const routes = await openTab('subscribers', { [paths.subscribers]: new Error('Lookup failed') });
    expect(screen.getByRole('alert')).toHaveTextContent('Lookup failed');
    expect(screen.queryByText('No public subscribers yet.')).not.toBeInTheDocument();
    routes[paths.subscribers] = { topics, counts: {}, subscribers: [], total: 0 };
    press('Try Again');
    expect(await screen.findByText('No public subscribers yet.')).toBeInTheDocument();
  });

  it('pages through subscribers and loads the rest without repeats', async () => {
    const routes = await openTab('subscribers', { [paths.subscribers]: { topics, counts: { agendas: 32 }, subscribers: first, total: 32 } });
    expect(screen.getByText('Agendas: 32')).toBeInTheDocument();
    expect(screen.getByText('Public Records: 0')).toBeInTheDocument();
    expect(screen.queryByText('r26@home.example')).not.toBeInTheDocument();
    press(/Next/);
    expect(screen.getByText('r26@home.example')).toBeInTheDocument();
    const more = '/api/subscriptions?offset=30';
    routes[more] = new Error('Try later');
    press(/Next/);
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Try later', 'error'));
    routes[more] = { topics, counts: {}, subscribers: [subscriber(30), subscriber(31, { is_active: false, unsubscribed: true }), subscriber(32, { is_active: false, unsubscribed: false })], total: 32 };
    // The error is shown just before the button changes back from "Loading…".
    await screen.findByRole('button', { name: /Next/ });
    press(/Next/);
    expect(await screen.findByText('r31@home.example')).toBeInTheDocument();
    expect(screen.getAllByText('r30@home.example')).toHaveLength(1);
    expect(within(screen.getByText('r31@home.example').closest('tr')).getByText('Unsubscribed')).toBeInTheDocument();
    expect(within(screen.getByText('r32@home.example').closest('tr')).getByText('Not confirmed')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Next/ })).toHaveAttribute('aria-disabled', 'true');
  });

  it('removes a subscriber only after confirming', async () => {
    await openTab('subscribers', { [paths.subscribers]: { topics, counts: { agendas: 2 }, subscribers: [subscriber(1), subscriber(2)], total: 2 }, 'DELETE /api/subscriptions/1': { deleted: true } });
    mockConfirm.mockResolvedValueOnce(false);
    press('Remove subscriber r1@home.example from Agendas');
    await settle();
    expect(writes()).toEqual([]);
    expect(mockConfirm.mock.calls[0][0].title).toBe('Remove r1@home.example?');
    press('Remove subscriber r1@home.example from Agendas');
    await waitFor(() => expect(screen.queryByText('r1@home.example')).not.toBeInTheDocument());
    expect(screen.getByText('r2@home.example')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Subscribers & Bulletins (1)' })).toBeInTheDocument();
    expect(screen.getByText('Agendas: 1')).toBeInTheDocument();
  });

  it('sends a bulletin, and keeps it when the server refuses', async () => {
    const path = '/api/subscriptions/bulletin';
    const routes = await openTab('subscribers', { [`POST ${path}`]: new Error('Outgoing SMTP email is not configured/enabled') });
    type('Audience', 'records');
    type(/^Subject/, ' Hydrant flushing ');
    type(/^Message/, 'Monday on Elm St.');
    type(/^Optional Link/, '/#notices');
    press('Send Email Bulletin');
    expect(await screen.findByRole('alert')).toHaveTextContent('Outgoing SMTP email is not configured/enabled');
    expect(screen.getByLabelText(/^Message/)).toHaveValue('Monday on Elm St.');
    routes[`POST ${path}`] = { queued: true, recipient_count: 14 };
    press('Send Email Bulletin');
    expect(await screen.findByText('Bulletin queued for 14 subscribers.')).toBeInTheDocument();
    expect(sentBody('POST', path)).toEqual({ topic: 'records', subject: 'Hydrant flushing', body: 'Monday on Elm St.', link_path: '/#notices' });
    expect(screen.getByLabelText(/^Subject/)).toHaveValue('');
  });

  it('emails all active DocketHall users from the bulletin composer', async () => {
    const path = '/api/subscriptions/bulletin';
    await openTab('subscribers', {
      [paths.subscribers]: { topics, counts: { agendas: 2 }, subscribers: [], total: 0, user_count: 5 },
      [`POST ${path}`]: { queued: true, recipient_count: 5 },
    });
    expect(screen.getByRole('option', { name: 'All Active DocketHall Users (5)' })).toBeInTheDocument();
    type('Audience', 'users');
    type(/^Subject/, 'System Maintenance');
    type(/^Message/, 'Brief downtime tonight.');
    press('Send Email Bulletin');
    expect(await screen.findByText('Bulletin queued for 5 users.')).toBeInTheDocument();
    expect(sentBody('POST', path)).toEqual({ topic: 'users', subject: 'System Maintenance', body: 'Brief downtime tonight.', link_path: '' });
  });

  it('previews and imports subscribers from a Mailchimp CSV', async () => {
    const path = '/api/subscriptions/import-csv';
    const routes = await openTab('subscribers', {
      [`POST ${path}`]: { dry_run: true, topic: 'agendas', valid: 3, new: 2, already_subscribed: 1, skipped_status: 1, invalid: 0 },
    });
    const file = new File(['Email Address,Status\na@example.com,subscribed\n'], 'audience.csv', { type: 'text/csv' });
    fireEvent.change(screen.getByLabelText('Mailchimp Export CSV'), { target: { files: [file] } });
    press('Preview CSV Import');
    expect(await screen.findByText('Preview ready: 2 new subscribers would be added.')).toBeInTheDocument();
    routes[`POST ${path}`] = { dry_run: false, topic: 'agendas', valid: 3, new: 2, already_subscribed: 1, skipped_status: 1, invalid: 0 };
    press('Import Subscribers');
    expect(await screen.findByText('Imported 2 new subscribers (1 already subscribed).')).toBeInTheDocument();
  });
});

describe('Print & Mail', () => {
  it('is removed, and keeps its settings when that failed', async () => {
    const routes = await openTab('print_mail', { [`DELETE ${paths.mail}`]: new Error('Try later') });
    press('Remove');
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText(/^Return Street Address/)).toHaveValue('1 Elm St');
    routes[`DELETE ${paths.mail}`] = { enabled: false, vendor: 'lob', api_url: 'https://api.lob.com/v1/letters', has_api_key: false, has_webhook_secret: false };
    press('Remove');
    expect(await screen.findByText('Not Enabled')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Return Street Address/)).toHaveValue('');
  });
});

describe('a Stripe key that Stripe has not accepted', () => {
  it.each([
    [{}, 'Enabled', null],
    [{ validated_at: null }, 'Key Not Confirmed', /has not confirmed this secret key/],
    [{ validated_at: null, last_status: 'Stripe rejected the secret key' }, 'Key Not Confirmed', /residents are not offered card payment/],
    [{ enabled: false, validated_at: null }, 'Not Configured', null],
  ])('%j is shown as %s', async (over, badge, warning) => {
    await openTab('payments', { [paths.stripe]: { ...saved.stripe, ...over } });
    expect(screen.getByText(badge, { selector: '.badge' })).toBeInTheDocument();
    if (warning) expect(screen.getByRole('alert')).toHaveTextContent(warning);
    else expect(screen.queryByRole('alert')).toBeNull();
  });
});
