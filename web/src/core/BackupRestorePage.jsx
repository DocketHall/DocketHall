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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { confirmAction } from './ConfirmDialog.jsx';
import DataTable from './DataTable.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import { api, downloadBackupArchive, downloadOffsiteSnapshot, formatDate } from './api.js';
import { safeHttpUrl } from './safeUrl.js';
import StorageFilesPanel from './StorageFilesPanel.jsx';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { usePageTitle } from './pageTitle.js';

const BACKUP_TABS = ['manual', 'offsite', 'retention', 'storage', 'onboarding'];
const BACKUP_TABS_ADMIN_ONLY = ['manual', 'onboarding'];
const BACKUP_TABS_STAFF = ['onboarding'];

const OFFSITE_FIELDS = [
  'enabled', 'schedule_frequency', 'target_type', 's3_endpoint', 's3_bucket', 's3_prefix', 's3_access_key',
  's3_secret_key', 's3_secure', 'retain_backups_count',
];
const RETENTION_FIELDS = ['retention_enabled', 'retention_complaints_years', 'retention_foia_years', 'retention_audit_years'];
const NUMBER_FIELDS = new Set([
  'retain_backups_count', 'retention_complaints_years', 'retention_foia_years', 'retention_audit_years',
]);

/**
 * @typedef {{ [key: string]: any, last_offsite_error?: string, last_offsite_error_at?: string,
 *   last_backup_warning?: string }} BackupPolicy
 */

