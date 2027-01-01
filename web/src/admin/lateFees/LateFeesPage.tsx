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
import { useWatch } from 'react-hook-form';
import BusyButton from '../../core/BusyButton.jsx';
import Field from '../../core/Field.jsx';
import Form from '../../core/Form.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api } from '../../core/api.js';
import { amountToCents } from '../../core/billPayments.js';
import { centsToAmount } from '../../core/money.js';
import { useAppForm } from '../../core/form.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import MailOffNote from '../../core/MailOffNote.jsx';
import type { BillingAutomationOut } from '../../core/apiTypes/index.js';

const URL = '/api/payments/automation-settings';

type NumberName = 'percent_fee' | 'grace_days' | 'delinquency_notice_days';

/** The form's own values. A flat fee is used before a percentage, so one that is set is the fee charged. */
function toForm({ own_rules: _ownRules, ...saved }: BillingAutomationOut) {
  const flat = centsToAmount(amountToCents(saved.flat_fee));
  return {
    ...saved,
    kind: Number(flat) === 0 && Number(saved.percent_fee) > 0 ? 'percent' : 'flat',
    flat_fee: flat,
    percent_fee: String(saved.percent_fee),
    grace_days: String(saved.grace_days),
    delinquency_notice_days: String(saved.delinquency_notice_days),
  };
}

/** Only the kind of fee that is chosen is kept, so that the other cannot be charged by surprise. */
function toBody({ kind, ...form }: ReturnType<typeof toForm>) {
  return JSON.stringify({
    ...form,
    grace_days: Number(form.grace_days),
    delinquency_notice_days: Number(form.delinquency_notice_days),
    flat_fee: kind === 'flat' ? form.flat_fee : '0',
    percent_fee: kind === 'percent' ? Number(form.percent_fee) : 0,
  });
}

/** What the daily job charges on overdue bills, and when it reminds people who have not paid. */
export default function LateFeesPage() {
  const { data, loading, error, reload, change } = useApi<BillingAutomationOut>(URL, { once: true, fallback: 'The late fee settings could not be loaded' });
  return (
    <section id="section-automatic-late-fees">
      <div className="gap-below">
        <h1 className="flush">Automatic Late Fees</h1>
        <p className="muted subtitle">Charge overdue bills once a day, without anyone pressing a button.</p>
      </div>
      {error && <LoadError message={error} onRetry={reload} />}
      {loading && <p className="muted" role="status">Loading…</p>}
      {data && <SettingsForm saved={data} onSaved={(answer) => change(() => answer)} />}
    </section>
  );
}

function SettingsForm({ saved, onSaved }: { saved: BillingAutomationOut; onSaved: (answer: BillingAutomationOut) => void }) {
  const showToast = useToast();
  const form = useAppForm({
    values: toForm(saved),
    send: (values) => api<BillingAutomationOut>(URL, { method: 'PUT', body: toBody(values), opened: saved }),
    done: (answer, values) => {
      onSaved(answer);
      showToast(values.auto_late_fees_enabled ? 'Saved. Late fees are charged automatically.' : 'Saved. Automatic late fees are off.', 'ok');
    },
  });
  const kind = useWatch({ control: form.control, name: 'kind' });
  const sendsEmails = useWatch({ control: form.control, name: 'send_emails' });

  const number = (name: NumberName, label: string, limits: React.InputHTMLAttributes<HTMLInputElement>, hint?: string) => (
    <Field label={label} hint={hint} required>
      <input type="number" {...limits} {...form.register(name)} />
    </Field>
  );
  const check = (name: 'auto_late_fees_enabled' | 'send_emails', label: string) => (
    <label className="check">
      <input type="checkbox" {...form.register(name)} />
      <span>{label}</span>
    </label>
  );

  return (
    <Form of={form} className="card form-stack">
      {check('auto_late_fees_enabled', 'Charge late fees automatically every day')}
      <fieldset className="form-section">
        <legend>Late fee</legend>
        {saved.own_rules?.length > 0 && (
          <p className="field-hint">
            {saved.own_rules.join(', ')} bills have a late fee rule of their own and do not use this fee. The emails below go out for them too.
          </p>
        )}
        <div className="field-row">
          <Field label="Kind of Fee">
            <select {...form.register('kind')}>
              <option value="flat">Flat dollar fee</option>
              <option value="percent">Percentage of unpaid balance</option>
            </select>
          </Field>
          {kind === 'flat'
            ? (
              <Field label="Late Fee ($)" hint="Enter 0 to charge no fee and only send reminders." required>
                <input inputMode="decimal" {...form.register('flat_fee')} />
              </Field>
            )
            : number('percent_fee', 'Late Fee (%)', { min: 0, max: 50, step: 'any' })}
          {number('grace_days', 'Grace Period (Days)', { min: 0, max: 90 }, 'Days after the due date before the fee is added.')}
        </div>
      </fieldset>
      <fieldset className="form-section">
        <legend>Emails</legend>
        <MailOffNote>no payer is emailed about a late fee or reminded until it is.</MailOffNote>
        {check('send_emails', 'Email payers when a late fee is added, and remind them while a bill is unpaid')}
        {sendsEmails && number(
          'delinquency_notice_days', 'First Reminder (Days)', { min: 1, max: 180 },
          'Days after the due date. Reminders repeat every 30 days.',
        )}
      </fieldset>
      <p className="field-hint">
        Each bill gets at most one late fee. Contested, dismissed and waived bills are skipped, and so are bills of a module that is turned off.
      </p>
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>Save Late Fees</BusyButton>
      </div>
    </Form>
  );
}
