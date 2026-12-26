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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import ContractorsManagePage from '../ContractorsManagePage.jsx';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const LIST = '/api/permits/contractors';
const oakridge = {
  id: 1,
  license_number: 'GC-100',
  business_name: 'Oakridge Builders',
  license_type: 'General Contractor',
  contact_name: 'Pat',
  email: 'pat@example.com',
  phone: '555-0100',
  address: '1 Elm St',
  license_expires_at: '2031-03-31',
  insurance_carrier: 'Shield Mutual',
  insurance_policy_no: 'P-9',
  insurance_expires_at: '2031-04-30',
  bond_amount: '$50,000',
  bond_expires_at: '2031-05-31',
  status: 'active',
  notes: '',
  documents: [],
  compliant: true,
  expiring_soon: false,
  compliance_issues: [],
};
const sams = {
  ...oakridge,
  id: 2,
  license_number: 'EL-200',
  business_name: 'Sam Electric',
  license_type: 'Electrical',
  contact_name: 'Sam',
  license_expires_at: '2020-01-31',
  insurance_carrier: '',
  insurance_expires_at: '',
  bond_expires_at: '',
  status: 'suspended',
  compliant: false,
  compliance_issues: ["The registration is suspended", 'License expired on 2020-01-31'],
};
const certificate = {
  id: 11, contractor_id: 1, doc_category: 'Certificate of Insurance', title: 'coi.pdf', filename: 'coi.pdf', revision_round: 2, is_superseded: false,
};

const serve = (routes) => serveApi(mockApi, { [LIST]: [oakridge, sams], ...routes });
const show = (props) => render(<ToastProvider><ContractorsManagePage {...props} /></ToastProvider>);
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const rowOf = async (name) => (await screen.findByText(name, { selector: 'strong' })).closest('tr');
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(rowAction(name));
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/');
});

