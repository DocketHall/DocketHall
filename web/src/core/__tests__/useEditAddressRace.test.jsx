import { afterEach, beforeEach, expect, it } from 'vitest';
import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { waitFor } from '@testing-library/react';
import { goTo } from '../../test/editAddress.js';
import { useEditAddress } from '../useEditAddress.js';

const ROWS = [{ id: 1 }];

function Screen() {
  const [editing, setEditing] = useState(null);
  useEditAddress('album', { rows: ROWS, editingId: editing, open: (row) => setEditing(row.id), close: () => setEditing(null) });
  return editing ? <h2>Edit Album</h2> : <p>Albums</p>;
}

let root;
let router;
beforeEach(() => { globalThis.IS_REACT_ACT_ENVIRONMENT = false; }); // act() would run every effect before Back
afterEach(() => { root.unmount(); router.dispose(); globalThis.IS_REACT_ACT_ENVIRONMENT = true; goTo('/'); });

it('closes a form on a Back that comes as soon as the form is on the screen', async () => {
  goTo('/app/gallery-manage?edit=album-1');
  const box = document.createElement('div');
  const wentBack = new Promise((resolve) => {
    new MutationObserver((_, observer) => {
      if (!box.querySelector('h2')) return;
      observer.disconnect();
      goTo('/app/gallery-manage');
      window.dispatchEvent(new PopStateEvent('popstate'));
      resolve();
    }).observe(box, { childList: true, subtree: true });
  });
  root = createRoot(box);
  router = createBrowserRouter([{ path: '*', element: <Screen /> }]);
  root.render(<RouterProvider router={router} useTransitions={false} />);
  await wentBack;
  await waitFor(() => expect(box).toHaveTextContent('Albums'));
  expect(location.search).toBe('');
});
