import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const mockApi = vi.fn();
vi.mock('../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));

import AgendasPublicTab from '../AgendasPublicTab.jsx';

const meeting = {
  id: 3, title: 'May meeting', body: 'City Council', meeting_date: '2026-05-01', media_type: 'video',
  media_url: 'https://media.example.org/may.mp4', has_captions: true, has_transcript: true, item_count: 0, doc_count: 0,
};

describe('meeting recording', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(async (url) => ({ ok: true, json: async () => (String(url) === '/api/agendas/public' ? { items: [meeting] } : { items: [] }) })));
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/agendas/public/3') return { ...meeting, media_transcript: 'Mayor: welcome.', items: [] };
      return { items: [] };
    });
  });

  it('plays a video file with a caption track and offers the transcript', async () => {
    const { container } = render(<AgendasPublicTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Watch Video for May meeting' }));
    const track = container.querySelector('video track');
    expect(track.getAttribute('kind')).toBe('captions');
    expect(track.getAttribute('src')).toBe('/api/agendas/public/3/captions.vtt');
    expect(screen.getByText('Read transcript')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText('Mayor: welcome.')).toBeInTheDocument());
  });
});
