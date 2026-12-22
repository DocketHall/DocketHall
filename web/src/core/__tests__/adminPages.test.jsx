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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const mocks = vi.hoisted(() => ({ api: vi.fn(), confirm: vi.fn(), toast: vi.fn() }));
vi.mock('../api.js', async (original) => ({ ...(await original()), api: mocks.api }));
vi.mock('../ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: mocks.confirm }));
vi.mock('../toast.jsx', () => ({ useToast: () => mocks.toast }));

import AuditLogPage from '../AuditLogPage.jsx';
import BackupRestorePage from '../BackupRestorePage.jsx';
import GeneralPrefsPage from '../GeneralPrefsPage.jsx';
import IntegrationsPage from '../IntegrationsPage.jsx';
import ModuleNotificationsCard from '../ModuleNotificationsCard.jsx';
import ModulesPage from '../ModulesPage.jsx';
import SlaEscalationPage from '../SlaEscalationPage.jsx';
import StorageFilesPanel from '../StorageFilesPanel.jsx';
import UsersPage from '../UsersPage.jsx';
import { aiHistoryPayload } from '../aiHistory.js';

/** Answer requests from `routes`, keyed "METHOD path" or "path" for GET. An Error value rejects. */
function serve(routes) {
  mocks.api.mockImplementation(async (path, opts) => {
    const method = opts?.method || 'GET';
    const key = method === 'GET' ? path : `${method} ${path}`;
    const answer = typeof routes[key] === 'function' ? routes[key](opts) : routes[key];
    if (answer instanceof Error) throw answer;
    return answer ?? {};
  });
}
const calls = (method, path) => mocks.api.mock.calls.filter(([p, o]) => p === path && (o?.method || 'GET') === method);
const sentBody = (method, path) => JSON.parse(calls(method, path).at(-1)[1].body);

beforeEach(() => {
  mocks.api.mockReset();
  mocks.confirm.mockReset().mockResolvedValue(true);
  mocks.toast.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('UsersPage', () => {
  const me = { id: 1, username: 'admin', role: 'admin' };
  const people = [
    { id: 1, username: 'admin', email: 'a@x.gov', role: 'admin', is_active: true, permissions: [], totp_enabled: false },
    { id: 2, username: 'clerk', email: 'c@x.gov', role: 'non_admin_staff', is_active: true, permissions: [], totp_enabled: false },
  ];

  it('asks before resetting a password and reports a failure', async () => {
    serve({ '/api/users': people, 'POST /api/users/2/reset-password': new Error('Not allowed') });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    const reset = async () => {
      fireEvent.click(await screen.findByRole('button', { name: 'Actions for clerk' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Reset Password' }));
    };
    mocks.confirm.mockResolvedValueOnce(false);
    await reset();
    await waitFor(() => expect(mocks.confirm).toHaveBeenCalledTimes(1));
    expect(calls('POST', '/api/users/2/reset-password')).toHaveLength(0);
    await reset();
    await waitFor(() => expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('Not allowed'), 'error'));
  });

  it('shows a failed load with a way to retry', async () => {
    serve({ '/api/users': new Error('Server unavailable') });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    expect(await screen.findByText(/Server unavailable/)).toBeInTheDocument();
    serve({ '/api/users': people });
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('button', { name: 'Actions for clerk' })).toBeInTheDocument();
  });

  it('lets an administrator turn on two-factor sign-in', async () => {
    serve({ '/api/users': people, 'POST /api/auth/totp/setup': { secret: 'ABC234', qr_svg: '<svg/>' } });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    fireEvent.click(screen.getByRole('tab', { name: /Two-Factor/ }));
    const start = screen.getByRole('button', { name: /Set Up Two-Factor/ });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    expect(await screen.findByText('ABC234')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'pw' } });
    fireEvent.change(screen.getByLabelText(/^6-digit code/), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: /Turn On/ }));
    await waitFor(() => expect(calls('POST', '/api/auth/totp/enable')).toHaveLength(1));
    expect(sentBody('POST', '/api/auth/totp/enable')).toEqual({ password: 'pw', code: '123456' });
  });
});

