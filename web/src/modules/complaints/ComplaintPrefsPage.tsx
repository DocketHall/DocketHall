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
import Field from '../../core/Field.jsx';
import { useFeature } from '../../core/features.js';
import { api } from '../../core/api.js';
import { useApi } from '../../core/useApi.js';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import ModuleNotificationsCard from '../../core/ModuleNotificationsCard.jsx';
import { useToast } from '../../core/toast.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import LoadError from '../../core/LoadError.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import type { ComplaintSettingsOut } from '../../core/apiTypes/index.js';

const COMPLAINT_NOTIFICATION_EVENTS = [
  {
    key: 'complaints_submitted',
    label: 'New Complaint Filed',
    description: 'Triggered when a resident or staff member submits a new complaint.',
    everyone: true,
  },
  {
    key: 'complaints_work_order',
    label: 'New 311 / Public Works Order Submitted',
    description: 'Triggered when a resident submits a public 311 service request or work order.',
    everyone: true,
  },
  {
    key: 'complaints_escalated',
    label: 'Notice of Violation Issued',
    description: 'Triggered when staff issues a Notice of Violation for a complaint.',
  },
];

interface ComplaintSettings {
  max_compliance_days: number;
  hearing_body: string;
  hearing_request_days: number;
  hearing_instructions: string;
  ordinance_presets: string[];
}

const settingsToForm = (s: ComplaintSettings) => ({
  max_compliance_days: String(s.max_compliance_days ?? 60),
  hearing_body: s.hearing_body || '',
  hearing_request_days: String(s.hearing_request_days ?? 10),
  hearing_instructions: s.hearing_instructions || '',
  ordinance_presets: (s.ordinance_presets || []).join('\n'),
});

const presetList = (lines: string) => lines.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);

/** Shown once the saved settings are here, so blanks can never be saved over them. */
function SettingsFields({ saved, novOn, onSaved }: { saved: ComplaintSettings; novOn: boolean; onSaved: (now: ComplaintSettingsOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: settingsToForm(saved),
    send: (_, { changes: { max_compliance_days: days, hearing_request_days: hearingDays, ordinance_presets: presets, ...changes }, opened }) => (
      api<ComplaintSettingsOut>('/api/complaints/settings', {
        method: 'PUT',
        body: JSON.stringify({
          ...changes,
          ...(days !== undefined && { max_compliance_days: Number(days) }),
          ...(hearingDays !== undefined && { hearing_request_days: Number(hearingDays) }),
          ...(presets !== undefined && { ordinance_presets: presetList(presets) }),
        }),
        opened: { ...opened, ordinance_presets: presetList(opened.ordinance_presets) },
      })
    ),
    done: (now) => {
      onSaved(now);
      showToast('Complaint settings saved', 'ok');
    },
  });

  return (
    <Form of={form} fields={{ max_compliance_days: 'cp-max-days', hearing_body: 'cp-hearing-body', hearing_request_days: 'cp-hearing-days', hearing_instructions: 'cp-hearing-how', ordinance_presets: 'cp-presets' }}>
      <div className="row gap-below">
        <Field label="Max NOV Compliance Days (0 = none)" className="input-sm" required>
          <input
            id="cp-max-days"
            type="number"
            min={0}
            max={3650}
            {...form.register('max_compliance_days')}
          />
        </Field>
      </div>
      {novOn && (
        <>
          <div className="row gap-below">
            <div className="field field-md">
              <label htmlFor="cp-hearing-body">Who Hears Appeals of a Notice</label>
              <input
                id="cp-hearing-body"
                maxLength={200}
                placeholder="City Council"
                {...form.register('hearing_body')}
              />
            </div>
            <Field label="Days to Ask for a Hearing" className="field-sm" required>
              <input
                id="cp-hearing-days"
                type="number"
                min={1}
                max={365}
                {...form.register('hearing_request_days')}
              />
            </Field>
          </div>
          <div className="field gap-below">
            <label htmlFor="cp-hearing-how">How to Ask for a Hearing (printed on the notice)</label>
            <textarea
              id="cp-hearing-how"
              rows={3}
              maxLength={2000}
              placeholder="e.g. Write to the City Clerk at City Hall, or call the office."
              {...form.register('hearing_instructions')}
            />
          </div>
        </>
      )}
      <div className="field gap-below">
        <label htmlFor="cp-presets">Ordinance / Category Presets (one per line)</label>
        <textarea
          id="cp-presets"
          rows={6}
          {...form.register('ordinance_presets')}
        />
      </div>
      <BusyButton type="submit" className="btn primary" busy={form.busy}>
        {form.busy ? 'Saving…' : 'Save Complaint Settings'}
      </BusyButton>
    </Form>
  );
}

export default function ComplaintPrefsPage() {
  const workOrdersOn = useFeature('complaints', 'work_orders');
  const novOn = useFeature('complaints', 'nov_enforcement');
  const loaded = useApi<ComplaintSettingsOut>('/api/complaints/settings', { once: true, fallback: 'Complaint settings could not be loaded.' });

  return (
    <section id="section-preferences-complaints">
      <h1>311 &amp; Code Preferences</h1>
      <div className="card">
        <h2 className="flush-top">Ordinance &amp; Enforcement Settings</h2>
        <p className="muted flush-top">
          Customize the Notice of Violation compliance window and hearing terms, and ordinance categories.
        </p>
        {loaded.error && <LoadError message={loaded.error} onRetry={loaded.reload} />}
        {!loaded.data && !loaded.error && <LoadingSkeleton variant="table" label="Loading settings…" />}
        {loaded.data && <SettingsFields saved={loaded.data} novOn={novOn} onSaved={(now) => loaded.change(() => now)} />}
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
