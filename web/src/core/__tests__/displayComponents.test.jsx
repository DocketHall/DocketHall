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
import { describe, expect, it } from 'vitest';
import Breadcrumb from '../Breadcrumb.jsx';
import EmptyState from '../EmptyState.jsx';
import LoadingSkeleton from '../LoadingSkeleton.jsx';
import StatusBadge from '../StatusBadge.jsx';
import Tag from '../Tag.jsx';
import RequiredMark from '../RequiredMark.jsx';

describe('badges, breadcrumbs, loading and empty states', () => {
  it('Shared UI primitives render accessible semantics', () => {
    render(
      <div>
        <StatusBadge kind="permit_status" status="under_review" />
        <Breadcrumb items={[{ label: 'Home', href: '/' }, { label: 'Permits' }]} />
        <LoadingSkeleton variant="table" label="Loading permits" />
        <EmptyState title="No items" description="Try changing filters." />
      </div>,
    );
    expect(screen.getByText('Under Review')).toHaveClass('badge', 'info');
    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Loading permits');
    expect(screen.getByText('No items')).toBeInTheDocument();
  });

  it('shows a status that is not on record as unknown, and a document type in its own color', () => {
    render(<><StatusBadge kind="permit_status" status="" wrap /><StatusBadge kind="payment_status" status="unpaid" className="gap-left" /><Tag fileType="PDF">PDF</Tag><Tag fileType={null}>?</Tag><Tag tone="warn" title="Why">Late</Tag></>);
    expect(screen.getByText('Unknown')).toHaveAttribute('class', 'badge neutral');
    expect(screen.getByText('Unpaid')).toHaveAttribute('class', 'badge danger one-line gap-left');
    expect(screen.getByText('PDF')).toHaveAttribute('class', 'badge pdf');
    expect(screen.getByText('?')).toHaveAttribute('class', 'badge neutral');
    expect(screen.getByTitle('Why')).toHaveAttribute('class', 'badge warn');
  });

  it('reads out that an answer is required only where the control cannot say it', () => {
    const { rerender } = render(<fieldset><legend>Topics<RequiredMark /></legend></fieldset>);
    expect(screen.getByRole('group', { name: 'Topics' })).toHaveTextContent('Topics (required)');
    rerender(<fieldset><legend>Topics<RequiredMark spoken /></legend></fieldset>);
    expect(screen.getByRole('group', { name: /Topics.*\(required\)/ })).toBeInTheDocument();
  });
});
