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
import { render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FileCheckNote from '../FileCheckNote.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

beforeEach(() => { mockApi.mockReset(); });

describe('FileCheckNote', () => {
  it('warns staff what is wrong with a file, and asks about it once', async () => {
    mockApi.mockResolvedValue({ problems: ['It has no tags.'] });
    const note = <FileCheckNote url="/api/records/files/1/accessibility" name="plan.pdf" />;
    const { unmount } = render(note);
    expect(await screen.findByText('It has no tags.')).toBeInTheDocument();
    expect(screen.getByText('Accessibility warning')).toBeInTheDocument();
    unmount();
    render(note);
    expect(await screen.findByText('It has no tags.')).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledTimes(1);
  });

  it('does not ask about a picture', () => {
    render(<FileCheckNote url="/api/records/files/2/accessibility" name="yard.jpg" />);
    expect(mockApi).not.toHaveBeenCalled();
  });

  it('says so when a file could not be checked', async () => {
    mockApi.mockRejectedValue(new Error('busy'));
    render(<FileCheckNote url="/api/records/files/3/accessibility" name="plan.pdf" />);
    await waitFor(() => expect(screen.getByText('plan.pdf could not be checked for accessibility.')).toBeInTheDocument());
  });
});
