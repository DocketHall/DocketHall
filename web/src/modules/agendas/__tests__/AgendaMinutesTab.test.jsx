import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AgendaMinutesTab from '../AgendaMinutesTab.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', () => ({
  api: (...args) => mockApi(...args),
}));

describe('AgendaMinutesTab workflow', () => {
  const baseAgenda = {
    id: 10,
    title: 'City Council Regular Meeting',
    minutes_attendance: '',
    minutes_notes: '',
    minutes_status: 'draft',
    has_uploaded_minutes: false,
    uploaded_minutes_name: '',
    items: [
      {
        id: 101,
        title: 'Approve Street Paving Contract',
        section: 'New Business',
        minutes_action: '',
        minutes_motion_by: '',
        minutes_second_by: '',
        minutes_vote: '',
        minutes_notes: '',
        minutes_roll_call: [],
        ordinance_number: '',
      },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    global.fetch = vi.fn();
    global.confirm = vi.fn(() => true);
  });

  it('supports recording attendance, auto-generating draft, approving minutes, and item votes', async () => {
    const onAgendaUpdated = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/agendas/council-members') {
        return { members: ['Mayor Lee', 'Member Patel'] };
      }
      if (path === '/api/agendas/10/generate-minutes-draft') {
        return { ...baseAgenda, minutes_notes: 'DRAFT MINUTES — City Council Regular Meeting', minutes_status: 'draft' };
      }
      if (path === '/api/agendas/10' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return { ...baseAgenda, ...body };
      }
      if (path === '/api/agendas/10/items/101' && opts?.method === 'PATCH') {
        const body = JSON.parse(opts.body);
        return {
          ...baseAgenda,
          items: [{ ...baseAgenda.items[0], ...body }],
        };
      }
      return {};
    });

    render(<AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={onAgendaUpdated} />);

    await waitFor(() => {
      expect(screen.getByText('Mayor Lee')).toBeInTheDocument();
    });

    // 1. Auto-generate draft minutes
    fireEvent.click(screen.getByRole('button', { name: /Auto-Generate Draft Minutes/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/generate-minutes-draft', { method: 'POST' });
    });

    // 2. Record attendance and approve minutes
    fireEvent.change(screen.getByLabelText(/Attendance \/ Roll Call/i), {
      target: { value: 'Present: Mayor Lee, Member Patel' },
    });
    fireEvent.change(screen.getByLabelText(/Minutes Approval Status/i), {
      target: { value: 'approved' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Save Attendance & Notes/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10', expect.objectContaining({
        method: 'PATCH',
      }));
    });

    // 3. Record roll-call vote on item and save item minutes
    const ayeButtons = screen.getAllByRole('button', { name: 'Aye' });
    fireEvent.click(ayeButtons[0]);
    fireEvent.click(ayeButtons[1]);
    fireEvent.click(screen.getByRole('button', { name: /Save Item Minutes/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/items/101', expect.objectContaining({
        method: 'PATCH',
      }));
    });
  });

  it('supports uploading a pre-made minutes PDF and reverting to generated minutes', async () => {
    const onReload = vi.fn().mockResolvedValue(undefined);
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/agendas/council-members') return { members: [] };
      if (path === '/api/agendas/10/minutes-pdf' && opts?.method === 'DELETE') {
        return { has_uploaded_minutes: false, uploaded_minutes_name: '' };
      }
      return {};
    });
    global.fetch.mockResolvedValue({
      ok: true,
      json: async () => ({ has_uploaded_minutes: true, uploaded_minutes_name: 'signed_minutes.pdf' }),
    });

    const { rerender } = render(
      <AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={vi.fn()} onReload={onReload} />,
    );

    const fileInput = document.querySelector('input[type="file"]');
    const pdfFile = new File(['%PDF-1.4\n'], 'signed_minutes.pdf', { type: 'application/pdf' });
    fireEvent.change(fileInput, { target: { files: [pdfFile] } });

    await waitFor(() => {
      expect(global.fetch).toHaveBeenCalledWith(
        '/api/agendas/10/minutes-pdf',
        expect.objectContaining({ method: 'POST' }),
      );
      expect(onReload).toHaveBeenCalled();
    });

    // Re-render with uploaded minutes active and revert
    rerender(
      <AgendaMinutesTab
        agenda={{ ...baseAgenda, has_uploaded_minutes: true, uploaded_minutes_name: 'signed_minutes.pdf' }}
        onAgendaUpdated={vi.fn()}
        onReload={onReload}
      />,
    );
    expect(screen.getByText('Pre-Made Minutes PDF')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Revert to Generated Minutes/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/agendas/10/minutes-pdf', { method: 'DELETE' });
    });
  });

  it('sends draft minutes to a subsequent agenda for approval', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/agendas/council-members') return { members: [] };
      if (path === '/api/agendas') {
        return [
          { id: 10, title: 'City Council Regular Meeting', meeting_date: '2026-08-12' },
          { id: 11, title: 'Next Council Meeting', meeting_date: '2026-09-09', status: 'In-Progress Agendas' },
        ];
      }
      if (path === '/api/agendas/preferences') return { sections: ['Call to Order', 'Consent Agenda'] };
      if (path === '/api/agendas/10/minutes/send-for-approval' && opts?.method === 'POST') {
        return {
          ok: true,
          target_agenda_id: 11,
          target_agenda_title: 'Next Council Meeting',
          item_id: 55,
          item_title: 'Approve Minutes — City Council Regular Meeting (2026-08-12)',
        };
      }
      return {};
    });

    render(
      <AgendaMinutesTab agenda={baseAgenda} onAgendaUpdated={vi.fn()} onReload={vi.fn()} onNavigate={onNavigate} />,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Send to Agenda for Approval' }));

    await waitFor(() => {
      expect(screen.getByRole('dialog', { name: 'Send Minutes to Agenda for Approval' })).toBeInTheDocument();
      expect(screen.getByRole('button', { name: 'Add to Agenda' })).not.toBeDisabled();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Add to Agenda' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/agendas/10/minutes/send-for-approval',
        expect.objectContaining({ method: 'POST' }),
      );
    });

    const openLink = await screen.findByRole('button', { name: /Open Target Agenda/i });
    fireEvent.click(openLink);
    expect(onNavigate).toHaveBeenCalledWith('#agendas/11');
  });
});
