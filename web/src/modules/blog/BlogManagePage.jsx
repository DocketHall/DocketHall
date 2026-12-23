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

import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import DataTable from '../../core/DataTable.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import { api, formatDate } from '../../core/api.js';
import CreatePanel from '../../core/CreatePanel.jsx';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { changedFields, toDatetimeLocalValue } from '../../core/formFields.js';
import { scrollBehavior, handleTabListKeyDown } from '../../core/a11y.js';
import { useToast } from '../../core/toast.jsx';
import RichTextEditor from '../../core/RichTextEditor.jsx';
import { pushAppUrl, useUrlTab } from '../../core/useUrlTab.js';
import Pagination, { usePagination } from '../../core/Pagination.jsx';

import { BlogCategoriesTab, BlogCommentsTab, BlogSettingsTab } from './BlogSecondaryTabs.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useKeepFocus } from '../records/shared/useKeepFocus.js';
import FormError from '../../core/FormError.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';
import { usePageTitle } from '../../core/pageTitle.js';
import RowActions from '../../core/RowActions.jsx';

const BLOG_TABS = ['posts', 'categories', 'comments', 'settings'];

const COMMENT_POLICY_OPTIONS = [
  { value: 'moderated', label: 'Moderated (requires approval)' },
  { value: 'open', label: 'Unmoderated (publish immediately)' },
  { value: 'disabled', label: 'No comments' },
];

const RSS_POLICY_OPTIONS = [
  { value: 'always_ask', label: 'Always ask per post' },
  { value: 'include', label: 'Always include in RSS' },
  { value: 'exclude', label: 'Exclude from RSS' },
];

const POLICY_LABELS = {
  moderated: 'Moderated',
  open: 'Unmoderated',
  disabled: 'No comments',
  always_ask: 'Ask per post',
  include: 'Included',
  exclude: 'Excluded',
  inherit: 'Inherit category default',
};

const STATUS_BADGE = {
  published: { cls: 'active', label: 'Published' },
  draft: { cls: 'draft', label: 'Draft' },
  scheduled: { cls: '', style: { background: 'var(--cd-blue-50)', color: 'var(--cd-blue-700)' }, label: 'Scheduled' },
  expired: { cls: 'disabled', label: 'Expired' },
  pending: { cls: '', style: { background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }, label: 'Pending' },
  approved: { cls: 'active', label: 'Approved' },
  rejected: { cls: 'disabled', label: 'Rejected' },
};

const EMPTY_CATEGORY = {
  name: '',
  description: '',
  header_text: '',
  comment_policy: 'moderated',
  allow_subscriptions: true,
  rss_policy: 'always_ask',
  show_on_home: true,
  sort_order: 0,
  is_public: true,
};

const EMPTY_POST = {
  category_id: '',
  title: '',
  author_name: '',
  lead_in: '',
  body: '',
  tags_text: '',
  publish_at: '',
  expires_at: '',
  is_featured: false,
  is_published: true,
  include_in_rss: true,
  comment_policy_override: 'inherit',
  notify_subscribers: false,
  image_mode: '',
  image_alt: '',
};

const BLOG_NOTIFICATION_EVENTS = [
  {
    key: 'blog_published',
    label: 'Blog Post Published',
    description: 'Sent to configured staff recipients whenever a blog article goes live.',
  },
  {
    key: 'blog_comment_pending',
    label: 'Resident Comment Awaiting Moderation',
    description: 'Sent to configured staff recipients when a resident submits a moderated comment.',
  },
];

function postToForm(p) {
  return {
    category_id: String(p.category_id),
    title: p.title || '',
    author_name: p.author_name || '',
    lead_in: p.lead_in || '',
    body: p.body || '',
    tags_text: Array.isArray(p.tags) ? p.tags.join(', ') : '',
    publish_at: toDatetimeLocalValue(p.publish_at),
    expires_at: p.expires_at || '',
    is_featured: Boolean(p.is_featured),
    is_published: Boolean(p.is_published),
    include_in_rss: Boolean(p.include_in_rss),
    comment_policy_override: p.comment_policy_override || 'inherit',
    notify_subscribers: Boolean(p.notify_on_publish),
    image_mode: p.image_decorative ? 'decorative' : (p.image_alt ? 'describe' : ''),
    image_alt: p.image_alt || '',
  };
}

function postPayload(form) {
  return {
      image_alt: form.image_mode === 'describe' ? form.image_alt.trim() : '',
      image_decorative: form.image_mode === 'decorative',
    category_id: Number(form.category_id),
    title: form.title.trim(),
    author_name: form.author_name.trim(),
    lead_in: form.lead_in.trim(),
    body: form.body.trim(),
    tags: form.tags_text,
    publish_at: form.publish_at ? new Date(form.publish_at).toISOString() : null,
    expires_at: form.expires_at || null,
    is_featured: Boolean(form.is_featured),
    is_published: Boolean(form.is_published),
    include_in_rss: Boolean(form.include_in_rss),
    comment_policy_override: form.comment_policy_override || 'inherit',
    notify_subscribers: Boolean(form.notify_subscribers && form.is_published),
  };
}

