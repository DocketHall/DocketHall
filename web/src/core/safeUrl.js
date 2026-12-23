export function hasControlChars(s) {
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
export function safeAppRedirectPath(raw, fallback = '/app') {
  const candidate = safeHttpUrl(raw);
  // The home page's email confirmation, which resumes after sign-in.
  if (/^\/\?verify_email=[A-Za-z0-9_-]{16,256}$/.test(candidate)) return candidate;
  if (!candidate || !/^\/(?:app|permits|code)(?:$|[/?#])/.test(candidate)) {
    return fallback;
  }
  return candidate;
}

/**
 * Validate that a URL uses an allowed http:, https:, or safe root-relative path
 * (never `javascript:`, `data:`, `vbscript:`, control chars, or protocol-relative `//`).
 * Returns the trimmed URL or '' if unsafe.
 */
export function safeHttpUrl(raw) {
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
export function isExternalHttpUrl(raw) {
  const s = String(raw || '').trim();
  if (!s || hasControlChars(s)) return false;
  try {
    const u = new URL(s);
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch {
    return false;
  }
}

/**
 * Validate the address of a picture written in Markdown: everything `safeHttpUrl` refuses, and also
 * any backslash (raw or encoded), protocol-relative `//`, and `http:` without its two slashes.
 */
export function isSafeImageUrl(raw) {
  const s = safeHttpUrl(raw);
  if (!s || s.startsWith('//') || s.includes('\\') || /%5c/i.test(s)) return false;
  return /^(https?:\/\/|\/)/i.test(s);
}
