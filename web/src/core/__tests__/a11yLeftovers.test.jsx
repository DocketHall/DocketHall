import React from 'react';
import { readFileSync, readdirSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { InlineEditable } from '../InlineEditable.jsx';
import { StripePaymentsCard } from '../IntegrationsCards.jsx';

const sources = (dir) => readdirSync(dir).flatMap((name) => {
  const path = join(dir, name);
  if (statSync(path).isDirectory()) return name === '__tests__' ? [] : sources(path);
  return path.endsWith('.jsx') ? [path] : [];
});

const reply = (status, body) => ({ ok: status < 400, status, json: async () => body, headers: { get: () => null } });

afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe('InlineEditable names', () => {
  it('every use passes a title', () => {
    const missing = sources(join(__dirname, '../..')).flatMap((path) => (
      readFileSync(path, 'utf8').split('<InlineEditable').slice(1)
        .filter((block) => !/\btitle=/.test(block.split('/>')[0]))
        .map(() => path)
    ));
    expect(missing).toEqual([]);
  });

  it('names the open field after what it edits', () => {
    render(<InlineEditable value="12:30" title="Click to edit video timestamp for Budget" onSave={() => {}} />);
    fireEvent.click(screen.getByRole('button'));
    expect(screen.getByRole('textbox', { name: 'Video timestamp for Budget' })).toBeTruthy();
  });
});

describe('server errors stay on the form', () => {
  it('marks the Stripe field the server rejected', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url, opts = {}) => (opts.method === 'PUT'
      ? reply(422, { detail: [{ loc: ['body', 'secret_key'], msg: 'Key is not valid' }] })
      : reply(200, { has_secret_key: false }))));
    render(<StripePaymentsCard showToast={() => {}} />);
    const save = await screen.findByRole('button', { name: 'Save & Validate Stripe' });
    await waitFor(() => expect(save.getAttribute('aria-disabled')).toBeNull());
    fireEvent.click(save);
    expect((await screen.findByRole('alert')).textContent).toBe('Key is not valid');
    expect(screen.getByLabelText(/Stripe Secret Key/).getAttribute('aria-invalid')).toBe('true');
  });
});

describe('phone header', () => {
  it('keeps button text for assistive technology instead of removing it', () => {
    const css = readFileSync(join(__dirname, '../../../app.css'), 'utf8');
    expect(css).toMatch(/header \.hdr-label[^{]*\{[^}]*clip-path: inset\(50%\)/);
    expect(css).not.toMatch(/\.hdr-label[^{]*\{[^}]*display: none/);
  });
});
