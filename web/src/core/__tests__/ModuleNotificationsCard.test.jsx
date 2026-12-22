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
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('ModuleNotificationsCard', () => {
  const events = [{ key: 'permits_new', label: 'New permit' }];

  it('does not offer Save when the settings did not load', async () => {
    serve({ '/api/integrations/notifications/permits': new Error('Down') });
    render(<ModuleNotificationsCard moduleId="permits" title="Alerts" events={events} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Down');
    expect(screen.queryByRole('button', { name: /Save/ })).not.toBeInTheDocument();
  });
});
