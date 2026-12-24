import { describe, expect, it } from 'vitest';
import { fileNote } from '../fileNote.js';

describe('fileNote', () => {
  it.each([
    ['plan.PDF', 4404019, '(PDF, 4.2 MB)'],
    ['bid.docx', 0, '(Word)'],
    ['https://example.org/files/map.xlsx?v=2', undefined, '(Excel)'],
    ['https://example.org/bids', undefined, ''],
    ['', 0, ''],
  ])('%s of %s bytes is noted as "%s"', (name, bytes, note) => {
    expect(fileNote(name, bytes)).toBe(note);
  });
});
