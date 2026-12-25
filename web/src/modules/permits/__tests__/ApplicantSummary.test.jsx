/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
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
