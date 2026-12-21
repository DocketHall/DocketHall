import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import UsersPage from '../UsersPage.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    api: (...args) => mockApi(...args),
    formatDate: (d) => d || '—',
    hasPermission: () => true,
  };
});

vi.mock('../toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('UsersPage management workflow', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('lists users and creates a new staff user', async () => {
    let users = [
      { id: 1, username: 'admin', email: 'admin@city.gov', role: 'admin', is_active: true, permissions: [] },
    ];

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/users' && !opts?.method) return users;
      if (path === '/api/users' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        const created = { id: 2, ...body, is_active: true, permissions: [] };
        users = [...users, created];
        return created;
      }
      return {};
    });

    render(<UsersPage me={{ id: 1, username: 'admin', role: 'admin' }} permissionsCatalog={[]} />);

    await waitFor(() => {
      expect(screen.getByText('admin')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /\+ Add User/i }));
    fireEvent.change(screen.getByLabelText(/^Email$/i), { target: { value: 'newclerk@city.gov' } });
    fireEvent.change(screen.getByLabelText(/^First Name/i), { target: { value: 'New' } });
    fireEvent.change(screen.getByLabelText(/^Last Name/i), { target: { value: 'Clerk' } });
    fireEvent.click(screen.getByRole('button', { name: /Create User/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/users',
        expect.objectContaining({
          method: 'POST',
          body: expect.stringContaining('"email":"newclerk@city.gov"'),
        }),
      );
    });
  });
});
