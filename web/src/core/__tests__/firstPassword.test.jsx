/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { jsonResponse } from '../../test/fetch.js';
import CoreShell from '../CoreShell.jsx';

let changed;
let sent;

beforeEach(() => {
  changed = false;
  sent = [];
  history.replaceState(null, '', '/app');
  vi.stubGlobal('fetch', vi.fn(async (path, opts) => {
    const p = String(path);
    if (p === '/api/me') {
      return jsonResponse({ id: 1, username: 'admin', role: 'admin', permissions: ['*'], must_change_password: !changed });
    }
    if (p === '/api/change-password') {
      changed = true;
      sent.push(JSON.parse(opts.body));
      return jsonResponse({ ok: true });
    }
    if (p === '/api/branding') return jsonResponse({ city_title: 'Testville' });
    if (!changed) return jsonResponse({ detail: 'Choose your own password before you continue.' }, 403);
    if (p === '/api/modules') return jsonResponse({ modules: [], permissions_catalog: [] });
    return jsonResponse({});
  }));
});

it('shows only the password form until a first password is replaced, then the workspace', async () => {
  render(<CoreShell />);
  const dialog = await screen.findByRole('dialog', { name: 'Choose Your Own Password' });
  expect(screen.queryByRole('banner')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Close dialog' })).toBeNull();
  fireEvent.keyDown(dialog, { key: 'Escape' });
  expect(screen.getByRole('button', { name: 'Sign Out' })).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText(/^Current password/), { target: { value: 'first' } });
  fireEvent.change(screen.getByLabelText(/^New password/), { target: { value: 'Another-Long-Secret-7' } });
  fireEvent.change(screen.getByLabelText(/^Confirm new password/), { target: { value: 'Another-Long-Secret-7' } });
  fireEvent.click(screen.getByRole('button', { name: 'Update Password' }));

  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(await screen.findByRole('banner')).toBeInTheDocument();
  expect(sent).toEqual([{ current_password: 'first', new_password: 'Another-Long-Secret-7' }]);
});
