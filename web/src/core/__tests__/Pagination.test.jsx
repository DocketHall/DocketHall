/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import Pagination, { usePagination } from '../Pagination.jsx';

describe('Pagination & usePagination', () => {
  function PaginatedHarness({ count = 30 }) {
    const [limit, setLimit] = useState(count);
    const items = Array.from({ length: limit }, (_, i) => `Item ${i + 1}`);
    const pg = usePagination(items, 10);

    return (
      <div>
        <button type="button" onClick={() => setLimit(5)}>Shrink to 5</button>
        <ul>
          {pg.pageItems.map((it) => <li key={it}>{it}</li>)}
        </ul>
        <Pagination
          page={pg.page}
          totalPages={pg.totalPages}
          totalItems={pg.totalItems}
          pageSize={pg.pageSize}
          onPageChange={pg.setPage}
          onPageSizeChange={pg.setPageSize}
        />
      </div>
    );
  }

  it('slices items, navigates pages, changes page size, and clamps when items shrink', () => {
    render(<PaginatedHarness count={30} />);

    expect(screen.getByText('Showing 1–10 of 30')).toBeInTheDocument();
    expect(screen.getByText('Item 1')).toBeInTheDocument();
    expect(screen.queryByText('Item 11')).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Next/i }));
    expect(screen.getByText('Showing 11–20 of 30')).toBeInTheDocument();
    expect(screen.getByText('Item 11')).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText('Rows per page'), { target: { value: '25' } });
    expect(screen.getByText('Showing 1–25 of 30')).toBeInTheDocument();
    expect(screen.getByText('Item 25')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Shrink to 5' }));
    expect(screen.queryByText(/Showing/)).not.toBeInTheDocument();
    expect(screen.getByText('Item 5')).toBeInTheDocument();
  });
});

describe('page buttons', () => {
  it('leaves the end pagination button focusable', () => {
    const onPageChange = vi.fn();
    render(<Pagination page={3} totalPages={3} totalItems={60} pageSize={25} onPageChange={onPageChange} />);
    const next = screen.getByRole('button', { name: /Next/ });
    expect(next).not.toBeDisabled();
    expect(next).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(next);
    expect(onPageChange).not.toHaveBeenCalled();
  });
});