describe('the contractor directory', () => {
  it('shows who may pull permits, who is blocked and why', async () => {
    serve({ [LIST]: [{ ...oakridge, expiring_soon: true }, sams, { ...sams, id: 3, business_name: 'Elm Roofing' }] });
    show();
    const ok = await rowOf('Oakridge Builders');
    expect(ok).toHaveTextContent('GC-100');
    expect(ok).toHaveTextContent('Pat · 555-0100 · pat@example.com');
    expect(ok).toHaveTextContent('License Exp: 31 Mar 2031');
    expect(ok).toHaveTextContent('COI Exp: 30 Apr 2031 (Shield Mutual)');
    expect(ok).toHaveTextContent('Bond Exp: 31 May 2031 ($50,000)');
    expect(ok).toHaveTextContent('Compliant (Expiring Soon)');
    const blocked = await rowOf('Sam Electric');
    expect(blocked).toHaveTextContent("BlockedThe registration is suspended; License expired on 2020-01-31");
    expect(blocked).toHaveTextContent('COI Exp: —');
    expect(screen.getByText('Compliant: 1')).toBeInTheDocument();
    expect(screen.getByText('Expiring ≤ 30d: 1')).toBeInTheDocument();
    expect(screen.getByText('Blocked / Non-Compliant: 2')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: 'Registered Directory (3)' })).toBeInTheDocument();
  });

  it('asks the server for the search and the status together', async () => {
    serve({ [`${LIST}?q=elm+%26+co&status=suspended`]: [sams] });
    show();
    await rowOf('Oakridge Builders');
    type('Status Filter', 'suspended');
    type('Search license #, business, contact', ' elm & co ');
    await waitFor(() => expect(screen.queryByText('Oakridge Builders')).toBeNull());
    expect(await rowOf('Sam Electric')).toBeInTheDocument();
  });

  it('keeps the newest search when an older one answers late', async () => {
    let answerOld;
    serve({
      [`${LIST}?q=o`]: () => new Promise((resolve) => { answerOld = resolve; }),
      [`${LIST}?q=os`]: [sams],
    });
    show();
    await rowOf('Oakridge Builders');
    type('Search license #, business, contact', 'o');
    await waitFor(() => expect(answerOld).toBeTypeOf('function'));
    type('Search license #, business, contact', 'os');
    await waitFor(() => expect(screen.queryByText('Oakridge Builders')).toBeNull());
    await act(async () => { answerOld([oakridge]); });
    expect(screen.getByText('Sam Electric')).toBeInTheDocument();
    expect(screen.queryByText('Oakridge Builders')).toBeNull();
  });

  it('does not say that nothing matches while the list is loading', async () => {
    let finish;
    serve({ [LIST]: () => new Promise((resolve) => { finish = resolve; }) });
    show();
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByText(/match your filter/)).not.toBeInTheDocument();
    finish([]);
    expect(await screen.findByText(/match your filter/)).toBeInTheDocument();
  });

  it('says when nothing matches', async () => {
    serve({ [LIST]: [] });
    show();
    expect(await screen.findByText('No contractor or business licenses match your filter.')).toBeInTheDocument();
  });

  it('shows why the list could not be loaded and loads it on Try Again', async () => {
    let rows = new Error('Database is down');
    serve({ [LIST]: () => rows });
    show();
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
    rows = [oakridge];
    click('Try Again');
    expect(await rowOf('Oakridge Builders')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
  });

  it('lists the permits of one contractor and hides them again', async () => {
    serve({
      [`${LIST}/1/permits`]: [{ id: 42, permit_number: 'PRM-42', permit_type_name: 'Building', property_address: '5 Elm St', status: 'under_review' }],
      [`${LIST}/2/permits`]: [],
    });
    show();
    await rowOf('Oakridge Builders');
    click('Permits for Oakridge Builders');
    const link = await screen.findByRole('link', { name: 'PRM-42 · 5 Elm St (Under Review)' });
    expect(link).toHaveAttribute('href', '/app/permits-review/42');
    click('Hide Permits for Oakridge Builders');
    expect(screen.queryByRole('link', { name: /PRM-42/ })).toBeNull();
    click('Permits for Sam Electric');
    expect(await screen.findByText('No permits linked to this contractor registration yet.')).toBeInTheDocument();
  });

  it('shows why the permits of a contractor could not be loaded', async () => {
    serve({ [`${LIST}/1/permits`]: new Error('Contractor not found') });
    show();
    await rowOf('Oakridge Builders');
    click('Permits for Oakridge Builders');
    await message('Contractor not found');
    expect(screen.queryByText('Loading permits…')).not.toBeInTheDocument();
    serve({ [`${LIST}/1/permits`]: [] });
    click('Permits for Oakridge Builders');
    expect(await screen.findByText('No permits linked to this contractor registration yet.')).toBeInTheDocument();
  });

  it('deletes a license only after confirmation', async () => {
    let rows = [oakridge, sams];
    serve({ [LIST]: () => rows, [`DELETE ${LIST}/2`]: () => { rows = [oakridge]; return { deleted: true, id: 2 }; } });
    show();
    await rowOf('Sam Electric');
    click('Delete contractor Sam Electric');
    expect(await screen.findByRole('dialog', { name: 'Delete license "EL-200"?' })).toBeInTheDocument();
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${LIST}/2`)).toHaveLength(0);

    click('Delete contractor Sam Electric');
    await answer('Delete');
    await waitFor(() => expect(screen.queryByText('Sam Electric')).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${LIST}/2`)).toHaveLength(1);
    expect(screen.getByText('Oakridge Builders')).toBeInTheDocument();
  });
});

