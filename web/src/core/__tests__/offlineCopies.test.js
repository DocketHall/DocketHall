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

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import vm from 'node:vm';
import { expect, it } from 'vitest';

/** Run the service worker with a stand-in browser, and return the names it keeps and the old caches it removes. */
async function visit(path, response) {
  const kept = [];
  const removed = [];
  const handlers = {};
  const waits = [];
  const cache = { addAll: async (urls) => kept.push(...urls), put: async (req) => kept.push(new URL(req.url).pathname), keys: async () => [], delete: async () => true };
  const self = { location: { origin: 'https://city.example' }, addEventListener: (name, fn) => { handlers[name] = fn; }, skipWaiting: () => {}, clients: { claim: () => {} } };
  const caches = { open: async () => cache, keys: async () => ['old-cache', 'dockethall-shell-v1'], delete: async (k) => removed.push(k), match: async () => undefined };
  vm.runInNewContext(readFileSync(resolve(process.cwd(), 'public/sw.js'), 'utf8'), { self, caches, fetch: async () => response, URL, Response });
  const event = { request: { url: `https://city.example${path}`, method: 'GET', headers: new Headers() }, waitUntil: (p) => waits.push(p), respondWith: (p) => waits.push(p) };
  handlers.install(event);
  handlers.activate(event);
  handlers.fetch(event);
  for (let i = 0; i < waits.length; i += 1) await waits[i];
  return { kept, removed };
}

const answer = (headers = {}, redirected = false) => Object.defineProperty(new Response('ok', { headers }), 'redirected', { value: redirected });

it('keeps an ordinary page for offline use', async () => {
  expect((await visit('/app/permits', answer())).kept).toContain('/app/permits');
});

it('never keeps private answers, or a sign-in page shown in place of another', async () => {
  const before = ['/manifest.webmanifest'];
  expect((await visit('/app/permits', answer({ 'Cache-Control': 'private, no-store' }))).kept).toEqual(before);
  expect((await visit('/app/permits', answer({}, true))).kept).toEqual(before);
  expect((await visit('/api/me', answer())).kept).toEqual(before);
});

it('removes the copies of older versions', async () => {
  expect((await visit('/app', answer())).removed).toEqual(['old-cache']);
});
