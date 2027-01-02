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

/** The address of a record that is not there says so, on every page that opens records by address. */

import React, { Suspense } from 'react';
import { cleanup, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { reply } from '../../test/fetch.js';
import { resolveRoute } from '../shell/resolveRoute.js';
import { ToastProvider } from '../toast.jsx';
import { PUBLIC_TABS } from '../siteParts.js';
import { loadEnabledFrontendModules } from '../registry.js';
import { isPublicTabAllowed } from '../../public/home/tabs.js';

const LISTS = {
  'GET /api/complaints/mine': { items: [], service_requests: [] },
  'GET /api/complaints/public-log': { items: [] },
  'GET /api/complaints': { items: [], stats: {} },
  'GET /api/records': { items: [] },
  'GET /api/notices': { items: [] },
  'GET /api/permits/public/catalog': { settings: {}, types: [], uses: [] },
  'GET /api/agendas/public': { items: [] },
  'GET /api/calendar/public': { facilities: [], items: [], booked_slots: [] },
  'GET /api/permits/parcels/profile': { found: false, parcel: { parcel_id: 'nope' }, permits: [], inspections: [], surveys: [], compliance_programs: [], code_enforcement: [] },
};

beforeEach(() => {
  localStorage.clear();
  const missing = /\/(999|nope|public-lookup|closed)$/;
  vi.stubGlobal('fetch', vi.fn(async (url) => {
    const path = String(url?.url || url).split('?')[0];
    if (missing.test(path)) return reply({ detail: 'Not found' }, 404);
    return reply(LISTS[`GET ${path}`] ?? []);
  }));
});

/** The page the workspace draws for an address, with its details. */
async function staffPage(address) {
  const modules = await loadEnabledFrontendModules(['permits', 'complaints', 'records', 'communications', 'gallery', 'spending']);
  const { component, props } = resolveRoute(address.split('?')[0], Object.values(modules).flatMap((mod) => mod.routes || []), admin);
  return [component, props];
}

const admin = { id: 1, username: 'pat', role: 'admin', permissions: ['*'] };
const found = async (page, props) => {
  const Page = page;
  window.history.replaceState(null, '', props.address || '/');
  render(<ToastProvider><Suspense fallback={null}><Page {...props} me={admin} onNavigate={() => {}} /></Suspense></ToastProvider>);
  return (await screen.findByText(/^That .* was not found\.$/, {}, { timeout: 8000 })).textContent;
};

describe('a record that is not there', () => {
  it.each([
    ['permits-review/999', 'permit'], ['my-permits/999', 'permit'], ['field-inspector/today/999', 'inspection'],
    ['properties?parcel=nope', 'property'], ['my-complaints/999', 'report'], ['complaints-log/999', 'complaint'],
    ['complaints-manage/999', 'complaint'], ['records-repo/999', 'record'], ['notices-manage/999', 'post'],
    ['spending/999', 'approval'], ['gallery-manage/999', 'album'], ['blog-manage/posts/999', 'post'], ['blog-manage/categories/999', 'category'],
  ])('/app/%s', async (address, what) => {
    const [Page, props] = await staffPage(address);
    expect(await found(Page, { ...props, address: `/app/${address}` })).toBe(`That ${what} was not found.`);
  });

  it.each([
    ['agendas', '999', 'meeting'], ['agendas', 'abc', 'meeting'], ['complaints', '999', 'complaint'], ['complaints', 'nope', 'complaint'],
    ['gallery', 'nope', 'album'], ['notices', '999', 'notice'], ['forms', '999', 'form'], ['pages', 'nope', 'page'],
    ['permits', '999', 'permit type'], ['calendar', '999', 'day'], ['calendar', '2027-02-30', 'day'],
  ])('/%s/%s', async (id, slug, what) => {
    const tab = PUBLIC_TABS.find((t) => t.id === id);
    expect(await found(tab.Page, { ...tab.props({ slug, features: {}, switches: {}, publicFeatures: {}, tabAllowed: () => false }), address: `/${id}/${slug}` })).toBe(`That ${what} was not found.`);
    cleanup();
  });
});

describe('a public page', () => {
  it.each(PUBLIC_TABS.map((t) => [t.id, t]))('%s says whether it opens things by address', (id, tab) => {
    const given = tab.props({ slug: 'marker', switches: {}, publicFeatures: {}, features: {}, enabledModules: [], tabAllowed: () => true });
    // The code reader finds its section in the address itself.
    expect(Object.values(given).includes('marker') || id === 'codification').toBe(Boolean(tab.opensItems));
    expect(isPublicTabAllowed(id, [tab.moduleId], {}, 'marker')).toBe(Boolean(tab.opensItems) && isPublicTabAllowed(id, [tab.moduleId], {}));
  });

  it('that belongs to no module opens things by address only when it has any', () => {
    const allowed = ['pay', 'transparency', 'help'].map((id) => isPublicTabAllowed(id, ['calendar', 'permits'], {}, '999'));
    expect(allowed).toEqual([false, false, true]);
  });
});
