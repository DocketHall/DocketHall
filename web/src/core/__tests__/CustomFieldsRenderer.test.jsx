import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import CustomFieldsRenderer, { computeImperviousChange } from '../CustomFieldsRenderer.jsx';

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
