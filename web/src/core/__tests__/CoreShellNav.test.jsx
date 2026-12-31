import React from 'react';
import { render, screen, fireEvent, within } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import CoreShell from '../CoreShell.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  hasPermission: () => true,
  roleLabel: (r) => r,
  ROLE_LABELS: { admin: 'Administrator', applicant: 'Resident' },
}));

vi.mock('../toast.jsx', () => ({
  useToast: () => vi.fn(),
}));

vi.mock('../registry.js', () => ({
  loadEnabledFrontendModules: async () => ({
    permits: {
      id: 'permits',
      advancedSections: ['preferences-permits'],
      routes: [
        {
          match: (h) => (h.startsWith('permits-review') ? {} : null),
          component: () => <div data-testid="staff-permits-view">Staff Permits</div>,
        },
        {
          match: (h) => (h === 'my-permits' ? {} : null),
          component: () => <div data-testid="resident-permits-view">Resident Permits</div>,
        },
      ],
    },
  }),
}));

vi.mock('../MyAccountPage.jsx', () => ({
  default: () => <div data-testid="my-account-view">My Account</div>,
}));

vi.mock('../ActionItemsPage.jsx', () => ({
  default: () => <div data-testid="action-items-view">Action Items</div>,
}));

describe('CoreShell navigation, Admin split, Simple/Full & Staff/Resident switching', () => {
  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    window.history.replaceState(null, '', '/app/permits-review/42');
  });

  it('splits Administration into Site & Access / Compliance & System, filters Simple vs Full, and switches routes on Staff <-> Resident toggle', async () => {
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/me') return { id: 1, username: 'admin', role: 'admin', permissions: ['permits.manage', 'permits.submit', 'settings.manage'] };
      if (url === '/api/modules') {
        return {
          modules: [
            {
              id: 'permits',
              name: 'Permits',
              nav_groups: [
                {
                  id: 'permits-staff',
                  section_title: 'Staff',
                  items: [
                    { section: 'permits-review', label: 'Permit Review Queue' },
                    { section: 'preferences-permits', label: 'Permit Preferences' },
                  ],
                },
                {
                  id: 'permits-applicant',
                  section_title: 'Applicant',
                  items: [{ section: 'my-permits', label: 'My Permits' }],
                },
              ],
            },
            {
              id: 'licensing',
              name: 'Licensing & Compliance',
              nav_groups: [
                {
                  id: 'licensing-resident',
                  section_title: 'Applicant',
                  items: [{ section: 'my-account/contractor', label: 'Contractor Registration', icon: 'contractors' }],
                },
              ],
            },
          ],
          permissions_catalog: [],
        };
      }
      if (url === '/api/branding') return { city_title: 'Oakridge', has_city_logo: false };
      if (url === '/api/backup/status') return { overdue: false };
      if (url === '/api/agendas/backlog') return { items: [] };
      return {};
    });

    const { container } = render(<CoreShell />);

    expect(await screen.findByTestId('staff-permits-view')).toBeInTheDocument();

    const header = within(container.querySelector('header'));
    fireEvent.click(header.getByRole('button', { name: /account/i }));
    expect(screen.getByRole('link', { name: 'My Account' })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });

    const sidebar = within(container.querySelector('nav'));

    // Administration split into two groups
    const siteAccessBtn = sidebar.getByRole('button', { name: /Site & Access/i });
    const complianceBtn = sidebar.getByRole('button', { name: /Compliance & System/i });
    expect(siteAccessBtn).toBeInTheDocument();
    expect(complianceBtn).toBeInTheDocument();

    // Simple mode hides Permit Preferences in the sidebar; Full mode reveals it
    fireEvent.click(sidebar.getByRole('button', { name: 'Simple' }));
    expect(sidebar.queryByRole('link', { name: 'Permit Preferences' })).toBeNull();
    fireEvent.click(sidebar.getByRole('button', { name: 'Full' }));
    expect(sidebar.getByRole('link', { name: 'Permit Preferences' })).toBeInTheDocument();

    // Toggling one sidebar group preserves the open/closed state of other groups
    const permitsBtn = sidebar.getByRole('button', { name: /Permits/i });
    expect(permitsBtn).toHaveAttribute('aria-expanded', 'true');
    expect(siteAccessBtn).toHaveAttribute('aria-expanded', 'false');
    fireEvent.click(siteAccessBtn);
    expect(siteAccessBtn).toHaveAttribute('aria-expanded', 'true');
    expect(permitsBtn).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(complianceBtn);
    expect(complianceBtn).toHaveAttribute('aria-expanded', 'true');
    expect(siteAccessBtn).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(permitsBtn);
    expect(permitsBtn).toHaveAttribute('aria-expanded', 'false');
    expect(siteAccessBtn).toHaveAttribute('aria-expanded', 'true');
    fireEvent.click(permitsBtn);
    expect(permitsBtn).toHaveAttribute('aria-expanded', 'true');

    // Toggling to Resident / Member while on permits-review switches right pane to my-permits
    fireEvent.click(sidebar.getByRole('tab', { name: 'Resident / Member' }));
    expect(await screen.findByTestId('resident-permits-view')).toBeInTheDocument();
    expect(sidebar.getByRole('link', { name: 'Contractor Registration' })).toBeInTheDocument();

    // Simple | Full toggle is hidden in Resident / Member view
    expect(sidebar.queryByRole('button', { name: 'Simple' })).toBeNull();
  });
});
