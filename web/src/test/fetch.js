/* Stand-ins for fetch() in component tests. */
import { vi } from 'vitest';
import { checkAnswer } from './checkAnswer.js';

/** A real Response. Its body can be read once, so build a new one for each request. */
export function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), { status, headers: { 'Content-Type': 'application/json' } });
}

/** Looks like a Response, but the same one can answer several requests. */
export function reply(data, status = 200) {
  return {
    ok: status < 400,
    status,
    headers: new Headers({ 'Content-Type': 'application/json' }),
    json: async () => data,
    text: async () => JSON.stringify(data),
    clone() { return this; },
  };
}

/** The same response, once what it says is checked. Errors and files are not described by the API's types. */
async function checkedResponse(given, url, opts) {
  const response = await given;
  if (response?.ok && /json/.test(response.headers?.get?.('Content-Type') || '')) {
    checkAnswer(opts?.method || 'GET', url, await response.clone().json());
  }
  return response;
}

/**
 * Replace fetch() with answers chosen by the longest matching URL prefix. A route is the data to
 * return, or a function (url, opts) returning a Response. Other URLs get {}. Undo it with
 * vi.unstubAllGlobals().
 */
export function stubFetch(routes) {
  const fn = vi.fn(async (url, opts) => {
    const key = Object.keys(routes).filter((k) => String(url).startsWith(k)).sort((a, b) => b.length - a.length)[0];
    if (!key) return reply(checkAnswer(opts?.method || 'GET', url, {}));
    const route = routes[key];
    return typeof route === 'function' ? checkedResponse(route(url, opts), url, opts) : reply(checkAnswer(opts?.method || 'GET', url, route));
  });
  vi.stubGlobal('fetch', fn);
  return fn;
}

/**
 * Replace fetch() with functions keyed "METHOD url", each returning a Response. `routes` is read on
 * each request, so a test may change it. Anything else gets `missing`. Returns the requests made so
 * far, as { key, body }.
 */
export function serveFetch(routes, missing = reply({ detail: 'Service unavailable' }, 500)) {
  const calls = [];
  vi.stubGlobal('fetch', vi.fn(async (url, init = {}) => {
    const key = `${init.method || 'GET'} ${url}`;
    calls.push({ key, body: init.body });
    return routes[key] ? checkedResponse(routes[key](init), url, init) : missing;
  }));
  return calls;
}
