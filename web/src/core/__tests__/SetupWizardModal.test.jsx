import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { validationError } from '../http.js';
import SetupWizardModal from '../SetupWizardModal.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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
    render(<SetupWizardModal onClose={vi.fn()} onNavigate={vi.fn()} />);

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

  it('marks the field the server refused and stays on the step', async () => {
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/branding' && opts?.method === 'PUT') throw validationError([{ loc: ['body', 'city_title'], msg: 'Use at most 120 characters.' }]);
      return answer(path, opts);
    });
    render(<SetupWizardModal onClose={vi.fn()} onNavigate={vi.fn()} />);
    const name = await screen.findByDisplayValue('Millbrook');
    fireEvent.change(name, { target: { value: 'A very long name' } });
    fireEvent.click(screen.getByRole('button', { name: /Save & Continue/i }));
    expect(await screen.findByText(/Use at most 120 characters/)).toBeInTheDocument();
    expect(name).toHaveAttribute('aria-invalid', 'true');
    expect(name).toHaveValue('A very long name');
  });
});
