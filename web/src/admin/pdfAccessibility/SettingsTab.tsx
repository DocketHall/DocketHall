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
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { SETTINGS_TEXT_FIELDS } from './constants.js';
import LoadError from '../../core/LoadError.jsx';
import { useApi } from '../../core/useApi.js';
import { usePolicySettings } from './usePolicySettings.js';
import type { PolicySettings } from './types.js';
import type { PdfPolicyOut } from '../../core/apiTypes/index.js';

type FieldsProps = Pick<ReturnType<typeof usePolicySettings>, 'settings' | 'setSettings'>;

function PolicyFields({ settings, setSettings }: FieldsProps) {
  return (
    <>
      <div>
        <label htmlFor="pdf-publish-policy" className="muted hint-label">
          Publishing guardrail for PDFs and Office files
        </label>
        <select id="pdf-publish-policy" value={settings.publish_policy} onChange={(e) => setSettings({ publish_policy: e.target.value === 'advisory' ? 'advisory' : 'strict' })} className="w-full">
          <option value="advisory">Advisory: warn, but allow publishing</option>
          <option value="strict">Strict (default): files must pass automatic checks</option>
        </select>
      </div>
      <div>
        <label htmlFor="pdf-sla-days" className="muted hint-label">
          Remediation request turnaround SLA (business days)
        </label>
        <input
          id="pdf-sla-days"
          type="number"
          min={1}
          max={30}
          value={settings.remediation_sla_days}
          onChange={(e) => setSettings({ remediation_sla_days: Number(e.target.value || 5) })}
          className="input-xs"
        />
      </div>
    </>
  );
}

function ContactFields({ settings, setSettings }: FieldsProps) {
  return (
    <>
      {SETTINGS_TEXT_FIELDS.map(([key, label, type, hint]) => (
        <div className="field" key={key}>
          <label htmlFor={`pdf-${key}`}>{label}</label>
          <input
            id={`pdf-${key}`}
            name={key}
            type={type}
            aria-describedby={hint ? `pdf-${key}-hint` : undefined}
            value={(settings[key] as string | undefined) || ''}
            onChange={(e) => setSettings({ [key]: e.target.value })}
          />
          {hint && <p className="field-hint" id={`pdf-${key}-hint`}>{hint}</p>}
        </div>
      ))}
      <Field label="Compliance date"
        hint="26 Apr 2028 is used unless you change it. The ADA rule gives that date to governments with fewer than 50,000 people and to special district governments. Larger ones have 26 Apr 2027. Ask your city attorney."
      >
        <input
          id="pdf-compliance-date"
          type="date"
          value={settings.compliance_date || ''}
          onChange={(e) => setSettings({ compliance_date: e.target.value })}
        />
      </Field>
    </>
  );
}

/** The policy, asked for each time the tab opens. */
export default function SettingsTab() {
  const { data, error, loading, reload, change } = useApi<PdfPolicyOut>('/api/pdf/settings', { fallback: 'The policy settings could not be loaded.' });
  return (
    <div className="card">
      <h2>PDF Accessibility Policy &amp; Turnaround SLA</h2>
      {error && <LoadError message={error} onRetry={reload} />}
      {loading && <LoadingSkeleton variant="table" label="Loading policy settings…" />}
      {data && <PolicyForm saved={data} onSaved={(answer) => change(() => answer)} />}
    </div>
  );
}

function PolicyForm({ saved, onSaved }: { saved: PolicySettings; onSaved: (answer: PolicySettings) => void }) {
  const { settings, setSettings, settingsBusy, saveError, saveSettings, useCurrentStatement } = usePolicySettings(saved, onSaved);
  return (
    <form onSubmit={saveSettings} className="single-column column-narrow">
      <FormError error={saveError} fields={{ publish_policy: 'pdf-publish-policy', remediation_sla_days: 'pdf-sla-days', compliance_date: 'pdf-compliance-date' }} />
      <PolicyFields settings={settings} setSettings={setSettings} />
      <ContactFields settings={settings} setSettings={setSettings} />
      <div className="cluster">
        <BusyButton type="submit" className="btn sm primary" busy={settingsBusy}>
          {settingsBusy ? 'Saving…' : 'Save Policy Settings'}
        </BusyButton>
        <button type="button" className="btn sm" onClick={useCurrentStatement}>
          Use the current accessibility statement template
        </button>
      </div>
      <p className="muted small-text">
        Your accessibility statement can show how DocketHall did on each WCAG criterion. The current template does.
        To keep your own text, add <code>{'{{accessibility_results}}'}</code> to the page on a line of its own.
      </p>
    </form>
  );
}
