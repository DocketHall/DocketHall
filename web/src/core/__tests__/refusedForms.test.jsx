/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

/* Forms that keep what was typed when the server refuses it, and that save it at the next try. */

import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi, sentBody } from '../../test/api.js';
import BillingManagePage from '../BillingManagePage.jsx';
import ModuleNotificationsCard from '../ModuleNotificationsCard.jsx';
import PaymentReversalsCard from '../PaymentReversalsCard.jsx';
import SetupWizardModal from '../SetupWizardModal.jsx';
import UnappliedPaymentsCard from '../UnappliedPaymentsCard.jsx';
import ProfileCard from '../myAccount/ProfileCard.jsx';
import TwoFactorCard from '../myAccount/TwoFactorCard.jsx';
import PasswordDialog from '../shell/PasswordDialog.jsx';
import { ToastProvider } from '../toast.jsx';
import { pressEscape } from '../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

/** Answers `path` with a refusal the first time, and with `answer` after that. Returns what was sent. */
function refuseOnce(path, answer, others = {}) {
  let refused = false;
  serveApi(mockApi, {
    ...others,
    [path]: () => {
      if (refused) return answer;
      refused = true;
      throw new Error('The server said no.');
    },
  }, { fallback: [], anyQuery: true });
  const [method, address] = path.split(' ');
  return () => mockApi.mock.calls.filter(([p, o]) => p === address && o?.method === method).map(([, o]) => sentBody(o));
}

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const refusal = () => screen.findByText('The server said no.');
const show = (part) => render(<ToastProvider>{part}</ToastProvider>);

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/license-fees');
});

