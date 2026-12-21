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
import { describe, expect, it } from 'vitest';

const source = readFileSync(resolve(process.cwd(), 'public/sw.js'), 'utf8');

function startWorker() {
  const entries = new Map();
  const cache = {
    addAll: async () => {},
    put: async (req, res) => { entries.delete(req.url); entries.set(req.url, res); },
    keys: async () => Array.from(entries.keys(), (url) => ({ url })),
    delete: async (req) => entries.delete(req.url),
  };
  const caches = { open: async () => cache, keys: async () => [], delete: async () => true, match: async () => undefined };
  const handlers = {};
  const self = {
    location: { origin: 'https://city.example' },
    addEventListener: (name, fn) => { handlers[name] = fn; },
    skipWaiting: () => {},
    clients: { claim: () => {} },
  };
  const fetch = async () => new Response('ok');
  vm.runInNewContext(source, { self, caches, fetch, URL, Response });
  const load = async (path) => {
    const waits = [];
    let response;
    handlers.fetch({
      request: { url: `https://city.example${path}`, method: 'GET', headers: new Headers() },
      respondWith: (p) => { response = p; },
      waitUntil: (p) => waits.push(p),
    });
    await response;
    await Promise.all(waits);
  };
  return { load, cached: () => Array.from(entries.keys(), (url) => new URL(url).pathname) };
}

describe('service worker cache', () => {
  it('drops build files from old releases and keeps the ones in use', async () => {
    const { load, cached } = startWorker();
    await load('/app/permits');
    await load('/assets/shared.js');
    for (let i = 0; i < 300; i += 1) {
      await load(`/assets/chunk-${i}.js`);
      if (i % 100 === 0) await load('/assets/shared.js');
    }
    const kept = cached();
    expect(kept.filter((p) => p.startsWith('/assets/'))).toHaveLength(250);
    expect(kept).toEqual(expect.arrayContaining(['/app/permits', '/assets/shared.js', '/assets/chunk-299.js']));
    expect(kept).not.toContain('/assets/chunk-0.js');
  });
});