describe('a revoked registration', () => {
  it('can be filtered for, shown in the edit form and set to another status', async () => {
    const revoked = { ...sams, status: 'revoked', compliance_issues: ["The registration is revoked"] };
    serve({ [LIST]: [revoked], [`${LIST}?status=revoked`]: [revoked], [`PATCH ${LIST}/2`]: { ...revoked, status: 'active' } });
    show();
    await rowOf('Sam Electric');
    type('Status Filter', 'revoked');
    await waitFor(() => expect(apiCalls(mockApi, 'GET', `${LIST}?status=revoked`).length).toBeGreaterThan(0));
    await rowOf('Sam Electric');
    click('Edit contractor Sam Electric');
    expect(screen.getByLabelText('Status')).toHaveValue('revoked');
    type('Status', 'active');
    click('Save License');
    await waitFor(() => expect(sentBodies(mockApi, 'PATCH', `${LIST}/2`)).toEqual([expect.objectContaining({ status: 'active' })]));
  });
});

describe('renewal reminders', () => {
  const due = { [`GET ${LIST}/reminders-due`]: { to_email: 3, without_email: 2 } };

  it('says how many people will be emailed, and sends nothing until that is confirmed', async () => {
    serve(due);
    show();
    await rowOf('Oakridge Builders');
    click('Send 30-Day Renewal Reminders');
    const dialog = await screen.findByRole('dialog', { name: 'Send reminders now?' });
    expect(dialog).toHaveTextContent('This sends 3 reminder emails at once. 2 more are due but have no email address.');
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(apiCalls(mockApi, 'POST', `${LIST}/send-reminders`)).toHaveLength(0);
  });

  it('says that there is nobody to email', async () => {
    serve({ [`GET ${LIST}/reminders-due`]: { to_email: 0, without_email: 1 } });
    show();
    await rowOf('Oakridge Builders');
    click('Send 30-Day Renewal Reminders');
    await message('There is nobody to email. 1 more is due but has no email address.');
    expect(apiCalls(mockApi, 'POST', `${LIST}/send-reminders`)).toHaveLength(0);
  });

  it('reports how many were sent and how many contractors have no email', async () => {
    serve({ ...due, [`POST ${LIST}/send-reminders`]: { sent_count: 3, skipped_count: 2, recipients: [] } });
    show();
    await rowOf('Oakridge Builders');
    click('Send 30-Day Renewal Reminders');
    await answer('Send Reminders');
    await message('Sent 3 reminder(s) (2 missing email)');
    expect(apiCalls(mockApi, 'POST', `${LIST}/send-reminders`)).toHaveLength(1);
  });

  it('says beforehand that email is off, and what was not sent', async () => {
    serve({
      ...due,
      '/api/notifications/mail-status': { configured: false },
      [`POST ${LIST}/send-reminders`]: { sent_count: 0, skipped_count: 0, unsent_count: 2, recipients: [] },
    });
    show();
    await rowOf('Oakridge Builders');
    expect(await screen.findByText('Outgoing email is not set up, so no renewal reminders can be sent.')).toBeInTheDocument();
    click('Send 30-Day Renewal Reminders');
    await answer('Send Reminders');
    await message('Sent 0 reminder(s) (2 not sent: check outgoing email)');
  });

  it('shows why they were not sent', async () => {
    serve({ ...due, [`POST ${LIST}/send-reminders`]: new Error('Contractor renewal reminders were recently sent.') });
    show();
    await rowOf('Oakridge Builders');
    click('Send 30-Day Renewal Reminders');
    await answer('Send Reminders');
    expect(await screen.findByRole('alert')).toHaveTextContent('Contractor renewal reminders were recently sent.');
  });
});

