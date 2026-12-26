import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import AsBuiltCard from '../workspace/AsBuiltCard.jsx';

const drawing = { id: 1, doc_category: 'As-Built', is_superseded: false };
const permit = { id: 5, as_built_status: 'under_review', as_built_approver_role: 'city_engineer', documents: [drawing] };
const engineer = { role: 'admin_staff', title: 'City Engineer' };
const show = (p, me = engineer, isManager = true) => render(
  <AsBuiltCard permit={p} me={me} isManager={isManager} busy={false} setBusy={vi.fn()} onUpdated={vi.fn()} showToast={vi.fn()} asBuiltNote="" setAsBuiltNote={vi.fn()} />,
);
const button = (name) => screen.queryByRole('button', { name });

describe('the as-built card', () => {
  it.each([
    ['an administrator', { role: 'admin', title: '' }, 'city_engineer'],
    ['the named position', { role: 'admin_staff', title: 'Assistant City Engineer' }, 'city_engineer'],
    ['office staff, when clerks approve', { role: 'admin_staff', title: '' }, 'clerk'],
  ])('offers the decision to %s', (_, me, as_built_approver_role) => {
    show({ ...permit, as_built_approver_role }, me);
    expect(button('Approve As-Built')).toBeInTheDocument();
    expect(button('Request Revisions')).toBeInTheDocument();
  });

  it('tells anyone else who reviews the drawing', () => {
    show(permit, { role: 'admin_staff', title: 'Clerk' });
    expect(button('Approve As-Built')).toBeNull();
    expect(button('Request Revisions')).toBeNull();
    expect(screen.getByText('The City Engineer or an administrator reviews this drawing.')).toBeInTheDocument();
  });

  it.each([[[]], [[{ ...drawing, is_superseded: true }]], [[{ ...drawing, doc_category: 'Design Plans' }]]])(
    'offers no approval without a drawing', (documents) => {
      show({ ...permit, documents });
      expect(button('Approve As-Built')).toBeNull();
      expect(screen.getByText(/No drawing has been uploaded/)).toBeInTheDocument();
    },
  );

  it('shows the applicant what to revise', () => {
    show({ ...permit, as_built_status: 'revision_requested', as_built_note: 'Show the culvert.' }, { role: 'applicant' }, false);
    expect(screen.getByText('Show the culvert.', { exact: false })).toBeInTheDocument();
  });
});
