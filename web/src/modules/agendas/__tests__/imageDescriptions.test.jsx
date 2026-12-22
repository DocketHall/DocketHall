import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import AgendaItemsTab from '../AgendaItemsTab.jsx';

const reply = (body) => ({ ok: true, status: 200, json: async () => body, headers: { get: () => null } });
const agenda = {
  id: 1,
  items: [{
    id: 2, position: 1, title: 'Zoning', documents: [
      { id: 3, title: 'Site map', filename: 'map.png', doc_type: 'PNG', size_bytes: 10, alt_text: '' },
    ],
  }],
};

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('picture attachments', () => {
  it('saves a description for an uploaded picture', async () => {
    const fetchMock = vi.fn(async () => reply(agenda));
    vi.stubGlobal('fetch', fetchMock);
    render(<AgendaItemsTab agenda={agenda} agendasList={[]} onAgendaUpdated={() => {}} />);
    fireEvent.change(screen.getByLabelText(/^Image description/), { target: { value: 'Map of lot 4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save description: Site map' }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [url, opts] = fetchMock.mock.calls[0];
    expect(url).toBe('/api/agendas/1/items/2/documents/3');
    expect(JSON.parse(opts.body)).toEqual({ alt_text: 'Map of lot 4' });
  });

  it('asks for a description when a picture is chosen for upload and sends it', async () => {
    const fetchMock = vi.fn(async () => reply(agenda));
    vi.stubGlobal('fetch', fetchMock);
    render(<AgendaItemsTab agenda={{ id: 1, items: [{ id: 2, position: 1, title: 'Zoning', documents: [] }] }} agendasList={[]} onAgendaUpdated={() => {}} />);
    const file = new File(['x'], 'photo.jpg', { type: 'image/jpeg' });
    const input = screen.getByLabelText('Attachment file (required) for Zoning');
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.change(screen.getByLabelText('Image description'), { target: { value: 'A culvert' } });
    fireEvent.submit(input.closest('form'));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][1].body.get('alt_text')).toBe('A culvert');
  });
});
