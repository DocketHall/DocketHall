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

import { useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { refresh } from '../../core/loaded.js';
import { useRecordEdits } from '../../core/recordForm.js';
import { useToast } from '../../core/toast.jsx';
import { SETTINGS_TEXT_FIELDS } from './constants.js';
import type { PolicySettings } from './types.js';
import type { PdfPolicyOut } from '../../core/apiTypes/index.js';

/** The form for the publishing policy, contact details and turnaround time. `onSaved` takes what the server then has. */
export function usePolicySettings(saved: PolicySettings, onSaved: (answer: PolicySettings) => void) {
  const showToast = useToast();
  const edits = useRecordEdits('pdf-settings', {
    ...saved, publish_policy: saved.publish_policy || 'strict', remediation_sla_days: Number(saved.remediation_sla_days || 5),
  });
  const settings = edits.values;
  const [settingsBusy, setSettingsBusy] = useState(false);
  const [saveError, setSaveError] = useState<unknown>(null);

  async function saveSettings(e: React.FormEvent) {
    e.preventDefault();
    setSettingsBusy(true);
    setSaveError(null);
    const extra = Object.fromEntries(
      [...SETTINGS_TEXT_FIELDS.map(([key]) => key), 'compliance_date' as const]
        .filter((key) => settings[key] !== undefined)
        .map((key) => [key, settings[key]]),
    );
    try {
      const res = await api<PdfPolicyOut>('/api/pdf/settings', {
        method: 'PUT',
        body: JSON.stringify({
          publish_policy: settings.publish_policy,
          remediation_sla_days: Number(settings.remediation_sla_days || 5),
          ...extra,
        }),
        opened: { ...saved, ...edits.opened },
      });
      onSaved(res);
      edits.markSaved(settings);
      showToast('Saved PDF accessibility policy settings', 'ok');
    } catch (err) {
      setSaveError(err);
    } finally {
      setSettingsBusy(false);
    }
  }

  async function useCurrentStatement() {
    if (!(await confirmAction({
      title: 'Replace the accessibility statement?',
      message: 'This replaces all text on the accessibility statement page, including any edits your staff made. The old text is kept in the audit log.',
      confirmLabel: 'Replace statement',
      danger: true,
    }))) return;
    try {
      await api('/api/pages/accessibility-statement/use-current-template', { method: 'POST' });
      showToast('Accessibility statement replaced with the current template', 'ok');
      await refresh('/api/pdf/settings'); // for the warnings; edits on this form stay
    } catch (err) {
      showToast((err as Error).message || 'Failed to replace the statement', 'error');
    }
  }

  return { settings, setSettings: edits.setValues, settingsBusy, saveError, saveSettings, useCurrentStatement };
}
