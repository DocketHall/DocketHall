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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi } from '../../../test/api.js';
import SlaEscalationPage from '../SlaEscalationPage.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('SlaEscalationPage', () => {
  it('says so when a digest had alerts but no recipients', async () => {
    serve({
      '/api/sla/rules': [], '/api/sla/alerts': { summary: { total: 1, overdue: 1, warning: 0, by_rule: {} }, alerts: [] },
      'POST /api/sla/run-digest': { sent: false, recipient_count: 0, overdue_count: 1, warning_count: 0 },
    });
    render(<SlaEscalationPage />);
    const btn = await screen.findByRole('button', { name: /Digest/i });
    await waitFor(() => expect(btn).toBeEnabled());
    fireEvent.click(btn);
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringMatching(/No email was sent/), 'error'));
  });
});
