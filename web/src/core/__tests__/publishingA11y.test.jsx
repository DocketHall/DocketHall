import React, { useState } from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import RichTextContent from '../RichTextContent.jsx';
import RichTextEditor from '../RichTextEditor.jsx';
import { getRichTextIssues, isReadableColor } from '../richTextA11y.js';
import { applyTheme, contrastRatio, getThemeContrastWarnings } from '../theme.js';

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
    const { container } = render(<RichTextContent text={'![](/a.png)'} />);
    expect(container.querySelector('img').getAttribute('alt')).toBe('');
  });

  it.each([
    ['a missing description', '![](/api/gallery/photos/1/image)', /no description/],
    ['pale text', '{color:#ffff00}pale{/color}', /too faint/],
    ['a skipped heading', '#### deep', /heading level is skipped/],
    ['an empty link label', '[](https://example.org)', /no label/],
    ['a vague link', '[click here](https://example.org)', /generic link text/],
  ])('warns about %s', (_, text, message) => {
    expect(getRichTextIssues(text).join('\n')).toMatch(message);
  });

  it('accepts the toolbar heading followed by a subheading', () => {
    expect(getRichTextIssues('## Section\n\n### Sub\n\n![A flyer](/a.png)')).toEqual([]);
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

function Editor() {
  const [value, setValue] = useState('Hola');
  return <RichTextEditor label="Body" value={value} onChange={setValue} />;
}

describe('rich text editor', () => {
  it('is one tab stop with arrow-key navigation', () => {
    render(<Editor />);
    const buttons = [...screen.getByRole('toolbar').querySelectorAll('[data-tool]')];
    expect(buttons.filter((b) => b.tabIndex === 0)).toHaveLength(1);
    buttons[0].focus();
    fireEvent.keyDown(buttons[0], { key: 'ArrowRight' });
    expect(document.activeElement).toBe(buttons[1]);
    fireEvent.keyDown(buttons[1], { key: 'End' });
    expect(document.activeElement).toBe(buttons[buttons.length - 1]);
    fireEvent.keyDown(document.activeElement, { key: 'ArrowRight' });
    expect(document.activeElement).toBe(buttons[0]);
  });

  it('requires a link label', () => {
    render(<Editor />);
    fireEvent.click(screen.getByRole('button', { name: 'Link' }));
    fireEvent.change(screen.getByLabelText(/Link URL/), { target: { value: 'https://example.org' } });
    fireEvent.submit(screen.getByLabelText(/Link URL/).closest('form'));
    expect(screen.getByRole('dialog', { name: 'Insert Link' }).textContent).toMatch(/Enter link text/);
  });

  it('marks the selection with a language', () => {
    render(<Editor />);
    const box = screen.getByLabelText('Body');
    box.setSelectionRange(0, 4);
    fireEvent.click(screen.getByRole('button', { name: 'Language of selected text' }));
    fireEvent.click(screen.getByRole('button', { name: 'Spanish' }));
    expect(box.value).toBe('{lang:es}Hola{/lang}');
  });
});

describe('brand colours', () => {
  const style = () => document.documentElement.style;

  it.each(['#f5b301', '#1d4ed8', '#00a37a', '#ffff00', '#0b1f3a'])('keeps buttons and links readable for %s', (color) => {
    applyTheme({ theme_primary: color, theme_secondary: color });
    for (const name of ['--cd-primary', '--cd-secondary']) {
      for (const bg of ['#ffffff', '#f3f5f8', '#e6f0ff']) {
        expect(contrastRatio(style().getPropertyValue(name), bg)).toBeGreaterThanOrEqual(4.5);
      }
    }
    applyTheme({});
  });

  it('warns about secondary on tint and white text on secondary', () => {
    const warnings = getThemeContrastWarnings({ theme_secondary: '#2563eb', theme_tint: '#e6f0ff' }).join('\n');
    expect(warnings).toMatch(/hover text on Soft Highlight/);
    expect(getThemeContrastWarnings({ theme_secondary: '#f5b301' }).join('\n')).toMatch(/skip link/);
  });
});
