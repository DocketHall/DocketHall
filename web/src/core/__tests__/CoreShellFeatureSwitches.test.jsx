import React from 'react';
import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import CoreShell from '../CoreShell.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../toast.jsx', () => ({ useToast: () => vi.fn() }));
vi.mock('../registry.js', () => ({
  loadEnabledFrontendModules: async () => ({
    permits: {
      id: 'permits',
      featurePages: [[/^permits-reports$/, 'reports']],
      routes: [{ match: (h) => (h === 'permits-reports' ? {} : null), component: () => <div data-testid="reports">Reports</div> }],
    },
  }),
}));

describe('the address of a switched-off page', () => {
  let features;

  beforeEach(() => {
    localStorage.clear();
    window.history.replaceState(null, '', '/app/permits-reports');
    mockApi.mockReset();
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/me') return { id: 1, username: 'clerk', role: 'admin', permissions: ['permits.manage'] };
      if (url === '/api/modules') return { modules: [{ id: 'permits', name: 'Permits', enabled_features: features, nav_groups: [] }] };
      return {};
    });
  });

  it('says the feature is turned off', async () => {
    features = { reports: false };
    render(<CoreShell />);
    expect(await screen.findByRole('heading', { name: 'This feature is turned off' })).toBeInTheDocument();
    expect(screen.queryByTestId('reports')).not.toBeInTheDocument();
  });

  it('opens the page when the feature is on', async () => {
    features = { reports: true };
    render(<CoreShell />);
    expect(await screen.findByTestId('reports')).toBeInTheDocument();
  });
});
