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

describe('a height or a place in the description', () => {
  const heights = {
    types: [{ id: 3, name: 'Zoning Permit' }],
    uses: [
      { id: 1, permit_type_id: 3, name: 'Fence (over 7 feet)' },
      { id: 2, permit_type_id: 3, name: 'Fence (under 7 feet)' },
      { id: 3, permit_type_id: 3, name: 'Residential Garage' },
    ],
  };
  const found = (text) => findUses(text, heights).map((u) => u.id);

  it.each([
    ['Put up a 6-foot cedar fence along my back lot line', [2]],
    ['a fence 8 ft high', [1]],
    ["a 6' fence", [2]],
    ['80 ft long fence, 8 feet tall', [1]],
    ['a 6 foot fence, 3 feet from the line', [2]],
    ['a 7 foot fence', [1, 2]],
    ['a fence', [1, 2]],
    ['a fence 90 feet long', [1, 2]],
    ['fence panels of 6 ft and 8 ft', [1, 2]],
  ])('picks by the height in "%s"', (text, ids) => {
    expect(found(text)).toEqual(ids);
  });

  it('does not take a length for a word of the project', () => {
    const lots = { types: [], uses: [{ id: 9, permit_type_id: 4, name: 'Lot Split', description: 'Within 6 feet of a cedar hedge' }] };
    expect(findUses('6 foot cedar', lots)).toEqual([]);
  });

  it('reads a limit written after the number, which takes in the limit itself', () => {
    const worded = { types: [], uses: [{ id: 1, permit_type_id: 1, name: 'Fence (7 feet or under)' }, { id: 2, permit_type_id: 1, name: 'Fence (over 7 feet)' }] };
    expect(findUses('a 7 foot fence', worded).map((u) => u.id)).toEqual([1, 2]);
    expect(findUses('a 9 foot fence', worded).map((u) => u.id)).toEqual([2]);
  });

  it.each([
    'Sauna next to my garage', 'sauna beside the detached garage', 'a sauna behind garage', 'a sauna by my garage',
    'sauna in front of the old garage',
  ])('does not take where it goes for what it is: "%s"', (text) => {
    expect(found(text)).toEqual([]);
  });

  it('still finds work on the thing itself', () => {
    expect(found('rebuild my garage')).toEqual([3]);
    expect(found('a fence by the garage')).toEqual([1, 2]);
  });
});
