/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { fireEvent, render, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HeaderSearchOverlay, PublicFooter, searchResultHref } from '../PublicChrome.jsx';
import { contrastRatio, footerColor } from '../theme.js';

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  document.title = '';
});

describe('searchResultHref', () => {
  it('search results always lead somewhere', () => {
    expect(searchResultHref({ tab: 'agendas', slug: '7' })).toBe('/agendas/7');
    expect(searchResultHref({ tab: 'blog', slug: 'a b' })).toBe('/blog/a%20b');
    expect(searchResultHref({ tab: 'pages', href: 'https://example.gov/' })).toBe('https://example.gov/');
    expect(searchResultHref({ tab: 'pages', href: 'javascript:alert(1)' })).toBe('/pages');
  });
});

describe('HeaderSearchOverlay', () => {
  function Harness() {
    const [open, setOpen] = useState(false);
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>Open search</button>
        <HeaderSearchOverlay open={open} onClose={() => setOpen(false)} />
      </>
    );
  }

  it('explains a short term and returns focus when closed with Escape', () => {
    render(<Harness />);
    const opener = screen.getByRole('button', { name: 'Open search' });
    opener.focus();
    fireEvent.click(opener);
    const input = screen.getByRole('searchbox');
    expect(input).toHaveFocus();
    expect(screen.getByRole('dialog')).toHaveAttribute('aria-modal', 'true');
    fireEvent.submit(input.closest('form'));
    expect(screen.getByRole('alert')).toHaveTextContent('at least 2 characters');
    fireEvent.keyDown(document.activeElement, { key: 'Escape' });
    expect(opener).toHaveFocus();
  });
});

describe('PublicFooter', () => {
  it('links the document archive in the footer', () => {
    render(<PublicFooter branding={{}} />);
    expect(screen.getByRole('link', { name: 'Document Archive' })).toHaveAttribute('href', '/api/pdf/public/archive?format=html');
  });

  it('puts the links of the modules under the headings, without those that are off', () => {
    const under = (heading) => within(screen.getByRole('heading', { name: heading }).parentElement).getAllByRole('link').map((a) => a.textContent);
    render(<PublicFooter branding={{}} isTabAllowed={(tab) => tab !== 'permits'} features={{ records: { foia_requests: false } }} />);
    expect(under('City Government')).toEqual(['Agendas & Minutes', 'City Code', 'Public Records', 'Document Archive']);
    expect(under('City Services')).toEqual(['Reservations & Rentals', 'Forms & Polls', 'Report an Issue']);
  });

  it('lists 911 and the city numbers, dialling only plain phone numbers', () => {
    render(<PublicFooter branding={{ footer_important_numbers: 'Water | 651-426-9386\nClerk | 555-0100 ext 4\n\n' }} />);
    expect(screen.getByRole('link', { name: '911' })).toHaveAttribute('href', 'tel:911');
    expect(screen.getByRole('link', { name: '651-426-9386' })).toHaveAttribute('href', 'tel:6514269386');
    expect(screen.queryByRole('link', { name: '555-0100 ext 4' })).toBeNull();
    expect(screen.getByText('555-0100 ext 4')).toBeInTheDocument();
  });
});

describe('footerColor', () => {
  it('uses the chosen color, else a dark shade of the primary that carries white text', () => {
    expect(footerColor({ theme_footer_bg: '#123456', theme_primary: '#2d4a2d' })).toBe('#123456');
    expect(footerColor({ theme_primary: '#2d4a2d' })).toBe('#2d4a2d');
    for (const primary of ['#1d4ed8', '#fde047', '#fff']) {
      expect(contrastRatio(footerColor({ theme_primary: primary }), '#ffffff')).toBeGreaterThanOrEqual(9.5);
    }
  });
});