describe('registering a contractor', () => {
  const openForm = async () => {
    show();
    await screen.findByRole('tab', { name: 'Registered Directory (2)' });
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Contractor' }));
  };

  it('does not send a bond that is not an amount', async () => {
    serve({ [LIST]: () => [oakridge, sams] });
    await openForm();
    type('License Number (required)', 'PL-300');
    type('Business / Contractor Name (required)', 'Elm Plumbing');
    type('Bond Amount', 'abc');
    click('Add Contractor License');
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter one amount');
    expect(sentBodies(mockApi, 'POST', LIST)).toEqual([]);
  });

  it('sends every field, without stray spaces, and returns to the directory', async () => {
    let rows = [oakridge, sams];
    serve({ [LIST]: () => rows, [`POST ${LIST}`]: () => { rows = [...rows, { ...oakridge, id: 3, business_name: 'Elm Plumbing' }]; return rows[2]; } });
    await openForm();
    type('License Number (required)', ' PL-300 ');
    type('Business / Contractor Name (required)', ' Elm Plumbing ');
    type('License Type', 'Plumbing');
    type('Status', 'pending');
    type('Primary Contact', ' Sam ');
    type('Email', 'sam@example.com');
    type('Phone', ' 555-0101 ');
    type('Address', ' 2 Elm St ');
    type('License Expiration', '2031-01-01');
    type('Insurance Carrier', ' Shield Mutual ');
    type('Policy #', ' P-1 ');
    type('COI / Insurance Exp.', '2031-02-02');
    type('Bond Amount', ' $10,000 ');
    type('Bond Expiration', '2031-03-03');
    type('Notes', ' Call first ');
    click('Add Contractor License');
    expect(await rowOf('Elm Plumbing')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', LIST)).toEqual([{
      license_number: 'PL-300',
      business_name: 'Elm Plumbing',
      license_type: 'Plumbing',
      status: 'pending',
      contact_name: 'Sam',
      email: 'sam@example.com',
      phone: '555-0101',
      address: '2 Elm St',
      license_expires_at: '2031-01-01',
      insurance_carrier: 'Shield Mutual',
      insurance_policy_no: 'P-1',
      insurance_expires_at: '2031-02-02',
      bond_amount: '$10,000',
      bond_expires_at: '2031-03-03',
      notes: 'Call first',
    }]);
    await message('Contractor license added');
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Contractor' }));
    expect(screen.getByLabelText('License Number (required)')).toHaveValue('');
  });

  it('sends nothing for a name or number that is only spaces', async () => {
    serve({});
    await openForm();
    type('License Number (required)', 'PL-300');
    type('Business / Contractor Name (required)', '   ');
    click('Add Contractor License');
    await act(async () => {});
    expect(apiCalls(mockApi, 'POST', LIST)).toHaveLength(0);
  });

  it('keeps what was typed when the license number is taken', async () => {
    serve({ [`POST ${LIST}`]: new Error('License number GC-100 already exists') });
    await openForm();
    type('License Number (required)', 'GC-100');
    type('Business / Contractor Name (required)', 'Elm Plumbing');
    click('Add Contractor License');
    expect(await screen.findByRole('alert')).toHaveTextContent('License number GC-100 already exists');
    expect(screen.getByLabelText('License Number (required)')).toHaveValue('GC-100');
    expect(screen.getByLabelText('Business / Contractor Name (required)')).toHaveValue('Elm Plumbing');
  });

  it('marks the field the server refused', async () => {
    const refused = Object.assign(new Error('Enter a valid email address'), {
      status: 422, detail: [{ loc: ['body', 'email'], msg: 'Value error, Enter a valid email address' }],
    });
    serve({ [`POST ${LIST}`]: refused });
    await openForm();
    type('License Number (required)', 'PL-300');
    type('Business / Contractor Name (required)', 'Elm Plumbing');
    type('Email', 'sam@example');
    click('Add Contractor License');
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveAttribute('aria-invalid', 'true'));
    await waitFor(() => expect(screen.getByLabelText('Email')).toHaveFocus());
  });
});

