import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import AsBuiltCard from '../workspace/AsBuiltCard.jsx';

const drawing = { id: 1, doc_category: 'As-Built', is_superseded: false };
const permit = { id: 5, as_built_status: 'under_review', as_built_approver_job: 'City Engineer', as_built_deciders: ['engineer'], documents: [drawing] };
const engineer = { username: 'engineer' };
const show = (p, me = engineer, isManager = true) => render(
  <AsBuiltCard permit={p} me={me} isManager={isManager} busy={false} setBusy={vi.fn()} onUpdated={vi.fn()} showToast={vi.fn()} asBuiltNote="" setAsBuiltNote={vi.fn()} />,
);
const button = (name) => screen.queryByRole('button', { name });

describe('the as-built card', () => {
  it('offers the decision to those the server names', () => {
    show(permit);
    expect(button('Approve As-Built')).toBeInTheDocument();
    expect(button('Request Revisions')).toBeInTheDocument();
  });

  it('tells anyone else who reviews the drawing', () => {
    show(permit, { username: 'clerk' });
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
    show({ ...permit, as_built_status: 'revision_requested', as_built_note: 'Show the culvert.' }, { username: 'alex' }, false);
    expect(screen.getByText('Show the culvert.', { exact: false })).toBeInTheDocument();
  });
});
