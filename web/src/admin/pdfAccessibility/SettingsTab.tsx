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
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import { SETTINGS_TEXT_FIELDS } from './constants.js';
import LoadError from '../../core/LoadError.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { ShowToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import type { PolicySettings } from './types.js';
import type { PdfPolicyOut } from '../../core/apiTypes/index.js';

const formOf = (saved: PolicySettings) => ({
  publish_policy: saved.publish_policy || 'strict',
  remediation_sla_days: String(saved.remediation_sla_days || 5),
  contact_name: saved.contact_name || '',
  contact_title: saved.contact_title || '',
  contact_phone: saved.contact_phone || '',
  contact_email: saved.contact_email || '',
  remediation_target: saved.remediation_target || '',
  compliance_date: saved.compliance_date || '',
});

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

async function replaceStatement(showToast: ShowToast) {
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

function PolicyForm({ saved, onSaved }: { saved: PolicySettings; onSaved: (answer: PolicySettings) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: formOf(saved),
    send: (values, { opened }) => api<PdfPolicyOut>('/api/pdf/settings', {
      method: 'PUT',
      body: JSON.stringify({ ...values, remediation_sla_days: Number(values.remediation_sla_days || 5) }),
      opened: { ...saved, ...opened },
    }),
    done: (answer) => {
      onSaved(answer);
      showToast('Saved PDF accessibility policy settings', 'ok');
    },
  });
  return (
    <Form
      of={form}
      className="single-column column-narrow"
      fields={{ publish_policy: 'pdf-publish-policy', remediation_sla_days: 'pdf-sla-days', compliance_date: 'pdf-compliance-date' }}
    >
      <div>
        <label htmlFor="pdf-publish-policy" className="muted hint-label">
          Publishing guardrail for PDFs and Office files
        </label>
        <select id="pdf-publish-policy" className="w-full" {...form.register('publish_policy')}>
          <option value="advisory">Advisory: warn, but allow publishing</option>
          <option value="strict">Strict (default): files must pass automatic checks</option>
        </select>
      </div>
      <div>
        <label htmlFor="pdf-sla-days" className="muted hint-label">
          Remediation request turnaround SLA (business days)
        </label>
        <input id="pdf-sla-days" type="number" min={1} max={30} className="input-xs" {...form.register('remediation_sla_days')} />
      </div>
      {SETTINGS_TEXT_FIELDS.map(([key, label, type, hint]) => (
        <div className="field" key={key}>
          <label htmlFor={`pdf-${key}`}>{label}</label>
          <input id={`pdf-${key}`} type={type} aria-describedby={hint ? `pdf-${key}-hint` : undefined} {...form.register(key)} />
          {hint && <p className="field-hint" id={`pdf-${key}-hint`}>{hint}</p>}
        </div>
      ))}
      <Field label="Compliance date"
        hint="26 Apr 2028 is used unless you change it. The ADA rule gives that date to governments with fewer than 50,000 people and to special district governments. Larger ones have 26 Apr 2027. Ask your city attorney."
      >
        <input id="pdf-compliance-date" type="date" {...form.register('compliance_date')} />
      </Field>
      <div className="cluster">
        <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
          {form.busy ? 'Saving…' : 'Save Policy Settings'}
        </BusyButton>
        <button type="button" className="btn sm" onClick={() => replaceStatement(showToast)}>
          Use the current accessibility statement template
        </button>
      </div>
      <p className="muted small-text">
        Your accessibility statement can show how DocketHall did on each WCAG criterion. The current template does.
        To keep your own text, add <code>{'{{accessibility_results}}'}</code> to the page on a line of its own.
      </p>
    </Form>
  );
}
