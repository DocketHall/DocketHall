import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { SectionEditor } from '../SectionEditor.jsx';

const reply = (body) => ({ ok: true, status: 200, json: async () => body, headers: { get: () => null } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('section image warnings', () => {
  it('keeps the warnings from a save on the page', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url, opts = {}) => (opts.method === 'PATCH'
      ? reply({ warnings: ['1 image(s) need a real description of what they show.'] })
      : reply([]))));
    render(<SectionEditor section={{ id: 4, section_number: '1.1', title: 'Fences', body: '' }} allSectionsMap={new Map()} onSaved={async () => {}} />);
    fireEvent.change(screen.getByLabelText('Section Title (required)'), { target: { value: 'Fences and walls' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Section' }));
    expect(await screen.findByText(/need a real description/)).toBeTruthy();
  });
});
