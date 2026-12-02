import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import SetupWizardModal from '../SetupWizardModal.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', () => ({
  api: (...args) => mockApi(...args),
}));

vi.mock('../toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

describe('SetupWizardModal', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/branding' && !opts?.method) {
        return { city_title: 'Millbrook', tagline: 'Civic Portal' };
      }
      if (path === '/api/integrations/email') return { configured: false };
      if (path === '/api/branding' && opts?.method === 'PUT') return {};
      if (path === '/api/pages/seed-legal-templates' && opts?.method === 'POST') {
        return { created: ['accessibility-statement', 'privacy-policy', 'terms-of-use'], skipped: [] };
      }
      return {};
    });
  });

  it('saves city branding and seeds legal & accessibility pages', async () => {
    render(<SetupWizardModal open={true} onClose={vi.fn()} onNavigate={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByDisplayValue('Millbrook')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Save & Continue/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/branding', expect.objectContaining({ method: 'PUT' }));
    });

    fireEvent.click(screen.getByRole('button', { name: /4\. Legal & Accessibility/i }));
    fireEvent.click(screen.getByRole('button', { name: /Seed Legal & Accessibility Pages/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/pages/seed-legal-templates', { method: 'POST' });
    });
  });
});
