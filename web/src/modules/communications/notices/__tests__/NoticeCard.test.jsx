import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import NoticeCard from '../public/NoticeCard.jsx';

const show = (fields) => render(
  <NoticeCard
    n={{ id: 3, title: 'Sewer bid', category: 'bid', publish_at: '2026-03-01T00:00:00Z', ...fields }}
    isOpen={false} onToggle={() => {}} companionIds={new Set()} updatingIds={new Set()} response={{}}
  />,
);

describe('NoticeCard', () => {
  it.each([
    [{ attachment_url: '/api/notices/public/3/attachment', attachment_filename: 'bid.docx', attachment_size_bytes: 24576 }, 'View Attachment (Word, 24 KB)'],
    [{ attachment_url: 'https://example.org/bid.pdf', attachment_filename: '', attachment_size_bytes: 0 }, 'View Attachment (PDF)'],
    [{ attachment_url: 'https://example.org/bids', attachment_filename: '', attachment_size_bytes: 0 }, 'View Attachment'],
  ])('says what kind of file is attached: %#', (fields, words) => {
    show(fields);
    expect(screen.getByRole('link').textContent.replace(/\s+/g, ' ')).toBe(`${words} ↗ for Sewer bid (opens in new tab)`.replace('  ', ' '));
  });
});
