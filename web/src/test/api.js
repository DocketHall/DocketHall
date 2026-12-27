/* Helpers for tests that replace core/api.js's api() with a mock. */

/**
 * Answer calls to `mockApi` from `routes`, keyed "METHOD path" (or just "path" for GET). A route is
 * the data to return, a function of the request options, or an Error to throw. `routes` is read on
 * each call, so a test may change it. Anything else gets `fallback`. With `anyQuery`, a key also
 * matches the same path followed by a query string.
 */
export function serveApi(mockApi, routes, { fallback = {}, anyQuery = false } = {}) {
  mockApi.mockImplementation(async (path, opts) => {
    const method = opts?.method || 'GET';
    const paths = anyQuery ? [path, path.split('?')[0]] : [path];
    const keys = paths.flatMap((p) => (method === 'GET' ? [`GET ${p}`, p] : [`${method} ${p}`]));
    const key = keys.find((k) => k in routes);
    const answer = typeof routes[key] === 'function' ? await routes[key](opts ?? {}, path) : routes[key];
    if (answer instanceof Error) throw answer;
    return answer ?? fallback;
  });
}

/** The calls made to `mockApi` with this method and path. */
export function apiCalls(mockApi, method, path) {
  return mockApi.mock.calls.filter(([p, opts]) => p === path && (opts?.method || 'GET') === method);
}

/** What was sent as JSON. A screen may give api() an object or the text of one. */
export const sentBody = (opts) => (typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body);

/** The JSON bodies sent with this method and path, oldest first. */
export function sentBodies(mockApi, method, path) {
  return apiCalls(mockApi, method, path).map(([, opts]) => sentBody(opts));
}
