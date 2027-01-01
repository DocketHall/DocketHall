/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AccountMenu from '../AccountMenu.jsx';
import HelpFeedback from '../HelpFeedback.jsx';
import LiveStatus from '../LiveStatus.jsx';
import LoadError from '../LoadError.jsx';
import { LoadMore } from '../LoadMore.jsx';
import ModalDialog from '../ModalDialog.jsx';
import ModalHeader from '../ModalHeader.jsx';
import Pagination, { usePagination } from '../Pagination.jsx';
import RowActions from '../RowActions.jsx';
import { rowAction } from '../../test/rowMenu.js';

const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const spoken = () => document.getElementById('cd-announcer-polite');

describe('where a dialog starts', () => {
  beforeEach(() => {
    // jsdom does no layout, so it reports every element as hidden.
    vi.spyOn(HTMLElement.prototype, 'offsetParent', 'get').mockReturnValue(document.body);
  });
  afterEach(() => vi.restoreAllMocks());

  const show = (body) => render(
    <ModalDialog ariaLabelledBy="t" onClose={() => {}}><ModalHeader id="t" onClose={() => {}}>Edit</ModalHeader>{body}</ModalDialog>,
  );

  it('is its first field', () => {
    show(<><button type="button">Help</button><label>Name <input /></label></>);
    expect(screen.getByLabelText('Name')).toHaveFocus();
  });

  it('is its first other control when it has no field', () => {
    show(<button type="button">Print</button>);
    expect(screen.getByRole('button', { name: 'Print' })).toHaveFocus();
  });

  it('is the close button only when there is nothing else', () => {
    show(<p>All done.</p>);
    expect(screen.getByRole('button', { name: 'Close dialog' })).toHaveFocus();
  });
});

describe('a control that removes itself', () => {
  it('moves from Load more to the words that say the list is complete', async () => {
    function List() {
      const [list, setList] = useState({ items: [1, 2], hasMore: true, loading: false });
      return <LoadMore noun="notices" list={{ ...list, loadMore: () => setList({ items: [1, 2, 3], hasMore: false, loading: false }) }} />;
    }
    render(<List />);
    const button = screen.getByRole('button', { name: 'Load more notices' });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByText('All 3 notices are loaded.')).toHaveFocus());
  });

  it('moves from Try again to the heading above', async () => {
    function Page() {
      const [error, setError] = useState('Could not load.');
      return <section><h2>Bills</h2>{error && <LoadError message={error} onRetry={() => setError('')} />}</section>;
    }
    render(<Page />);
    const button = screen.getByRole('button', { name: 'Try Again' });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Bills' })).toHaveFocus());
  });

  it('says once what could not be loaded', () => {
    const { rerender } = render(<LoadError what="Programs" message="Too many requests." />);
    expect(screen.getByRole('alert')).toHaveTextContent('Programs could not be loaded: Too many requests.');
    rerender(<LoadError what="Programs" message="Programs could not be loaded." busy>Your list may be old.</LoadError>);
    expect(screen.getByRole('alert')).toHaveTextContent(/^Programs could not be loaded\. Your list may be old\./);
    expect(screen.getByRole('button', { name: 'Try Again' })).toHaveAttribute('aria-disabled', 'true');
    rerender(<LoadError what="Programs" />);
    expect(screen.getByRole('alert')).toHaveTextContent(/^Programs could not be loaded\./);
  });

  it('moves from the help answer to the thanks', () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({}));
    render(<HelpFeedback slug="intro" />);
    press('Yes');
    expect(screen.getByText('Thank you for telling us.')).toHaveFocus();
    vi.unstubAllGlobals();
  });

  it('gives the account menu button focus before opening the password dialog, and Sign In after signing out', () => {
    function Header() {
      const [me, setMe] = useState({ username: 'pat', role: 'applicant' });
      const [focused, setFocused] = useState('');
      return (
        <>
          <AccountMenu me={me} onSignIn={() => {}} onSignOut={() => setMe(null)} onChangePassword={() => setFocused(document.activeElement.className)} />
          <output>{focused}</output>
        </>
      );
    }
    render(<Header />);
    press(/Account menu/);
    press('Change Password');
    expect(screen.getByText('account-menu-btn')).toBeInTheDocument();
    press(/Account menu/);
    press('Sign Out');
    expect(screen.getByRole('button', { name: 'Sign In' })).toHaveFocus();
  });
});

