/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import PermitAlerts from '../workspace/PermitAlerts.jsx';
import ApplicantSummary from '../workspace/ApplicantSummary.jsx';

const permit = { id: 42, status: 'submitted', applicant_name: 'Jane Resident', contractor_name: 'North Builders', contractor_license: 'GC-1' };
const contractorCheck = { matched: true, compliant: true, issues: [], contractor: { id: 7, coi_on_file: true } };

describe('a contractor’s certificate of insurance on a permit', () => {
  it('is named to the applicant without a link they may not follow', () => {
    render(<ApplicantSummary permit={permit} contractorCheck={contractorCheck} confirmParcel={() => {}} />);
    expect(screen.getByText('COI on File')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /COI on File/ })).toBeNull();
  });

  it('can be opened by permit staff', () => {
    render(<ApplicantSummary permit={permit} isManager contractorCheck={contractorCheck} confirmParcel={() => {}} />);
    expect(screen.getByRole('link', { name: /COI on File/ })).toHaveAttribute('href', '/api/permits/contractors/7/coi/download');
  });
});

describe('who applied and what the work is worth', () => {
  const show = (over) => render(<ApplicantSummary permit={{ ...permit, applicant_name: 'Jane Resident', ...over }} contractorCheck={contractorCheck} confirmParcel={() => {}} />);

  it('names the staff member who entered it as that, not as the applicant', () => {
    show({ applicant_username: 'front_desk', entered_by: 'front_desk' });
    expect(screen.getByText('Entered by:').parentElement).toHaveTextContent('Entered by: front_desk');
    expect(screen.queryByText(/\(front_desk\)/)).toBeNull();
  });

  it('shows the account of an applicant who applied', () => {
    show({ applicant_username: 'jane', entered_by: '' });
    expect(screen.getByText(/Jane Resident \(jane\)/)).toBeInTheDocument();
    expect(screen.queryByText('Entered by:')).toBeNull();
  });

  it('writes a typed value as money', () => {
    show({ estimated_value: '12000' });
    expect(screen.getByText('Est. Value:').parentElement).toHaveTextContent('Est. Value: $12,000.00');
  });
});

describe('a compliant contractor’s standing on a permit', () => {
  const standing = (insured) => render(
    <ApplicantSummary permit={permit} contractorCheck={{ ...contractorCheck, contractor: { id: 7, insured } }} confirmParcel={() => {}} />,
  );

  it('says insured when there is insurance on record', () => {
    standing(true);
    expect(screen.getByText('Licensed & Insured')).toBeInTheDocument();
  });

  it('claims only the license when there is none', () => {
    standing(false);
    expect(screen.getByText('Licensed')).toBeInTheDocument();
    expect(screen.queryByText(/Insured/)).toBeNull();
  });
});

describe('who does the work', () => {
  const show = (over) => render(<ApplicantSummary permit={{ ...permit, contractor_name: 'Elm Co', contractor_license: '', ...over }} isManager contractorCheck={null} confirmParcel={() => {}} />);
  const line = () => screen.getByText('Contractor:').parentElement;

  it.each([['registered', 'Registered'], ['pending', 'Pending review'], ['not_registered', 'Not registered']])('says when a contractor is %s', (standing, words) => {
    show({ contractor_standing: standing });
    expect(line()).toHaveTextContent(`Contractor: Elm Co (Lic: —)${words}`);
  });

  it('says that the owner does it', () => {
    show({ contractor_standing: 'owner', contractor_name: '' });
    expect(line()).toHaveTextContent(/^Contractor: Owner doing the work$/);
  });
});

describe('the warning about a contractor who is not registered', () => {
  const alerts = (over, isManager = true) => render(
    <PermitAlerts permit={{ status: 'approved', contractor_name: 'Elm Co', contractor_registration: 'warn', contractor_standing: 'not_registered', ...over }} isManager={isManager} tab="overview" setTab={() => {}} />,
  );
  const warning = () => screen.queryByText('Contractor not registered:');

  it('is for staff, before the permit is issued, where the city asked for it', () => {
    alerts({});
    expect(warning().parentElement).toHaveTextContent('Contractor not registered: Elm Co. You can still issue this permit.');
  });

  it.each([[{ contractor_registration: 'not_needed' }], [{ contractor_registration: 'required' }], [{ contractor_standing: 'registered' }], [{ status: 'issued' }], [{}, false]])(
    'is not shown for %o', (over, isManager) => {
      alerts(over, isManager);
      expect(warning()).toBeNull();
    },
  );
});
