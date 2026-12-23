import { describe, expect, it } from 'vitest';
import { facilitySlug, programSlug, slugify } from '../reservePaths.js';
// tests/features/website/test_web_addresses.py checks the server against the same cases.
import cases from './slugCases.json';

describe('reservation page addresses', () => {
  it.each(cases)('makes %j into %j', (text, slug) => {
    expect(slugify(text)).toBe(slug);
  });

  it('carry the ID, so a name in another script still has its own page', () => {
    expect(facilitySlug({ id: 3, name: 'Café Hall' })).toBe('facility-3-cafe-hall');
    expect(programSlug({ id: 7, title: '日本語' })).toBe('program-7');
  });
});
