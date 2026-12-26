/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { Suspense, lazy } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import ErrorBoundary, { PartMissing } from '../ErrorBoundary.jsx';
import { watchForUpdates } from '../siteUpdated.js';

/** An import() that fails the way it does in the built site, where Vite reports it first. */
function missingPart() {
  const error = new TypeError('Failed to fetch dynamically imported module: /assets/Page-old.js');
  const event = new Event('vite:preloadError', { cancelable: true });
  event.payload = error;
  window.dispatchEvent(event);
  return Promise.reject(error);
}

describe('a tab left open while the site is updated', () => {
  const reload = vi.fn();
  let stop;
  let script;

  beforeEach(() => {
    vi.spyOn(console, 'error').mockImplementation(() => {});
    sessionStorage.clear();
    reload.mockReset();
    script = document.createElement('script');
    script.type = 'module';
    script.setAttribute('src', '/assets/app-1.js');
    script.type = 'module';
    document.body.append(script);
    stop = watchForUpdates(reload);
  });
  afterEach(() => {
    stop();
    script.remove();
    vi.restoreAllMocks();
  });

  it('reloads once, and not again while the same build is still running', async () => {
    await missingPart().catch(() => {});
    expect(reload).toHaveBeenCalledTimes(1);
    await missingPart().catch(() => {});
    expect(reload).toHaveBeenCalledTimes(1);
    // A later update is another build.
    script.setAttribute('src', '/assets/app-2.js');
    await missingPart().catch(() => {});
    expect(reload).toHaveBeenCalledTimes(2);
  });

  it('does not reload while there are typed words that would be lost', async () => {
    const { unmount } = render(<><input aria-label="Find" type="search" /><input aria-label="Title" /></>);
    fireEvent.input(screen.getByLabelText('Title'), { target: { value: 'Half a sentence' } });
    await missingPart().catch(() => {});
    expect(reload).not.toHaveBeenCalled();
    // Once that form is gone there is nothing left to lose. A search box does not count.
    fireEvent.input(screen.getByLabelText('Title'), { target: { value: '' } });
    fireEvent.input(screen.getByLabelText('Find'), { target: { value: 'permit' } });
    await missingPart().catch(() => {});
    expect(reload).toHaveBeenCalledTimes(1);
    unmount();
  });

  it('says the site was updated in place of the page', async () => {
    const Page = lazy(missingPart);
    render(<ErrorBoundary><Suspense fallback="Loading"><Page /></Suspense></ErrorBoundary>);
    expect(await screen.findByRole('heading', { name: 'The site was updated' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Reload page' })).toBeInTheDocument();
    expect(screen.queryByText(/dynamically imported module/)).not.toBeInTheDocument();
  });

  it('keeps the rest of a form when only one part of it is missing', async () => {
    const Editor = lazy(missingPart);
    render(
      <ErrorBoundary>
        <input aria-label="Heading" defaultValue="Welcome" />
        <ErrorBoundary fallback={<PartMissing />}><Suspense fallback="Loading"><Editor /></Suspense></ErrorBoundary>
      </ErrorBoundary>,
    );
    expect(await screen.findByRole('alert')).toHaveTextContent('Copy anything you have not saved');
    expect(screen.getByLabelText('Heading')).toHaveValue('Welcome');
  });

  it('leaves any other error to the page', () => {
    const Broken = () => { throw new Error('That did not work'); };
    render(<ErrorBoundary><ErrorBoundary fallback={<PartMissing />}><Broken /></ErrorBoundary></ErrorBoundary>);
    expect(screen.getByRole('heading', { name: 'Something went wrong' })).toBeInTheDocument();
    expect(screen.getByText('That did not work')).toBeInTheDocument();
  });
});
