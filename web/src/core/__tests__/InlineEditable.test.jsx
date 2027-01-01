import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { InlineEditable } from '../InlineEditable.jsx';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('InlineEditable', () => {
  it('names the open field after what it edits', () => {
    render(<InlineEditable value="12:30" title="Click to edit video timestamp for Budget" onSave={() => {}} />);
    fireEvent.click(screen.getByRole('button'));
    expect(screen.getByRole('textbox', { name: 'Video timestamp for Budget' })).toBeTruthy();
  });

  it('shows the typed words while they are saved, then announces "Saved"', async () => {
    let finish;
    const onSave = () => new Promise((resolve) => { finish = resolve; });
    render(<InlineEditable value="Paving" title="Click to edit title" onSave={onSave} />);
    fireEvent.click(screen.getByRole('button'));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Paving on Elm St' } });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter' });
    expect(screen.getByRole('button')).toHaveTextContent('Paving on Elm St');
    const spoken = document.getElementById('cd-announcer-polite');
    expect(spoken).not.toHaveTextContent('Saved');
    finish();
    await waitFor(() => expect(spoken).toHaveTextContent('Saved'));
    // This value never changes, so the typed words were only standing in.
    expect(screen.getByRole('button')).toHaveTextContent(/^Paving$/);
  });

  it('opens again with what was typed when it cannot be saved', async () => {
    const onSave = vi.fn().mockRejectedValueOnce(new Error('The server is busy')).mockResolvedValueOnce(undefined);
    render(<InlineEditable value="Paving" title="Click to edit title" onSave={onSave} />);
    fireEvent.click(screen.getByRole('button'));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Paving on Elm St' } });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter' });

    const field = await screen.findByRole('textbox');
    expect(field).toHaveValue('Paving on Elm St');
    expect(field).toBeInvalid();
    await waitFor(() => expect(field).toHaveFocus());
    fireEvent.keyDown(field, { key: 'Enter' });
    await waitFor(() => expect(screen.queryByRole('textbox')).toBeNull());
    expect(onSave).toHaveBeenLastCalledWith('Paving on Elm St', 'Paving');
  });

  it('leaves someone who has moved on to another field where they are', async () => {
    let refuse;
    const onSave = () => new Promise((_, reject) => { refuse = () => reject(new Error('No')); });
    render(
      <>
        <InlineEditable value="Paving" title="Click to edit title" onSave={onSave} />
        <input aria-label="Search" />
      </>,
    );
    fireEvent.click(screen.getByRole('button'));
    fireEvent.change(screen.getByRole('textbox', { name: 'Title' }), { target: { value: 'Paving on Elm St' } });
    fireEvent.blur(screen.getByRole('textbox', { name: 'Title' }));
    await new Promise((done) => { requestAnimationFrame(done); });
    screen.getByLabelText('Search').focus();
    refuse();
    expect(await screen.findByRole('textbox', { name: 'Title' })).toHaveValue('Paving on Elm St');
    expect(document.activeElement).toBe(screen.getByLabelText('Search'));
  });

  it('goes back to the saved text on Escape after a failed save', async () => {
    render(<InlineEditable value="Paving" title="Click to edit title" onSave={() => Promise.reject(new Error('No'))} />);
    fireEvent.click(screen.getByRole('button'));
    fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Oops' } });
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Enter' });
    fireEvent.keyDown(await screen.findByRole('textbox'), { key: 'Escape' });
    expect(screen.getByRole('button')).toHaveTextContent('Paving');
  });
});
