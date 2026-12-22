import React from 'react';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { InlineEditable } from '../InlineEditable.jsx';

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('InlineEditable', () => {
  it('names the open field after what it edits', () => {
    render(<InlineEditable value="12:30" title="Click to edit video timestamp for Budget" onSave={() => {}} />);
    fireEvent.click(screen.getByRole('button'));
    expect(screen.getByRole('textbox', { name: 'Video timestamp for Budget' })).toBeTruthy();
  });
});
