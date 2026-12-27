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
import React, { useCallback, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import Field from '../../core/Field.jsx';
import FormError from '../../core/FormError.jsx';
import LoadError from '../../core/LoadError.jsx';
import { api } from '../../core/api.js';
import { amountToCents } from '../../core/billPayments.js';
import { centsToAmount } from '../../core/money.js';
import { formatCents } from '../../core/money.js';
import { useToast } from '../../core/toast.jsx';
import { useLoad } from '../../core/useLoad.js';
import MailOffNote from '../../core/MailOffNote.jsx';

const URL = '/api/payments/automation-settings';

/** `/api/payments/automation-settings`. In the form the numbers are text while being typed. */
interface LateFeeSettings {
  auto_late_fees_enabled: boolean;
  send_emails: boolean;
  flat_fee: string;
  percent_fee: number;
  grace_days: number;
  delinquency_notice_days: number;
  own_rules: string[];
}

type NumberName = 'percent_fee' | 'grace_days' | 'delinquency_notice_days';

type LateFeeForm = Omit<LateFeeSettings, NumberName> & Record<NumberName, number | string> & { kind: string };

/** The form's own values. A flat fee is used before a percentage, so one that is set is the fee charged. */
function toForm(saved: LateFeeSettings): LateFeeForm {
  const flat = centsToAmount(amountToCents(saved.flat_fee));
  return { ...saved, flat_fee: flat, kind: Number(flat) === 0 && Number(saved.percent_fee) > 0 ? 'percent' : 'flat' };
}

/** Only the kind of fee that is chosen is kept, so that the other cannot be charged by surprise. */
function toBody({ kind, own_rules: _ownRules, ...form }: LateFeeForm) {
  return JSON.stringify({
    ...form,
    grace_days: Number(form.grace_days),
    delinquency_notice_days: Number(form.delinquency_notice_days),
    flat_fee: kind === 'flat' ? String(form.flat_fee) : '0',
    percent_fee: kind === 'percent' ? Number(form.percent_fee) : 0,
  });
}

/** Asks first when the next daily run would charge somebody. */
async function agreed(body: string, sendsEmails: boolean) {
  const next = await api<{ applied: number; fee_total_cents: number; emails: number }>(`${URL}/preview`, { method: 'POST', body });
  if (!next.applied) return true;
  return confirmAction({
    title: 'Charge late fees automatically?',
    message: `The next daily run will add late fees totaling ${formatCents(next.fee_total_cents)} to ${next.applied} bill(s) that are already overdue`
      + `${sendsEmails && next.emails ? ` and email ${next.emails} payer(s)` : ''}. A late fee cannot be removed on its own.`,
    confirmLabel: 'Save and charge late fees',
    danger: true,
  });
}

/** What the daily job charges on overdue bills, and when it reminds people who have not paid. */
export default function LateFeesPage() {
  const showToast = useToast();
  const [form, setForm] = useState<LateFeeForm | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => setForm(toForm(await api<LateFeeSettings>(URL))), []);
  const { loadError, reload } = useLoad(load, 'The late fee settings could not be loaded');
  // The fields, the only callers, are rendered once the form is loaded.
  const set = (patch: Partial<LateFeeForm>) => setForm((f) => ({ ...(f as LateFeeForm), ...patch }));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (busy) return;
    setError(null);
    setBusy(true);
    try {
      // The form that submits is rendered once loaded.
      const loaded = form as LateFeeForm;
      const body = toBody(loaded);
      if (loaded.auto_late_fees_enabled && !(await agreed(body, loaded.send_emails))) return;
      setForm(toForm(await api<LateFeeSettings>(URL, { method: 'PUT', body })));
      showToast(loaded.auto_late_fees_enabled ? 'Saved. Late fees are charged automatically.' : 'Saved. Automatic late fees are off.', 'success');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  // number() and check() are called only where the form is loaded, hence the casts.
  const number = (name: NumberName, label: string, limits: React.InputHTMLAttributes<HTMLInputElement>, hint?: string) => (
    <Field label={label} hint={hint} required>
      <input type="number" name={name} {...limits} value={(form as LateFeeForm)[name]} onChange={(e) => set({ [name]: e.target.value })} />
    </Field>
  );
  const check = (name: 'auto_late_fees_enabled' | 'send_emails', label: string) => (
    <label className="check">
      <input type="checkbox" name={name} checked={(form as LateFeeForm)[name]} onChange={(e) => set({ [name]: e.target.checked })} />
      <span>{label}</span>
    </label>
  );

  return (
    <section id="section-automatic-late-fees">
      <div className="gap-below">
        <h1 className="flush">Automatic Late Fees</h1>
        <p className="muted subtitle">Charge overdue bills once a day, without anyone pressing a button.</p>
      </div>
      {loadError && <LoadError message={loadError} onRetry={reload} />}
      {!loadError && !form && <p className="muted" role="status">Loading…</p>}
      {!loadError && form && (
        <form className="card form-stack" onSubmit={save}>
          {check('auto_late_fees_enabled', 'Charge late fees automatically every day')}
          <fieldset className="form-section">
            <legend>Late fee</legend>
            {form.own_rules && form.own_rules.length > 0 && (
              <p className="field-hint">
                {form.own_rules.join(', ')} bills have a late fee rule of their own and do not use this fee. The emails below go out for them too.
              </p>
            )}
            <div className="field-row">
              <Field label="Kind of Fee">
                <select name="kind" value={form.kind} onChange={(e) => set({ kind: e.target.value })}>
                  <option value="flat">Flat dollar fee</option>
                  <option value="percent">Percentage of unpaid balance</option>
                </select>
              </Field>
              {form.kind === 'flat'
                ? (
                  <Field label="Late Fee ($)" hint="Enter 0 to charge no fee and only send reminders." required>
                    <input name="flat_fee" inputMode="decimal" value={form.flat_fee} onChange={(e) => set({ flat_fee: e.target.value })} />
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
            {form.send_emails && number(
              'delinquency_notice_days', 'First Reminder (Days)', { min: 1, max: 180 },
              'Days after the due date. Reminders repeat every 30 days.',
            )}
          </fieldset>
          <p className="field-hint">
            Each bill gets at most one late fee. Contested, dismissed and waived bills are skipped, and so are bills of a module that is turned off.
          </p>
          <FormError error={error} />
          <div className="form-actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>Save Late Fees</BusyButton>
          </div>
        </form>
      )}
    </section>
  );
}