export default function BackupRestorePage({ reminderDays, onRefreshBackupBanner, onRestored, user = null, initialTab = '' }) {
  // Archives, policies and storage need infrastructure access; the reminder needs an administrator.
  const isManagedLocked = user?.can_manage_infra === false;
  const isAdmin = !user || user.role === 'admin';
  let tabs = BACKUP_TABS;
  if (isManagedLocked) tabs = isAdmin ? BACKUP_TABS_ADMIN_ONLY : BACKUP_TABS_STAFF;
  const [tab, setTab] = useUrlTab('preferences-backup', tabs, tabs[0], initialTab);
  usePageTitle({ onboarding: 'Onboarding', manual: 'Manual Backup', offsite: 'Offsite Backups', retention: 'Retention', storage: 'Storage' }[tab]);
  const [days, setDays] = useState(String(reminderDays ?? 0));
  const [msg, setMsg] = useState('');
  // One per form: { reminder, restore, offsite, retention }
  const [formErrors, setFormErrors] = useState(/** @type {Record<string, any>} */ ({}));
  const setFormError = (form, error) => setFormErrors((prev) => ({ ...prev, [form]: error }));
  const [policy, setPolicy] = useState(/** @type {BackupPolicy} */ ({
    enabled: false,
    schedule_frequency: 'daily',
    target_type: 'local_s3',
    s3_endpoint: '',
    s3_bucket: '',
    s3_prefix: 'backups/',
    s3_access_key: '',
    s3_secret_key: '',
    s3_secure: true,
    retain_backups_count: 30,
    retention_enabled: false,
    retention_complaints_years: 0,
    retention_foia_years: 0,
    retention_audit_years: 0,
    has_s3_secret: false,
    last_offsite_backup_at: null,
    last_retention_run_at: null,
  }));
  // What the server has. Only fields that differ from it are sent, so the two forms cannot undo each other.
  const [savedPolicy, setSavedPolicy] = useState(null);
  const [policyError, setPolicyError] = useState('');
  const [snapshots, setSnapshots] = useState([]);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [runningOffsite, setRunningOffsite] = useState(false);
  const [offsiteError, setOffsiteError] = useState('');
  const [downloadingKey, setDownloadingKey] = useState('');
  const [runningRetention, setRunningRetention] = useState(false);
  const [readiness, setReadiness] = useState(null);
  const [readinessErr, setReadinessErr] = useState('');
  const [seedingDemo, setSeedingDemo] = useState(false);
  const fileRef = useRef(null);
  const showToast = useToast();

  const loadReadiness = useCallback(async () => {
    setReadinessErr('');
    try {
      const d = await api('/api/backup/readiness');
      setReadiness(d);
    } catch (err) {
      setReadinessErr(err.message || 'Unable to load readiness checks');
    }
  }, []);

  useEffect(() => { loadReadiness(); }, [loadReadiness]);

  useEffect(() => {
    setDays(String(reminderDays ?? 0));
  }, [reminderDays]);

  const loadPolicy = useCallback(async () => {
    if (isManagedLocked) return;
    try {
      const d = await api('/api/backup/policy');
      const loaded = { ...(d?.policy || {}), s3_secret_key: '' };
      setPolicy((prev) => ({ ...prev, ...loaded }));
      setSavedPolicy(loaded);
      setSnapshots(d?.snapshots || []);
      setPolicyError('');
    } catch (err) {
      setPolicyError(err.message || 'Request failed.');
    }
  }, [isManagedLocked]);

  useEffect(() => { loadPolicy(); }, [loadPolicy]);

  const handleReminderSave = async (e) => {
    e.preventDefault();
    const num = Number(days || 0);
    setFormError('reminder', null);
    try {
      await api('/api/backup/settings', {
        method: 'PUT',
        body: JSON.stringify({ reminder_days: num }),
      });
      await onRefreshBackupBanner?.();
      showToast(num > 0 ? `Backup reminder set to every ${num} day(s)` : 'Backup reminder disabled', 'ok');
    } catch (err) {
      setFormError('reminder', err);
    }
  };

  const handleRestore = async (e) => {
    e.preventDefault();
    const file = fileRef.current?.files?.[0];
    if (!file) return;
    if (!(await confirmAction({
      title: 'Replace everything with this archive?',
      message: 'All current data in every module is replaced: agendas, permits, complaints, records, billing, pages, settings, user accounts, and uploaded files. Anything added since the archive was made is lost, and everyone is signed out. Download a backup first if you may need the current data.',
      confirmLabel: 'Replace everything',
      danger: true,
    }))) return;
    setFormError('restore', null);
    setMsg('Restoring archive…');
    try {
      const fd = new FormData();
      fd.append('file', file);
      const data = await api('/api/backup/import', {
        method: 'POST',
        body: fd,
      });
      if (fileRef.current) fileRef.current.value = '';
      const totalRows = Object.values(data.row_counts || {}).reduce((a, b) => a + b, 0);
      setMsg(`Restored ${totalRows} database rows and ${data.restored_files || 0} files.`);
      showToast('Archive restored', 'ok');
      await onRestored?.();
    } catch (err) {
      setMsg('');
      setFormError('restore', err);
    }
  };

  async function savePolicy(e, fields) {
    e.preventDefault();
    const payload = {};
    for (const key of fields) {
      const value = NUMBER_FIELDS.has(key) ? Number(policy[key]) : policy[key];
      if (value !== savedPolicy[key]) payload[key] = value;
    }
    if (!Object.keys(payload).length) {
      showToast('No changes to save.', 'ok');
      return;
    }
    setSavingPolicy(true);
    const form = fields === RETENTION_FIELDS ? 'retention' : 'offsite';
    setFormError(form, null);
    try {
      await api('/api/backup/policy', { method: 'PUT', body: JSON.stringify(payload) });
      showToast(fields === RETENTION_FIELDS ? 'Retention policy saved' : 'Offsite backup policy saved', 'ok');
      setSavedPolicy((prev) => ({ ...prev, ...payload, s3_secret_key: '' }));
      setPolicy((prev) => ({
        ...prev,
        ...(payload.s3_secret_key ? { has_s3_secret: true, s3_secret_key: '' } : {}),
      }));
    } catch (err) {
      setFormError(form, err);
    } finally {
      setSavingPolicy(false);
    }
  }

  // Refresh status and snapshots after a job without discarding unsaved edits in either form.
  async function refreshAfterJob() {
    try {
      const d = await api('/api/backup/policy');
      const status = Object.fromEntries(Object.entries(d?.policy || {}).filter(([k]) => k.startsWith('last_')));
      setPolicy((prev) => ({ ...prev, ...status }));
      setSnapshots(d?.snapshots || []);
    } catch { /* the job itself already reported its result */ }
  }

  async function runOffsiteNow() {
    setRunningOffsite(true);
    setOffsiteError('');
    try {
      const res = await api('/api/backup/run-offsite', { method: 'POST' });
      showToast(`Uploaded offsite snapshot (${res.object_key})`, 'ok');
      await onRefreshBackupBanner?.();
      await refreshAfterJob();
    } catch (err) {
      const msg = err.message || 'Offsite backup failed';
      setOffsiteError(msg);
      showToast(msg, 'error');
      await refreshAfterJob();
    } finally {
      setRunningOffsite(false);
    }
  }

  async function runRetentionNow() {
    if (!(await confirmAction('Run record retention cleanup now? Closed records older than the configured retention years will be permanently removed.'))) return;
    setRunningRetention(true);
    try {
      const res = await api('/api/backup/run-retention', { method: 'POST' });
      showToast(`Retention cleanup complete (Complaints: ${res.complaints_pruned}, FOIA: ${res.foia_pruned}, Audit: ${res.audit_pruned})`, 'ok');
      await refreshAfterJob();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      setRunningRetention(false);
    }
  }

  const activeOffsiteError = offsiteError || policy.last_offsite_error;

  return (
    <section id="section-preferences-backup">
      <h1>Backup &amp; Restore</h1>
      {activeOffsiteError && (
        <div
          role="alert"
          style={{
            marginBottom: '.85rem',
            padding: '.75rem 1rem',
            borderRadius: '8px',
            border: '1px solid var(--cd-red-600)',
            background: 'var(--cd-red-50)',
            color: 'var(--cd-red-800)',
            fontSize: '.9rem',
          }}
        >
          <strong>Offsite Backup Failed:</strong> {activeOffsiteError}
          {policy.last_offsite_error_at && !offsiteError && (
            <span style={{ display: 'block', fontSize: '.78rem', marginTop: '.2rem', opacity: 0.85 }}>
              Recorded at {formatDate(policy.last_offsite_error_at)}
            </span>
          )}
        </div>
      )}
      {policy.last_backup_warning && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.85rem' }}>
          <strong>The latest backup may not restore fully:</strong> {policy.last_backup_warning}
        </div>
      )}
      {policyError && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.85rem' }}>
          The backup and retention settings could not be loaded, so they cannot be changed yet. {policyError}{' '}
          <button type="button" className="btn sm" onClick={loadPolicy}>Try again</button>
        </div>
      )}
      <div className="tabs" role="tablist" aria-label="Backup and restore sections" onKeyDown={handleTabListKeyDown}>
        {tabs.includes('manual') && (
          <button role="tab" aria-selected={tab === 'manual'} {...tabAttrs('backup', 'manual', tab)} tabIndex={tab === 'manual' ? 0 : -1} type="button" className={`btn sm${tab === 'manual' ? ' active' : ''}`} onClick={() => setTab('manual')}>
            Manual Backup &amp; Restore
          </button>
        )}
        {!isManagedLocked && (
          <button role="tab" aria-selected={tab === 'offsite'} {...tabAttrs('backup', 'offsite', tab)} tabIndex={tab === 'offsite' ? 0 : -1} type="button" className={`btn sm${tab === 'offsite' ? ' active' : ''}`} onClick={() => setTab('offsite')}>
            Scheduled Offsite (S3)
          </button>
        )}
        {!isManagedLocked && (
          <button role="tab" aria-selected={tab === 'retention'} {...tabAttrs('backup', 'retention', tab)} tabIndex={tab === 'retention' ? 0 : -1} type="button" className={`btn sm${tab === 'retention' ? ' active' : ''}`} onClick={() => setTab('retention')}>
            Record Retention
          </button>
        )}
        {!isManagedLocked && (
          <button role="tab" aria-selected={tab === 'storage'} {...tabAttrs('backup', 'storage', tab)} tabIndex={tab === 'storage' ? 0 : -1} type="button" className={`btn sm${tab === 'storage' ? ' active' : ''}`} onClick={() => setTab('storage')}>
            Storage &amp; Files
          </button>
        )}
        <button role="tab" aria-selected={tab === 'onboarding'} {...tabAttrs('backup', 'onboarding', tab)} tabIndex={tab === 'onboarding' ? 0 : -1} type="button" className={`btn sm${tab === 'onboarding' ? ' active' : ''}`} onClick={() => setTab('onboarding')}>
          Launch &amp; Demo Setup
        </button>
      </div>
      <div {...tabPanelAttrs('backup', tab)}>

      {tab === 'onboarding' && (
        <div style={{ display: 'grid', gap: '1rem' }}>
          <div className="card" style={{ marginBottom: 0 }}>
            <h2 style={{ marginTop: 0 }}>City Launch Readiness Checklist</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              Verify core configuration before sharing your public portal with residents.
            </p>
            {readinessErr ? (
              <p role="alert" className="error-msg">{readinessErr}</p>
            ) : !readiness ? (
              <LoadingSkeleton variant="table" label="Loading readiness checks…" />
            ) : (
              <div style={{ display: 'grid', gap: '.5rem' }}>
                {(readiness.checks || []).map((chk) => (
                  <div key={chk.id} className="between" style={{ padding: '.55rem .75rem', border: '1px solid var(--cd-slate-200)', borderRadius: 6, gap: '.5rem' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '.55rem' }}>
                      <span className={`badge ${chk.done ? 'active' : 'draft'}`}>{chk.done ? 'Done' : 'Pending'}</span>
                      <strong>{chk.label}</strong>
                    </div>
                    {!chk.done && safeHttpUrl(chk.route) && (
                      <a className="btn sm" aria-label={`Configure ${chk.label}`} href={safeHttpUrl(chk.route)}>
                        Configure <span aria-hidden="true">&rarr;</span>
                      </a>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card" style={{ marginBottom: 0 }}>
            <h2 style={{ marginTop: 0 }}>One-Click Demo / Sample City Data</h2>
            <p className="muted" style={{ marginTop: 0 }}>
              Evaluating DocketHall? Populate sample council agendas, a city code chapter, a welcome blog post, and a sample utility bill without overwriting any existing records.
            </p>
            <BusyButton
              type="button"
              className="btn primary"
              busy={seedingDemo}
              onClick={async () => {
                setSeedingDemo(true);
                try {
                  const res = await api('/api/backup/seed-demo', { method: 'POST' });
                  const total = Object.values(res.seeded || {}).reduce((a, b) => a + b, 0);
                  showToast(total > 0 ? `Loaded ${total} sample item group(s)` : 'Sample data already present (nothing overwritten)', 'ok');
                  await loadReadiness();
                } catch (err) {
                  showToast(err.message || 'Failed to seed demo data', 'error');
                } finally {
                  setSeedingDemo(false);
                }
              }}
            >
              {seedingDemo ? 'Loading Sample Data…' : 'Load Sample City Data'}
            </BusyButton>
          </div>
        </div>
      )}

      {tab === 'manual' && (
      <div className="card" style={{ marginBottom: '1rem' }}>
        {isManagedLocked ? (
          <p className="muted" style={{ marginTop: 0 }}>
            Your hosting provider downloads and restores archives. You can set how often administrators are reminded.
          </p>
        ) : (
          <>
            <p className="muted" style={{ marginTop: 0 }}>
              Download a full archive (.zip) containing human-readable agendas, CSVs, database JSON, users, preferences, templates, and uploaded attachments, or restore onto an instance.
            </p>
            <div className="actions" style={{ marginBottom: '.75rem' }}>
              <button
                type="button"
                id="backup-export-btn"
                className="btn primary"
                onClick={() => downloadBackupArchive(onRefreshBackupBanner, showToast).then(refreshAfterJob).catch(e => showToast(e.message, 'error'))}
              >
                Download Full Archive (.zip)
              </button>
            </div>
          </>
        )}
        <form id="backup-reminder-form" className="row" style={{ alignItems: 'flex-end', marginBottom: '.85rem' }} onSubmit={handleReminderSave}>
          <FormError error={formErrors.reminder} fields={{ reminder_days: 'backup-days' }} />
          <div className="field" style={{ maxWidth: '260px' }}>
            <label htmlFor="backup-days">Backup Reminder Interval (days, 0 = off)<RequiredMark /></label>
            <input
              id="backup-days"
              type="number"
              min="0"
              max="3650"
              required
              value={days}
              onChange={(e) => setDays(e.target.value)}
            />
          </div>
          <button type="submit" className="btn sm">Save Reminder</button>
        </form>
        {!isManagedLocked && (
          <form id="backup-restore-form" className="row" style={{ alignItems: 'flex-end' }} onSubmit={handleRestore}>
            <FormError error={formErrors.restore} fields={{ file: 'backup-import-file' }} />
            <div className="field" style={{ flex: 1, minWidth: '220px' }}>
              <label htmlFor="backup-import-file">Restore from Archive (.zip)<RequiredMark /></label>
              <input id="backup-import-file" ref={fileRef} type="file" accept=".zip" required />
            </div>
            <button type="submit" className="btn danger">Restore Archive</button>
          </form>
        )}
        {msg && <div id="backup-msg" className="ok-msg" role="status">{msg}</div>}
      </div>
      )}

      {tab === 'offsite' && !isManagedLocked && (
      <div className="card" style={{ marginBottom: '1rem' }}>
        <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Automated Scheduled Backups (S3 / Offsite Storage)</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
              Schedule automatic snapshots to Local SeaweedFS or an external S3-compatible bucket.
            </p>
          </div>
          <BusyButton type="button" className="btn sm primary" onClick={runOffsiteNow} busy={runningOffsite}>
            {runningOffsite ? 'Uploading…' : 'Run Offsite Backup Now'}
          </BusyButton>
        </div>
        <form onSubmit={(e) => savePolicy(e, OFFSITE_FIELDS)} style={{ display: 'grid', gap: '.75rem' }}>
          <FormError error={formErrors.offsite} fields={{ schedule_frequency: 'bk-sched-freq', target_type: 'bk-target-type', s3_prefix: 'bk-s3-prefix', retain_backups_count: 'bk-retain-cnt', s3_endpoint: 'bk-s3-endpoint', s3_bucket: 'bk-s3-bucket', s3_access_key: 'bk-s3-ak', s3_secret_key: 'bk-s3-sk' }} />
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontWeight: 600 }}>
            <input
              type="checkbox"
              checked={!!policy.enabled}
              onChange={(e) => { const { checked } = e.target; setPolicy((p) => ({ ...p, enabled: checked })); }}
            />
            Enable Scheduled Offsite Backups
          </label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem' }}>
            <div>
              <label htmlFor="bk-sched-freq" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Schedule Frequency</label>
              <select
                id="bk-sched-freq"
                value={policy.schedule_frequency}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, schedule_frequency: value })); }}
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
              </select>
            </div>
            <div>
              <label htmlFor="bk-target-type" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Destination</label>
              <select
                id="bk-target-type"
                value={policy.target_type}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, target_type: value })); }}
              >
                <option value="local_s3">Local SeaweedFS Object Bucket</option>
                <option value="s3_compatible">External S3-Compatible Endpoint</option>
              </select>
            </div>
            <div>
              <label htmlFor="bk-s3-prefix" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Object Prefix</label>
              <input
                id="bk-s3-prefix"
                value={policy.s3_prefix}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_prefix: value })); }}
              />
            </div>
            <div>
              <label htmlFor="bk-retain-cnt" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Snapshots to Retain</label>
              <input
                id="bk-retain-cnt"
                type="number"
                min={1}
                max={3650}
                value={policy.retain_backups_count}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retain_backups_count: value })); }}
              />
            </div>
          </div>

          {policy.target_type === 's3_compatible' && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem' }}>
              <div>
                <label htmlFor="bk-s3-endpoint" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>S3 Endpoint Host</label>
                <input
                  id="bk-s3-endpoint"
                  placeholder="s3.amazonaws.com"
                  value={policy.s3_endpoint}
                  onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_endpoint: value })); }}
                />
              </div>
              <div>
                <label htmlFor="bk-s3-bucket" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>S3 Bucket</label>
                <input
                  id="bk-s3-bucket"
                  placeholder="city-backups"
                  value={policy.s3_bucket}
                  onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_bucket: value })); }}
                />
              </div>
              <div>
                <label htmlFor="bk-s3-ak" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Access Key</label>
                <input
                  id="bk-s3-ak"
                  value={policy.s3_access_key}
                  onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_access_key: value })); }}
                />
              </div>
              <div>
                <label htmlFor="bk-s3-sk" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>
                  Secret Key {policy.has_s3_secret ? '(saved)' : ''}
                </label>
                <input
                  id="bk-s3-sk"
                  type="password"
                  autoComplete="new-password"
                  placeholder={policy.has_s3_secret ? '••••••••' : 'Enter secret key'}
                  value={policy.s3_secret_key}
                  onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, s3_secret_key: value })); }}
                />
              </div>
            </div>
          )}

          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={savingPolicy || !savedPolicy}>
              {savingPolicy ? 'Saving…' : 'Save Offsite Policy'}
            </BusyButton>
            {policy.last_offsite_backup_at && (
              <span className="muted" style={{ fontSize: '.84rem' }}>
                Last snapshot: {formatDate(policy.last_offsite_backup_at)}
              </span>
            )}
          </div>
        </form>

        {snapshots.length > 0 && (
          <div style={{ marginTop: '.85rem' }}>
            <h3 style={{ fontSize: '.95rem', marginBottom: '.4rem' }}>Recent Offsite Snapshots ({snapshots.length})</h3>
            <div role="region" tabIndex={0} aria-label="Recent Offsite Snapshots" style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Recent Offsite Snapshots">
              <thead>
                <tr><th scope="col">Object Key</th><th scope="col">Size</th><th scope="col">Timestamp</th><th scope="col">Action</th></tr>
              </thead>
              <tbody>
                {snapshots.map((s) => (
                  <tr key={s.object_key}>
                    <td><code>{s.object_key}</code></td>
                    <td>{((s.size_bytes || 0) / 1024).toFixed(1)} KB</td>
                    <td>{s.last_modified || '—'}</td>
                    <td>
                      <BusyButton
                        type="button"
                        className="btn sm"
                        aria-label={downloadingKey === s.object_key ? `Downloading snapshot ${s.object_key}` : `Download snapshot ${s.object_key}`}
                        busy={downloadingKey === s.object_key}
                        onClick={async () => {
                          setDownloadingKey(s.object_key);
                          try {
                            await downloadOffsiteSnapshot(s.object_key, showToast);
                          } catch (err) {
                            showToast(err.message || 'Download failed', 'error');
                          } finally {
                            setDownloadingKey('');
                          }
                        }}
                      >
                        {downloadingKey === s.object_key ? 'Downloading…' : 'Download'}
                      </BusyButton>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
            </div>
          </div>
        )}
      </div>
      )}

      {tab === 'retention' && !isManagedLocked && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Record Retention &amp; Auto-Archival Policies</h2>
            <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
              Configure statutory retention windows (0 years = keep indefinitely). Applies only to closed/resolved records.
            </p>
          </div>
          <BusyButton type="button" className="btn sm" onClick={runRetentionNow} busy={runningRetention}>
            {runningRetention ? 'Running…' : 'Run Retention Cleanup Now'}
          </BusyButton>
        </div>
        <form onSubmit={(e) => savePolicy(e, RETENTION_FIELDS)} style={{ display: 'grid', gap: '.75rem' }}>
          <FormError error={formErrors.retention} fields={{ retention_complaints_years: 'backuprestorepage-closed-311-complaints-years', retention_foia_years: 'backuprestorepage-fulfilled-foia-requests-year', retention_audit_years: 'backuprestorepage-audit-log-entries-years' }} />
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', fontWeight: 600 }}>
            <input
              type="checkbox"
              checked={!!policy.retention_enabled}
              onChange={(e) => { const { checked } = e.target; setPolicy((p) => ({ ...p, retention_enabled: checked })); }}
            />
            Enable Automated Retention Policy Enforcement
          </label>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '.65rem' }}>
            <div>
              <label htmlFor="backuprestorepage-closed-311-complaints-years" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Closed 311 / Complaints (Years)</label>
              <input id="backuprestorepage-closed-311-complaints-years"
                type="number"
                min={0}
                max={100}
                value={policy.retention_complaints_years}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_complaints_years: value })); }}
              />
            </div>
            <div>
              <label htmlFor="backuprestorepage-fulfilled-foia-requests-year" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Fulfilled FOIA Requests (Years)</label>
              <input id="backuprestorepage-fulfilled-foia-requests-year"
                type="number"
                min={0}
                max={100}
                value={policy.retention_foia_years}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_foia_years: value })); }}
              />
            </div>
            <div>
              <label htmlFor="backuprestorepage-audit-log-entries-years" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Audit Log Entries (Years)</label>
              <input id="backuprestorepage-audit-log-entries-years"
                type="number"
                min={0}
                max={100}
                value={policy.retention_audit_years}
                onChange={(e) => { const { value } = e.target; setPolicy((p) => ({ ...p, retention_audit_years: value })); }}
              />
            </div>
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn sm primary" busy={savingPolicy || !savedPolicy}>
              {savingPolicy ? 'Saving…' : 'Save Retention Policies'}
            </BusyButton>
            {policy.last_retention_run_at && (
              <span className="muted" style={{ fontSize: '.84rem' }}>
                Last retention run: {formatDate(policy.last_retention_run_at)}
              </span>
            )}
          </div>
        </form>
      </div>
      )}

      {tab === 'storage' && !isManagedLocked && <StorageFilesPanel />}
      </div>
    </section>
  );
}
