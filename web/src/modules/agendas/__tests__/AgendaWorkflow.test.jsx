import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AgendaDetailPage from '../AgendaDetailPage.jsx';
import AgendasListPage from '../AgendasListPage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    api: (...args) => mockApi(...args),
  };
});

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('Consolidated Agenda Workflow', () => {
  const sampleAgenda = {
    id: 10,
    title: 'City Council Regular Meeting',
    body: 'City Council',
    meeting_date: '2026-12-15',
    meeting_time: '18:00',
    status: 'In-Progress Agendas',
    items: [
      { id: 1, position: 1, title: 'Call to Order', documents: [], minutes_roll_call: [] },
    ],
    activity_log: [],
  };

  const samplePrefs = {
    bodies: ['City Council'],
    sections: ['Call to Order', 'New Business'],
    categories: [
      { name: 'In-Progress Agendas', warn_on_leave: false },
      { name: 'Finalized Agendas', warn_on_leave: true },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation((path) => {
      if (path === '/api/agendas/10') return Promise.resolve(sampleAgenda);
      if (path === '/api/agendas') {
        return Promise.resolve([
          { id: 10, title: 'Draft Council Meeting', body: 'City Council', meeting_date: '2026-12-15', status: 'In-Progress Agendas', item_count: 1 },
          { id: 11, title: 'Published Council Meeting', body: 'City Council', meeting_date: '2026-12-20', status: 'Finalized Agendas', finalized_at: '2026-12-10T00:00:00Z', item_count: 3 },
        ]);
      }
      if (path === '/api/agendas/preferences') return Promise.resolve(samplePrefs);
      if (path === '/api/agendas/10/comments') return Promise.resolve([]);
      return Promise.resolve([]);
    });
  });

  it('renders 3 lifecycle stages on AgendaDetailPage and switches Meeting & Minutes modes', async () => {
    const onNavigate = vi.fn();
    const { rerender } = render(
      <AgendaDetailPage agendaId={10} tab="edit" onNavigate={onNavigate} />
    );

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '1. Build & Items' })).toBeInTheDocument();
    });
    expect(screen.getByRole('tab', { name: '2. Packet & Publish' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: '3. Meeting & Minutes' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: '2. Packet & Publish' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/contents');

    rerender(<AgendaDetailPage agendaId={10} tab="contents" onNavigate={onNavigate} />);
    expect(screen.getByText('Packet & Publishing')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Full Packet PDF/i })).toBeInTheDocument();

    rerender(<AgendaDetailPage agendaId={10} tab="live" onNavigate={onNavigate} />);
    expect(screen.getByRole('button', { name: 'Live Clerk Console' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Full Minutes & PDF' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/minutes');
  });

  it('filters agendas by status pills and links to Boards & Templates on AgendasListPage', async () => {
    const onNavigate = vi.fn();
    render(<AgendasListPage onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText('Draft Council Meeting')).toBeInTheDocument();
      expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Finalized \(1\)/ }));
    expect(screen.queryByText('Draft Council Meeting')).not.toBeInTheDocument();
    expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Boards & Templates' }));
    expect(onNavigate).toHaveBeenCalledWith('#preferences-agenda');
  });
});
