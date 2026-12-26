import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../test/fetch.js';
import { usePdfUpload } from '../usePdfUpload.js';

const REFUSAL = 'This file was not accepted, because it did not pass the accessibility checks and some residents may not be able to read it. No title is set.';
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
  it.each(['clerk', 'council_member'])('shows a %s the refusal as the server words it, and asks for no reason', async (role) => {
    refuse(REFUSAL);
    upload(role);
    await waitFor(() => expect(screen.getByTestId('said')).not.toBeEmptyDOMElement());
    expect(screen.getByTestId('said').textContent).toBe(REFUSAL);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('lets an administrator give a reason', async () => {
    const calls = refuse(REFUSAL);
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
