import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../../test/fetch.js';
import SpeakerQueuePanel from '../SpeakerQueuePanel.jsx';

describe('SpeakerQueuePanel', () => {
  let fetchSpy;

  beforeEach(() => { window.confirm = vi.fn(() => true); });

  afterEach(() => vi.restoreAllMocks());

  it('SpeakerQueuePanel sends valid JSON when calling up a speaker', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/agendas/1/speakers' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse([{ id: 5, queue_order: 1, speaker_name: 'Jordan', status: 'waiting', speaking_seconds: 180 }]);
      }
      if (url === '/api/agendas/1/speakers/5' && opts?.method === 'PATCH') {
        return jsonResponse({ id: 5, status: 'speaking' });
      }
      return jsonResponse({});
    });

    const onCall = vi.fn();
    render(<SpeakerQueuePanel agendaId={1} items={[]} onCallSpeaker={onCall} />);
    const callBtn = await screen.findByRole('button', { name: /^Call Up:/ });
    fireEvent.click(callBtn);

    await waitFor(() => {
      const patchCall = fetchSpy.mock.calls.find(([u]) => u === '/api/agendas/1/speakers/5');
      expect(patchCall).toBeTruthy();
      expect(typeof patchCall[1].body).toBe('string');
      expect(JSON.parse(patchCall[1].body)).toEqual({ status: 'speaking' });
    });
  });

  it('shows staff what the speaker wrote', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => jsonResponse([
      { id: 5, queue_order: 1, speaker_name: 'Ann Lee', status: 'waiting', organization: 'Elm Street', topic_note: 'Parking' },
    ]));
    render(<SpeakerQueuePanel agendaId={1} />);
    expect(await screen.findByText('Elm Street · Parking')).toBeInTheDocument();
  });
});