describe('editing a contractor', () => {
  it('starts from the saved record and sends only what changed', async () => {
    let rows = [oakridge, sams];
    serve({ [LIST]: () => rows, [`PATCH ${LIST}/1`]: () => { rows = [{ ...oakridge, phone: '555-0199' }, sams]; return rows[0]; } });
    show();
    await rowOf('Oakridge Builders');
    click('Edit contractor Oakridge Builders');
    expect(screen.getByRole('heading', { name: 'Edit Contractor / Business License' })).toBeInTheDocument();
    expect(screen.getByLabelText('License Expiration')).toHaveValue('2031-03-31');
    expect(screen.getByLabelText('Bond Amount')).toHaveValue('$50,000');
    type('Phone', '555-0199');
    type('Bond Expiration', '');
    click('Save License');
    expect(await rowOf('Oakridge Builders')).toHaveTextContent('555-0199');
    expect(sentBodies(mockApi, 'PATCH', `${LIST}/1`)).toEqual([{ phone: '555-0199', bond_expires_at: '' }]);
    await message('Contractor license updated');
    expect(screen.getByRole('tab', { name: '+ Register Contractor' })).toBeInTheDocument();
  });

  it('keeps the changes when saving is refused', async () => {
    serve({ [`PATCH ${LIST}/1`]: new Error('Contractor license number already exists') });
    show();
    await rowOf('Oakridge Builders');
    click('Edit contractor Oakridge Builders');
    type('License Number (required)', 'EL-200');
    click('Save License');
    expect(await screen.findByRole('alert')).toHaveTextContent('Contractor license number already exists');
    expect(screen.getByLabelText('License Number (required)')).toHaveValue('EL-200');
    expect(screen.getByRole('button', { name: 'Save License' })).not.toHaveAttribute('aria-disabled');
  });

  it('drops the changes on Cancel, so the next registration starts empty', async () => {
    serve({});
    show();
    await rowOf('Oakridge Builders');
    click('Edit contractor Oakridge Builders');
    type('Phone', '555-0199');
    click('Cancel');
    expect(await rowOf('Oakridge Builders')).toHaveTextContent('555-0100');
    expect(mockApi.mock.calls.every(([, opts]) => !opts?.method)).toBe(true);
    fireEvent.click(screen.getByRole('tab', { name: '+ Register Contractor' }));
    expect(screen.getByLabelText('Phone')).toHaveValue('');
    expect(screen.getByRole('button', { name: 'Add Contractor License' })).toBeInTheDocument();
  });

  it('shows the documents of the contractor being edited', async () => {
    serve({ [LIST]: [{ ...oakridge, documents: [certificate] }, sams] });
    show();
    await rowOf('Oakridge Builders');
    click('Edit contractor Oakridge Builders');
    expect(screen.getByRole('link', { name: /coi\.pdf/ })).toBeInTheDocument();
    click('Cancel');
    click('Edit contractor Sam Electric');
    expect(screen.getByText('No documents uploaded yet.')).toBeInTheDocument();
  });
});

