import { describe, expect, it } from 'vitest';
import { linkedDocument } from '../linkedDocument.js';

const link = (fields) => `?${new URLSearchParams({ document: 'Budget', document_url: '/api/records/public/files/7/download', source_type: 'record', source_id: '7', ...fields })}`;

describe('linkedDocument', () => {
  it('reads the document that the link names', () => {
    expect(linkedDocument(link({ document: 'Budget & <b>Plan</b>' }))).toEqual({
      documentTitle: 'Budget & <b>Plan</b>', documentUrl: '/api/records/public/files/7/download', sourceType: 'record', sourceId: 7,
    });
  });

  it.each(['https://evil.example/x', '//evil.example/x', '/\\evil.example', '/\t/evil.example', 'javascript:alert(1)', 'files/7', ''])(
    'ignores a link whose address is %j',
    (url) => expect(linkedDocument(link({ document_url: url }))).toBeNull(),
  );

  it('ignores a link without a title', () => {
    expect(linkedDocument(link({ document: ' ' }))).toBeNull();
    expect(linkedDocument('')).toBeNull();
  });

  it.each([{ source_id: '7x' }, { source_id: '-1' }, { source_type: 'Record; drop' }])('keeps the title but not a bad source: %j', (bad) => {
    expect(linkedDocument(link(bad))).toMatchObject({ documentTitle: 'Budget', sourceType: '', sourceId: null });
  });

  it('shortens a title that is too long for a request', () => {
    expect(linkedDocument(link({ document: 'a'.repeat(500) })).documentTitle).toHaveLength(240);
  });
});
