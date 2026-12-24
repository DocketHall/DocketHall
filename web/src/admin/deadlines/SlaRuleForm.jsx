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
import FormError from '../../core/FormError.jsx';

/** One rule, in its own form because each is saved separately. */
export default function SlaRuleForm({ rule: r, error, saving, onChange, onSave }) {
  return (
    <form
      aria-label={r.label}
      data-no-unsaved // the page declares its unsaved rules
      noValidate // so a blank or out-of-range number is explained in the form
      onSubmit={(e) => { e.preventDefault(); onSave(); }}
      style={{ border: '1px solid var(--cd-slate-200)', borderRadius: 8, padding: '.85rem', background: 'var(--cd-slate-50)' }}
    >
      <FormError error={error} />
      <div className="between" style={{ marginBottom: '.6rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <strong>{r.label}</strong>
          <span className="badge" style={{ marginLeft: '.5rem' }}>{r.module_id}</span>
        </div>
        <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.88rem' }}>
          <input
            type="checkbox"
            aria-label={`Enabled for ${r.label}`}
            checked={!!r.enabled}
            onChange={(e) => onChange({ enabled: e.target.checked })}
          />
          Enabled
        </label>
      </div>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '.65rem', alignItems: 'end' }}>
        <div>
          <label htmlFor={`sla-target-${r.rule_key}`} className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Target (Calendar Days)</label>
          <input id={`sla-target-${r.rule_key}`} name="target_days"
            type="number"
            min={1}
            max={365}
            value={r.target_days}
            onChange={(e) => onChange({ target_days: e.target.value })}
          />
        </div>
        <div>
          <label htmlFor={`sla-warn-${r.rule_key}`} className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Warning Window (Days Before)</label>
          <input id={`sla-warn-${r.rule_key}`} name="warning_days"
            type="number"
            min={0}
            max={90}
            value={r.warning_days}
            onChange={(e) => onChange({ warning_days: e.target.value })}
          />
        </div>
        <div>
          <label htmlFor={`sla-email-${r.rule_key}`} className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Manager Escalation Email(s)</label>
          <input id={`sla-email-${r.rule_key}`} name="escalation_email"
            type="text"
            placeholder="clerk@city.gov, manager@city.gov"
            value={r.escalation_email}
            onChange={(e) => onChange({ escalation_email: e.target.value })}
          />
        </div>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '.5rem' }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem', fontSize: '.85rem' }}>
            <input
              type="checkbox"
              aria-label={`Auto-escalate ${r.label}`}
              checked={!!r.auto_escalate}
              onChange={(e) => onChange({ auto_escalate: e.target.checked })}
            />
            Auto-escalate
          </label>
          <BusyButton
            type="submit"
            className="btn sm primary"
            aria-label={`Save ${r.label}`}
            busy={saving}
          >
            {saving ? 'Saving…' : 'Save'}
          </BusyButton>
        </div>
      </div>
    </form>
  );
}
