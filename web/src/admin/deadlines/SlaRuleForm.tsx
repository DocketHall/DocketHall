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

import Tag from '../../core/Tag.jsx';
import React from 'react';
import { api } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { changedFields } from '../../core/formFields.js';
import { validationError } from '../../core/http.js';
import { useToast } from '../../core/toast.jsx';
import type { DeadlineRuleOut } from '../../core/apiTypes/index.js';

interface SlaRuleFormProps {
  rule: DeadlineRuleOut;
  onSaved: (updated: DeadlineRuleOut) => Promise<void>;
}

const formOf = (rule: DeadlineRuleOut) => ({
  target_days: String(rule.target_days),
  warning_days: String(rule.warning_days),
  escalation_email: rule.escalation_email || '',
  auto_escalate: Boolean(rule.auto_escalate),
  enabled: Boolean(rule.enabled),
});

type RuleForm = ReturnType<typeof formOf>;

const payloadOf = (values: RuleForm) => ({ ...values, target_days: Number(values.target_days), warning_days: Number(values.warning_days) });

/** `Number('')` is 0, which for the warning window is a value the server accepts. */
function blankDays(values: RuleForm) {
  const blank = ([
    ['target_days', 'Enter the target in days.'],
    ['warning_days', 'Enter how many days before the target to warn. Use 0 for no early warning.'],
  ] as const).filter(([name]) => values[name].trim() === '');
  return blank.length ? validationError(blank.map(([name, msg]) => ({ loc: ['body', name], msg }))) : null;
}

/** One rule, in its own form because each is saved separately. */
export default function SlaRuleForm({ rule: r, onSaved }: SlaRuleFormProps) {
  const toast = useToast();
  const form = useAppForm({
    values: formOf(r),
    record: r.rule_key,
    within: '/app/sla-rules',
    send: async (values, { opened }) => {
      const blank = blankDays(values);
      if (blank) throw blank;
      const was = payloadOf(opened);
      return api<DeadlineRuleOut>(`/api/sla/rules/${r.rule_key}`, {
        method: 'PATCH', body: JSON.stringify(changedFields(payloadOf(values), was)), opened: was,
      });
    },
    done: async (updated) => {
      toast(`Saved ${r.label}`);
      await onSaved(updated);
    },
  });
  return (
    <Form
      of={form}
      aria-label={r.label}
      noValidate // so a blank or out-of-range number is explained in the form
      className="surface box-pad"
    >
      <div className="between wraps-row">
        <div className="cluster-center">
          <h3 className="plain-heading">{r.label}</h3>
          <Tag>{r.module_id}</Tag>
        </div>
        <label className="check-option">
          <input type="checkbox" aria-label={`Enabled for ${r.label}`} {...form.register('enabled')} />
          Enabled
        </label>
      </div>
      <div className="row">
        {r.days_set_in ? <p className="muted field-md">{r.days_set_in}</p> : (
          <div className="field field-md">
            <label htmlFor={`sla-target-${r.rule_key}`} className="muted hint-label">Target (Calendar Days)</label>
            <input id={`sla-target-${r.rule_key}`} type="number" min={1} max={365} {...form.register('target_days')} />
          </div>
        )}
        <div className="field field-md">
          <label htmlFor={`sla-warn-${r.rule_key}`} className="muted hint-label">Warning Window (Days Before)</label>
          <input id={`sla-warn-${r.rule_key}`} type="number" min={0} max={90} {...form.register('warning_days')} />
        </div>
        <div className="field field-md">
          <label htmlFor={`sla-email-${r.rule_key}`} className="muted hint-label">Manager Escalation Emails</label>
          <input id={`sla-email-${r.rule_key}`} type="text" placeholder="clerk@city.gov, manager@city.gov" {...form.register('escalation_email')} />
        </div>
        <div className="between field-md">
          <label className="check-option">
            <input type="checkbox" aria-label={`Auto-escalate ${r.label}`} {...form.register('auto_escalate')} />
            Auto-escalate
          </label>
          <BusyButton type="submit" className="btn sm primary" aria-label={`Save ${r.label}`} busy={form.busy}>
            {form.busy ? 'Saving…' : 'Save'}
          </BusyButton>
        </div>
      </div>
    </Form>
  );
}
