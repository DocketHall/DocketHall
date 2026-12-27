import { act, renderHook } from '@testing-library/react';
import { useState } from 'react';
import { beforeEach, describe, expect, it } from 'vitest';
import { fillBlanks, saveKnownContact, useLateContact } from '../contactPrefill.js';

const ANN = { email: 'ann@example.com', first_name: 'Ann', last_name: 'Roe' };

const show = (start, me = null) => renderHook(({ who }) => {
  const [form, setForm] = useState(start);
  useLateContact(who, ({ name, email }) => setForm((typed) => fillBlanks(typed, { name, email })));
  return [form, setForm];
}, { initialProps: { who: me } });

describe('a form shown before the server says who is signed in', () => {
  beforeEach(() => sessionStorage.clear());

  it('is filled in when the answer comes', () => {
    const { result, rerender } = show({ name: '', email: '' });
    expect(result.current[0]).toEqual({ name: '', email: '' });
    rerender({ who: ANN });
    expect(result.current[0]).toEqual({ name: 'Ann Roe', email: 'ann@example.com' });
  });

  it('keeps what was typed', () => {
    const { result, rerender } = show({ name: 'Sam', email: '' });
    rerender({ who: ANN });
    expect(result.current[0]).toEqual({ name: 'Sam', email: 'ann@example.com' });
  });

  it('is not filled again when only the page is drawn again', () => {
    const { result, rerender } = show({ name: '', email: '' }, ANN);
    act(() => result.current[1]({ name: '', email: '' }));
    rerender({ who: { ...ANN } });
    expect(result.current[0]).toEqual({ name: '', email: '' });
  });

  it('is left alone for a visitor who is not signed in', () => {
    saveKnownContact({ name: 'Sam', email: 'sam@example.com' });
    const { result } = show({ name: '', email: '' });
    expect(result.current[0]).toEqual({ name: '', email: '' });
  });
});
