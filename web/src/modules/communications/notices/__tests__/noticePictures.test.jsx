import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply } from '../../../../test/fetch.js';
import NoticesManagePage from '../NoticesManagePage.jsx';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('notice picture description', () => {
  it('is required for a picture and is sent with the post and the upload', async () => {
    const fetchMock = vi.fn(async (url, opts = {}) => {
      if (url.endsWith('/attachment')) return reply({ attachment_url: '/api/notices/public/7/attachment', attachment_filename: 'site.png' });
      if (opts.method) return reply({ id: 7, title: 'Hearing' });
      return reply([]);
    });
    vi.stubGlobal('fetch', fetchMock);
    history.replaceState(null, '', '/app/notices-manage/create');
    render(<NoticesManagePage />);
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Hearing' } });
    fireEvent.change(screen.getByLabelText('Upload notice attachment'), { target: { files: [new File(['x'], 'site.png', { type: 'image/png' })] } });
    const alt = screen.getByLabelText('Image description (required)');
    expect(alt.required).toBe(true);
    fireEvent.change(alt, { target: { value: 'Aerial view of the site' } });
    fireEvent.submit(alt.closest('form'));
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => u === '/api/notices/7/attachment')).toBe(true));
    const post = fetchMock.mock.calls.find(([u, o]) => u === '/api/notices' && o?.method === 'POST');
    expect(JSON.parse(post[1].body).attachment_alt).toBe('Aerial view of the site');
    const upload = fetchMock.mock.calls.find(([u]) => u === '/api/notices/7/attachment');
    expect(upload[1].body.get('alt_text')).toBe('Aerial view of the site');
  });
});
