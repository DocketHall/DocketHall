import { fireEvent, screen, waitFor } from '@testing-library/react';

/**
 * The control for a row action: the row's button or link, or else its entry in a row menu,
 * which is opened and left open.
 */
export function rowAction(name) {
  const shown = screen.queryByRole('button', { name }) || screen.queryByRole('menuitem', { name });
  if (shown) return shown;
  const link = screen.queryByRole('link', { name });
  if (link) return link;
  for (const opener of screen.queryAllByRole('button', { name: /^More actions/ })) {
    fireEvent.click(opener);
    const item = screen.queryByRole('menuitem', { name });
    if (item) return item;
    fireEvent.click(opener);
  }
  throw new Error(`No row action named ${name}`);
}

export const findRowAction = (name) => waitFor(() => rowAction(name));
