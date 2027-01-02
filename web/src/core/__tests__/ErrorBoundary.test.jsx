/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import CoreShell from '../CoreShell.jsx';
import { serveApi } from '../../test/api.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const Broken = () => { throw new Error('The map has no size'); };
vi.mock('../registry.js', () => ({
  loadEnabledFrontendModules: async () => ({
    permits: {
      id: 'permits',
      HeaderTool: Broken,
      routes: [{ path: 'properties', component: Broken }, { path: 'permits-review', component: () => <h1>Review Queue</h1> }],
    },
  }),
}));

beforeEach(() => {
  vi.spyOn(console, 'error').mockImplementation(() => {});
  serveApi(mockApi, {
    '/api/me': { id: 1, username: 'pat', role: 'admin', permissions: ['*'], does_staff_work: true, uses_staff_assistant: true, has_workspace: true },
    '/api/branding': { city_title: 'Oakridge' },
    '/api/backup/status': { overdue: false },
    '/api/modules': {
      modules: [{
        id: 'permits', name: 'Permits',
        nav_groups: [{ id: 'staff', section_title: 'Staff', items: [{ section: 'properties', label: 'Properties' }, { section: 'permits-review', label: 'Permit Review Queue' }] }],
      }],
      permissions_catalog: [],
    },
  }, { anyQuery: true });
});

it('keeps the menu when a page fails, and opens the next page from it', async () => {
  render(<CoreShell />, { at: '/app/properties' });
  expect(await screen.findByRole('heading', { name: 'Something went wrong' })).toBeInTheDocument();
  // The tool in the header is broken too, and is only left out.
  fireEvent.click(screen.getByRole('link', { name: 'Permit Review Queue' }));
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Review Queue' })).toBeInTheDocument());
  expect(screen.queryByText('Something went wrong')).toBeNull();
});
