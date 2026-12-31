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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { stubFetch } from '../../test/fetch.js';
import PostRow from '../../modules/communications/notices/manage/PostRow.jsx';
import RecordFiles from '../../modules/records/RecordFiles.jsx';
import { warnPdf } from '../warnPdf.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const PROBLEM = 'It has no title of its own. Set one in the document properties.';

describe('Word, Excel and PowerPoint files that are hard to read', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('warns staff when one is uploaded', async () => {
    stubFetch({ '/api/pdf/check': { compliant: false, problems: [PROBLEM] } });
    const showToast = vi.fn();
    await warnPdf(new File(['x'], 'plan.docx'), showToast);
    expect(showToast).toHaveBeenCalledWith(`Accessibility warning for "plan.docx": ${PROBLEM}`, 'warning');
  });

  it('keeps the warning beside the file of a record', async () => {
    mockApi.mockResolvedValue({ problems: [PROBLEM] });
    const selected = { id: 4, files: [{ id: 7, filename: 'plan.docx', size_bytes: 1, created_at: '2026-12-01T09:00:00Z' }] };
    render(<RecordFiles selected={selected} canManage={false} />);
    expect(await screen.findByText(PROBLEM)).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledWith('/api/records/files/7/accessibility');
  });

  it('shows the warning on the list of posts', async () => {
    mockApi.mockResolvedValue({ problems: [PROBLEM] });
    const n = { id: 3, title: 'Paving bid', category: 'news', attachment_url: '/api/notices/public/3/attachment', attachment_filename: 'specs.xlsx', updated_at: '2026-12-01' };
    render(<table><tbody><PostRow n={n} /></tbody></table>);
    expect(await screen.findByText(PROBLEM)).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledWith('/api/notices/3/attachment/accessibility?v=2026-12-01');
  });
});
