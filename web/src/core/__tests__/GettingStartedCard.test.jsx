import React from 'react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import GettingStartedCard from '../GettingStartedCard.jsx';

describe('GettingStartedCard Setup Wizard visibility', () => {
  it('hides Setup Wizard button for citizen (applicant) accounts', () => {
    render(<GettingStartedCard section="my-account" onNavigate={vi.fn()} />);
    expect(screen.getByText(/Getting Started with My Account/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Setup Wizard/i })).not.toBeInTheDocument();
  });

  it('shows Setup Wizard to admins until setup is done, then only on General & Branding', () => {
    const wizard = () => screen.queryByRole('button', { name: /Setup Wizard/i });
    const card = (section, setupDone) => <GettingStartedCard section={section} onNavigate={vi.fn()} isAdmin setupDone={setupDone} />;
    const { rerender } = render(card('permits-review', false));
    expect(wizard()).toBeInTheDocument();
    rerender(card('my-account', false));
    expect(wizard()).toBeNull();
    rerender(card('permits-review', true));
    expect(wizard()).toBeNull();
    rerender(card('preferences-general', true));
    expect(wizard()).toBeInTheDocument();
  });
});

it.each(['permits-apply', 'my-permits'])('explains %s only to those who may apply', (section) => {
  const { container, rerender } = render(<GettingStartedCard section={section} me={{ permissions: ['permits.manage'] }} />);
  expect(container).toBeEmptyDOMElement();
  rerender(<GettingStartedCard section={section} me={{ permissions: ['permits.submit'] }} />);
  expect(container).not.toBeEmptyDOMElement();
});
