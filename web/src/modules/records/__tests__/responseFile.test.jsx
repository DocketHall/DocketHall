import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import AccountCard from '../AccountCard.jsx';

const request = { id: 1, request_number: 'PRR-2026-0001-1A2B3C4D5E6F', subject: 'Roads', status: 'fulfilled', fulfillment_filename: 'roads.pdf' };

describe('a records response in My Account', () => {
  it('can be asked for in an accessible version, without giving away the number that opens the file', () => {
    render(<AccountCard user={{ email: 'pat@example.org' }} items={[request]} />);
    expect(screen.getByRole('button', { name: 'Request an accessible version of roads.pdf (response to records request PRR-2026-0001)' })).toBeInTheDocument();
  });

  it.each([['submitted', false], ['in_review', false], ['denied', false], ['ready', true], ['fulfilled', true]])(
    'offers the file of a %s request only if the server will send it', (status, offered) => {
      render(<AccountCard user={{ email: 'pat@example.org' }} items={[{ ...request, status }]} />);
      expect(screen.queryByRole('link', { name: /Download \(roads\.pdf\)/ }) !== null).toBe(offered);
      expect(screen.queryByRole('button', { name: /accessible version/ }) !== null).toBe(offered);
    },
  );

  it('offers nothing before there is a file', () => {
    render(<AccountCard user={{ email: 'pat@example.org' }} items={[{ ...request, fulfillment_filename: '' }]} />);
    expect(screen.queryByRole('button', { name: /accessible version/ })).toBeNull();
  });
});
