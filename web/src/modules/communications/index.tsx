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
const WebsiteCheckPage = React.lazy(() => import('./websiteCheck/WebsiteCheckPage.jsx'));
const FormsManagePage = React.lazy(() => import('./forms/FormsManagePage.jsx'));
const NewslettersManagePage = React.lazy(() => import('./newsletters/NewslettersManagePage.jsx'));

const communicationsModule = {
  id: 'communications',
  advancedSections: ['directory-manage/boards'],
  featurePages: [[/^blog-(manage|admin)(\/|$)/, 'blog'], [/^newsletters-manage(\/|$)/, 'newsletters']],
  prefNavItems: [],
  routes: [
    { path: ['blog-manage/:tab?', 'blog-manage/posts/:id', 'blog-manage/categories/:id'], permission: 'blog.manage', component: BlogManagePage },
    { path: 'blog-admin', movedTo: 'blog-manage/settings' },
    { path: 'blog-admin/*', movedTo: 'blog-manage/*' },
    { path: 'notices-manage/:tab?', permission: 'notices.manage', component: NoticesManagePage },
    { path: 'directory-manage/:tab?', permission: 'directory.manage', component: DirectoryManagePage },
    { path: 'pages-manage/:tab?', permission: 'pages.manage', component: PagesManagePage },
    { path: 'website-check', permission: 'pages.manage', component: WebsiteCheckPage },
    { path: ['forms-manage/:tab?', 'forms-manage/:id/submissions'], permission: 'forms.manage', component: FormsManagePage },
    { path: 'newsletters-manage/:tab?', permission: 'newsletters.manage', component: NewslettersManagePage },
  ],
};

export default communicationsModule;
