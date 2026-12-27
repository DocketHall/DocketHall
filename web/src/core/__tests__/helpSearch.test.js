import { describe, expect, it } from 'vitest';
import { guidesForScreen, searchGuides, snippet } from '../helpSearch.js';

const guides = [
  { slug: 'agendas', title: 'Agendas', body: 'Permit review happens [elsewhere](/app/permits-review).', routes: ['agendas'] },
  { slug: 'permit', title: 'Apply for a permit', body: 'Ask the city before you build a **fence**.', routes: ['permits-apply'] },
];

describe('help search', () => {
  it('matches every word in any order and puts title matches first', () => {
    expect(searchGuides(guides, 'permit').map((g) => g.slug)).toEqual(['permit', 'agendas']);
    expect(searchGuides(guides, 'fence permit').map((g) => g.slug)).toEqual(['permit']);
    expect(searchGuides(guides, 'fence agendas')).toEqual([]);
  });

  it('does not match link addresses, and shows the text around a match', () => {
    expect(searchGuides(guides, 'permits-review')).toEqual([]);
    expect(snippet(guides[1], 'fence')).toContain('build a fence');
  });

  it('finds words in any order', () => {
    const [guide] = searchGuides(guides, 'fence build');
    expect(guide).toBe(guides[1]);
    expect(searchGuides(guides, 'fence unheard')).toEqual([]);
  });

  it('finds a screen’s guides, falling back to the section above it', () => {
    expect(guidesForScreen(guides, 'agendas/12').map((g) => g.slug)).toEqual(['agendas']);
    expect(guidesForScreen(guides, 'users')).toEqual([]);
  });
});
