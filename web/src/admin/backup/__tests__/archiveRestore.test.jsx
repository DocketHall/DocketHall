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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import BackupRestorePage from '../BackupRestorePage.jsx';
import { DEFAULT_POLICY } from '../policy.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';

vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));

let answers;

beforeEach(() => {
  answers = {};
  vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => new Response(JSON.stringify(answers[url] || {}), {
    headers: { 'Content-Type': 'application/json' },
  }));
});

afterEach(() => vi.restoreAllMocks());

const show = (tab) => render(<><ConfirmDialogHost /><BackupRestorePage reminderDays={0} onRefreshBackupBanner={vi.fn()} onRestored={vi.fn()} /></>, { at: `/app/preferences-backup/${tab || ''}` });

it('sends the chosen archive as a request the server accepts from this site', async () => {
  answers['/api/backup/import'] = { row_counts: { agendas: 2, users: 1 }, restored_files: 4 };
  show('manual');
  const file = new File(['x'], 'backup.zip');
  const input = screen.getByLabelText(/Restore from Archive/);
  fireEvent.change(input, { target: { files: [file] } });
  fireEvent.change(screen.getByLabelText('Archive Password (if encrypted)'), { target: { value: 'kept somewhere safe' } });
  fireEvent.submit(input.closest('form'));
  expect(await screen.findByText('Restored 3 database rows and 4 files.')).toBeInTheDocument();
  const [, sent] = globalThis.fetch.mock.calls.find(([url]) => url === '/api/backup/import');
  expect(sent.method).toBe('POST');
  expect(sent.body.get('file').name).toBe('backup.zip');
  expect(sent.body.get('archive_password')).toBe('kept somewhere safe');
  expect(new Headers(sent.headers).get('X-Requested-With')).toBeTruthy();
});

it('keeps the password that was typed when a restore is refused', async () => {
  show('manual');
  globalThis.fetch.mockImplementation(async () => new Response(JSON.stringify({ detail: 'Wrong archive password' }), { status: 400, headers: { 'Content-Type': 'application/json' } }));
  const input = screen.getByLabelText(/Restore from Archive/);
  const password = screen.getByLabelText('Archive Password (if encrypted)');
  fireEvent.change(input, { target: { files: [new File(['x'], 'backup.zip')] } });
  fireEvent.change(password, { target: { value: 'nearly right' } });
  fireEvent.submit(input.closest('form'));
  expect(await screen.findByText('Wrong archive password')).toBeInTheDocument();
  expect(password).toHaveValue('nearly right');
  expect(screen.queryByText('Restoring archive…')).not.toBeInTheDocument();
});

it('lists what a restored archive was made without', async () => {
  answers['/api/backup/import'] = { row_counts: {}, restored_files: 0, warnings: ['Missing storage object records/gone.pdf: not found'] };
  show('manual');
  const input = screen.getByLabelText(/Restore from Archive/);
  fireEvent.change(input, { target: { files: [new File(['x'], 'backup.zip')] } });
  fireEvent.submit(input.closest('form'));
  expect(await screen.findByText('Missing storage object records/gone.pdf: not found')).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('made without some stored files');
});

it('lists what has to be set up again after a restore', async () => {
  answers['/api/backup/import'] = { row_counts: {}, restored_files: 0, must_reenter: ['Stripe secret key', 'Two-factor sign-in for pat'] };
  show('manual');
  const input = screen.getByLabelText(/Restore from Archive/);
  fireEvent.change(input, { target: { files: [new File(['x'], 'backup.zip')] } });
  fireEvent.submit(input.closest('form'));
  expect(await screen.findByText('Two-factor sign-in for pat')).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('Set these up again.');
});

it.each([
  ['/app/integrations', 1], ['javascript:alert(1)', 0], ['//evil.example/x', 0],
])('links the launch checklist to %s only if it is safe', async (route, links) => {
  answers['/api/backup/readiness'] = { checks: [{ id: 'smtp', label: 'Email configured', done: false, route }] };
  show('onboarding');
  await waitFor(() => expect(screen.getByText('Email configured')).toBeInTheDocument());
  expect(screen.queryAllByRole('link', { name: 'Configure Email configured' })).toHaveLength(links);
});

it('says that offsite backups are readable until they are encrypted, and sends the password once', async () => {
  answers['/api/backup/policy'] = { policy: { ...DEFAULT_POLICY, encrypt_archives: false }, snapshots: [] };
  show('offsite');
  expect(await screen.findByText(/anyone who can read the bucket can read the backups/)).toBeInTheDocument();
  const puts = () => globalThis.fetch.mock.calls.filter(([, init]) => init?.method === 'PUT').map(([, init]) => JSON.parse(init.body));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Save Offsite Policy' })).toBeEnabled());

  fireEvent.click(screen.getByLabelText('Encrypt Offsite Backups'));
  expect(screen.queryByText(/anyone who can read the bucket/)).toBeNull();
  const password = screen.getByLabelText(/^Archive Password/);
  expect(password).toBeRequired();
  fireEvent.change(password, { target: { value: 'kept somewhere safe' } });
  fireEvent.change(screen.getByLabelText(/^Confirm Archive Password/), { target: { value: 'kept somewhere safe' } });
  answers['/api/backup/policy'] = { policy: { ...DEFAULT_POLICY, encrypt_archives: true, has_archive_password: true } };
  fireEvent.submit(password.closest('form'));
  await waitFor(() => expect(puts()).toEqual([{ encrypt_archives: true, archive_password: 'kept somewhere safe' }]));
  await waitFor(() => expect(password).toHaveValue(''));
  await waitFor(() => expect(password).not.toBeRequired());
});
