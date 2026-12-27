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
});