describe('row actions', () => {
  function Rows({ extra = true }) {
    const [rows, setRows] = useState(['Oak', 'Elm', 'Ash']);
    return (
      <section>
        <h2>Trees</h2>
        <table>
          <tbody>
            {rows.map((name) => (
              <tr key={name}>
                <td>
                  <RowActions label={`More actions for ${name}`}>
                    <button type="button" aria-label={`Edit ${name}`}>Edit</button>
                    {extra && <button type="button" aria-label={`Copy ${name}`}>Copy</button>}
                    <button type="button" aria-label={`Delete ${name}`} onClick={() => setRows((all) => all.filter((n) => n !== name))}>Delete</button>
                  </RowActions>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    );
  }

  it('shows a second action as a button instead of a menu of one', () => {
    render(<Rows extra={false} />);
    expect(screen.queryByRole('button', { name: /More actions/ })).toBeNull();
    expect(screen.getByRole('button', { name: 'Delete Oak' })).toBeInTheDocument();
  });

  it.each([
    ['menu', true, 'More actions for Elm', 'More actions for Oak'],
    ['button', false, 'Delete Elm', 'Delete Oak'],
  ])('moves to the next row, then the previous one, then the heading after a delete from a %s', async (_, extra, next, previous) => {
    render(<Rows extra={extra} />);
    const remove = (name) => {
      const control = rowAction(`Delete ${name}`);
      act(() => control.focus());
      fireEvent.click(control);
    };
    remove('Ash');
    await waitFor(() => expect(screen.getByRole('button', { name: next })).toHaveFocus());
    remove('Elm');
    await waitFor(() => expect(screen.getByRole('button', { name: previous })).toHaveFocus());
    remove('Oak');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Trees' })).toHaveFocus());
  });

  it.each([['menu', true, 'More actions for Oak'], ['button', false, 'Delete Oak']])(
    'still finds the row left when two are deleted from a %s in quick succession', async (_, extra, left) => {
      const frames = [];
      const frame = vi.spyOn(window, 'requestAnimationFrame').mockImplementation((draw) => frames.push(draw));
      try {
        render(<Rows extra={extra} />);
        const remove = (name) => {
          const control = rowAction(`Delete ${name}`);
          act(() => control.focus());
          fireEvent.click(control);
        };
        remove('Ash');
        await waitFor(() => expect(document.activeElement).toHaveAccessibleName(/Elm/));
        // The second look for the first row comes just as the next one goes.
        frames.splice(0).forEach((draw) => draw(0));
        remove('Elm');
        await act(async () => { await new Promise((resolve) => { setTimeout(resolve, 20); }); });
        await waitFor(() => expect(screen.getByRole('button', { name: left })).toHaveFocus());
      } finally {
        frame.mockRestore();
      }
    },
  );
});

describe('page changes', () => {
  function Pages({ rest = [] }) {
    const [items, setItems] = useState(Array.from({ length: 20 }, (_, i) => i + 1));
    const [hasMore, setHasMore] = useState(rest.length > 0);
    const pg = usePagination(items, 10);
    return (
      <>
        <ul>{pg.pageItems.map((n) => <li key={n}>Row {n}</li>)}</ul>
        <Pagination
          {...pg}
          onPageChange={pg.setPage}
          more={{ hasMore, loading: false, loadMore: () => { setItems((all) => [...all, ...rest]); setHasMore(false); } }}
        />
      </>
    );
  }

  it('are announced', async () => {
    render(<Pages />);
    press(/Next/);
    await waitFor(() => expect(spoken()).toHaveTextContent('Page 2 of 2'));
    expect(screen.getByRole('button', { name: /Next/ })).toHaveAttribute('aria-disabled', 'true');
  });

  it('go on past what the server sent first', async () => {
    render(<Pages rest={[21, 22]} />);
    expect(screen.getByText('Page 1 of 2+')).toBeInTheDocument();
    press(/Next/);
    press(/Next/);
    expect(await screen.findByText('Row 21')).toBeInTheDocument();
    expect(screen.getByText('Page 3 of 3')).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Page 3 of 3'));
  });
});

describe('LiveStatus', () => {
  it('puts its text into a region that is already on the page', async () => {
    const regions = [];
    const watch = new MutationObserver((changes) => {
      for (const { target, addedNodes } of changes) if (addedNodes.length && target.getAttribute?.('role') === 'status') regions.push(target.textContent);
    });
    watch.observe(document.body, { childList: true, subtree: true });
    render(<LiveStatus className="ok-msg">Saved</LiveStatus>);
    await waitFor(() => expect(regions).toEqual(['Saved']));
    watch.disconnect();
  });
});
