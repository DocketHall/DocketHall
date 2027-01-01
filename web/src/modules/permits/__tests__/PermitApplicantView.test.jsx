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
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApplySteps } from '../apply/ApplyIntro.jsx';
import { prerequisiteChoices, permitName } from '../apply/prerequisites.js';
import { unfinished } from '../apply/useAnswerCheck.js';
import ApplicantStatus from '../workspace/ApplicantStatus.jsx';

describe('what the applicant can pay', () => {
  const permit = { id: 42, permit_number: 'PRM-42', status: 'approved', payment_text: 'Unpaid', fee_amount: '40', fee_summary: { balance_due_cents: 4000 }, applicant_name: 'Pat Lee' };
  const show = (pay, over) => render(<ApplicantStatus permit={{ ...permit, ...over }} amountDue="$40.00" startPermitCheckout={vi.fn()} {...pay} />);
  const button = () => screen.queryByRole('button', { name: 'Pay Fee Online ($40.00)' });
  const link = () => screen.queryByRole('link', { name: /^Pay Fee Online \(\$40\.00\)/ });
  const elsewhere = 'https://secure.cpteller.com/terminal/portal/?op=X';

  it('goes to the city\'s own payment page where it has one, with what is owed', () => {
    show({ externalPayUrl: elsewhere });
    expect(button()).toBeNull();
    const address = new URL(link().href);
    expect(address.host).toBe('secure.cpteller.com');
    expect([...address.searchParams.values()]).toEqual(expect.arrayContaining(['PRM-42', '40.00']));
  });

  it('is never offered in two places', () => {
    show({ paymentsEnabled: true, externalPayUrl: elsewhere });
    expect(button()).toBeInTheDocument();
    expect(link()).toBeNull();
  });

  it.each([[{ paymentsEnabled: true }], [{ externalPayUrl: elsewhere }], [{ payInstructions: 'Mail a check' }]])('is not offered when nothing is owed: %o', (pay) => {
    show({ ...pay, amountDue: '' });
    expect(button() || link()).toBeNull();
    expect(screen.queryByText('Other ways to pay:')).toBeNull();
  });

  it('is only the counter where the city takes nothing online', () => {
    show({});
    expect(button() || link()).toBeNull();
    expect(screen.getByText('Other ways to pay:').parentElement).toHaveTextContent(/PRM-42\.$/);
  });

  it('says when the fee is on a bill', () => {
    show({}, { fee_on_bill: { text: 'It is on bill PER-9.' } });
    expect(screen.getByText('Fee:').parentElement).toHaveTextContent('$40.00 (Unpaid) It is on bill PER-9.');
  });
});

describe('the steps of an application', () => {
  const filled = { permit_type_id: '1', permit_use_id: '2', property_address: '1 Elm St', project_description: 'Deck', estimated_value: '', accepted_terms: true };
  const steps = (answers, props) => {
    const { unmount } = render(<ApplySteps answers={{ ...filled, ...answers }} checking={false} isAnnualLicense={false} documentsMissing={false} {...props} />);
    const said = screen.getAllByRole('listitem').map((li) => li.textContent.match(/(Current step|Done|Documents missing)/g)?.join() || '');
    unmount();
    return said;
  };

  it.each([
    ['nothing chosen', { permit_type_id: '', permit_use_id: '', property_address: '', project_description: '', accepted_terms: false }, {}, ['Current step', '', '', '']],
    ['a type but not what it is for', { permit_use_id: '' }, {}, ['Current step', 'Done', 'Done', '']],
    ['no address', { property_address: ' ' }, {}, ['Done', 'Current step', 'Done', '']],
    ['no address on a license for the year', { property_address: '' }, { isAnnualLicense: true }, ['Done', 'Done', 'Current step', '']],
    ['no description', { project_description: ' ' }, {}, ['Done', 'Current step', 'Done', '']],
    ['two amounts for the value', { estimated_value: '5 to 10' }, {}, ['Done', 'Current step', 'Done', '']],
    ['terms not accepted', { accepted_terms: false }, {}, ['Done', 'Done', 'Current step', '']],
    ['the answers read back', {}, { checking: true }, ['Done', 'Done', 'Done', 'Current step']],
    ['the answers read back without a document', {}, { checking: true, documentsMissing: true }, ['Done', 'Done', 'Documents missing', 'Current step']],
  ])('say where it is with %s', (_, answers, props, said) => {
    expect(steps(answers, props)).toEqual(said);
  });

  it('are not read back before the permit, its use and one value are chosen', () => {
    expect(unfinished(filled)).toBeNull();
    expect(unfinished({ ...filled, permit_type_id: '', permit_use_id: '', estimated_value: '5 to 10' }).detail.map(({ loc }) => loc[1]))
      .toEqual(['permit_type_id', 'permit_use_id', 'estimated_value']);
  });
});

describe('the permits that one can depend on', () => {
  const other = { id: 41, permit_number: 'PRM-41', permit_type_name: 'Variance', status: 'approved' };
  const draft = (...linked_permits) => ({ permit: { id: 42, linked_permits } });

  it('never include itself, and the saved one is there once', () => {
    const saved = { permit_id: 40, direction: 'prerequisite', permit_number: 'PRM-40' };
    const ids = (...given) => prerequisiteChoices(...given).map(({ id }) => id);
    expect(ids(null, [other])).toEqual([41]);
    expect(ids(draft(), [{ ...other, id: 42 }, other])).toEqual([41]);
    expect(ids(draft(saved), [other])).toEqual([40, 41]);
    expect(ids(draft({ ...saved, permit_id: 41 }), [{ ...other, id: 39 }, other])).toEqual([39, 41]);
  });

  it('are named with their status and project', () => {
    expect(permitName(other)).toBe('PRM-41 — Variance (Approved)');
    expect(permitName({ ...other, project_name: 'Barn' })).toBe('PRM-41 — Variance (Approved) [Barn]');
  });
});