describe('GeneralPrefsPage', () => {
  it('sends only the changed setting', async () => {
    serve({ '/api/branding': { city_title: 'Millbrook', city_timezone: '', footer_text: 'Keep me' }, 'PUT /api/branding': { city_title: 'Newtown' } });
    render(<GeneralPrefsPage />);
    const title = await screen.findByDisplayValue('Millbrook');
    fireEvent.change(title, { target: { value: 'Newtown' } });
    fireEvent.submit(title.closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/branding')).toHaveLength(1));
    expect(sentBody('PUT', '/api/branding')).toEqual({ city_title: 'Newtown' });
  });

  it('cannot be saved when the current settings did not load', async () => {
    serve({ '/api/branding': new Error('Offline') });
    render(<GeneralPrefsPage />);
    expect(await screen.findByText(/Offline/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Save/ })).toHaveAttribute('aria-disabled', 'true');
  });
});

describe('BackupRestorePage', () => {
  const policy = {
    enabled: false, target_type: 'local_s3', schedule_frequency: 'daily', retain_backups_count: 14, s3_secure: true,
    retention_enabled: false, retention_complaints_years: 7, retention_foia_years: 5, retention_audit_years: 3,
    last_backup_warning: 'The archive is over the limit for a restore.',
  };

  it('each policy form sends only its own changes', async () => {
    serve({ '/api/backup/policy': { policy, snapshots: [] } });
    render(<BackupRestorePage reminderDays={0} />);
    expect(await screen.findByText(/over the limit for a restore/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /Retention/ }));
    const box = (await screen.findAllByRole('checkbox'))[0];
    fireEvent.click(box);
    fireEvent.submit(box.closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/backup/policy')).toHaveLength(1));
    expect(sentBody('PUT', '/api/backup/policy')).toEqual({ retention_enabled: true });
  });

  it('blocks saving a policy that could not be loaded', async () => {
    serve({ '/api/backup/policy': new Error('Timed out') });
    render(<BackupRestorePage reminderDays={0} />);
    expect(await screen.findByText(/Timed out/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /Retention/ }));
    expect(screen.getByRole('button', { name: /Save/ })).toHaveAttribute('aria-disabled', 'true');
  });

  it('shows only what an administrator without infrastructure access can use', async () => {
    serve({});
    render(<BackupRestorePage reminderDays={0} user={{ role: 'admin', can_manage_infra: false }} />);
    expect(screen.getAllByRole('tab')).toHaveLength(2);
    expect(document.querySelector('#backup-restore-form')).toBeNull();
    expect(calls('GET', '/api/backup/policy')).toHaveLength(0);
  });

  it('says that a restore replaces everything', async () => {
    serve({ '/api/backup/policy': { policy, snapshots: [] } });
    mocks.confirm.mockResolvedValue(false);
    const { container } = render(<BackupRestorePage reminderDays={0} />);
    const form = container.querySelector('#backup-restore-form');
    fireEvent.change(form.querySelector('input[type=file]'), { target: { files: [new File(['x'], 'b.zip')] } });
    fireEvent.submit(form);
    await waitFor(() => expect(mocks.confirm).toHaveBeenCalled());
    expect(mocks.confirm.mock.calls[0][0].message).toMatch(/every module.*user accounts.*uploaded files/s);
  });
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
    mocks.confirm.mockResolvedValue(false);
    render(<IntegrationsPage initialTab="o365" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Remove' }));
    await waitFor(() => expect(mocks.confirm).toHaveBeenCalled());
    expect(calls('DELETE', '/api/integrations/o365')).toHaveLength(0);
  });

  it('confirms and reports a failed subscriber removal', async () => {
    serve({ ...base, 'DELETE /api/subscriptions/9': new Error('Try later') });
    render(<IntegrationsPage initialTab="subscribers" />);
    fireEvent.click(await screen.findByRole('button', { name: /Remove subscriber r@x.org/ }));
    await waitFor(() => expect(mocks.toast).toHaveBeenCalledWith('Try later', 'error'));
    expect(mocks.confirm).toHaveBeenCalledTimes(1);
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

describe('ModulesPage', () => {
  const mods = (a, b) => [{
    id: 'permits', name: 'Permits', description: '', category: 'Core', enabled: true,
    features: [{ key: 'a', label: 'Online payments', enabled: a }, { key: 'b', label: 'Inspections', enabled: b }],
  }];

  it('keeps both of two feature toggles whose answers arrive out of order', async () => {
    const pending = [];
    serve({
      '/api/modules/admin': mods(true, true),
      'PATCH /api/modules/admin/permits': () => new Promise((resolve) => { pending.push(resolve); }),
    });
    render(<ModulesPage />);
    fireEvent.click(await screen.findByRole('button', { name: /Configure Permits/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Online payments/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Inspections/ }));
    await waitFor(() => expect(pending).toHaveLength(2));
    pending[1](mods(false, false));
    pending[0](mods(false, true));
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Online payments/ })).toBeEnabled());
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Inspections/ })).toBeEnabled());
    expect(screen.getByRole('checkbox', { name: /Online payments/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Inspections/ })).not.toBeChecked();
  });

  it('asks before turning a module off', async () => {
    serve({ '/api/modules/admin': mods(true, true) });
    mocks.confirm.mockResolvedValue(false);
    render(<ModulesPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Disable Permits' }));
    await waitFor(() => expect(mocks.confirm).toHaveBeenCalled());
    expect(calls('PATCH', '/api/modules/admin/permits')).toHaveLength(0);
  });
});

