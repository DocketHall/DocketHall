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
import { afterEach, expect, it, vi } from 'vitest';
import { stubFetch } from '../../../../test/fetch.js';
import NoticesPublicTab from '../NoticesPublicTab.jsx';

afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

it('labels a notice whose file is archived', async () => {
  const notice = (id, title) => ({ id, title, category: 'public_notice', publish_at: '2020-01-02T12:00:00Z', attachment_url: `/api/notices/public/${id}/attachment` });
  stubFetch({
    '/api/pdf/public/companions': { items: [], updating: [], archived: [{ source_type: 'notice', source_id: 2 }] },
    '/api/notices/public': [notice(1, 'New hearing'), notice(2, 'Old study')],
  });
  render(<NoticesPublicTab />);
  expect(await screen.findByText('Archived')).toHaveTextContent('Archived document: Old study');
});
