import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import SetupWizardModal from '../SetupWizardModal.jsx';
import GettingStartedCard from '../GettingStartedCard.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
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
        return { city_title: 'Millbrook', home_heading: '', city_timezone: '' };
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

    fireEvent.change(screen.getByLabelText(/Welcome Heading/i), { target: { value: 'Welcome neighbors' } });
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

describe('GettingStartedCard Setup Wizard visibility', () => {
  it('hides Setup Wizard button for citizen (applicant) accounts', () => {
    render(<GettingStartedCard section="my-account" onNavigate={vi.fn()} userRole="applicant" />);
    expect(screen.getByText(/Getting Started with My Account/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Setup Wizard/i })).not.toBeInTheDocument();
  });

  it('shows Setup Wizard to admins until setup is done, then only on General & Branding', () => {
    const wizard = () => screen.queryByRole('button', { name: /Setup Wizard/i });
    const card = (section, setupDone) => <GettingStartedCard section={section} onNavigate={vi.fn()} userRole="admin" setupDone={setupDone} />;
    const { rerender } = render(card('permits-review', false));
    expect(wizard()).toBeInTheDocument();
    rerender(card('my-account', false));
    expect(wizard()).toBeNull();
    rerender(card('permits-review', true));
    expect(wizard()).toBeNull();
    rerender(card('preferences-general', true));
    expect(wizard()).toBeInTheDocument();
  });
});
