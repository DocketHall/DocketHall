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
    render(<MarkdownMessage text={text} outsideSites={['https://www.example.org/']} />);
    return screen.getByRole('link').textContent;
  };

  it('names the other site, whatever the link text says', () => {
    expect(linkName('[Pay your **city** bill](https://example.org/pay)')).toBe('Pay your city bill (example.org) (opens in new tab)');
  });

  it('is not fooled by an address as the link text', () => {
    expect(linkName('[https://city.example/pay](https://example.org/pay)')).toContain('(example.org)');
  });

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

describe('addresses an assistant reply may not link to', () => {
  const show = (text, outsideSites) => render(<MarkdownMessage text={text} outsideSites={outsideSites} />).container;

  it.each([
    ['[Open **permit**](https://evil.example/?d=secret)', 'Open permit (https://evil.example/?d=secret)'],
    ['[https://example.org/a](https://evil.example/)', 'https://example.org/a (https://evil.example/)'],
    ['[Pay](HTTPS://evil.example/)', 'Pay (HTTPS://evil.example/)'],
    ['[Pay](https://example.org.evil.example/)', 'Pay (https://example.org.evil.example/)'],
    ['[Pay](https://example.org@evil.example/)', 'Pay (https://example.org@evil.example/)'],
    ['[Pay](https://city.example@example.org/)', 'Pay (https://city.example@example.org/)'],
    ['https://evil.example/pay', 'https://evil.example/pay'],
    ['www.evil.example', 'www.evil.example'],
  ])('shows %s as text', (text, shown) => {
    const container = show(text, ['https://example.org/', 'not an address']);
    expect(container.querySelector('a')).toBeNull();
    expect(container.textContent.trim()).toBe(shown);
  });

  it('links to no other site unless the city has listed it', () => {
    expect(show('[Hours](https://example.org/hours)').querySelector('a')).toBeNull();
    expect(show('[Hours](https://example.org/hours)', ['https://www.example.org/']).querySelector('a')).toHaveAttribute('href', 'https://example.org/hours');
    expect(show('[Hours](https://www.example.org/hours)', ['https://example.org/start']).querySelector('a')).toHaveAttribute('href', 'https://www.example.org/hours');
  });
});

describe('long replies', () => {
  it.each([
    ['maths that is never closed', `$${'a='.repeat(50_000)}`],
    ['section marks without a number', '§'.repeat(50_000)],
  ])('shows %s without freezing the page', (_name, text) => {
    const started = performance.now();
    render(<MarkdownMessage text={text} />);
    expect(performance.now() - started).toBeLessThan(2500);
  });

  it('still reads maths and section numbers', () => {
    const { container } = render(<MarkdownMessage text={'It costs $x and $y = 3$, see §§ 12.04(a)(1).'} />);
    expect(container).toHaveTextContent('It costs $x and y = 3, see §§ 12.04(a)(1)');
    expect(screen.getByRole('link')).toHaveAttribute('href', '/code?sec=12.04');
  });
});
