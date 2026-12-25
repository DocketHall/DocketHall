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
import MarkdownMessage, { normalizeSafeHref } from '../MarkdownMessage.jsx';

describe('MarkdownMessage', () => {
  it('renders LaTeX math expressions cleanly without raw TeX commands', () => {
    const text =
      '$$\\text{Height} = (\\text{Average Elevation of Eaves}) + 70\\% \\text{ of the vertical distance}$$';
    render(<MarkdownMessage text={text} />);
    expect(
      screen.getByText('Height = (Average Elevation of Eaves) + 70% of the vertical distance')
    ).toBeInTheDocument();
  });

  it('loads the pictures this site publishes', () => {
    const paths = [
      '/api/branding/logo?v=2', '/api/gallery/public/photos/42/image', '/api/codification/images/5/abc123def456.png',
      '/api/blog/public/posts/7/image',
    ];
    const text = [...paths, `${window.location.origin}/api/branding/hero`].map((src) => `![Picture](${src})`).join(' ');
    const { container } = render(<MarkdownMessage text={text} />);
    expect(Array.from(container.querySelectorAll('img')).map((i) => i.getAttribute('src'))).toEqual([...paths, '/api/branding/hero']);
  });

  it.each([
    'https://example.com/a.png?x=1', '/api/backup/export', '/api/gallery/public/photos/1/../../../../me',
    '/api/gallery/public/photos/..%2f..%2fimage', '/logo.png',
  ])('shows only the description of a picture at %s', (src) => {
    const { container } = render(<MarkdownMessage text={`![Outside](${src})`} />);
    expect(container.querySelector('img')).toBeNull();
    expect(container).toHaveTextContent('Outside');
  });

  it('renders markdown pipe tables', () => {
    const text = [
      '| Lot Line | Setback |',
      '| :--- | :--- |',
      '| Street | 30 ft. |',
    ].join('\n');
    render(<MarkdownMessage text={text} />);
    expect(screen.getByRole('table')).toBeInTheDocument();
    expect(screen.getByText('30 ft.')).toBeInTheDocument();
  });

  it('renders horizontal rules for ---', () => {
    const { container } = render(<MarkdownMessage text={'Above\n---\nBelow'} />);
    expect(container.querySelector('hr')).toBeInTheDocument();
    expect(screen.queryByText('---')).not.toBeInTheDocument();
  });

  it('keeps multi-line ordered list items and blank-line-separated items in one <ol>', () => {
    const text = [
      'Here are the most recent city announcements:',
      '',
      '1. **Emergency Notice: Water Main Break at Cedar and Wildwood**',
      '   Summary: Emergency repair underway.',
      '   Published: November 29, 2026',
      '',
      '2. **Emergency Notice: Cedar and Wildwood**',
      '   Summary: Emergency notice regarding Cedar and Wildwood.',
      '   Published: November 29, 2026',
    ].join('\n');
    const { container } = render(<MarkdownMessage text={text} />);
    const ols = container.querySelectorAll('ol');
    expect(ols).toHaveLength(1);
    expect(ols[0].querySelectorAll(':scope > li')).toHaveLength(2);
    expect(screen.getByText(/Summary: Emergency repair underway\./)).toBeInTheDocument();
  });

  it('renders indented sub-bullets inside ordered list items without splitting the <ol>', () => {
    const text = [
      '1. First Notice',
      '   - Summary: First summary',
      '   - Published: Nov 29',
      '2. Second Notice',
      '   - Summary: Second summary',
    ].join('\n');
    const { container } = render(<MarkdownMessage text={text} />);
    const ols = container.querySelectorAll('ol');
    expect(ols).toHaveLength(1);
    expect(ols[0].querySelectorAll(':scope > li')).toHaveLength(2);
    expect(ols[0].querySelectorAll('ul')).toHaveLength(2);
  });

  it('preserves explicit start number on ordered lists', () => {
    const { container } = render(<MarkdownMessage text={'3. Third item\n4. Fourth item'} />);
    const ol = container.querySelector('ol');
    expect(ol).toHaveAttribute('start', '3');
  });

  it('links City Code sections without hyperlinking currency amounts like $1,000.00', () => {
    const text =
      'Per City Code Section 619.015 - Penalty: punishable by a fine of not more than $1,000.00 or $500.00 (up to 100.00%). Also see Section 623.060 and 625.010.';
    const { container } = render(<MarkdownMessage text={text} />);
    const links = Array.from(container.querySelectorAll('a')).map((a) => ({
      text: a.textContent,
      href: a.getAttribute('href'),
    }));
    expect(links).toEqual([
      { text: 'Section 619.015 (opens in new tab)', href: '/code?sec=619.015' },
      { text: 'Section 623.060 (opens in new tab)', href: '/code?sec=623.060' },
      { text: '625.010 (opens in new tab)', href: '/code?sec=625.010' },
    ]);
  });

  it('blocks protocol-relative and backslash URLs in markdown links', () => {
    const text =
      'Check [phish](//evil.example/login) and [bs](/\\evil.example) vs [ok](/permits) and [ext](https://example.gov).';
    const { container } = render(<MarkdownMessage text={text} outsideSites={['https://example.gov/']} />);
    const links = Array.from(container.querySelectorAll('a')).map((a) => ({
      text: a.textContent,
      href: a.getAttribute('href'),
    }));
    expect(links).toEqual([
      { text: 'ok', href: '/permits' },
      { text: 'ext (example.gov) (opens in new tab)', href: 'https://example.gov' },
    ]);
    expect(container.textContent).toContain('phish');
    expect(container.textContent).toContain('bs');
  });

  it('blocks control characters in normalizeSafeHref and unsafe image URLs', () => {
    expect(normalizeSafeHref('https://example.gov/\x00evil')).toBeNull();
    expect(normalizeSafeHref('https://example.gov/\x07evil')).toBeNull();
    expect(normalizeSafeHref('https://example.gov/\x7fevil')).toBeNull();
    expect(normalizeSafeHref('javascript:alert(1)')).toBeNull();
    expect(normalizeSafeHref('#section-1')).toBe('#section-1');
    expect(normalizeSafeHref('./permits')).toBe('/permits');

    const text =
      'Link [bad](javascript:alert(1)) and ![badimg](javascript:alert(1)) and ![goodimg](/api/branding/logo).';
    const { container } = render(<MarkdownMessage text={text} />);
    expect(container.querySelectorAll('a')).toHaveLength(0);
    const imgs = Array.from(container.querySelectorAll('img')).map((i) => i.getAttribute('src'));
    expect(imgs).toEqual(['/api/branding/logo']);
  });
});

describe('MarkdownMessage', () => {
  it('does not add links inside a link that is already in the message', () => {
    const { container } = render(<MarkdownMessage text={'See [City Code § 12.04.010](https://example.com/code) and § 12.04.020.'} outsideSites={['https://example.com/']} />);
    expect(container.querySelector('a a')).toBeNull();
    expect(container.querySelectorAll('a')).toHaveLength(2);
  });
});
