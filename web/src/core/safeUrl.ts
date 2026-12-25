export function hasControlChars(s: string) {
  for (let i = 0; i < s.length; i++) {
    const code = s.charCodeAt(i);
    if (code < 32 || code === 127) return true;
  }
  return false;
}

// The browser or the web server would read these as a different path from the one written.
const REWRITTEN_PATH = /\/\/|\/\.{1,2}(?:\/|$)|%2e|%2f|%5c/i;

/**
 * Validate a post-login redirect to the workspace, a permit page or the City Code
 * (`^/app(?:$|[/?#])` and so on). Returns `fallback` if invalid. `_sanitize_next_url` in
 * api/app/sso.py applies the same rule to Microsoft sign-in.
 */
export function safeAppRedirectPath(raw: unknown, fallback = '/app') {
  const candidate = safeHttpUrl(raw);
  // The home page's email confirmation, which resumes after sign-in.
  if (candidate === '/?confirm_email=1') return candidate;
  if (!candidate || !/^\/(?:app|permits|code)(?:$|[/?#])/.test(candidate)
    || REWRITTEN_PATH.test(candidate.split(/[?#]/)[0])) {
    return fallback;
  }
  return candidate;
}

/**
 * Validate that a URL uses an allowed http:, https:, or safe root-relative path
 * (never `javascript:`, `data:`, `vbscript:`, control chars, or protocol-relative `//`).
 * Returns the trimmed URL or '' if unsafe.
 */
export function safeHttpUrl(raw: unknown) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s)) return '';
  if (s.startsWith('/') && !s.startsWith('//') && !s.includes('\\')) {
    try {
      const u = new URL(s, 'https://example.invalid');
      if (u.origin === 'https://example.invalid') {
        return s;
      }
    } catch {
      return '';
    }
    return '';
  }
  try {
    const u = new URL(s);
    if (u.protocol === 'http:' || u.protocol === 'https:') {
      return s;
    }
  } catch {
    // ignore invalid URLs
  }
  return '';
}

/**
 * Return true iff `raw` parses as an absolute http: or https: URL.
 */
export function isExternalHttpUrl(raw: unknown) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s)) return false;
  try {
    const u = new URL(s);
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch {
    return false;
  }
}

// The addresses that serve a picture. Anything else on this site would run as a request by the signed-in reader.
const IMAGE_PATHS = [
  /^\/api\/branding\/(?:logo|hero)$/,
  /^\/api\/gallery\/public\/photos\/\d+\/image$/,
  /^\/api\/codification\/images\/\d+\/[a-f0-9]{12}\.(?:png|jpg|gif|webp)$/,
  /^\/api\/blog\/public\/(?:posts|categories)\/\d+\/image$/,
];

/**
 * The address of a picture written in Markdown, or null if it may not be shown. Pictures load from this site
 * only: another site would learn who read them and what their address contains.
 */
export function sameSiteImageSrc(raw: unknown) {
  const s = safeHttpUrl(raw);
  if (!s || s.includes('\\') || /%5c/i.test(s)) return null;
  // Read as the browser will, so that `..` cannot lead somewhere else.
  const url = new URL(s, window.location.origin);
  return url.origin === window.location.origin && IMAGE_PATHS.some((path) => path.test(url.pathname)) ? url.pathname + url.search : null;
}
