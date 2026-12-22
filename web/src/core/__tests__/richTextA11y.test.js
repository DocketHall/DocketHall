import { describe, expect, it } from 'vitest';
import { getRichTextIssues } from '../richTextA11y.js';

describe('getRichTextIssues', () => {
  it.each([
    ['a missing description', '![](/api/gallery/photos/1/image)', /no description/],
    ['pale text', '{color:#ffff00}pale{/color}', /too faint/],
    ['a skipped heading', '#### deep', /heading level is skipped/],
    ['an empty link label', '[](https://example.org)', /no label/],
    ['a vague link', '[click here](https://example.org)', /generic link text/],
  ])('warns about %s', (_, text, message) => {
    expect(getRichTextIssues(text).join('\n')).toMatch(message);
  });

  it('accepts the toolbar heading followed by a subheading', () => {
    expect(getRichTextIssues('## Section\n\n### Sub\n\n![A flyer](/a.png)')).toEqual([]);
  });
});
