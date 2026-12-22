import React from 'react';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import RichTextContent from '../RichTextContent.jsx';
import RichTextEditor from '../RichTextEditor.jsx';

describe('RichTextContent font colors', () => {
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

describe('RichTextEditor font color picker', () => {
  it('wraps selected text with a preset color and renders it in Preview', () => {
    const onChange = vi.fn();
    const { rerender } = render(
      <RichTextEditor id="blog-body" label="Body" value="Hello world" onChange={onChange} />
    );

    const textarea = screen.getByLabelText('Body');
    textarea.setSelectionRange(6, 11);

    fireEvent.click(screen.getByRole('button', { name: 'A — Text Color' }));
    fireEvent.click(screen.getByRole('button', { name: 'Crimson (#b91c1c)' }));

    expect(onChange).toHaveBeenCalledWith('Hello {color:#b91c1c}world{/color}');

    rerender(
      <RichTextEditor
        id="blog-body"
        label="Body"
        value="Hello {color:#b91c1c}world{/color}"
        onChange={onChange}
      />
    );
    fireEvent.click(screen.getByRole('button', { name: 'Preview' }));
    expect(screen.getByText('world')).toHaveStyle({ color: '#b91c1c' });
  });

  it('supports applying a custom color from the color input', () => {
    const onChange = vi.fn();
    render(<RichTextEditor id="blog-body" label="Body" value="Highlight" onChange={onChange} />);

    const textarea = screen.getByLabelText('Body');
    textarea.setSelectionRange(0, 9);

    fireEvent.click(screen.getByRole('button', { name: 'A — Text Color' }));
    const colorInput = screen.getByLabelText('Custom:');
    fireEvent.change(colorInput, { target: { value: '#2563eb' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply' }));

    expect(onChange).toHaveBeenCalledWith('{color:#2563eb}Highlight{/color}');
  });
});
