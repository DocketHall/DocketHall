import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import CustomFieldsRenderer, { answersFromContact, computeImperviousChange, contactFromAnswers } from '../CustomFieldsRenderer.jsx';

describe('CustomFieldsRenderer', () => {
  it('computes impervious surface change cleanly', () => {
    expect(computeImperviousChange('1,000', '1,250')).toBe('250');
    expect(computeImperviousChange('10.5', '12.0')).toBe('1.5');
    expect(computeImperviousChange('', '100')).toBe('');
  });

  it('renders sections/fields and emits updated values unless readOnly', () => {
    const onChange = vi.fn();
    const fields = [
      { key: 'lot_size', label: 'Lot Size (sq ft)', type: 'text', section: 'Site Info' },
    ];

    const { rerender } = render(
      <CustomFieldsRenderer fields={fields} value={{ lot_size: '5000' }} onChange={onChange} />,
    );
    expect(screen.getByText('Site Info')).toBeInTheDocument();
    const input = screen.getByDisplayValue('5000');
    fireEvent.change(input, { target: { value: '6000' } });
    expect(onChange).toHaveBeenCalledWith({ lot_size: '6000' });

    onChange.mockReset();
    rerender(
      <CustomFieldsRenderer fields={fields} value={{ lot_size: '6000' }} onChange={onChange} readOnly />,
    );
    fireEvent.change(screen.getByDisplayValue('6000'), { target: { value: '7000' } });
    expect(onChange).not.toHaveBeenCalled();
  });
});

describe('field names and help text', () => {
  const form = {
    id: 1,
    title: 'House watch',
    form_kind: 'form',
    allow_anonymous: true,
    fields: [
      { key: 'away', label: 'Dates away', type: 'text', required: true },
      { key: 'pets', label: 'Pets at home', type: 'radio', options: ['Dog', 'None'], required: true, help_text: 'Pick one.' },
    ],
  };

  it('exposes required choices and help text', () => {
    render(<CustomFieldsRenderer fields={form.fields} value={{}} onChange={() => {}} />);
    const group = screen.getByRole('group', { name: /Pets at home.*\(required\)/ });
    expect(group).toHaveAccessibleDescription('Pick one.');
    expect(screen.getByRole('radio', { name: 'Dog' })).toBeRequired();
    expect(screen.getByRole('heading', { name: 'Form Details' })).toBeInTheDocument();
  });
});

describe('impervious surface table', () => {
  it('clears an automatic impervious change that no longer applies', () => {
    const onChange = vi.fn();
    const table = (row) => (
      <CustomFieldsRenderer fields={[{ key: 't', label: 'T', type: 'impervious_table', rows: ['Garage'] }]} value={{ t: { Garage: row } }} onChange={onChange} />
    );
    const { rerender } = render(table({ existing: '100', proposed: '150', change: '50' }));
    fireEvent.change(screen.getByLabelText('Garage proposed (sq ft)'), { target: { value: '' } });
    expect(onChange).toHaveBeenLastCalledWith({ t: { Garage: { existing: '100', proposed: '', change: '' } } });
    rerender(table({ existing: '', proposed: '', change: 'n/a' }));
    fireEvent.change(screen.getByLabelText('Garage existing (sq ft)'), { target: { value: '5' } });
    expect(onChange).toHaveBeenLastCalledWith({ t: { Garage: { existing: '5', proposed: '', change: 'n/a' } } });
  });
});

describe('questions about the sender', () => {
  const fields = [
    { key: 'who', label: 'Your name', type: 'name', required: true },
    { key: 'mail', label: 'Email', type: 'email' },
    { key: 'cell', label: 'Cell phone', type: 'phone' },
    { key: 'work', label: 'Work phone', type: 'phone' },
    { key: 'home', label: 'Address', type: 'address' },
    { key: 'why', label: 'Why', type: 'text' },
  ];

  it('tells the browser what each one asks for', () => {
    render(<CustomFieldsRenderer fields={fields} value={{}} onChange={() => {}} />);
    const attrs = (label) => {
      const el = screen.getByLabelText(new RegExp(`^${label}`));
      return [el.type, el.getAttribute('autocomplete'), el.maxLength];
    };
    expect(attrs('Your name')).toEqual(['text', 'name', 160]);
    expect(attrs('Email')).toEqual(['email', 'email', 254]);
    expect(attrs('Cell phone')).toEqual(['tel', 'tel', 60]);
    expect(attrs('Address')).toEqual(['text', 'street-address', 300]);
    expect(attrs('Why').slice(0, 2)).toEqual(['text', null]);
  });

  it('fills in only the first question of each kind', () => {
    const known = { name: 'Pat Doe', email: '', phone: '555-0100', address: '1 Oak St', organization: 'Acme' };
    expect(answersFromContact(fields, known)).toEqual({ who: 'Pat Doe', cell: '555-0100', home: '1 Oak St' });
    expect(contactFromAnswers(fields, { who: 'Pat', cell: '1', work: '2', why: 'x' }))
      .toEqual({ name: 'Pat', email: undefined, phone: '1', address: undefined });
  });
});

describe('a date held to another', () => {
  it('says so and sets the earliest day', () => {
    const fields = [{ key: 'from', label: 'Leaving', type: 'date' }, { key: 'to', label: 'Back', type: 'date', not_before: 'from' }];
    render(<CustomFieldsRenderer fields={fields} value={{ from: '2030-06-10' }} onChange={() => {}} />);
    expect(screen.getByLabelText('Back')).toHaveAttribute('min', '2030-06-10');
    expect(screen.getByLabelText('Back')).toHaveAccessibleDescription('Not before “Leaving”.');
    expect(screen.getByLabelText('Leaving')).not.toHaveAttribute('min');
  });
});
