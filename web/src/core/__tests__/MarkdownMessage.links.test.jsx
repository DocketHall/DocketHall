import { describe, expect, it } from 'vitest';
import { normalizeSafeHref } from '../MarkdownMessage.jsx';

describe('links in assistant replies', () => {
  it.each(['//evil.example', '/\\evil.example', '/%5cevil.example', '/%5Cevil.example', 'https://city.example/%5cevil', 'javascript:alert(1)'])(
    'does not link to %s',
    (href) => expect(normalizeSafeHref(href)).toBeNull(),
  );

  it.each(['/permits', 'https://example.gov/a%20b'])('links to %s', (href) => expect(normalizeSafeHref(href)).toBe(href));
});
