import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import ComplaintCard from '../public/ComplaintCard.jsx';

describe('ComplaintCard', () => {
  it.each([
    ['investigating', '', 'Pending resolution'],
    ['resolved', '', 'No resolution recorded'],
    ['dismissed', '', 'No resolution recorded'],
    ['resolved', 'Grass mowed', 'Grass mowed'],
  ])('says of a %s case with resolution "%s": %s', (status, resolution, shown) => {
    render(<ComplaintCard c={{ id: 1, complaint_number: 'COM-2026-0001', status, final_resolution: resolution, created_at: '2026-01-05T12:00:00Z' }} isSel={false} onOpen={() => {}} />);
    expect(screen.getByText(shown)).toBeInTheDocument();
  });
});
