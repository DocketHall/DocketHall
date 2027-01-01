import React from 'react';
import { act, render, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import CoreShell from '../CoreShell.jsx';
import { resolveNavMeta } from '../routeMeta.js';
import { resolveRoute } from '../shell/resolveRoute.js';
import { ToastProvider } from '../toast.jsx';
import utilitiesModule from '../../modules/utilities/index.jsx';

const mockApi = vi.fn();
const mockApiFetch = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  apiFetch: (...args) => mockApiFetch(...args),
}));

afterEach(() => {
  mockApi.mockReset();
  mockApiFetch.mockReset();
  history.replaceState(null, '', '/');
});

const menu = (section_title, sections) => ({
  section_title,
  items: sections.map(([section, label]) => ({ section, label })),
});
const STAFF = [['agendas', 'Manage Agendas'], ['agendas/queue', 'Proposals'], ['permits-review', 'Permit Review Queue']];
const MEMBER = [['finalized-agendas', 'Finalized Agendas'], ['council', 'Propose Agenda Item'], ['permits-apply', 'Apply for Permit'],
  ['my-permits', 'My Permits'], ['complaints-file', 'File a Complaint'], ['my-complaints', 'My Complaints'],
  ['complaints-log', 'Complaint Log Book'], ['my-account/contractor', 'Contractor Registration']];

describe('route titles', () => {
  const toMenu = (rows) => [{ id: 'm', name: 'M', items: rows.map(([section, label]) => ({ section, label })) }];
  const menus = [...toMenu(STAFF), ...toMenu(MEMBER)];

  it('gives every route a title of its own, whichever menu view is showing', () => {
    const routes = [...STAFF, ...MEMBER].map(([section]) => section)
      .concat(['users', 'modules', 'integrations', 'audit', 'sla-rules', 'automatic-late-fees', 'pdf-accessibility', 'preferences-general',
        'preferences-backup', 'billing', 'action-items', 'my-account', 'help', 'something-new']);
    const titles = routes.map((routePath) => resolveNavMeta({
      routePath, activeSection: routePath === 'agendas/queue' ? 'agendas' : routePath.replace('/contractor', ''), menus,
    })?.itemLabel);
    expect(titles.every(Boolean)).toBe(true);
    expect(new Set(titles).size).toBe(routes.length);
  });

  it('titles a member route opened from the staff view and announces the change', async () => {
    mockApi.mockImplementation((path) => {
      if (path === '/api/me') return Promise.resolve({ id: 1, username: 'clerk', role: 'admin', permissions: ['*'] });
      if (path === '/api/modules') {
        return Promise.resolve({ modules: [{ id: 'agendas', name: 'Agendas', nav_groups: [menu('Staff', STAFF), menu('Member', MEMBER)] }] });
      }
      if (path === '/api/branding') return Promise.resolve({ city_title: 'Springfield' });
      return Promise.resolve([]);
    });
    history.replaceState(null, '', '/app/action-items');
    render(<ToastProvider><CoreShell /></ToastProvider>);
    await waitFor(() => expect(document.title).toBe('Action Items — Springfield - DocketHall'));
    act(() => {
      history.pushState(null, '', '/app/my-account/contractor');
      window.dispatchEvent(new PopStateEvent('popstate'));
    });
    await waitFor(() => expect(document.title).toContain('Contractor Registration — Springfield - DocketHall'));
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Navigated to Contractor Registration'));
    expect(document.activeElement).toBe(document.getElementById('main-content'));
  });

  it('uses the page heading for a calendar address that no menu entry names', () => {
    expect(resolveNavMeta({ routePath: 'calendar-manage', activeSection: 'calendar-manage', menus })?.itemLabel).toBe('Reservations & Events');
  });

  it('names the tab a page opens on when its address names none', () => {
    const { activeSection } = resolveRoute('utilities-manage', utilitiesModule.routes, { id: 1, role: 'admin', permissions: ['*'] });
    const utilities = toMenu([['utilities-manage/accounts', 'Accounts & Transfers'], ['utilities-manage/batch', 'Meter Reader & Billing']]);
    expect(resolveNavMeta({ routePath: 'utilities-manage', activeSection, menus: utilities }).itemLabel).toBe('Meter Reader & Billing');
    expect(resolveNavMeta({ routePath: 'utilities-manage/accounts', activeSection, menus: utilities }).itemLabel).toBe('Accounts & Transfers');
  });
});
