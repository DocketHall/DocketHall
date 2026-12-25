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
import RichTextContent from '../RichTextContent.jsx';
import { isReadableColor } from '../richTextA11y.js';

describe('rich text colours, images, headings and languages', () => {
  it('drops unreadable colours and keeps readable ones', () => {
    const { container } = render(<RichTextContent text={'{color:yellow}pale{/color} {color:#b91c1c}red{/color}'} />);
    const spans = container.querySelectorAll('span[style]');
    expect(spans).toHaveLength(1);
    expect(spans[0].textContent).toBe('red');
    expect(container.textContent).toContain('pale');
    expect(isReadableColor('#ff0')).toBe(false);
    expect(isReadableColor('navy')).toBe(true);
  });

  it('never invents an image description', () => {
    const { container } = render(<RichTextContent text={'![](/api/branding/logo)'} />);
    expect(container.querySelector('img').getAttribute('alt')).toBe('');
  });

  it('renders deep headings instead of printing the markers', () => {
    const { container } = render(<RichTextContent text="#### deep" />);
    expect(container.querySelector('h5').textContent).toBe('deep');
  });

  it('marks a passage with a valid language only, across lines and headings', () => {
    const { container } = render(<RichTextContent text={'{lang:es}## Hola\n\nBuenos días{/lang}\n\n{lang:qq}nope{/lang}'} />);
    const marked = [...container.querySelectorAll('[lang]')];
    expect(marked.map((n) => [n.getAttribute('lang'), n.textContent])).toEqual([['es', 'Hola'], ['es', 'Buenos días']]);
    expect(container.querySelector('h3 [lang="es"]')).not.toBeNull();
    expect(container.textContent).toContain('nope');
  });
});

describe('colours', () => {
  it('renders valid hex and named color spans including nested formatting', () => {
    render(
      <RichTextContent text="Notice: {color:#b91c1c}**Road Closed**{/color} and {color:teal}detour{/color}." />
    );

    const strong = screen.getByText('Road Closed');
    expect(strong.tagName).toBe('STRONG');
    expect(strong.parentElement).toHaveStyle({ color: '#b91c1c' });

    const detour = screen.getByText('detour');
    expect(detour.tagName).toBe('SPAN');
    expect(detour).toHaveStyle({ color: 'rgb(0, 128, 128)' });
  });

  it('ignores unsafe or invalid color values without applying style', () => {
    const { container } = render(
      <RichTextContent text="{color:red;background:url(x)}blocked{/color} and {color:#12345}badhex{/color}" />
    );
    expect(container.querySelector('span')).toBeNull();
    expect(screen.getByText(/badhex/)).toBeInTheDocument();
    expect(screen.getByText(/\{color:red;background:url\(x\)\}blocked\{\/color\}/)).toBeInTheDocument();
  });

  it('renders headings wrapped in color tags and headings without a space after ##', () => {
    render(
      <RichTextContent text={'{color:#b91c1c}## Colored Heading{/color}\n##welcome to Oakridge'} />
    );
    const colored = screen.getByText('Colored Heading');
    expect(colored.closest('h3')).toBeInTheDocument();
    expect(colored).toHaveStyle({ color: '#b91c1c' });

    const unspaced = screen.getByText('welcome to Oakridge');
    expect(unspaced.tagName).toBe('H3');
  });
});

describe('text that is hard to read', () => {
  it.each([
    ['pictures', '!['.repeat(60_000)],
    ['links', '['.repeat(120_000)],
    ['addresses', '[a]('.repeat(40_000)],
    ['colours', '{color:a}'.repeat(60_000)],
    ['languages', '{lang:es}'.repeat(60_000)],
    ['a coloured heading', `{color:a}#${' '.repeat(100_000)}x`],
  ])('shows a long line of unclosed %s without freezing the page', (_name, text) => {
    const started = performance.now();
    const { container } = render(<RichTextContent text={text} />);
    expect(performance.now() - started).toBeLessThan(2500);
    expect(container.textContent).toHaveLength(text.length);
  });

  it.each(['\r', '\u2028', '\u2029', '\r\n'])('starts a new line at any kind of line break', (lineBreak) => {
    const { container } = render(<RichTextContent text={`1. One${lineBreak}2. Two`} />);
    expect([...container.querySelectorAll('li')].map((li) => li.textContent)).toEqual(['One', 'Two']);
  });

  it('reads a link after a bracket that is never closed', () => {
    const { container } = render(<RichTextContent text="[Note: see [the page](/pages/a)" />);
    expect(container.querySelector('a')).toHaveTextContent('the page');
    expect(container).toHaveTextContent('[Note: see the page');
  });
});

describe('lists and colours that span lines', () => {
  it('keeps numbering across blank lines and interruptions', () => {
    const { container } = render(<RichTextContent text={'1. One\n\n2. Two\n\nA note\n\n3. Three'} />);
    const lists = container.querySelectorAll('ol');
    expect(lists).toHaveLength(2);
    expect(lists[0].querySelectorAll('li')).toHaveLength(2);
    expect(lists[1].getAttribute('start')).toBe('3');
  });

  it('starts a new list when the numbering starts over', () => {
    const { container } = render(<RichTextContent text={'1. One\n2. Two\n\n1. Other'} />);
    expect(container.querySelectorAll('ol')).toHaveLength(2);
  });

  it('applies a colour that spans lines and list items', () => {
    const { container } = render(<RichTextContent text={'{color:navy}First\n- Item{/color}\n\nPlain'} />);
    expect(container.textContent).not.toMatch(/\{\/?color/);
    expect(screen.getByText('First')).toHaveStyle({ color: 'rgb(0, 0, 128)' });
    expect(screen.getByText('Item')).toHaveStyle({ color: 'rgb(0, 0, 128)' });
    expect(screen.getByText('Item').closest('li')).toBeInTheDocument();
    expect(screen.getByText('Plain').tagName).toBe('P');
  });
});
