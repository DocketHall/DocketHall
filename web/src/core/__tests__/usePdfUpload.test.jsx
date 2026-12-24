import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../test/fetch.js';
import { usePdfUpload } from '../usePdfUpload.js';

const PDF_REFUSAL = 'Strict PDF accessibility policy blocks publishing untagged or failing PDFs. You can also provide an admin override_reason. '
  + 'Failed checks: Document Language (WCAG 3.1.1), Tagged Content (WCAG 1.3.1, 1.3.2), Colour Contrast (WCAG 1.4.3).';
const WORD_REFUSAL = 'This document does not pass the accessibility checks: No title is set. Fix it in the original program and upload it again.';
const file = new File(['x'], 'plan.pdf');

function Upload({ me }) {
  const { uploadFile, overrideDialog } = usePdfUpload(me);
  const [said, setSaid] = useState('');
  return (
    <>
      <button type="button" onClick={() => uploadFile('/api/files', file).then(() => setSaid('Stored'), (e) => setSaid(e.message))}>Upload</button>
      <p data-testid="said">{said}</p>
      {overrideDialog}
    </>
  );
}

const refuse = (detail) => serveFetch({
  'POST /api/files': (init) => (init.body.get('override_reason') ? reply({ id: 1 }, 201) : reply({ detail }, 422)),
});
const upload = (role) => {
  render(<Upload me={{ role }} />);
  fireEvent.click(screen.getByRole('button', { name: 'Upload' }));
};

afterEach(() => vi.unstubAllGlobals());

describe('usePdfUpload', () => {
  it('tells a clerk in plain words what is wrong and who can help', async () => {
    refuse(PDF_REFUSAL);
    upload('clerk');
    await waitFor(() => expect(screen.getByTestId('said')).not.toBeEmptyDOMElement());
    const said = screen.getByTestId('said').textContent;
    expect(said).toContain('The file does not say which language it is in. Some text or pictures are outside the tags');
    expect(said).toContain('Colour Contrast (WCAG 1.4.3).');
    expect(said).toContain('ask an administrator');
    expect(said).not.toMatch(/override_reason|1\.3\.2/);
  });

  it.each([['a PDF', PDF_REFUSAL], ['a Word file', WORD_REFUSAL]])('lets an administrator give a reason for %s', async (_kind, detail) => {
    const calls = refuse(detail);
    upload('admin');
    fireEvent.change(await screen.findByRole('textbox', { name: /Reason for publishing/ }), { target: { value: 'Needed tonight' } });
    fireEvent.click(screen.getByRole('button', { name: 'Publish anyway' }));
    await waitFor(() => expect(screen.getByTestId('said')).toHaveTextContent('Stored'));
    expect(calls[1].body.get('override_reason')).toBe('Needed tonight');
  });

  it('does not offer a reason for a file that can never be accepted', async () => {
    refuse('Old .doc files cannot be checked for accessibility. Save it as .docx.');
    upload('admin');
    await waitFor(() => expect(screen.getByTestId('said')).toHaveTextContent('Old .doc files'));
    expect(screen.queryByRole('dialog')).toBeNull();
  });
});
