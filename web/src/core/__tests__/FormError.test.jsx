import React, { useLayoutEffect, useRef, useState } from 'react';
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import FormError from '../FormError.jsx';
import { ApiError, formatApiError } from '../api.js';
import { pushUrl } from '../router.js';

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
    await waitFor(() => expect(document.activeElement).toBe(input));
    expect(within(input.closest('form')).getByRole('alert')).toHaveTextContent('Email is not valid');
  });

  it('leaves the focus with somebody who has already moved on', async () => {
    const { rerender } = render(<form><FormError error={null} /><input aria-label="Email" name="email" /><input aria-label="Phone" /></form>);
    rerender(<form><FormError error={new ApiError('Email is not valid', 400, [{ loc: ['body', 'email'], msg: 'not valid' }])} /><input aria-label="Email" name="email" /><input aria-label="Phone" /></form>);
    screen.getByLabelText('Phone').focus();
    await new Promise((resolve) => { setTimeout(resolve, 200); });
    expect(document.activeElement).toBe(screen.getByLabelText('Phone'));
  });

  it('gives each blamed field its own line, in plain words, as that field\'s description', async () => {
    const detail = [
      { loc: ['body', 'reporter_email'], msg: 'Value error, Please enter a valid email address' },
      { loc: ['body', 'longitude'], msg: 'Input should be less than or equal to 180' },
      { loc: ['body', 'nowhere'], msg: 'Field required' },
    ];
    function Form() {
      const [error, setError] = useState(null);
      return (
        <form onSubmit={(e) => { e.preventDefault(); setError(new ApiError(formatApiError({ detail }), 422, detail)); }}>
          <FormError error={error} fields={{ reporter_email: 'f-email' }} />
          <label htmlFor="f-email">Email (optional)</label>
          <input id="f-email" />
          <label>Longitude *<input name="longitude" aria-describedby="hint" /></label>
          <span id="hint">Decimal degrees</span>
          <button type="submit">Save</button>
        </form>
      );
    }
    render(<Form />);
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    const email = screen.getByLabelText('Email (optional)');
    const longitude = screen.getByLabelText(/Longitude/);
    await waitFor(() => expect(longitude).toHaveAttribute('aria-invalid', 'true'));
    await waitFor(() => expect(document.activeElement).toBe(email));
    const lines = within(screen.getByRole('alert')).getAllByRole('listitem').map((li) => li.textContent);
    expect(lines).toEqual([
      'Email: Please enter a valid email address',
      'Longitude: Must be 180 or less',
      'Nowhere: This is required',
    ]);
    expect(screen.getByRole('alert')).toHaveTextContent('Please fix 3 things:');
    expect(email).toHaveAccessibleDescription('Email: Please enter a valid email address');
    expect(longitude).toHaveAccessibleDescription('Decimal degrees Longitude: Must be 180 or less');
  });

  it('marks the second field of a pair and describes it by the one message', async () => {
    const detail = [
      { loc: ['body', 'email'], msg: 'Enter an email address or a phone number', type: 'value_error' },
      { loc: ['body', 'phone'], msg: '', type: 'value_error' },
    ];
    render(
      <form>
        <FormError error={new ApiError('Enter an email address or a phone number', 400, detail)} />
        <label>Email<input name="email" /></label>
        <label>Phone<input name="phone" /></label>
      </form>,
    );
    const phone = screen.getByLabelText('Phone');
    await waitFor(() => expect(phone).toHaveAttribute('aria-invalid', 'true'));
    expect(within(screen.getByRole('alert')).getAllByRole('listitem')).toHaveLength(1);
    expect(phone).toHaveAccessibleDescription('Email: Enter an email address or a phone number');
  });

  it('marks a field that is itself called body, as the text of a message is', async () => {
    const detail = [{ loc: ['body', 'body'], msg: 'String should have at least 1 character', type: 'string_too_short' }];
    render(
      <form>
        <FormError error={new ApiError(formatApiError({ detail }), 422, detail)} />
        <label>Message<textarea name="body" /></label>
      </form>,
    );
    await waitFor(() => expect(screen.getByLabelText('Message')).toHaveAttribute('aria-invalid', 'true'));
    expect(screen.getByRole('alert')).toHaveTextContent('Message: This is required');
  });

  it('shows an error that names no field as one message', () => {
    render(<form><FormError error={new ApiError('The server is busy', 503, 'The server is busy')} /></form>);
    expect(screen.getByRole('alert')).toHaveTextContent('The server is busy');
    expect(screen.queryByRole('list')).toBeNull();
  });

  it('marks the field by the time the message is on screen', () => {
    const seen = [];
    function Form() {
      const form = useRef(null);
      useLayoutEffect(() => { seen.push(form.current.querySelector('input').getAttribute('aria-invalid')); });
      return (
        <form ref={form}>
          <FormError error={new ApiError('No', 422, [{ loc: ['body', 'email'], msg: 'Not valid' }])} />
          <label>Email<input name="email" /></label>
        </form>
      );
    }
    render(<Form />);
    expect(seen[0]).toBe('true');
  });

  describe('goes once it is out of date', () => {
    const blame = (...names) => new ApiError('Check these', 422, names.map((n) => ({ loc: ['body', n], msg: 'not valid' })));
    const show = (error) => {
      const view = (e) => <form onSubmit={(ev) => ev.preventDefault()}><FormError error={e} /><input aria-label="Email" name="email" /><input aria-label="Phone" name="phone" /></form>;
      const { rerender } = render(view(error));
      return (next) => rerender(view(next));
    };
    const change = (label) => fireEvent.input(screen.getByLabelText(label), { target: { value: 'new' } });

    it('when the last blamed field was changed', () => {
      show(blame('email', 'phone'));
      change('Email');
      expect(screen.getByRole('alert')).toBeInTheDocument();
      expect(screen.getByLabelText('Email')).not.toHaveAttribute('aria-invalid');
      expect(screen.getByLabelText('Phone')).toHaveAttribute('aria-invalid', 'true');
      change('Phone');
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      expect(screen.getByLabelText('Phone')).not.toHaveAttribute('aria-invalid');
    });

    it('not when another field was changed', () => {
      show(blame('email'));
      change('Phone');
      expect(screen.getByRole('alert')).toBeInTheDocument();
    });

    it.each([
      ['any field, when none is blamed', () => change('Phone')],
      ['a new attempt', () => fireEvent.submit(screen.getByLabelText('Email').closest('form'))],
      ['another tab', () => act(() => pushUrl('/app/users/add'))],
      ['the Back button', () => act(() => { window.dispatchEvent(new Event('popstate')); })],
    ])('after %s', (_, act_) => {
      show(new Error('That did not work'));
      act_();
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      window.history.replaceState(null, '', '/');
    });

    it('and shows the same words again when they are the next answer', () => {
      const answer = show('Down');
      fireEvent.submit(screen.getByLabelText('Email').closest('form'));
      expect(screen.getByRole('alert')).toHaveTextContent('Down');
      act(() => pushUrl('/app/users/add'));
      expect(screen.queryByRole('alert')).not.toBeInTheDocument();
      fireEvent.submit(screen.getByLabelText('Email').closest('form'));
      expect(screen.getByRole('alert')).toHaveTextContent('Down');
      act(() => pushUrl('/app/users'));
      answer('');
      answer('Down');
      expect(screen.getByRole('alert')).toHaveTextContent('Down');
      window.history.replaceState(null, '', '/');
    });
  });
});
