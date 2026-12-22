import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import FormError from '../FormError.jsx';
import { ApiError } from '../api.js';

describe('FormError', () => {
  it('marks and focuses the field the server named', async () => {
    function Form() {
      const [error, setError] = useState(null);
      return (
        <form onSubmit={(e) => {
          e.preventDefault();
          setError(new ApiError('Email is not valid', 422, [{ loc: ['body', 'email'], msg: 'bad' }]));
        }}
        >
          <FormError error={error} fields={{ email: 'f-email' }} />
          <label htmlFor="f-email">Email</label>
          <input id="f-email" />
          <button type="submit">Save</button>
        </form>
      );
    }
    render(<Form />);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    const input = screen.getByRole('textbox');
    await waitFor(() => expect(input).toHaveAttribute('aria-invalid', 'true'));
    expect(document.activeElement).toBe(input);
    expect(within(input.closest('form')).getByRole('alert')).toHaveTextContent('Email is not valid');
  });
});
