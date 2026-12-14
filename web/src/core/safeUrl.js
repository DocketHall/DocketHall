/**
 * Validate that a URL uses an allowed http:, https:, or safe root-relative path
 * (never `javascript:`, `data:`, `vbscript:`, or protocol-relative `//`).
 * Returns the trimmed URL or '' if unsafe.
 */
export function safeHttpUrl(raw) {
  const s = String(raw || '').trim();
  if (!s) return '';
  if (s.startsWith('/') && !s.startsWith('//') && !s.includes('\\')) {
    return s;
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
  if (!s) return false;
  try {
    const u = new URL(s);
    return u.protocol === 'http:' || u.protocol === 'https:';
  } catch {
    return false;
  }
}
