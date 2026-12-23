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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import BackupRestorePage from '../BackupRestorePage.jsx';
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

const show = (tab) => render(<><ConfirmDialogHost /><BackupRestorePage reminderDays={0} initialTab={tab} onRefreshBackupBanner={vi.fn()} onRestored={vi.fn()} /></>);

it('sends the chosen archive as a request the server accepts from this site', async () => {
  answers['/api/backup/import'] = { row_counts: { agendas: 2, users: 1 }, restored_files: 4 };
  show('manual');
  const file = new File(['x'], 'backup.zip');
  const input = screen.getByLabelText(/Restore from Archive/);
  fireEvent.change(input, { target: { files: [file] } });
  fireEvent.submit(input.closest('form'));
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Replace everything' }));
  expect(await screen.findByText('Restored 3 database rows and 4 files.')).toBeInTheDocument();
  const [, sent] = globalThis.fetch.mock.calls.find(([url]) => url === '/api/backup/import');
  expect(sent.method).toBe('POST');
  expect(sent.body.get('file').name).toBe('backup.zip');
  expect(new Headers(sent.headers).get('X-Requested-With')).toBeTruthy();
});

it.each([
  ['/app/integrations', 1], ['javascript:alert(1)', 0], ['//evil.example/x', 0],
])('links the launch checklist to %s only if it is safe', async (route, links) => {
  answers['/api/backup/readiness'] = { checks: [{ id: 'smtp', label: 'Email configured', done: false, route }] };
  show('onboarding');
  await waitFor(() => expect(screen.getByText('Email configured')).toBeInTheDocument());
  expect(screen.queryAllByRole('link', { name: 'Configure Email configured' })).toHaveLength(links);
});
