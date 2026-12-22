/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { HeaderSearchOverlay, PublicFooter, searchResultHref } from '../PublicChrome.jsx';

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  document.title = '';
});

describe('searchResultHref', () => {
  it('search results always lead somewhere', () => {
    expect(searchResultHref({ tab: 'agendas', id: 7 })).toBe('/agendas/7');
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
});
