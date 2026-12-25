import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import QueueCard from '../inspector/QueueCard.jsx';

const visit = { id: 1, permit_id: 2, permit_number: 'PRM-1', inspection_type: 'Framing', result: 'scheduled', inspector: 'Lee' };
const show = (over) => render(<QueueCard ins={{ ...visit, ...over }} openInspection={vi.fn()} />);

describe('a visit in the inspection queue', () => {
  it('is overdue once its day has passed without a result', () => {
    show({ scheduled_date: '2020-01-02' });
    expect(screen.getByText('Overdue')).toBeInTheDocument();
  });

  it.each([
    ['today or later', { scheduled_date: '2999-01-02' }],
    ['without a date', { scheduled_date: '' }],
    ['with a result', { scheduled_date: '2020-01-02', result: 'passed' }],
  ])('is not overdue %s', (_, over) => {
    show(over);
    expect(screen.queryByText('Overdue')).toBeNull();
  });

  it('says when nobody has been given it', () => {
    show({ inspector: '' });
    expect(screen.getByText(/No inspector assigned/)).toBeInTheDocument();
  });
});
