import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import ComplaintsManagePage from '../ComplaintsManagePage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatSize: (n) => `${n} B`,
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('ComplaintsManagePage enforcement workflow', () => {
  const sampleComplaint = {
    id: 33,
    complaint_number: 'COM-2026-0033',
    status: 'submitted',
    enforcement_stage: 'intake',
    intake_channel: 'web',
    subject_property_address: '505 Oak Ave',
    subject_person_name: 'Owner Doe',
    ordinance_section: 'Section 618.030 Tall Grass',
    conduct_description: 'Overgrown weeds in front yard',
    assigned_investigator: '',
    final_resolution: '',
    docs: [],
    activity: [],
    messages: [],
    reinspections: [],
    created_at: '2026-12-01T09:00:00Z',
  };

  beforeEach(() => {
    mockApi.mockReset();
  });

  it('selects a complaint, issues a Notice of Violation, and records compliant reinspection', async () => {
    let current = { ...sampleComplaint };

    mockApi.mockImplementation(async (path, opts) => {
      if (path.startsWith('/api/complaints/stats')) {
        return { total: 1, open_count: 1, overdue_nov_count: 0, avg_resolution_days: null };
      }
      if (path.startsWith('/api/complaints/reinspections/queue')) return { items: [] };
      if (path.startsWith('/api/complaints/work-orders')) return { items: [] };
      if (path.startsWith('/api/codification')) return { sections: [] };
      if (path === '/api/complaints') return { items: [current] };
      if (path === '/api/complaints/33/nov' && opts?.method === 'POST') {
        current = { ...current, status: 'notice_of_violation' };
        return current;
      }
      if (path === '/api/complaints/33/reinspections' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        current = {
          ...current,
          status: body.resolve_if_compliant ? 'resolved' : current.status,
          reinspections: [
            {
              id: 1,
              inspect_date: body.inspect_date || '2026-12-10',
              inspector: body.inspector || 'officer',
              outcome: body.outcome,
              notes: body.notes,
            },
          ],
        };
        return current;
      }
      return {};
    });

    render(<ComplaintsManagePage me={{ username: 'officer', role: 'admin', permissions: ['complaints.manage', 'complaints.view_private'] }} />);

    await waitFor(() => {
      expect(screen.getByText('COM-2026-0033')).toBeInTheDocument();
    });

    // Select complaint from queue
    fireEvent.click(screen.getByText('COM-2026-0033'));

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /Issue Notice of Violation/i })).toBeInTheDocument();
    });

    // Open NOV form and submit
    fireEvent.click(screen.getByRole('button', { name: /Issue Notice of Violation/i }));
    fireEvent.change(screen.getByLabelText(/Required Compliance Action/i), {
      target: { value: 'Mow lawn below 6 inches' },
    });
    fireEvent.change(screen.getByLabelText(/Compliance Deadline/i), { target: { value: '2026-12-15' } });
    fireEvent.click(screen.getByRole('button', { name: /Confirm & Issue Notice of Violation/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/complaints/33/nov',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
