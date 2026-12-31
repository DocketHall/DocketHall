import { act, screen, waitFor } from '@testing-library/react';
import { expect, it } from 'vitest';

export const goTo = (url) => window.history.replaceState(null, '', url);
export const addressNow = () => `${window.location.pathname}${window.location.search}`;
/** What Back or Forward does: the address changes, and then the page is told. */
export const backTo = (url) => act(() => {
  goTo(url);
  window.dispatchEvent(new PopStateEvent('popstate'));
});

/**
 * The tests for a form with an address (`core/useEditAddress.js`): a reload opens it, Back closes
 * it, and the address of a row that is gone opens nothing.
 *
 * @param base The address of the screen
 * @param edit What names the row, such as `album-1`
 * @param show Renders the screen
 * @param press Clicks what opens the form. May wait for it.
 * @param form The label of a field that is only in the form, or a function that finds the form
 */
export function itHasAnAddress({ base, edit, show, press, form }) {
  const joined = `${base}${base.includes('?') ? '&' : '?'}edit=`;
  const field = () => (typeof form === 'function' ? form() : screen.queryByLabelText(form));

  it(`opens the form of ${edit} again after a reload`, async () => {
    goTo(`${joined}${edit}`);
    await show();
    await waitFor(() => expect(field()).toBeInTheDocument());
    expect(addressNow()).toBe(`${joined}${edit}`);
  });

  it(`gives the form of ${edit} an address, and closes it on Back`, async () => {
    goTo(base);
    await show();
    await press();
    await waitFor(() => expect(field()).toBeInTheDocument());
    expect(addressNow()).toBe(`${joined}${edit}`);
    backTo(base);
    await waitFor(() => expect(field()).toBeNull());
    expect(addressNow()).toBe(base);
  });

  it(`opens nothing for a missing ${edit.split('-')[0]}`, async () => {
    const gone = `${joined}${edit.split('-')[0]}-999`;
    goTo(gone);
    await show();
    await act(async () => { await new Promise((resolve) => { setTimeout(resolve, 0); }); });
    expect(field()).toBeNull();
    expect(addressNow()).toBe(gone);
  });
}
