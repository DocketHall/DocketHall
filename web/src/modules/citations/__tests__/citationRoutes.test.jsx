import React from 'react';
import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import citationsModule from '../index.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  formatDate: (d) => d || '—',
  formatDateOnly: (d) => d || '—',
  hasPermission: () => true,
}));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({
  default: () => <div data-testid="citation-notifications-card" />,
}));
vi.mock('../../../core/BillingManagePage.jsx', () => ({
  default: ({ pageTitle, hideTabs }) => (
    <div data-testid="billing-manage-mock" data-hide-tabs={String(Boolean(hideTabs))}>
      <h1>{pageTitle}</h1>
    </div>
  ),
}));

describe('citation routes', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  const { component: Page } = citationsModule.routes[0];

  it.each([['', 'Citation Tracking'], ['/create', 'Issue'], ['/tools', ''], ['/reconciliation', '']])(
    'shows the view of the menu entry citations-manage%s without tabs', (tab) => {
      render(<Page />, { at: `/app/citations-manage${tab}` });
      expect(screen.getByTestId('billing-manage-mock')).toHaveAttribute('data-hide-tabs', 'true');
    },
  );
});
