import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import DirectoryManagePage from '../DirectoryManagePage.jsx';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('DirectoryManagePage workflows', () => {
  beforeEach(() => {
    mockApi.mockReset();
    window.history.replaceState(null, '', '/app/directory-manage');
  });

  it('opens directly to Boards & Commissions and Public FAQs and creates an FAQ', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/directory/contacts') return [];
      if (url === '/api/directory/faqs' && !opts) {
        return [{ id: 1, question: 'When are meetings?', answer: 'First Tuesday.', category: 'General', sort_order: 1, is_public: true }];
      }
      if (url === '/api/directory/faqs' && opts?.method === 'POST') {
        return { id: 2 };
      }
      if (url === '/api/directory/resources') return [];
      if (url === '/api/directory/boards') {
        return [{ id: 1, board_name: 'Planning Commission', seat_name: 'Chair', member_name: 'Pat Lee', is_vacant: false, is_public: true }];
      }
      if (url === '/api/directory/locations') return [];
      return {};
    });

    const { rerender } = render(<DirectoryManagePage initialTab="boards" />);
    expect(await screen.findByText('Planning Commission')).toBeInTheDocument();

    rerender(<DirectoryManagePage initialTab="faqs" />);
    expect(await screen.findByText('When are meetings?')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '+ Add FAQ' }));
    fireEvent.change(screen.getByPlaceholderText(/When is brush pickup/i), {
      target: { value: 'Where do I pay water bills?' },
    });
    fireEvent.change(screen.getByPlaceholderText(/Clear answer for residents/i), {
      target: { value: 'Use the online Pay Bills portal.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Add FAQ/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/directory/faqs',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
