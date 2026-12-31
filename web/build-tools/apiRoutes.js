/** Finds an endpoint in openapi.json by an address that a screen or a test uses. */

const routesOf = (api) => Object.entries(api.paths).map(([path, methods]) => ({
  path,
  methods,
  // A fixed address comes before one with a part that varies, as in the API.
  varies: (path.match(/\{/g) || []).length,
  matches: new RegExp(`^${path.replace(/[\\.*+?^$()|[\]]/g, '\\$&').replace(/\{[^}]+:path\}/g, '.+').replace(/\{[^}]+\}/g, '[^/]+')}$`),
})).sort((a, b) => a.varies - b.varies);

const known = new WeakMap();

/** `{ path, answer }`: the endpoint and the schema of what it answers, or `answer: null` when that is not JSON. */
export function findRoute(api, method, address) {
  if (!known.has(api)) known.set(api, routesOf(api));
  const path = address.split(/[?#]/)[0];
  const route = known.get(api).find((r) => r.methods[method.toLowerCase()] && r.matches.test(path));
  if (!route) return null;
  const good = Object.entries(route.methods[method.toLowerCase()].responses).filter(([code]) => code.startsWith('2'));
  return { path: route.path, answer: good.map(([, given]) => given.content?.['application/json']?.schema).find(Boolean) ?? null };
}

/** The part of an address that differs from one request to the next, as the lint rule writes it. */
export const VARIES = 'x1';

/** For an address read from source code: the endpoints it may mean, since `/api/permits/${id}/${action}` is several. */
export function possibleRoutes(api, method, address) {
  const exact = findRoute(api, method, address);
  if (exact) return [exact];
  const parts = address.split(/[?#]/)[0].split('/');
  return known.get(api)
    .filter((r) => r.methods[method.toLowerCase()])
    .filter((r) => {
      const own = r.path.split('/');
      return own.length === parts.length && own.every((part, i) => part === parts[i] || parts[i] === VARIES || part.startsWith('{'));
    })
    .map((r) => ({ path: r.path, answer: null }));
}
