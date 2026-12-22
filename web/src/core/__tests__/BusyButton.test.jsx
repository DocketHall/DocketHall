import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import BusyButton from '../BusyButton.jsx';

describe('BusyButton', () => {
  it('ignores presses while busy without dropping focus', () => {
    const onClick = vi.fn();
    render(<BusyButton busy onClick={onClick}>Refresh</BusyButton>);
    const button = screen.getByRole('button', { name: 'Refresh' });
    button.focus();
    fireEvent.click(button);
    expect(onClick).not.toHaveBeenCalled();
    expect(button).not.toBeDisabled();
    expect(button).toHaveAttribute('aria-disabled', 'true');
    expect(document.activeElement).toBe(button);
  });
});
