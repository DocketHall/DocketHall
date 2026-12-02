import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import FormsManagePage from '../FormsManagePage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', () => ({
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({
  default: () => <div data-testid="notifications-card" />,
}));

describe('FormsManagePage workflow', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('lists forms and loads submissions for a form', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/forms') {
        return [
          {
            id: 5,
            title: 'Park Improvement Survey',
            slug: 'park-survey',
            form_kind: 'form',
            is_public: true,
            submission_count: 1,
            fields: [{ id: 'priority', label: 'Top Priority', type: 'text', required: true }],
          },
        ];
      }
      if (path === '/api/forms/5/submissions') {
        return [
          {
            id: 100,
            created_at: '2026-12-01T12:00:00Z',
            submitter_name: 'Resident',
            status: 'new',
            data: undefined,
            responses: { priority: 'More shade trees' },
          },
        ];
      }
      return [];
    });

    render(<FormsManagePage />);

    await waitFor(() => {
      expect(screen.getByText('Park Improvement Survey')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Responses' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/forms/5/submissions');
      expect(screen.getByText(/More shade trees/i)).toBeInTheDocument();
    });
  });
});
