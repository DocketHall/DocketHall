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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import BackupRestorePage from '../BackupRestorePage.jsx';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
const mockDownloadOffsiteSnapshot = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  downloadBackupArchive: vi.fn(),
  downloadOffsiteSnapshot: (...args) => mockDownloadOffsiteSnapshot(...args),
}));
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

describe('policies and restore', () => {
  const policy = {
    enabled: false, target_type: 'local_s3', schedule_frequency: 'daily', retain_backups_count: 14, s3_secure: true,
    retention_enabled: false, retention_complaints_years: 7, retention_foia_years: 5, retention_audit_years: 3,
    last_backup_warning: 'The archive is over the limit for a restore.',
  };

  it('asks browsers not to fill a saved password into the restore form', async () => {
    serve({ '/api/backup/policy': { policy, snapshots: [] } });
    render(<BackupRestorePage reminderDays={30} />);
    expect(await screen.findByLabelText(/^Archive Password/)).toHaveAttribute('autocomplete', 'new-password');
  });

  it('has nothing unsaved until something is changed', async () => {
    serve({ '/api/backup/policy': { policy, snapshots: [] } });
    render(<BackupRestorePage reminderDays={30} />);
    await screen.findByText(/over the limit for a restore/);
    fireEvent.click(screen.getByRole('tab', { name: /Retention/ }));
    const box = (await screen.findAllByRole('checkbox'))[0];
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.click(box);
    expect(hasUnsavedChanges()).toBe(true);
    expect(hasUnsavedChanges('/app/preferences-backup')).toBe(false);
  });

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

  it('saves an archive password only when it is typed the same way twice', async () => {
    serve({ '/api/backup/policy': { policy: { ...policy, encrypt_archives: false }, snapshots: [] } });
    render(<BackupRestorePage reminderDays={0} />);
    expect(await screen.findByText(/over the limit for a restore/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /Offsite/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Encrypt Offsite Backups' }));
    const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
    type(/^Archive Password \(at least/, 'correct horse battery');
    type('Confirm Archive Password (required)', 'correct horse batery');
    const save = () => fireEvent.submit(screen.getByLabelText(/^Confirm Archive Password/).closest('form'));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Save Offsite Policy' })).not.toHaveAttribute('aria-disabled'));
    save();
    expect(await screen.findByText(/do not match/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Confirm Archive Password/)).toHaveAttribute('aria-invalid', 'true');
    expect(calls('PUT', '/api/backup/policy')).toHaveLength(0);

    type('Confirm Archive Password (required)', 'correct horse battery');
    save();
    await waitFor(() => expect(calls('PUT', '/api/backup/policy')).toHaveLength(1));
    expect(sentBody('PUT', '/api/backup/policy')).toMatchObject({ encrypt_archives: true, archive_password: 'correct horse battery' });
    expect(sentBody('PUT', '/api/backup/policy')).not.toHaveProperty('archive_password_confirm');
  });

  it('saves the reminder, and keeps what was typed when that is refused', async () => {
    const routes = { '/api/backup/status': { reminder_days: 7 }, 'PUT /api/backup/settings': new Error('Try later') };
    serve(routes);
    render(<BackupRestorePage />);
    const days = await screen.findByLabelText(/^Backup Reminder Interval/);
    await waitFor(() => expect(days).toHaveValue(7));
    fireEvent.change(days, { target: { value: '30' } });
    fireEvent.submit(days.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(days).toHaveValue(30);
    expect(hasUnsavedChanges()).toBe(true);
    routes['PUT /api/backup/settings'] = {};
    routes['/api/backup/status'] = { reminder_days: 30 };
    fireEvent.submit(days.closest('form'));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Backup reminder set to every 30 days', 'ok'));
    expect(sentBody('PUT', '/api/backup/settings')).toEqual({ reminder_days: 30 });
    expect(hasUnsavedChanges()).toBe(false);
  });

  it('keeps retention settings that were refused, also while another tab is shown', async () => {
    serve({ '/api/backup/policy': { policy, snapshots: [] }, 'PUT /api/backup/policy': new Error('Try later') });
    render(<BackupRestorePage />);
    fireEvent.click(screen.getByRole('tab', { name: /Retention/ }));
    const years = screen.getByLabelText('Audit Log Entries (Years)');
    await waitFor(() => expect(years).toHaveValue(3));
    fireEvent.change(years, { target: { value: '10' } });
    fireEvent.submit(years.closest('form'));
    await waitFor(() => expect(sentBody('PUT', '/api/backup/policy')).toEqual({ retention_audit_years: 10 }));
    expect(await screen.findByText('Try later')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: /Offsite/ }));
    fireEvent.click(screen.getByRole('tab', { name: /Retention/ }));
    expect(screen.getByLabelText('Audit Log Entries (Years)')).toHaveValue(10);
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
    render(<BackupRestorePage reminderDays={0} user={{ permissions: ['*'], can_manage_infra: false }} />);
    expect(screen.getAllByRole('tab')).toHaveLength(2);
    expect(document.querySelector('#backup-restore-form')).toBeNull();
    expect(calls('GET', '/api/backup/policy')).toHaveLength(0);
  });

});

describe('launch checklist and offsite snapshots', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
    mockDownloadOffsiteSnapshot.mockReset();
  });

  it('loads City Launch Readiness Checklist cleanly on Launch & Demo Setup tab', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/backup/readiness') {
        return {
          checks: [
            { id: 'admin_pw', label: 'Admin password changed', done: true, route: '/app/my-account' },
            { id: 'smtp', label: 'Email configured', done: true, route: '/app/integrations' },
            { id: 'backup', label: 'Backups scheduled', done: false, problem: 'The last offsite backup failed.', route: '/app/preferences-backup/offsite' },
          ],
        };
      }
      if (path === '/api/backup/policy') {
        return { policy: { enabled: false, s3_prefix: 'backups/' }, snapshots: [] };
      }
      return {};
    });

    render(<BackupRestorePage reminderDays={0} onRefreshBackupBanner={vi.fn()} onRestored={vi.fn()} />);
    expect(screen.getByRole('heading', { name: 'Backup & Restore' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: 'Launch & Demo Setup' }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'City Launch Readiness Checklist' })).toBeInTheDocument();
      expect(screen.getByText('Admin password changed')).toBeInTheDocument();
    });
    expect(screen.getByText('Failing')).toBeInTheDocument();
    expect(screen.getByText('The last offsite backup failed.', { exact: false })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Fix Backups scheduled' })).toHaveAttribute('href', '/app/preferences-backup/offsite');
    expect(screen.queryByText('Loading readiness checks…')).not.toBeInTheDocument();
  });

  it.each([['*', 1], ['settings.manage', 0]])('offers the sample data to someone with %s only if they may load it', (permission, buttons) => {
    serve({});
    render(<BackupRestorePage reminderDays={0} user={{ permissions: [permission], can_manage_infra: false }} />);
    fireEvent.click(screen.getByRole('tab', { name: 'Launch & Demo Setup' }));
    expect(screen.queryAllByRole('button', { name: 'Load Sample City Data' })).toHaveLength(buttons);
  });

  it('shows error feedback if readiness endpoint fails', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/backup/readiness') throw new Error('Database timeout');
      return {};
    });

    render(<BackupRestorePage reminderDays={0} onRefreshBackupBanner={vi.fn()} onRestored={vi.fn()} />);
    fireEvent.click(screen.getByRole('tab', { name: 'Launch & Demo Setup' }));

    await waitFor(() => {
      expect(screen.getByText(/Database timeout/i)).toBeInTheDocument();
    });
  });

  it('renders a Download button for each offsite snapshot', async () => {
    mockDownloadOffsiteSnapshot.mockResolvedValueOnce();
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/backup/policy') {
        return {
          policy: { enabled: true, s3_prefix: 'backups/' },
          snapshots: [
            {
              object_key: 'backups/default/dockethall_backup_20261120_215018.zip',
              size_bytes: 2048,
              last_modified: '2026-11-20T21:50:18+00:00',
            },
          ],
        };
      }
      return {};
    });

    render(<BackupRestorePage reminderDays={0} onRefreshBackupBanner={vi.fn()} onRestored={vi.fn()} />);
    fireEvent.click(screen.getByRole('tab', { name: 'Scheduled Offsite (S3)' }));

    await waitFor(() => {
      expect(screen.getByText('backups/default/dockethall_backup_20261120_215018.zip')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Download snapshot backups/default/dockethall_backup_20261120_215018.zip' }));
    await waitFor(() => {
      expect(mockDownloadOffsiteSnapshot).toHaveBeenCalledWith(
        'backups/default/dockethall_backup_20261120_215018.zip',
        mockToast,
      );
    });
  });
});
