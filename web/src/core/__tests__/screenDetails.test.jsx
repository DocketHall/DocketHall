import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { readStylesheet } from '../../test/sourceFiles.js';
import { PublicFooter } from '../PublicChrome.jsx';
import AuthModal from '../../public/AuthModal.jsx';
import AccountHeader from '../myAccount/AccountHeader.jsx';
import TransparencySummary from '../../public/transparency/TransparencySummary.jsx';

afterEach(() => { vi.unstubAllGlobals(); document.querySelectorAll('style[data-test]').forEach((s) => s.remove()); });

const withStylesheet = () => {
  const style = document.createElement('style');
  style.dataset.test = '';
  style.textContent = readStylesheet();
  document.head.append(style);
};

const signInBox = async (sso = false) => {
  vi.stubGlobal('fetch', vi.fn(async () => ({ ok: true, status: 200, json: async () => ({ o365_enabled: sso }) })));
  render(<AuthModal open nextUrl="/app" reason="" onClose={() => {}} />);
};

describe('the sign-in box', () => {
  it('keeps a space between Cancel and Sign In', async () => {
    withStylesheet();
    await signInBox();
    const row = screen.getByRole('button', { name: 'Cancel' }).parentElement;
    expect(getComputedStyle(row).display).toBe('flex');
  });

  it('offers Microsoft sign-in after the form most people use', async () => {
    await signInBox(true);
    const microsoft = await screen.findByRole('link', { name: 'Sign in with Microsoft' });
    const submit = screen.getByRole('button', { name: 'Sign In' });
    expect(submit.compareDocumentPosition(microsoft) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});

it('makes a box that cannot be typed in look different', () => {
  withStylesheet();
  render(<><input aria-label="fixed" readOnly /><input aria-label="open" /></>);
  const shade = (name) => getComputedStyle(screen.getByLabelText(name)).background;
  expect(shade('fixed')).not.toBe(shade('open'));
});

it.each([[false, 'Portal Sign In'], [true, 'My Portal']])('names the footer link for someone signed in: %s', (signedIn, name) => {
  render(<PublicFooter branding={{}} signedIn={signedIn} />);
  expect(screen.getByRole('link', { name })).toHaveAttribute('href', '/app');
});

const account = (user, displayName) => render(
  <AccountHeader user={user} displayName={displayName} parts={[]} loading={false} load={() => {}} sendingVerify={false} handleRequestVerification={() => {}} />,
);

it.each([
  ['pat@example.com', 'Pat Lee'],
  ['pat@example.com', ''],
])('shows the email address once to someone who signs in with it', (username, displayName) => {
  const { container } = account({ username, email: 'pat@example.com', email_verified: true, role: 'applicant' }, displayName);
  expect(container.textContent.split('pat@example.com')).toHaveLength(2);
  fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
});

it('still shows a username that is not the email address', () => {
  const { container } = account({ username: 'plee', email: 'pat@example.com', email_verified: true, role: 'applicant' }, 'Pat Lee');
  expect(container.textContent).toContain('(plee)');
  expect(container.textContent).toContain('pat@example.com');
});

it('says the performance figures are not for one year only', () => {
  render(<TransparencySummary summary={{}} foia={{}} />);
  expect(screen.getByText(/cover every\s+record on file; counts on the home page cover this year only/)).toBeInTheDocument();
});
