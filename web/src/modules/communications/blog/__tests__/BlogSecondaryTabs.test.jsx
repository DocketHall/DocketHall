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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from '../BlogSecondaryTabs.jsx';
import { api } from '../../../../core/api.js';
import { rowAction } from '../../../../test/rowMenu.js';

vi.mock('../../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }));

const NEWS = {
  id: 2, name: 'City News', slug: 'city-news', comment_policy: 'moderated', rss_policy: 'full',
  published_count: 1, post_count: 2, is_public: false,
};
const COMMENT = { id: 8, author_name: 'Ann', body: 'Great news', status: 'pending', post_title: 'Leaf pickup' };
const BADGES = { pending: { label: 'Awaiting review' }, approved: { label: 'Approved' } };
const NO_EVENTS = [];

function categoryProps() {
  return {
    categories: [NEWS], editCatId: null, setCatForm: vi.fn(),
    catForm: { name: '', comment_policy: '', rss_policy: '', sort_order: 0, description: '', header_text: '', is_public: true, allow_subscriptions: false, show_on_home: false },
    COMMENT_POLICY_OPTIONS: [], RSS_POLICY_OPTIONS: [], POLICY_LABELS: { moderated: 'Moderated' },
    saving: false, handleSaveCategory: vi.fn(), resetCategoryForm: vi.fn(), formError: null, headingRef: { current: null },
    catImageInputKey: 0, setCatImageFile: vi.fn(), editingCatObj: null, setEditingCatObj: vi.fn(),
    loadCategories: vi.fn(), loadPosts: vi.fn(), loadComments: vi.fn(), startEditCategory: vi.fn(), showToast: vi.fn(),
  };
}

beforeEach(() => vi.mocked(api).mockReset());
afterEach(() => vi.restoreAllMocks());

describe('BlogCategoriesTab', () => {
  it('lists each category and opens it for editing', () => {
    const props = categoryProps();
    render(<BlogCategoriesTab {...props} />);
    expect(screen.getByRole('heading', { name: 'Blog Categories (1)' })).toBeInTheDocument();
    expect(screen.getByText('1 published / 2 total')).toBeInTheDocument();
    expect(screen.getByText('Hidden')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Edit category City News' }));
    expect(props.startEditCategory).toHaveBeenCalledWith(NEWS);
  });

  it('deletes a category only after the question is answered yes', async () => {
    vi.mocked(api).mockResolvedValue({});
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const props = categoryProps();
    render(<BlogCategoriesTab {...props} />);
    fireEvent.click(rowAction('Delete category City News'));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(api).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(rowAction('Delete category City News'));
    await waitFor(() => expect(props.loadCategories).toHaveBeenCalled());
    expect(api).toHaveBeenCalledWith('/api/blog/categories/2', { method: 'DELETE' });
  });
});

describe('BlogCommentsTab', () => {
  const props = () => ({
    commentData: { items: [COMMENT], counts: { pending: 1 } }, commentFilter: 'pending',
    setCommentFilter: vi.fn(), STATUS_BADGE: BADGES, loadComments: vi.fn(), loadPosts: vi.fn(),
  });

  it('approves a comment and reloads the queue', async () => {
    vi.mocked(api).mockResolvedValue({});
    const given = props();
    render(<BlogCommentsTab {...given} />);
    fireEvent.click(screen.getByRole('button', { name: 'Approve comment by Ann' }));
    await waitFor(() => expect(given.loadComments).toHaveBeenCalled());
    expect(api).toHaveBeenCalledWith('/api/blog/comments/8', { method: 'PATCH', body: '{"status":"approved"}' });
  });

  it('filters by status', () => {
    const given = props();
    render(<BlogCommentsTab {...given} />);
    expect(screen.getByRole('button', { name: 'Pending (1)' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Rejected (0)' }));
    expect(given.setCommentFilter).toHaveBeenCalledWith('rejected');
  });

  it('offers to reload comments that failed to load', () => {
    const given = props();
    render(<BlogCommentsTab {...given} commentsError="Server busy" />);
    expect(screen.getByRole('alert')).toHaveTextContent('Comments could not be loaded: Server busy');
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(given.loadComments).toHaveBeenCalled();
  });
});

describe('BlogSettingsTab', () => {
  function renderSettings(overrides) {
    vi.mocked(api).mockResolvedValue([]);
    const props = {
      homeBlogEnabled: true, setHomeBlogEnabled: vi.fn(), homeBlogCount: 3, setHomeBlogCount: vi.fn(),
      homeBlogStyle: 'cards', setHomeBlogStyle: vi.fn(), homeBlogPosition: 'below_services', setHomeBlogPosition: vi.fn(),
      homeBlogHeading: '', setHomeBlogHeading: vi.fn(), savingHomeBlog: false,
      handleSaveHomeBlogSettings: vi.fn((e) => e.preventDefault()), formError: null, events: NO_EVENTS,
      ...overrides,
    };
    render(<BlogSettingsTab {...props} />);
    return props;
  }

  it('saves the main page display settings', async () => {
    const props = renderSettings();
    fireEvent.change(screen.getByRole('combobox', { name: 'Display Style' }), { target: { value: 'full' } });
    expect(props.setHomeBlogStyle).toHaveBeenCalledWith('full');
    fireEvent.click(screen.getByRole('button', { name: 'Save Display Settings' }));
    expect(props.handleSaveHomeBlogSettings).toHaveBeenCalled();
    expect(await screen.findByRole('button', { name: 'Save Notification Routing' })).toBeInTheDocument();
  });

  it('hides the display choices while the feed is off', async () => {
    renderSettings({ homeBlogEnabled: false });
    expect(screen.queryByRole('combobox', { name: 'Display Style' })).not.toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Save Notification Routing' })).toBeInTheDocument();
  });
});
