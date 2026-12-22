/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import CreatePanel from '../CreatePanel.jsx';
import { watchUnsavedChanges } from '../unsavedChanges.js';

let stop;

beforeEach(() => { stop = watchUnsavedChanges(); });

afterEach(() => stop());

describe('CreatePanel', () => {
  it('starts closed, keeps typed text, and closes when a row is added', () => {
    const panel = (n) => <CreatePanel label="+ Add Page" savedCount={n}><input aria-label="Page title" /></CreatePanel>;
    const { rerender } = render(panel(2));
    expect(screen.getByLabelText('Page title')).not.toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: '+ Add Page' }));
    expect(screen.getByLabelText('Page title')).toHaveFocus();
    fireEvent.change(screen.getByLabelText('Page title'), { target: { value: 'Trash days' } });
    fireEvent.click(screen.getByRole('button', { name: 'Close Form' }));
    fireEvent.click(screen.getByRole('button', { name: '+ Add Page' }));
    expect(screen.getByLabelText('Page title')).toHaveValue('Trash days');
    rerender(panel(3));
    expect(screen.getByLabelText('Page title')).not.toBeVisible();
  });
});
