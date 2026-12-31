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
  default: ({ pageTitle, initialTab, hideTabs }) => (
    <div data-testid="billing-manage-mock" data-tab={initialTab} data-hide-tabs={String(Boolean(hideTabs))}>
      <h1>{pageTitle}</h1>
    </div>
  ),
}));

describe('citation routes', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('routes all 5 citations-manage left-menu sub-views without duplicate tabs', () => {
    const route = citationsModule.routes[0];
    expect(route.match('citations-manage')).toEqual({ initialTab: 'ledger' });
    expect(route.match('citations-manage/create')).toEqual({ initialTab: 'create' });
    expect(route.match('citations-manage/contests')).toEqual({ initialTab: 'contests' });
    expect(route.match('citations-manage/tools')).toEqual({ initialTab: 'tools' });
    expect(route.match('citations-manage/reconciliation')).toEqual({ initialTab: 'reconciliation' });

    const Comp = route.component;
    render(<Comp initialTab="create" />);
    const el = screen.getByTestId('billing-manage-mock');
    expect(el).toHaveAttribute('data-tab', 'create');
    expect(el).toHaveAttribute('data-hide-tabs', 'true');
  });
});
