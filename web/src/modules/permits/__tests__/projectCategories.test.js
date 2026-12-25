import { describe, expect, it } from 'vitest';
import { findUses } from '../apply/projectCategories.js';

const catalog = {
  types: [{ id: 1, name: 'Small Craft Permits' }, { id: 2, name: 'Building Permit' }, { id: 3, name: 'Zoning Permit' }],
  uses: [
    { id: 1, permit_type_id: 1, name: 'Annual Small Craft Permit (Household income limit)', description: 'A new permit for the back of the beach house.' },
    { id: 2, permit_type_id: 3, name: 'Decks / Platforms (less than 30 inches above grade)' },
    { id: 3, permit_type_id: 2, name: 'Residential Deck' },
    { id: 4, permit_type_id: 2, name: 'New Home' },
    { id: 5, permit_type_id: 2, name: 'Reroof' },
    { id: 6, permit_type_id: 2, name: 'Home Demolition' },
    { id: 7, permit_type_id: 1, name: 'Kayak / Canoe Beach Rack' },
  ],
};

const ids = (text) => findUses(text, catalog).map((u) => u.id);

describe('finding the permit for a described project', () => {
  it('goes by whole words that name the work', () => {
    expect(ids('New deck on the back of my house')).toEqual([3, 2]);
    expect(ids('put new shingles on the garage')).toEqual([5]);
    expect(ids('store two canoes by the beach')).toEqual([7]);
  });

  it('counts a whole name that was typed, even of common words', () => {
    expect(ids('I want to build a new house')[0]).toBe(4);
  });

  it('suggests nothing when only filler words match', () => {
    expect(ids('something for the back of my house')).toEqual([]);
    expect(ids('a hot tub')).toEqual([]);
  });

  it('takes a match in the type, but not one word of a description', () => {
    expect(ids('zoning question')).toEqual([2]);
    expect(ids('beach')).toEqual([7]);
  });
});