function categoryToForm(c) {
  return {
    name: c.name || '',
    description: c.description || '',
    header_text: c.header_text || '',
    comment_policy: c.comment_policy || 'moderated',
    allow_subscriptions: Boolean(c.allow_subscriptions),
    rss_policy: c.rss_policy || 'always_ask',
    show_on_home: Boolean(c.show_on_home),
    sort_order: Number(c.sort_order) || 0,
    is_public: Boolean(c.is_public),
  };
}

function categoryPayload(form) {
  return {
    ...form,
    name: form.name.trim(),
    description: form.description.trim(),
    header_text: form.header_text.trim(),
    sort_order: Number(form.sort_order) || 0,
  };
}

const ITEM_PATH_RE = /^\/app\/blog-manage\/(posts|categories)\/(\d+)$/;

export default function BlogManagePage({ initialTab = '', initialItemId = null }) {
  const keepRef = useKeepFocus();
  const [tab, setTab] = useUrlTab('blog-manage', BLOG_TABS, 'posts', initialTab);
  const [categories, setCategories] = useState([]);
  const [posts, setPosts] = useState([]);
  const postsPg = usePagination(posts, 25);
  const [postsError, setPostsError] = useState('');
  const [commentsError, setCommentsError] = useState('');
  const [commentData, setCommentData] = useState({ items: [], counts: { pending: 0, approved: 0, rejected: 0 } });

  const [homeBlogEnabled, setHomeBlogEnabled] = useState(true);
  const [homeBlogCount, setHomeBlogCount] = useState(3);
  const [homeBlogStyle, setHomeBlogStyle] = useState('cards');
  const [homeBlogPosition, setHomeBlogPosition] = useState('below_services');
  const [homeBlogHeading, setHomeBlogHeading] = useState('');
  const [savingHomeBlog, setSavingHomeBlog] = useState(false);

  const [catFilter, setCatFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [q, setQ] = useState('');
  const [commentFilter, setCommentFilter] = useState('pending');

  const [postForm, setPostForm] = useState({ ...EMPTY_POST });
  const [editPostId, setEditPostId] = useState(null);
  const postHeadingRef = useViewFocus(editPostId);
  const [postError, setPostError] = useState(null);
  useEffect(() => { setPostError(null); }, [editPostId]);
  const [editingPostObj, setEditingPostObj] = useState(null);
  const [postImageFile, setPostImageFile] = useState(null);
  const [postImageInputKey, setPostImageInputKey] = useState(0);

  const [homeError, setHomeError] = useState(null);
  const [categoryError, setCategoryError] = useState(null);
  const [catForm, setCatForm] = useState({ ...EMPTY_CATEGORY });
  const [editCatId, setEditCatId] = useState(null);
  const catHeadingRef = useViewFocus(editCatId);
  const [editingCatObj, setEditingCatObj] = useState(null);
  const [catImageFile, setCatImageFile] = useState(null);
  const [catImageInputKey, setCatImageInputKey] = useState(0);

  const [saving, setSaving] = useState(false);
  const showToast = useToast();

  const loadCategories = useCallback(async () => {
    const rows = await api('/api/blog/categories');
    const list = Array.isArray(rows) ? rows : [];
    setCategories(list);
    setPostForm((f) => {
      if (f.category_id || !list.length) return f;
      return { ...f, category_id: String(list[0].id) };
    });
  }, []);

  const postsSeqRef = useRef(0);
  const loadPosts = useCallback(async () => {
    const seq = ++postsSeqRef.current;
    const params = new URLSearchParams();
    if (catFilter) params.set('category_id', catFilter);
    if (statusFilter) params.set('status', statusFilter);
    if (q.trim()) params.set('q', q.trim());
    const qs = params.toString() ? `?${params.toString()}` : '';
    try {
      const rows = await fetchAllPages(`/api/blog/posts${qs}`);
      if (seq !== postsSeqRef.current) return;
      setPosts(rows);
      setPostsError('');
    } catch (err) {
      if (seq !== postsSeqRef.current) return;
      setPosts([]);
      setPostsError(err.message);
    }
  }, [catFilter, statusFilter, q]);

  const commentsSeqRef = useRef(0);
  const loadComments = useCallback(async () => {
    const seq = ++commentsSeqRef.current;
    const status = encodeURIComponent(commentFilter || 'all');
    try {
      const items = [];
      let counts = { pending: 0, approved: 0, rejected: 0 };
      for (;;) {
        const d = await api(`/api/blog/comments?status=${status}&limit=500&offset=${items.length}`);
        const batch = Array.isArray(d?.items) ? d.items : [];
        items.push(...batch);
        counts = d?.counts || counts;
        if (batch.length < 500) break;
      }
      if (seq !== commentsSeqRef.current) return;
      setCommentData({ items, counts });
      setCommentsError('');
    } catch (err) {
      if (seq !== commentsSeqRef.current) return;
      setCommentData((prev) => ({ ...prev, items: [] }));
      setCommentsError(err.message);
    }
  }, [commentFilter]);

  useEffect(() => {
    loadCategories().catch((e) => showToast(e.message, 'error'));
  }, [loadCategories, showToast]);

  useEffect(() => {
    loadPosts();
  }, [loadPosts]);

  useEffect(() => {
    loadComments();
  }, [loadComments]);

  useEffect(() => {
    const onAiAction = () => {
      loadPosts();
      loadCategories().catch(() => {});
      loadComments();
    };
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [loadPosts, loadCategories, loadComments]);

  useEffect(() => {
    api('/api/branding')
      .then((b) => {
        setHomeBlogEnabled(b?.home_blog_enabled !== false);
        setHomeBlogCount(Number(b?.home_blog_count) || 3);
        setHomeBlogStyle(b?.home_blog_style === 'full' ? 'full' : 'cards');
        setHomeBlogPosition(b?.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
        setHomeBlogHeading(b?.home_blog_heading || '');
      })
      .catch(() => {});
  }, []);

  const handleSaveHomeBlogSettings = async (e) => {
    e.preventDefault();
    setHomeError(null);
    setSavingHomeBlog(true);
    try {
      const saved = await api('/api/branding/home-text', {
        method: 'PUT',
        body: JSON.stringify({
          home_blog_enabled: homeBlogEnabled,
          home_blog_count: Math.max(1, Math.min(20, Number(homeBlogCount) || 3)),
          home_blog_style: homeBlogStyle,
          home_blog_position: homeBlogPosition,
          home_blog_heading: homeBlogHeading.trim(),
        }),
      });
      setHomeBlogEnabled(saved?.home_blog_enabled !== false);
      setHomeBlogCount(Number(saved?.home_blog_count) || 3);
      setHomeBlogStyle(saved?.home_blog_style === 'full' ? 'full' : 'cards');
      setHomeBlogPosition(saved?.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
      setHomeBlogHeading(saved?.home_blog_heading || '');
      showToast('Main page blog display settings saved', 'ok');
    } catch (err) {
      setHomeError(err);
    } finally {
      setSavingHomeBlog(false);
    }
  };

  const selectedCategory = useMemo(
    () => categories.find((c) => String(c.id) === String(postForm.category_id)) || null,
    [categories, postForm.category_id]
  );

  const parsedTagsPreview = useMemo(
    () => (postForm.tags_text || '').split(',').map((t) => t.trim()).filter(Boolean),
    [postForm.tags_text]
  );

  // Leaving an item must also leave its address, or a reload or Back would open it again.
  const leaveItemUrl = (section) => {
    const m = typeof location === 'undefined' ? null : location.pathname.match(ITEM_PATH_RE);
    if (m && m[1] === section) {
      pushAppUrl(section === 'posts' ? '/app/blog-manage' : `/app/blog-manage/${section}`, { replace: true });
    }
  };

  const resetPostForm = () => {
    leaveItemUrl('posts');
    setEditPostId(null);
    setEditingPostObj(null);
    setPostImageFile(null);
    setPostImageInputKey((k) => k + 1);
    setPostForm({
      ...EMPTY_POST,
      category_id: categories[0] ? String(categories[0].id) : '',
    });
  };

  const handleSavePost = async (e) => {
    e.preventDefault();
    setPostError(null);
    if (!postForm.title.trim()) return;
    const catId = Number(postForm.category_id);
    if (!catId) {
      setPostError({ message: 'Create or select a blog category first', detail: [{ loc: ['category_id'], msg: 'Create or select a blog category first' }] });
      return;
    }
    setSaving(true);
    try {
      const payload = postPayload(postForm);
      let saved;
      if (editPostId) {
        saved = await api(`/api/blog/posts/${editPostId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, postPayload(postToForm(editingPostObj)))),
        });
        showToast('Blog post updated', 'ok');
      } else {
        saved = await api('/api/blog/posts', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Blog post saved', 'ok');
      }
      if (postImageFile && saved?.id) {
        const fd = new FormData();
        fd.append('file', postImageFile);
        fd.append('image_alt', payload.image_alt);
        fd.append('image_decorative', String(payload.image_decorative));
        try {
          await api(`/api/blog/posts/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          // The post itself exists now: keep editing it, so that saving again does not add a second one.
          setEditPostId(saved.id);
          setEditingPostObj(saved);
          // Keep the description typed for the picture that still has to be uploaded.
          setPostForm({ ...postToForm(saved), image_mode: postForm.image_mode, image_alt: postForm.image_alt });
          loadPosts();
          setPostError(`The post was saved, but its image was not uploaded: ${err.message}. Save again to retry.`);
          return;
        }
      }
      resetPostForm();
      await Promise.all([loadPosts(), loadCategories()]);
    } catch (err) {
      setPostError(err);
    } finally {
      setSaving(false);
    }
  };

  // The item address already acted on, so that later list reloads do not open a form again.
  const openedItemRef = useRef('');

  const startEditPost = useCallback((p, pushUrl = true) => {
    setTab('posts', { skipUrl: true });
    if (pushUrl && typeof history !== 'undefined' && typeof location !== 'undefined') {
      const target = `/app/blog-manage/posts/${p.id}`;
      openedItemRef.current = `posts/${p.id}`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    setEditPostId(p.id);
    setEditingPostObj(p);
    setPostImageFile(null);
    setPostImageInputKey((k) => k + 1);
    setPostForm(postToForm(p));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }, [setTab]);

  const resetCategoryForm = () => {
    leaveItemUrl('categories');
    setEditCatId(null);
    setEditingCatObj(null);
    setCatImageFile(null);
    setCatImageInputKey((k) => k + 1);
    setCatForm({ ...EMPTY_CATEGORY });
  };

  const handleSaveCategory = async (e) => {
    e.preventDefault();
    setCategoryError(null);
    if (!catForm.name.trim()) return;
    setSaving(true);
    try {
      const payload = categoryPayload(catForm);
      let saved;
      if (editCatId) {
        saved = await api(`/api/blog/categories/${editCatId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, categoryPayload(categoryToForm(editingCatObj)))),
        });
        showToast('Blog category updated', 'ok');
      } else {
        saved = await api('/api/blog/categories', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Blog category created', 'ok');
      }
      if (catImageFile && saved?.id) {
        const fd = new FormData();
        fd.append('file', catImageFile);
        try {
          await api(`/api/blog/categories/${saved.id}/image`, { method: 'POST', body: fd });
        } catch (err) {
          setEditCatId(saved.id);
          setEditingCatObj(saved);
          setCatForm(categoryToForm(saved));
          loadCategories().catch(() => {});
          setCategoryError(`The category was saved, but its image was not uploaded: ${err.message}. Save again to retry.`);
          return;
        }
      }
      resetCategoryForm();
      await Promise.all([loadCategories(), loadPosts()]);
    } catch (err) {
      setCategoryError(err);
    } finally {
      setSaving(false);
    }
  };

  const startEditCategory = useCallback((c, pushUrl = true) => {
    setTab('categories', { skipUrl: true });
    if (pushUrl && typeof history !== 'undefined' && typeof location !== 'undefined') {
      const target = `/app/blog-manage/categories/${c.id}`;
      openedItemRef.current = `categories/${c.id}`;
      if (location.pathname !== target) pushAppUrl(target);
    }
    setEditCatId(c.id);
    setEditingCatObj(c);
    setCatImageFile(null);
    setCatImageInputKey((k) => k + 1);
    setCatForm(categoryToForm(c));
    window.scrollTo({ top: 0, behavior: scrollBehavior() });
  }, [setTab]);

  useEffect(() => {
    if (typeof location === 'undefined') return;
    const m = location.pathname.match(ITEM_PATH_RE);
    if (!m) {
      openedItemRef.current = '';
      return;
    }
    const key = `${m[1]}/${m[2]}`;
    if (openedItemRef.current === key) return;
    const isPost = m[1] === 'posts';
    const id = Number(m[2]);
    const found = (isPost ? posts : categories).find((row) => row.id === id);
    if (!found) return;
    openedItemRef.current = key;
    // Coming back to the item that is still open must not discard unsaved typing.
    if (id === (isPost ? editPostId : editCatId)) setTab(m[1], { skipUrl: true });
    else if (isPost) startEditPost(found, false);
    else startEditCategory(found, false);
  }, [categories, editCatId, editPostId, initialItemId, initialTab, posts, setTab, startEditCategory, startEditPost]);

  const pendingCount = commentData.counts?.pending || 0;

  usePageTitle(editPostId ? `Editing: ${postForm.title}` : { posts: 'Posts', categories: 'Categories', comments: 'Comments', settings: 'Settings' }[tab]);

  return (
    <section ref={keepRef} id="section-blog-manage">
      <div className="between" style={{ marginBottom: '1rem' }}>
        <h1 style={{ margin: 0 }}>Blog &amp; Articles</h1>
        <div className="actions">
          <a href="/api/blog/rss.xml" target="_blank" rel="noreferrer" className="btn sm">RSS Feed XML<span className="sr-only"> (opens in new tab)</span></a>
          <a href="/blog" target="_blank" rel="noreferrer" className="btn sm">View Public Blog<span className="sr-only"> (opens in new tab)</span></a>
        </div>
      </div>

      <div className="tabs" role="tablist" aria-label="News and updates sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'posts'} tabIndex={tab === 'posts' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'posts' ? ' active' : ''}`}
          onClick={() => setTab('posts')}
        >
          Blog Posts ({posts.length})
        </button>
        <button role="tab" aria-selected={tab === 'categories'} tabIndex={tab === 'categories' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'categories' ? ' active' : ''}`}
          onClick={() => setTab('categories')}
        >
          Categories &amp; Custom Headers ({categories.length})
        </button>
        <button role="tab" aria-selected={tab === 'comments'} tabIndex={tab === 'comments' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'comments' ? ' active' : ''}`}
          onClick={() => setTab('comments')}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem' }}
        >
          <span>Comment Moderation</span>
          {pendingCount > 0 && (
            <span className="badge" style={{ background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}>{pendingCount}</span>
          )}
        </button>
        <button role="tab" aria-selected={tab === 'settings'} tabIndex={tab === 'settings' ? 0 : -1}
          type="button"
          className={`btn sm${tab === 'settings' ? ' active' : ''}`}
          onClick={() => setTab('settings')}
        >
          Blog Settings &amp; Feed
        </button>
      </div>

      {tab === 'posts' && (
        <>
          <CreatePanel label="+ New Post" editing={Boolean(editPostId)} savedCount={posts.length}>
            <div className="card">
              <h2 ref={postHeadingRef} tabIndex={-1}>{editPostId ? 'Edit Blog Post' : 'Create Blog Post'}</h2>
              {categories.length === 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  Create a blog category first under the <strong>Categories &amp; Custom Headers</strong> tab before adding posts.
                </p>
              ) : (
                <form onSubmit={handleSavePost}>
                  <FormError error={postError} fields={{ title: 'blog-post-title', category_id: 'blog-post-cat', author_name: 'blog-post-author', lead_in: 'blog-post-lead', body: 'blog-post-body', tags_text: 'blog-post-tags', publish_at: 'blog-post-start', expires_at: 'blog-post-stop', comment_policy_override: 'blog-post-comments' }} />
                  <div className="row" style={{ marginBottom: '.75rem' }}>
                    <div className="field" style={{ flex: 2, minWidth: 230 }}>
                      <label htmlFor="blog-post-title">Post Title (required)</label>
                      <input
                        id="blog-post-title"
                        required
                        placeholder="e.g. Spring Parks Improvement Schedule & Trail Updates"
                        value={postForm.title}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, title: value })); }}
                      />
                    </div>
                    <div className="field" style={{ flex: 1, minWidth: 180 }}>
                      <label htmlFor="blog-post-cat">Blog Category *</label>
                      <select aria-required="true"
                        id="blog-post-cat"
                        value={postForm.category_id}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, category_id: value })); }}
                      >
                        {categories.map((c) => (
                          <option key={c.id} value={c.id}>{c.name}</option>
                        ))}
                      </select>
                    </div>
                    <div className="field" style={{ flex: 1, minWidth: 160 }}>
                      <label htmlFor="blog-post-author">Author / Department Byline</label>
                      <input
                        id="blog-post-author"
                        placeholder="e.g. City Administrator"
                        value={postForm.author_name}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, author_name: value })); }}
                      />
                    </div>
                  </div>

                  <div className="field" style={{ marginBottom: '.75rem' }}>
                    <label htmlFor="blog-post-lead">Lead-In Summary (displayed on Blog overview &amp; RSS preview)</label>
                    <textarea
                      id="blog-post-lead"
                      rows={2}
                      placeholder="Concise 1–2 sentence introduction shown in feed cards..."
                      value={postForm.lead_in}
                      onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, lead_in: value })); }}
                    />
                  </div>

                  <div style={{ marginBottom: '.75rem' }}>
                    <RichTextEditor
                      id="blog-post-body"
                      label="Full Post Content (Rich Custom Formatting)"
                      rows={10}
                      placeholder="Write your article using headings, bullet lists, callouts, links, or dividers..."
                      value={postForm.body}
                      onChange={(next) => setPostForm((f) => ({ ...f, body: next }))}
                      helpText="Supports headings (H2/H3), bold, italic, text colors, bullet/numbered lists, quote callouts, links, and horizontal dividers."
                    />
                  </div>

                  <div className="row" style={{ marginBottom: '.75rem' }}>
                    <div className="field" style={{ flex: 2, minWidth: 220 }}>
                      <label htmlFor="blog-post-tags">Tags (comma-separated keywords)</label>
                      <input
                        id="blog-post-tags"
                        placeholder="e.g. Public Works, Parks, Budget"
                        value={postForm.tags_text}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, tags_text: value })); }}
                      />
                      {parsedTagsPreview.length > 0 && (
                        <div style={{ display: 'flex', gap: '.3rem', flexWrap: 'wrap', marginTop: '.25rem' }}>
                          {parsedTagsPreview.map((t, idx) => (
                            <span key={`${t}-${idx}`} className="badge neutral">{t}</span>
                          ))}
                        </div>
                      )}
                    </div>
                    <div className="field" style={{ minWidth: 190 }}>
                      <label htmlFor="blog-post-start">Start Display Date / Time</label>
                      <input
                        id="blog-post-start"
                        type="datetime-local"
                        value={postForm.publish_at}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, publish_at: value })); }}
                      />
                    </div>
                    <div className="field" style={{ minWidth: 160 }}>
                      <label htmlFor="blog-post-stop">Stop Display Date (optional)</label>
                      <input
                        id="blog-post-stop"
                        type="date"
                        value={postForm.expires_at}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, expires_at: value })); }}
                      />
                    </div>
                  </div>

                  <div className="row" style={{ marginBottom: '.75rem', alignItems: 'flex-start' }}>
                    <div className="field" style={{ flex: 1, minWidth: 230 }}>
                      <label htmlFor="blog-post-img">Featured Cover Image (PNG, JPEG, GIF, WEBP)</label>
                      <input
                        key={postImageInputKey}
                        id="blog-post-img"
                        type="file"
                        accept="image/png,image/jpeg,image/gif,image/webp,.png,.jpg,.jpeg,.gif,.webp"
                        onChange={(e) => setPostImageFile(e.target.files?.[0] || null)}
                      />
                      {editingPostObj?.has_image && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginTop: '.35rem' }}>
                          <img
                            src={`${editingPostObj.image_url}?v=${editingPostObj.updated_at || ''}`}
                            alt={editingPostObj.image_alt || ''}
                            style={{ height: 48, width: 72, objectFit: 'cover', borderRadius: 4, border: '1px solid var(--cd-slate-300)' }}
                          />
                          <button
                            type="button"
                            className="btn sm danger"
                            onClick={async () => {
                              if (!(await confirmAction('Remove the cover image from this post?'))) return;
                              const updated = await api(`/api/blog/posts/${editingPostObj.id}/image`, { method: 'DELETE' });
                              setEditingPostObj(updated);
                              setPostForm((f) => ({ ...f, image_mode: '', image_alt: '' }));
                              await loadPosts();
                              showToast('Cover image removed', 'ok');
                            }}
                          >
                            Remove Image
                          </button>
                        </div>
                      )}
                      {(postImageFile || editingPostObj?.has_image) && (
                        <fieldset style={{ border: 'none', padding: 0, margin: '.5rem 0 0' }}>
                          <legend style={{ fontSize: '.85rem', fontWeight: 600 }}>Cover image for screen reader users (required)</legend>
                          <label className="checkbox-row">
                            <input type="radio" name="blog-img-mode" required style={{ width: 'auto' }} checked={postForm.image_mode === 'describe'} onChange={() => setPostForm((f) => ({ ...f, image_mode: 'describe' }))} />
                            <span>Describe this image</span>
                          </label>
                          <label className="checkbox-row">
                            <input type="radio" name="blog-img-mode" required style={{ width: 'auto' }} checked={postForm.image_mode === 'decorative'} onChange={() => setPostForm((f) => ({ ...f, image_mode: 'decorative' }))} />
                            <span>Decorative (adds no information)</span>
                          </label>
                          {postForm.image_mode === 'describe' && (
                            <div className="field" style={{ marginTop: '.25rem' }}>
                              <label htmlFor="blog-post-img-alt">Image description (required)</label>
                              <input
                                id="blog-post-img-alt"
                                data-field="image_alt"
                                required
                                maxLength={500}
                                placeholder="What the picture shows, including any text in it"
                                value={postForm.image_alt}
                                onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, image_alt: value })); }}
                              />
                            </div>
                          )}
                        </fieldset>
                      )}
                    </div>

                    <div className="field" style={{ flex: 1, minWidth: 200 }}>
                      <label htmlFor="blog-post-comments">Comment Setting Override</label>
                      <select
                        id="blog-post-comments"
                        value={postForm.comment_policy_override}
                        onChange={(e) => { const { value } = e.target; setPostForm((f) => ({ ...f, comment_policy_override: value })); }}
                      >
                        <option value="inherit">
                          Inherit Category ({POLICY_LABELS[selectedCategory?.comment_policy || 'moderated']})
                        </option>
                        {COMMENT_POLICY_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>{opt.label}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '1.25rem', flexWrap: 'wrap', marginBottom: '.85rem' }}>
                    <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                      <input
                        type="checkbox"
                        style={{ width: 'auto', flexShrink: 0 }}
                        checked={postForm.is_published}
                        onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, is_published: checked })); }}
                      />
                      <span>Published on Public Portal</span>
                    </label>
                    <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                      <input
                        type="checkbox"
                        style={{ width: 'auto', flexShrink: 0 }}
                        checked={postForm.is_featured}
                        onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, is_featured: checked })); }}
                      />
                      <span>Pin / Feature Post</span>
                    </label>
                    <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                      <input
                        type="checkbox"
                        style={{ width: 'auto', flexShrink: 0 }}
                        disabled={selectedCategory?.rss_policy === 'include' || selectedCategory?.rss_policy === 'exclude'}
                        checked={
                          selectedCategory?.rss_policy === 'include'
                            ? true
                            : (selectedCategory?.rss_policy === 'exclude' ? false : postForm.include_in_rss)
                        }
                        onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, include_in_rss: checked })); }}
                      />
                      <span>
                        Include in RSS Feed
                        {selectedCategory?.rss_policy === 'include' && ' (Forced by Category)'}
                        {selectedCategory?.rss_policy === 'exclude' && ' (Excluded by Category)'}
                      </span>
                    </label>
                    {selectedCategory?.allow_subscriptions !== false && (
                      <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.4rem', cursor: 'pointer', fontSize: '.9rem' }}>
                        <input
                          type="checkbox"
                          style={{ width: 'auto', flexShrink: 0 }}
                          disabled={!postForm.is_published}
                          checked={postForm.notify_subscribers && postForm.is_published}
                          onChange={(e) => { const { checked } = e.target; setPostForm((f) => ({ ...f, notify_subscribers: checked })); }}
                        />
                        <span>Notify Blog Subscribers When Published</span>
                      </label>
                    )}
                  </div>

                  <div className="actions">
                    <BusyButton type="submit" className="btn primary" busy={saving}>
                      {saving ? 'Saving…' : (editPostId ? 'Save Changes' : (postForm.is_published ? 'Save & Publish Post' : 'Save Draft'))}
                    </BusyButton>
                    {editPostId && (
                      <button type="button" className="btn" onClick={resetPostForm}>
                        Cancel
                      </button>
                    )}
                  </div>
                </form>
              )}
            </div>
          </CreatePanel>

          <div className="card">
            <div className="between" style={{ marginBottom: '.85rem', flexWrap: 'wrap', gap: '.5rem' }}>
              <h2 style={{ margin: 0 }}>All Blog Posts ({posts.length})</h2>
              <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap' }}>
                <select aria-label="Filter posts by category" value={catFilter} onChange={(e) => setCatFilter(e.target.value)} style={{ width: 'auto' }}>
                  <option value="">All Categories</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>{c.name}</option>
                  ))}
                </select>
                <select aria-label="Status Filter" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: 'auto' }}>
                  <option value="">All Statuses</option>
                  <option value="published">Published</option>
                  <option value="draft">Draft</option>
                  <option value="scheduled">Scheduled</option>
                  <option value="expired">Expired</option>
                </select>
                <input aria-label="Search posts or tags"
                  placeholder="Search posts or tags…"
                  value={q}
                  onChange={(e) => setQ(e.target.value)}
                  style={{ minWidth: 200 }}
                />
              </div>
            </div>

            {postsError ? (
              <div role="alert" className="error-msg">
                Blog posts could not be loaded: {postsError}{' '}
                <button type="button" className="btn sm" onClick={loadPosts}>Try Again</button>
              </div>
            ) : posts.length === 0 ? (
              <EmptyState>No matching blog posts yet.</EmptyState>
            ) : (
              <>
              <div role="region" tabIndex={0} aria-label="All Blog Posts" style={{ overflowX: 'auto' }}>
              <DataTable aria-label="All Blog Posts">
                <thead>
                  <tr>
                    <th scope="col">Post</th>
                    <th scope="col">Category</th>
                    <th scope="col">Display Window</th>
                    <th scope="col">Comments</th>
                    <th scope="col">Status</th>
                    <th scope="col" style={{ width: 210 }}>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {postsPg.pageItems.map((p) => {
                    const st = STATUS_BADGE[p.computed_status] || STATUS_BADGE.draft;
                    return (
                      <tr key={p.id}>
                        <td>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '.6rem' }}>
                            {p.has_image && (
                              <img
                                src={`${p.image_url}?v=${p.updated_at || ''}`}
                                alt=""
                                style={{ width: 46, height: 36, objectFit: 'cover', borderRadius: 4, flexShrink: 0 }}
                              />
                            )}
                            <div>
                              <strong>{p.title}</strong>
                              {p.is_featured && (
                                <span className="badge neutral" style={{ marginLeft: '.35rem' }}>
                                  Featured
                                </span>
                              )}
                              {p.lead_in && <div className="muted" style={{ fontSize: '.81rem' }}>{p.lead_in}</div>}
                              {Array.isArray(p.tags) && p.tags.length > 0 && (
                                <div style={{ display: 'flex', gap: '.25rem', flexWrap: 'wrap', marginTop: '.2rem' }}>
                                  {p.tags.map((t) => (
                                    <span key={t} className="badge neutral" style={{ fontSize: '.72rem' }}>{t}</span>
                                  ))}
                                </div>
                              )}
                            </div>
                          </div>
                        </td>
                        <td><span className="badge neutral">{p.category_name}</span></td>
                        <td className="muted" style={{ fontSize: '.82rem' }}>
                          <div>Start: {formatDate(p.publish_at)}</div>
                          {p.expires_at && <div>Stop: {formatDate(p.expires_at)}</div>}
                          <div>RSS: {p.in_rss ? 'Yes' : 'No'}</div>
                        </td>
                        <td className="muted" style={{ fontSize: '.82rem' }}>
                          <div>{POLICY_LABELS[p.effective_comment_policy] || p.effective_comment_policy}</div>
                          <div>
                            {p.approved_comment_count} approved
                            {p.pending_comment_count > 0 ? ` · ${p.pending_comment_count} pending` : ''}
                          </div>
                        </td>
                        <td>
                          <span className={`badge ${st.cls || ''}`} style={st.style}>
                            {st.label}
                          </span>
                        </td>
                        <td>
                          <RowActions label={`More actions for post ${p.title}`}>
                            <button type="button" className="btn sm" aria-label={`Edit post ${p.title}`} onClick={() => startEditPost(p)}>Edit</button>
                            <button
                              type="button"
                              className="btn sm"
                              aria-label={`${p.is_published ? 'Unpublish' : 'Publish'} post ${p.title}`}
                              onClick={async () => {
                                await api(`/api/blog/posts/${p.id}`, {
                                  method: 'PATCH',
                                  body: JSON.stringify({ is_published: !p.is_published }),
                                });
                                await Promise.all([loadPosts(), loadCategories()]);
                              }}
                            >
                              {p.is_published ? 'Unpublish' : 'Publish'}
                            </button>
                            <button
                              type="button"
                              className="btn sm danger"
                              aria-label={`Delete post ${p.title}`}
                              onClick={async () => {
                                if (!(await confirmAction(`Delete post "${p.title}"?`))) return;
                                await api(`/api/blog/posts/${p.id}`, { method: 'DELETE' });
                                await Promise.all([loadPosts(), loadCategories()]);
                              }}
                            >
                              Delete
                            </button>
                          </RowActions>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </DataTable>
              </div>
              <Pagination
                page={postsPg.page}
                totalPages={postsPg.totalPages}
                totalItems={postsPg.totalItems}
                pageSize={postsPg.pageSize}
                onPageChange={postsPg.setPage}
                onPageSizeChange={postsPg.setPageSize}
              />
              </>
            )}
          </div>
        </>
      )}

      {tab === 'categories' && (
        <BlogCategoriesTab
          headingRef={catHeadingRef}
          categories={categories} editCatId={editCatId}
          catForm={catForm} setCatForm={setCatForm}
          COMMENT_POLICY_OPTIONS={COMMENT_POLICY_OPTIONS} RSS_POLICY_OPTIONS={RSS_POLICY_OPTIONS}
          POLICY_LABELS={POLICY_LABELS} saving={saving} handleSaveCategory={handleSaveCategory} formError={categoryError}
          resetCategoryForm={resetCategoryForm} catImageInputKey={catImageInputKey}
          setCatImageFile={setCatImageFile} editingCatObj={editingCatObj} setEditingCatObj={setEditingCatObj}
          loadCategories={loadCategories} loadPosts={loadPosts} loadComments={loadComments}
          startEditCategory={startEditCategory} showToast={showToast}
        />
      )}
      {tab === 'comments' && (
        <BlogCommentsTab
          commentsError={commentsError} commentData={commentData} commentFilter={commentFilter} setCommentFilter={setCommentFilter}
          STATUS_BADGE={STATUS_BADGE} loadComments={loadComments} loadPosts={loadPosts}
        />
      )}
      {tab === 'settings' && (
        <BlogSettingsTab
          homeBlogEnabled={homeBlogEnabled} setHomeBlogEnabled={setHomeBlogEnabled}
          homeBlogCount={homeBlogCount} setHomeBlogCount={setHomeBlogCount}
          homeBlogStyle={homeBlogStyle} setHomeBlogStyle={setHomeBlogStyle}
          homeBlogPosition={homeBlogPosition} setHomeBlogPosition={setHomeBlogPosition}
          homeBlogHeading={homeBlogHeading} setHomeBlogHeading={setHomeBlogHeading}
          savingHomeBlog={savingHomeBlog} handleSaveHomeBlogSettings={handleSaveHomeBlogSettings} formError={homeError}
          events={BLOG_NOTIFICATION_EVENTS}
        />
      )}
    </section>
  );
}
