/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ModalDialog from '../ModalDialog.jsx';
import RichTextEditor from '../RichTextEditor.jsx';
import { pressEscape } from '../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  formatDate: (d) => d || '—',
}));

describe('toolbar, links and languages', () => {
  function Editor() {
    const [value, setValue] = useState('Hola');
    return <RichTextEditor label="Body" value={value} onChange={setValue} />;
  }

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

  it('requires a link label', async () => {
    render(<Editor />);
    fireEvent.click(screen.getByRole('button', { name: 'Link' }));
    fireEvent.change(screen.getByLabelText(/Link URL/), { target: { value: 'https://example.org' } });
    fireEvent.submit(screen.getByLabelText(/Link URL/).closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter link text');
    expect(screen.getByRole('dialog', { name: 'Insert Link' })).toBeInTheDocument();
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

describe('editing', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  function Editor({ initial, onOuterClose }) {
    const [text, setText] = useState(initial);
    const editor = <RichTextEditor id="body" label="Body" value={text} onChange={setText} />;
    return onOuterClose ? <ModalDialog ariaLabel="Edit" onClose={onOuterClose}>{editor}</ModalDialog> : editor;
  }

  it('keeps typed text when a line button is pressed with nothing selected', () => {
    render(<Editor initial={'Intro\nOffice hours are 9 to 5'} />);
    const ta = screen.getByLabelText('Body');
    ta.setSelectionRange(ta.value.length, ta.value.length);
    fireEvent.click(screen.getByRole('button', { name: /Heading 2/ }));
    expect(ta.value).toBe('Intro\n## Office hours are 9 to 5');
  });

  it('Escape closes only the colour picker, not the dialog around it', () => {
    const onClose = vi.fn();
    render(<Editor initial="x" onOuterClose={onClose} />);
    fireEvent.click(screen.getByRole('button', { name: 'A — Text Color' }));
    pressEscape();
    expect(screen.queryByRole('dialog', { name: 'Choose text color' })).toBeNull();
    expect(onClose).not.toHaveBeenCalled();
  });
});

describe('text colour picker', () => {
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

describe('gallery photo picker', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('takes the address of a picture on this site only', async () => {
    mockApi.mockRejectedValue(new Error('Gallery is off'));
    const onChange = vi.fn();
    render(<RichTextEditor id="blog-body" label="Body" value="" onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: 'Photo' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Insert Image URL' }));
    const address = screen.getByLabelText(/Image address/);
    fireEvent.change(screen.getByLabelText(/Alternative/), { target: { value: 'Map' } });
    for (const refused of ['https://example.com/a.png', '/api/backup/export']) {
      fireEvent.change(address, { target: { value: refused } });
      fireEvent.submit(address.closest('form'));
      expect(await screen.findByRole('alert')).toHaveTextContent('stored on this site');
    }
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.change(address, { target: { value: '/api/gallery/public/photos/4/image' } });
    fireEvent.submit(address.closest('form'));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.stringContaining('![Map](/api/gallery/public/photos/4/image)')));
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('uploads a photo and inserts it, and keeps what was typed when it is refused', async () => {
    const uploads = [];
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/gallery/albums') return [{ id: 7, title: 'Parks' }];
      if (path !== '/api/gallery/albums/7/photos') return [];
      uploads.push(Object.fromEntries(opts.body));
      if (uploads.length === 1) throw new Error('The picture is too large.');
      return { id: 9, image_url: '/api/gallery/public/photos/9/image', alt_text: 'Pond', caption: '' };
    });
    const onChange = vi.fn();
    render(<RichTextEditor id="blog-body" label="Body" value="" onChange={onChange} />);
    fireEvent.click(screen.getByRole('button', { name: 'Photo' }));
    const upload = await screen.findByRole('button', { name: 'Upload & Insert' });
    fireEvent.submit(upload.closest('form'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Select an album and an image file.');
    fireEvent.change(screen.getByLabelText('Image File'), { target: { files: [new File(['x'], 'pond.png', { type: 'image/png' })] } });
    fireEvent.change(screen.getByLabelText(/Alternative/), { target: { value: ' Pond ' } });
    fireEvent.submit(upload.closest('form'));
    expect(await screen.findByText('The picture is too large.')).toBeInTheDocument();
    expect(screen.getByLabelText(/Alternative/)).toHaveValue(' Pond ');
    fireEvent.submit(upload.closest('form'));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(expect.stringContaining('![Pond](/api/gallery/public/photos/9/image)')));
    expect(uploads[1]).toMatchObject({ alt_text: 'Pond', title: 'Pond' });
    expect(uploads[1].file.name).toBe('pond.png');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('inserts a gallery photo into RichTextEditor markdown', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/gallery/photos') {
        return [
          {
            id: 42,
            title: 'City Hall',
            alt_text: 'Front view of City Hall',
            caption: 'Main entrance',
            album_title: 'Buildings',
            image_url: '/api/gallery/public/photos/42/image',
          },
        ];
      }
      if (path === '/api/gallery/albums') return [];
      return [];
    });

    const onChange = vi.fn();
    render(<RichTextEditor id="blog-body" label="Body" value="" onChange={onChange} />);

    fireEvent.click(screen.getByRole('button', { name: 'Photo' }));
    await waitFor(() => {
      expect(screen.getByText('City Hall')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('City Hall'));
    expect(onChange).toHaveBeenCalledWith(
      expect.stringContaining('![Front view of City Hall](/api/gallery/public/photos/42/image)'),
    );
  });
});
