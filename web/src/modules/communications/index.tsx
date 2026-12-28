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

const BlogManagePage = React.lazy(() => import('./blog/BlogManagePage.jsx'));
const NoticesManagePage = React.lazy(() => import('./notices/NoticesManagePage.jsx'));
const DirectoryManagePage = React.lazy(() => import('./directory/DirectoryManagePage.jsx'));
const PagesManagePage = React.lazy(() => import('./pages/PagesManagePage.jsx'));
const FormsManagePage = React.lazy(() => import('./forms/FormsManagePage.jsx'));
const NewslettersManagePage = React.lazy(() => import('./newsletters/NewslettersManagePage.jsx'));

const matchTab = (prefix: string) => (hash: string) => {
  if (hash === prefix) return {};
  const m = hash.match(new RegExp(`^${prefix}/([^/?#]+)$`));
  return m ? { initialTab: m[1] } : null;
};

const matchForms = (hash: string) => {
  if (hash === 'forms-manage') return {};
  const sub = hash.match(/^forms-manage\/(\d+)\/(submissions)$/);
  if (sub) return { initialTab: 'list', initialFormId: Number(sub[1]), initialView: sub[2] };
  const idm = hash.match(/^forms-manage\/(\d+)$/);
  if (idm) return { initialTab: 'create', initialFormId: Number(idm[1]) };
  const m = hash.match(/^forms-manage\/([^/?#]+)$/);
  return m ? { initialTab: m[1] } : null;
};

const matchNotices = (hash: string) => {
  if (hash === 'notices-manage') return {};
  const idm = hash.match(/^notices-manage\/(\d+)$/);
  if (idm) return { initialTab: 'create', initialNoticeId: Number(idm[1]) };
  const m = hash.match(/^notices-manage\/([^/?#]+)$/);
  return m ? { initialTab: m[1] } : null;
};

const matchBlog = (hash: string) => {
  const admin = hash.match(/^blog-admin(?:\/([^/?#]*))?/);
  if (admin) return { initialTab: admin[1] || 'settings' };
  if (hash === 'blog-manage') return {};
  const sub = hash.match(/^blog-manage\/(posts|categories)\/(\d+)$/);
  if (sub) return { initialTab: sub[1], initialItemId: Number(sub[2]) };
  const m = hash.match(/^blog-manage\/([^/?#]+)$/);
  return m ? { initialTab: m[1] } : null;
};

const communicationsModule = {
  id: 'communications',
  menuEntries: { 'blog-admin': 'blog-manage' },
  advancedSections: ['directory-manage/boards'],
  featurePages: [[/^blog-(manage|admin)(\/|$)/, 'blog'], [/^newsletters-manage(\/|$)/, 'newsletters']],
  prefNavItems: [],
  routes: [
    {
      match: matchBlog,
      permission: 'blog.manage',
      component: BlogManagePage,
    },
    {
      match: matchNotices,
      permission: 'notices.manage',
      component: NoticesManagePage,
    },
    {
      match: matchTab('directory-manage'),
      permission: 'directory.manage',
      component: DirectoryManagePage,
    },
    {
      match: matchTab('pages-manage'),
      permission: 'pages.manage',
      component: PagesManagePage,
    },
    {
      match: matchForms,
      permission: 'forms.manage',
      component: FormsManagePage,
    },
    {
      match: matchTab('newsletters-manage'),
      permission: 'newsletters.manage',
      component: NewslettersManagePage,
    },
  ],
};

export default communicationsModule;