describe('ModuleNotificationsCard', () => {
  const events = [{ key: 'permits_new', label: 'New permit' }];

  it('does not offer Save when the settings did not load', async () => {
    serve({ '/api/integrations/notifications/permits': new Error('Down') });
    render(<ModuleNotificationsCard moduleId="permits" title="Alerts" events={events} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Down');
    expect(screen.queryByRole('button', { name: /Save/ })).not.toBeInTheDocument();
  });
});

describe('AuditLogPage', () => {
  it('loads older events and shows a failed load', async () => {
    const ev = (id) => ({ id, action: `act.${id}`, actor_username: 'admin', summary: `Event ${id}`, target_type: '', target_id: '' });
    serve({
      '/api/audit': { items: [ev(9), ev(8)], target_types: [], has_more: true },
      '/api/audit?before_id=8': { items: [ev(7)], target_types: [], has_more: false },
    });
    const { unmount } = render(<AuditLogPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Load older events' }));
    expect(await screen.findByText(/Event 7/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Load older events' })).not.toBeInTheDocument();
    unmount();
    serve({ '/api/audit': new Error('No connection') });
    render(<AuditLogPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('No connection');
    expect(screen.queryByText(/No audit events/)).not.toBeInTheDocument();
  });
});

describe('SlaEscalationPage', () => {
  it('says so when a digest had alerts but no recipients', async () => {
    serve({
      '/api/sla/rules': [], '/api/sla/alerts': { summary: { total: 1, overdue: 1, warning: 0, by_rule: {} }, alerts: [] },
      'POST /api/sla/run-digest': { sent: false, recipient_count: 0, overdue_count: 1, warning_count: 0 },
    });
    render(<SlaEscalationPage />);
    const btn = await screen.findByRole('button', { name: /Digest/i });
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    await waitFor(() => expect(mocks.toast).toHaveBeenCalledWith(expect.stringMatching(/No email was sent/), 'error'));
  });
});

describe('StorageFilesPanel', () => {
  it('does not offer a purge window the server refuses', async () => {
    serve({ '/api/backup/storage': { summary: {}, items: [] } });
    const { container } = render(<StorageFilesPanel />);
    await waitFor(() => expect(container.querySelector('option')).toBeTruthy());
    expect(within(container).queryByRole('option', { name: /0h/ })).not.toBeInTheDocument();
  });
});

describe('assistant history', () => {
  it('stays within what the server accepts', () => {
    const long = Array.from({ length: 30 }, (_, i) => ({ role: i % 2 ? 'assistant' : 'user', text: `${i} ${'x'.repeat(3000)}` }));
    const out = aiHistoryPayload([...long, { role: 'assistant', text: '' }, { role: 'assistant', text: 'failed', isError: true }]);
    expect(out).toHaveLength(20);
    expect(out.every((m) => m.text.length <= 2000)).toBe(true);
    expect(out.at(-1)).toMatchObject({ role: 'model', text: expect.stringMatching(/^29 /) });
  });
});
