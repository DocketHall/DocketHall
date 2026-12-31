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

import { useCallback, useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { SETTINGS_TEXT_FIELDS } from './constants.js';
import type { PolicySettings } from './types.js';
import type { ShowToast } from '../../core/toast.jsx';
import type { PdfPolicyOut } from '../../core/apiTypes/index.js';

/** The publishing policy, contact details and turnaround time. */
export function usePolicySettings({ setWarnings, showToast }: { setWarnings: (warnings: string[]) => void; showToast: ShowToast }) {
  const [policy, setPolicy] = useState<string | null>(null); // null until loaded, so an unread policy is never saved over
  const [settingsErr, setSettingsErr] = useState('');
  const [slaDays, setSlaDays] = useState(5);
  const [settingsBusy, setSettingsBusy] = useState(false);
  const [settings, setSettings] = useState<Partial<PolicySettings>>({});
  const [opened, setOpened] = useState<PolicySettings | null>(null);
  const [saveError, setSaveError] = useState<unknown>(null);

  const loadSettings = useCallback(async () => {
    try {
      const res = await api<PdfPolicyOut>('/api/pdf/settings');
      setPolicy(res.publish_policy || 'strict');
      setSlaDays(Number(res.remediation_sla_days || 5));
      setSettings(res);
      setOpened(res);
      setWarnings(res.warnings || []);
      setSettingsErr('');
    } catch (err) {
      setSettingsErr((err as Error).message || 'The policy settings could not be loaded.');
    }
  }, [setWarnings]);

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
          publish_policy: policy,
          remediation_sla_days: Number(slaDays || 5),
          ...extra,
        }),
        opened,
      });
      setOpened(res);
      setWarnings(res?.warnings || []);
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
      setWarnings((await api<PdfPolicyOut>('/api/pdf/settings')).warnings || []); // only the warnings, so edits on this form stay
    } catch (err) {
      showToast((err as Error).message || 'Failed to replace the statement', 'error');
    }
  }

  return {
    policy, setPolicy, settingsErr, slaDays, setSlaDays, settingsBusy, settings, setSettings, saveError,
    loadSettings, saveSettings, useCurrentStatement,
  };
}
