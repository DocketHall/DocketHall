import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import MarkdownMessage, { normalizeSafeHref } from '../MarkdownMessage.jsx';

describe('links in assistant replies', () => {
  it.each(['//evil.example', '/\\evil.example', '/%5cevil.example', '/%5Cevil.example', 'https://city.example/%5cevil', 'javascript:alert(1)'])(
    'does not link to %s',
    (href) => expect(normalizeSafeHref(href)).toBeNull(),
  );

  it.each(['/permits', 'https://example.gov/a%20b'])('links to %s', (href) => expect(normalizeSafeHref(href)).toBe(href));
});

describe('where a link in an assistant reply leads', () => {
  const linkName = (text) => {
    render(<MarkdownMessage text={text} />);
    return screen.getByRole('link').textContent;
  };

  it('names the other site, whatever the link text says', () => {
    expect(linkName('[Pay your **city** bill](https://example.org/pay)')).toBe('Pay your city bill (example.org) (opens in new tab)');
  });

  it.each([
    '[https://city.example/pay](https://example.org/pay)',
    '[https://city.example@example.org/pay](https://city.example@example.org/pay)',
  ])('is not fooled by an address as the link text: %s', (text) => expect(linkName(text)).toContain('(example.org)'));

  it('does not repeat an address that is written out', () => {
    expect(linkName('https://example.org/pay')).toBe('https://example.org/pay (opens in new tab)');
  });

  it('adds nothing to links within this site', () => {
    expect(linkName('[Permits](/permits)')).toBe('Permits');
  });

  it('does not name this site', () => {
    expect(linkName(`[Permits](${location.origin}/permits)`)).toBe('Permits (opens in new tab)');
  });
});
