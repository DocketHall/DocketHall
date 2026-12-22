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

import React, { useCallback, useEffect, useState } from 'react';
import { useFeature } from '../../core/features.js';
import { api } from '../../core/api.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import { changedFields } from '../records/shared/editDiff.js';
import { LoadError } from '../records/shared/ListStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

const COMPLAINT_NOTIFICATION_EVENTS = [
  {
    key: 'complaints_submitted',
    label: 'New Complaint Filed',
    description: 'Triggered when a resident or staff member submits a new complaint.',
  },
  {
    key: 'complaints_work_order',
    label: 'New 311 / Public Works Order Submitted',
    description: 'Triggered when a resident submits a public 311 service request or work order.',
  },
  {
    key: 'complaints_escalated',
    label: 'Notice of Violation Issued',
    description: 'Triggered when staff issues a Notice of Violation for a complaint.',
  },
];

const settingsToForm = (s) => ({
  code_citation: s.code_citation || '',
  privacy_statute: s.privacy_statute || '',
  max_compliance_days: String(s.max_compliance_days ?? 60),
  ordinance_presets: (s.ordinance_presets || []).join('\n'),
});

export default function ComplaintPrefsPage() {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const novOn = useFeature('complaints', 'nov_enforcement');
  // null until the saved settings arrive, so blanks can never be saved over them.
  const [edit, setEdit] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveErr, setSaveErr] = useState(null);
  const showToast = useToast();

  const load = useCallback(async () => {
    setLoadError('');
    try {
      const form = settingsToForm(await api('/api/complaints/settings'));
      setEdit({ base: form, form });
    } catch (err) {
      setLoadError(err.message || 'Complaint settings could not be loaded.');
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const setField = (key) => (e) => {
    const { value } = e.target;
    setEdit((prev) => ({ ...prev, form: { ...prev.form, [key]: value } }));
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    setSaving(true);
    setSaveErr(null);
    try {
      const changes = changedFields(edit.base, edit.form);
      if ('max_compliance_days' in changes) changes.max_compliance_days = Number(changes.max_compliance_days) || 0;
      if ('ordinance_presets' in changes) {
        changes.ordinance_presets = changes.ordinance_presets.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
      }
      const form = settingsToForm(await api('/api/complaints/settings', {
        method: 'PUT',
        body: JSON.stringify(changes),
      }));
      setEdit({ base: form, form });
      showToast('Complaint settings saved', 'ok');
    } catch (err) {
      setSaveErr(err);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section id="section-preferences-complaints">
      <h1>311 &amp; Code Preferences</h1>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Ordinance &amp; Enforcement Settings</h2>
        <p className="muted" style={{ marginTop: 0 }}>
          Customize optional local code/statute citations, Notice of Violation compliance window, and ordinance categories.
        </p>
        {loadError && <LoadError message={loadError} onRetry={load} />}
        {!edit && !loadError && <LoadingSkeleton variant="table" label="Loading settings…" />}
        {edit && (
        <form onSubmit={handleSaveSettings}>
          <div className="row" style={{ marginBottom: '.75rem' }}>
            <div className="field" style={{ flex: 1, minWidth: 200 }}>
              <label htmlFor="cp-code-citation">Local Code Citation (optional)</label>
              <input
                id="cp-code-citation"
                placeholder="e.g. City Code Chapter 10"
                value={edit.form.code_citation}
                onChange={setField('code_citation')}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 200 }}>
              <label htmlFor="cp-privacy-statute">Public-Records Privacy Citation (optional)</label>
              <input
                id="cp-privacy-statute"
                placeholder="e.g. applicable state public-records law"
                value={edit.form.privacy_statute}
                onChange={setField('privacy_statute')}
              />
            </div>
            <div className="field" style={{ width: 190 }}>
              <label htmlFor="cp-max-days">Max NOV Compliance Days (0 = none)</label>
              <input
                id="cp-max-days"
                type="number"
                min={0}
                max={3650}
                value={edit.form.max_compliance_days}
                onChange={setField('max_compliance_days')}
              />
            </div>
          </div>
          <div className="field" style={{ marginBottom: '.85rem' }}>
            <label htmlFor="cp-presets">Ordinance / Category Presets (one per line)</label>
            <textarea
              id="cp-presets"
              rows={6}
              value={edit.form.ordinance_presets}
              onChange={setField('ordinance_presets')}
            />
          </div>
          <FormError error={saveErr} fields={{ code_citation: 'cp-code-citation', privacy_statute: 'cp-privacy-statute', max_compliance_days: 'cp-max-days', ordinance_presets: 'cp-presets' }} />
          <BusyButton type="submit" className="btn primary" busy={saving}>
            {saving ? 'Saving…' : 'Save Complaint Settings'}
          </BusyButton>
        </form>
        )}
      </div>
      <ModuleNotificationsCard
        moduleId="complaints"
        title="Complaint Email Notifications"
        events={COMPLAINT_NOTIFICATION_EVENTS.filter(
          (e) => (workOrdersOn || e.key !== 'complaints_work_order') && (novOn || e.key !== 'complaints_escalated'),
        )}
      />
    </section>
  );
}