describe('after a refusal', () => {
  it('a held payment keeps its note', async () => {
    const sent = refuseOnce('POST /api/payments/unapplied/7/resolve', { ok: true }, { '/api/payments/unapplied': [
      { id: 7, item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', currency: 'usd', reason: 'bill is waived', session_id: 'cs_1' },
    ] });
    show(<UnappliedPaymentsCard />);
    fireEvent.click(await screen.findByRole('button', { name: /^Resolve payment/ }));
    type('What was done?', 'other');
    type(/^Note/, ' Called ');
    press('Save');
    await refusal();
    expect(screen.getByLabelText(/^Note/)).toHaveValue(' Called ');
    press('Save');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Save' })).toBeNull());
    expect(sent()[1]).toEqual({ action: 'other', note: 'Called' });
  });

  it('a disputed payment keeps what was done', async () => {
    const sent = refuseOnce('POST /api/payments/reversals/3/resolve', { ok: true }, { '/api/payments/reversals': [
      { id: 3, kind: 'dispute', item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', created_at: '2026-01-01T00:00:00Z' },
    ] });
    show(<PaymentReversalsCard />);
    fireEvent.click((await screen.findAllByRole('button')).at(-1));
    type(/^What was done/, 'Reopened the bill');
    press('Save');
    await refusal();
    expect(screen.getByLabelText(/^What was done/)).toHaveValue('Reopened the bill');
    press('Save');
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Save' })).toBeNull());
    expect(sent()[1]).toEqual({ note: 'Reopened the bill' });
  });

  it('the profile keeps its changes', async () => {
    const user = { username: 'pat', first_name: 'Pat', last_name: 'Lee', email: 'pat@example.com', phone: '' };
    const sent = refuseOnce('PUT /api/my-account/profile', { ...user, id: 1, role: 'resident', email_verified: true });
    show(<ProfileCard user={user} />);
    press('Save Profile');
    expect(await screen.findByText('No changes to save')).toBeInTheDocument();
    type('First Name', ' Patrice ');
    press('Save Profile');
    await refusal();
    expect(screen.getByLabelText('First Name')).toHaveValue(' Patrice ');
    press('Save Profile');
    expect(await screen.findByText('Profile updated')).toBeInTheDocument();
    expect(sent()).toEqual([{ first_name: 'Patrice' }, { first_name: 'Patrice' }]);
  });

  it('the two-factor form keeps its fields, and is empty once it is off', async () => {
    const onChanged = vi.fn(async () => {});
    const sent = refuseOnce('POST /api/auth/totp/disable', { totp_enabled: false });
    show(<TwoFactorCard enabled loaded onChanged={onChanged} />);
    type(/^Password/, 'secret');
    type(/code/i, '123456');
    const submit = screen.getByLabelText(/^Password/).closest('form');
    fireEvent.submit(submit);
    await refusal();
    expect(screen.getByLabelText(/^Password/)).toHaveValue('secret');
    fireEvent.submit(submit);
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(screen.getByLabelText(/^Password/)).toHaveValue('');
    expect(sent()[1]).toEqual({ password: 'secret', code: '123456' });
  });

  it('the password dialog keeps the passwords, and is empty once they are changed', async () => {
    const sent = refuseOnce('POST /api/change-password', { ok: true });
    show(<PasswordDialog me={{ min_password_length: 8 }} onClose={() => {}} />);
    type(/^Current password/, 'first');
    type(/^New password/, 'Another-Secret-7');
    type(/^Confirm/, 'Another-Secret-8');
    press('Update Password');
    expect(await screen.findByText('New passwords do not match.')).toBeInTheDocument();
    expect(sent()).toEqual([]);
    type(/^Confirm/, 'Another-Secret-7');
    press('Update Password');
    await refusal();
    expect(screen.getByLabelText(/^Current password/)).toHaveValue('first');
    press('Update Password');
    expect(await screen.findByText('Password updated.')).toBeInTheDocument();
    expect(screen.getByLabelText(/^Current password/)).toHaveValue('');
    expect(sent()[1]).toEqual({ current_password: 'first', new_password: 'Another-Secret-7' });
  });

  it('the notification rules keep what was chosen', async () => {
    const routing = { rules: { filed: { gavel_enabled: true, email_enabled: true, user_ids: [], extra_emails: '' } } };
    const sent = refuseOnce('PUT /api/integrations/notifications/complaints', routing, {
      '/api/integrations/notifications/complaints': routing,
      '/api/integrations/notifications': routing,
    });
    show(<ModuleNotificationsCard moduleId="complaints" events={[{ key: 'filed', label: 'Complaint filed' }]} />);
    const extra = await screen.findByLabelText(/additional|extra|other/i);
    fireEvent.change(extra, { target: { value: 'clerk@example.com' } });
    fireEvent.submit(extra.closest('form'));
    await refusal();
    expect(extra).toHaveValue('clerk@example.com');
    fireEvent.submit(extra.closest('form'));
    expect(await screen.findByText('Notification routing saved')).toBeInTheDocument();
    expect(sent()[1].rules.filed).toMatchObject({ extra_emails: 'clerk@example.com', gavel_enabled: true });
  });
});

describe('billing', () => {
  const BILL = {
    id: 1, bill_type: 'license', reference_number: 'LIC-1', amount_due: '$100.00', balance_due: '$100.00', amount_paid: '',
    payment_status: 'unpaid', due_date: '2026-12-01', payer_name: 'Pat', dispute_status: '',
  };

  it('keeps a payment that was refused', async () => {
    const sent = refuseOnce('POST /api/payments/bills/1/record-payment', BILL, { '/api/payments/bills': [BILL] });
    show(<BillingManagePage fixedBillType="license" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill LIC-1' }));
    type(/^Payment Amount/, ' 40 ');
    press('Record Payment');
    await refusal();
    expect(screen.getByLabelText(/^Payment Amount/)).toHaveValue(' 40 ');
    press('Record Payment');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(sent()[1]).toEqual({ payment_amount: '40', payment_method: 'check', payment_ref: '' });
  });

  it('keeps a half-filled bill through a refusal and a change of tab, and starts blank after it is saved', async () => {
    const sent = refuseOnce('POST /api/payments/bills', BILL, { '/api/payments/bills': [BILL] });
    show(<BillingManagePage fixedBillType="license" />);
    const open = async (name) => fireEvent.click(await screen.findByRole('tab', { name }));
    await open(/Create/);
    type(/^Total Amount Due/, '75');
    type(/^Line Items/, 'Permit: $70\nStamp');
    const create = () => fireEvent.click(within(screen.getByRole('tabpanel')).getByRole('button', { name: 'Create License Bill or Fee' }));
    create();
    await refusal();
    await open(/^Bills & Ledger/);
    await open(/Create/);
    expect(screen.getByLabelText(/^Total Amount Due/)).toHaveValue('75');
    create();
    await waitFor(() => expect(sent()).toHaveLength(2));
    expect(sent()[1]).toMatchObject({ bill_type: 'license', amount_due: '75', line_items: [{ label: 'Permit', amount: '$70' }, { label: 'Stamp', amount: '' }] });
    await screen.findByText('LIC-1');
    await open(/Create/);
    expect(screen.getByLabelText(/^Total Amount Due/)).toHaveValue('');
  });

  it('keeps the late fee when it was refused and another tab was opened', async () => {
    const sent = refuseOnce('POST /api/payments/bills/apply-late-fees', { applied: 0, emailed: 0, left_out: '' }, { '/api/payments/bills': [BILL] });
    show(<BillingManagePage fixedBillType="license" />);
    fireEvent.click(await screen.findByRole('tab', { name: /Late Fees/ }));
    type(/^Bill Type/, 'misc');
    type(/^Overdue Late Fee/, '15');
    press('Apply Late Fees to Overdue Bills');
    await refusal();
    fireEvent.click(screen.getByRole('tab', { name: /^Bills & Ledger/ }));
    fireEvent.click(screen.getByRole('tab', { name: /Late Fees/ }));
    expect(screen.getByLabelText(/^Overdue Late Fee/)).toHaveValue('15');
    press('Apply Late Fees to Overdue Bills');
    await waitFor(() => expect(sent()).toHaveLength(2));
    expect(sent()[1]).toEqual({ bill_type: 'misc', flat_fee: '15', send_emails: false });
  });
});

it('the setup wizard asks about the city’s name that was typed, also from a later step', async () => {
  serveApi(mockApi, { '/api/branding': { city_title: 'Millbrook', home_heading: '', city_timezone: '' } }, { fallback: {}, anyQuery: true });
  const onClose = vi.fn();
  show(<SetupWizardModal onClose={onClose} onNavigate={vi.fn()} />);
  fireEvent.change(await screen.findByDisplayValue('Millbrook'), { target: { value: 'Millbrook City' } });
  press(/2\. Modules/);
  pressEscape();
  expect(await screen.findByRole('button', { name: /Stay|Keep/ })).toBeInTheDocument();
  expect(onClose).not.toHaveBeenCalled();
  press(/Stay|Keep/);
  await waitFor(() => expect(screen.getAllByRole('dialog')).toHaveLength(1));
  press(/1\. City Identity/);
  expect(screen.getByDisplayValue('Millbrook City')).toBeInTheDocument();
});