describe('contractor documents', () => {
  const upload = (row, file) => fireEvent.change(row.querySelector('input[type=file]'), { target: { files: [file] } });

  it('links to the file and shows its version', async () => {
    serve({ [LIST]: [{ ...oakridge, documents: [certificate] }] });
    show();
    const row = await rowOf('Oakridge Builders');
    expect(within(row).getByRole('link', { name: /coi\.pdf/ })).toHaveAttribute('href', `${LIST}/1/documents/11/download`);
    expect(row).toHaveTextContent('Certificate of Insurancev2');
  });

  it('uploads the file under the chosen category and replaces the previous one', async () => {
    let rows = [oakridge];
    serve({
      [LIST]: () => rows,
      [`POST ${LIST}/1/documents`]: () => {
        rows = [{ ...oakridge, documents: [{ ...certificate, doc_category: 'Surety Bond', filename: 'bond.pdf' }] }];
        return rows[0];
      },
    });
    show();
    const row = await rowOf('Oakridge Builders');
    type('Document category for Oakridge Builders', 'Surety Bond');
    const file = new File(['x'], 'bond.pdf', { type: 'application/pdf' });
    upload(row, file);
    expect(await screen.findByRole('link', { name: /bond\.pdf/ })).toBeInTheDocument();
    await message('Surety Bond uploaded');
    const [[, { body }]] = apiCalls(mockApi, 'POST', `${LIST}/1/documents`);
    expect(Object.fromEntries(body)).toEqual({ file, doc_category: 'Surety Bond', supersede_existing: 'true' });
  });

  it('shows why an upload was refused', async () => {
    serve({ [`POST ${LIST}/1/documents`]: new Error('File exceeds 50 MB limit') });
    show();
    upload(await rowOf('Oakridge Builders'), new File(['x'], 'big.pdf'));
    expect(await screen.findByRole('alert')).toHaveTextContent('File exceeds 50 MB limit');
  });

  it('marks a document superseded and restores it', async () => {
    let doc = certificate;
    serve({
      [LIST]: () => [{ ...oakridge, documents: [doc] }],
      [`PATCH ${LIST}/1/documents/11/supersede`]: () => { doc = { ...doc, is_superseded: !doc.is_superseded }; return {}; },
    });
    show();
    await rowOf('Oakridge Builders');
    click('Supersede coi.pdf');
    const restore = await screen.findByRole('button', { name: 'Restore coi.pdf' });
    expect(screen.getByText('Superseded')).toBeInTheDocument();
    fireEvent.click(restore);
    expect(await screen.findByRole('button', { name: 'Supersede coi.pdf' })).toBeInTheDocument();
    expect(apiCalls(mockApi, 'PATCH', `${LIST}/1/documents/11/supersede`)).toHaveLength(2);
  });

  it('removes a document only after confirmation', async () => {
    let documents = [certificate];
    serve({
      [LIST]: () => [{ ...oakridge, documents }],
      [`DELETE ${LIST}/1/documents/11`]: () => { documents = []; return {}; },
    });
    show();
    await rowOf('Oakridge Builders');
    click('Remove document coi.pdf');
    const dialog = await screen.findByRole('dialog', { name: 'Remove "coi.pdf" from Oakridge Builders?' });
    expect(dialog).toHaveTextContent('The file is deleted permanently.');
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${LIST}/1/documents/11`)).toHaveLength(0);

    click('Remove document coi.pdf');
    await answer('Remove');
    await waitFor(() => expect(screen.queryByRole('link', { name: /coi\.pdf/ })).toBeNull());
    expect(apiCalls(mockApi, 'DELETE', `${LIST}/1/documents/11`)).toHaveLength(1);
    await message('Document removed');
  });
});

describe('a registration waiting for approval', () => {
  const waiting = { ...oakridge, status: 'pending' };

  it('is approved from its row once confirmed', async () => {
    let current = waiting;
    serve({ [LIST]: () => [current], [`PATCH ${LIST}/1`]: () => { current = oakridge; return oakridge; } });
    show();
    expect(await rowOf('Oakridge Builders')).toHaveTextContent('Pending approval');
    fireEvent.click(screen.getByRole('button', { name: 'Approve Oakridge Builders' }));
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(sentBodies(mockApi, 'PATCH', `${LIST}/1`)).toEqual([]);
    fireEvent.click(screen.getByRole('button', { name: 'Approve Oakridge Builders' }));
    await answer('Approve');
    await message('Oakridge Builders approved');
    expect(sentBodies(mockApi, 'PATCH', `${LIST}/1`)).toEqual([{ status: 'active' }]);
    await waitFor(() => expect(screen.queryByText('Pending approval')).toBeNull());
  });

  it('says why it could not be approved', async () => {
    serve({ [LIST]: [waiting], [`PATCH ${LIST}/1`]: () => { throw new Error('License number missing'); } });
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Approve Oakridge Builders' }));
    await answer('Approve');
    await message('License number missing');
  });

  it('is the only kind with an Approve button', async () => {
    serve({});
    show();
    await rowOf('Sam Electric');
    expect(screen.queryByRole('button', { name: /^Approve/ })).toBeNull();
  });
});
