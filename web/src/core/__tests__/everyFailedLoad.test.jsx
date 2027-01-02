/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { Suspense } from 'react';
import { render, screen } from '@testing-library/react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { adminRoutes } from '../../admin/routes.jsx';
import { movedAddress, resolveRoute } from '../shell/resolveRoute.js';
import { reply } from '../../test/fetch.js';
import { ToastProvider } from '../toast.jsx';

const FOLDERS = import.meta.glob('../../modules/*/index.tsx', { eager: true });
const routes = Object.values(FOLDERS).flatMap((mod) => (mod.default || mod).routes || []);

const ADDRESSES = [
  'agendas', 'agendas/3', 'agendas/queue/propose', 'agendas/ordinances', 'agendas/decisions', 'decisions', 'agendas/past-meetings', 'agendas/past-meetings/publish', 'backlog', 'preferences-agenda', 'finalized-agendas', 'finalized-agendas/3', 'council',
  'calendar-manage', 'calendar-manage/events', 'calendar-manage/programs', 'preferences-calendar', 'citations-manage',
  'codification-admin', 'codification-admin/sections/3',
  'blog-manage', 'blog-manage/categories', 'blog-manage/categories/3', 'blog-manage/comments', 'blog-manage/settings',
  'notices-manage', 'notices-manage/41', 'directory-manage', 'pages-manage', 'website-check', 'forms-manage', 'forms-manage/64', 'newsletters-manage',
  'preferences-complaints', 'complaints-file', 'my-complaints', 'complaints-log', 'complaints-manage', 'complaints-manage/3',
  'complaints-manage/reinspection', 'complaints-manage/work_orders', 'complaints-manage/assets', 'gallery-manage', 'gallery-manage/3', 'spending', 'spending/3', 'claims', 'checks',
  'contractors', 'compliance-programs', 'renewals', 'permits-review/new', 'permits-apply', 'my-permits', 'permits-review',
  'permits-reports', 'field-inspector', 'properties', 'preferences-permits', 'records-repo', 'records-repo/3', 'spots', 'utilities-manage',
];
const ADMIN = [
  'users', 'modules', 'integrations', 'audit', 'preferences-general', 'preferences-backup', 'sla-rules', 'automatic-late-fees', 'pdf-accessibility',
  'resident-addresses',
];

const ME = { id: 1, username: 'pat', role: 'admin', permissions: ['complaints.manage', 'complaints.work_orders', 'billing.manage'] };

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => reply({ detail: 'Service unavailable' }, 500)));
});
afterEach(() => vi.unstubAllGlobals());

const everywhere = { ...ME, permissions: ['*'] };
const pageAt = (address) => resolveRoute(movedAddress(address, routes) || address, routes, everywhere);

async function open(address, { component: Page, props }) {
  render(
    <ToastProvider><Suspense fallback={null}><Page me={ME} user={ME} onNavigate={() => {}} {...props} /></Suspense></ToastProvider>,
    { at: `/app/${address}` },
  );
  await screen.findAllByRole('button', { name: 'Try Again' }, { timeout: 4000 });
}

it('every page of every module is in the list below', () => {
  const opened = new Set(ADDRESSES.map((address) => pageAt(address)?.component));
  expect(routes.filter((r) => r.component && !opened.has(r.component)).map((r) => r.path)).toEqual([]);
});

it.each(ADDRESSES)('%s offers to try again when nothing can be loaded', async (address) => {
  await open(movedAddress(address, routes) || address, pageAt(address));
  // An empty form in the place of a saved record looks like one that lost everything.
  if (/\/\d+$/.test(address)) expect(screen.queryByRole('heading', { name: /^(Create|New|Add) / })).toBeNull();
});

it.each(ADMIN)('%s offers to try again when nothing can be loaded', async (address) => {
  const ctx = { me: ME, isAdmin: true, canManageSettings: true, canCheckPdfs: true, canVerifyAddresses: true, applyBranding: () => {}, refreshBackupBanner: () => {} };
  await open(address, resolveRoute(address, adminRoutes(ctx), everywhere));
});
