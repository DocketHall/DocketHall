/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React from 'react';
import { render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi } from '../../test/api.js';
import ModuleNotificationsCard from '../ModuleNotificationsCard.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('ModuleNotificationsCard', () => {
  const events = [{ key: 'permits_new', label: 'New permit' }];

  it('says truly who is emailed while nobody is chosen', async () => {
    const rule = { gavel_enabled: true, email_enabled: true, user_ids: [], extra_emails: '' };
    serve({ '/api/integrations/notifications/permits': { rules: { permits_new: rule, incoming: rule } }, '/api/integrations/notification-users?module_id=permits': [] });
    render(<ModuleNotificationsCard moduleId="permits" title="Alerts" events={[...events, { key: 'incoming', label: 'Sent in', everyone: true }]} />);
    expect(await screen.findByText('Gavel only (no one chosen for email)')).toBeInTheDocument();
    expect(screen.getByText('Gavel + Email')).toBeInTheDocument();
  });

  it('does not offer Save when the settings did not load', async () => {
    serve({ '/api/integrations/notifications/permits': new Error('Down') });
    render(<ModuleNotificationsCard moduleId="permits" title="Alerts" events={events} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Down');
    expect(screen.queryByRole('button', { name: /Save/ })).not.toBeInTheDocument();
  });

  it('marks who has no email address', async () => {
    serve({
      '/api/integrations/notifications/permits': { rules: {} },
      '/api/integrations/notification-users?module_id=permits': [{ id: 1, username: 'pat', has_email: true }, { id: 2, username: 'kim', has_email: false }],
    });
    render(<ModuleNotificationsCard moduleId="permits" title="Alerts" events={events} />);
    expect(await screen.findByRole('checkbox', { name: 'pat' })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: 'kim (no email — gavel only)' })).toBeInTheDocument();
  });
});
