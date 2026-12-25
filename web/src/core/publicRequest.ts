import type { JsonAnswer } from './types.js';

export function hasControlChars(s: string) {
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    if (code < 32 || code === 127) return true;
  }
  return false;
}

/**
 * Validate a post-login `/app` redirect path using `safeHttpUrl` and an `/app`
 * path-boundary check (`^/app(?:$|[/?#])`). Returns `fallback` if invalid.
 */

/**
 * The one way public pages call the server. Unlike `api()`, a 401 never redirects the visitor,
 * and the Response comes back so that each screen decides what a failure means.
 * `json` is sent as the body.
 */
export function publicRequest(url: string, opts: RequestInit & { json?: unknown } = {}): Promise<Response> {
  const { json, ...init } = opts;
  if (json !== undefined) init.body = JSON.stringify(json);
  const write = !['GET', 'HEAD'].includes(String(init.method || 'GET').toUpperCase());
  const sent = {
    ...(json !== undefined ? { 'Content-Type': 'application/json' } : {}),
    ...(write ? { 'X-Requested-With': 'fetch' } : {}),
    ...init.headers,
  };
  if (Object.keys(sent).length) init.headers = sent;
  return Object.keys(init).length ? fetch(url, init) : fetch(url);
}

/**
 * The JSON of a successful answer, or `fallback` when the server refuses. A network failure rejects.
 */
export async function publicData(url: string, fallback: unknown, opts?: Parameters<typeof publicRequest>[1]): Promise<JsonAnswer> {
  const r = await publicRequest(url, opts);
  return r.ok ? r.json() : fallback;
}

/**
 * Like `publicData` with no options, for content a city may turn off: a refusal answers `fallback`,
 * but a server fault rejects along with a network failure, so the screen can say it is missing.
 */
export async function publicOptionalData(url: string, fallback: unknown): Promise<JsonAnswer> {
  const r = await publicRequest(url);
  if (r.ok) return r.json();
  if (r.status >= 500) throw new Error(`The server answered ${r.status}.`);
  return fallback;
}
