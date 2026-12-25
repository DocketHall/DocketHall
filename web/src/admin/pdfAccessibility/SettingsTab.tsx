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
import type { usePolicySettings } from './usePolicySettings.js';

type SettingsProps = ReturnType<typeof usePolicySettings>;

type PolicyFieldsProps = Pick<SettingsProps, 'setPolicy' | 'slaDays' | 'setSlaDays'> & { policy: string };

function PolicyFields({ policy, setPolicy, slaDays, setSlaDays }: PolicyFieldsProps) {
  return (
    <>
      <div>
        <label htmlFor="pdf-publish-policy" className="muted hint-label">
          Publishing guardrail for untagged PDFs
        </label>
        <select id="pdf-publish-policy" value={policy} onChange={(e) => setPolicy(e.target.value)} className="w-full">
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
          value={slaDays}
          onChange={(e) => setSlaDays(Number(e.target.value || 5))}
          className="input-xs"
        />
      </div>
    </>
  );
}

function ContactFields({ settings, setSettings }: Pick<SettingsProps, 'settings' | 'setSettings'>) {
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
            onChange={(e) => { const { value } = e.target; setSettings((prev) => ({ ...prev, [key]: value })); }}
          />
          {hint && <p className="field-hint" id={`pdf-${key}-hint`}>{hint}</p>}
        </div>
      ))}
      <Field label="Compliance date"
        hint="April 26, 2027 is used unless you change it. April 26, 2028 may apply to your city: the ADA rule gives that date to governments with fewer than 50,000 people and to special district governments. Ask your city attorney."
      >
        <input
          id="pdf-compliance-date"
          type="date"
          value={settings.compliance_date || ''}
          onChange={(e) => { const { value } = e.target; setSettings((prev) => ({ ...prev, compliance_date: value })); }}
        />
      </Field>
    </>
  );
}

export default function SettingsTab(props: SettingsProps) {
  const { settingsErr, loadSettings, policy, saveSettings, saveError, settingsBusy, useCurrentStatement } = props;
  return (
    <div className="card">
      <h2>PDF Accessibility Policy &amp; Turnaround SLA</h2>
      {settingsErr && (
        <LoadError message={settingsErr} onRetry={loadSettings} />
      )}
      {!settingsErr && policy === null && <LoadingSkeleton variant="table" label="Loading policy settings…" />}
      {policy !== null && <form onSubmit={saveSettings} className="single-column column-narrow">
        <FormError error={saveError} fields={{ publish_policy: 'pdf-publish-policy', remediation_sla_days: 'pdf-sla-days', compliance_date: 'pdf-compliance-date' }} />
        <PolicyFields {...props} policy={policy} />
        <ContactFields {...props} />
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
        </form>}
    </div>
  );
}
