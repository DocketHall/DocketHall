import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FieldInspectorPage from '../FieldInspectorPage.jsx';
import CitationsContestsTab from '../../citations/CitationsContestsTab.jsx';
import { useKeepFocus } from '../../records/shared/useKeepFocus.js';

const mockApi = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  todayIso: () => '2026-11-21',
  formatDate: (v) => v,
  formatDateOnly: (v) => v,
}));

vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

const inspection = {
  id: 101, permit_id: 55, permit_number: 'PRM-55', property_address: '123 Maple St',
  inspection_type: 'Framing', scheduled_date: '2026-11-21', result: 'scheduled',
};

describe('staff accessibility', () => {
  beforeEach(() => {
    localStorage.clear();
    mockApi.mockReset();
    // jsdom has no canvas.
    HTMLCanvasElement.prototype.getContext = () => new Proxy({}, { get: () => () => {}, set: () => true });
    HTMLCanvasElement.prototype.toDataURL = () => 'data:image/png;base64,AA==';
  });

  it('focuses the inspection heading, names the signature state, and returns focus', async () => {
    mockApi.mockImplementation(async (path) => (path.includes('inspections/queue') ? [inspection] : []));
    render(<FieldInspectorPage />);

    const open = await screen.findByRole('button', { name: 'Inspect Framing for 123 Maple St' });
    open.focus();
    fireEvent.click(open);
    expect(screen.getByRole('heading', { name: 'Framing' })).toHaveFocus();

    expect(screen.getByRole('img', { name: 'Signature: empty' })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Type full name to sign'), { target: { value: 'Sam Lee' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply Typed Signature' }));
    expect(screen.getByRole('img', { name: 'Signature: signed as Sam Lee' })).toBeInTheDocument();
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('signed as Sam Lee'));

    fireEvent.click(screen.getByRole('button', { name: /Back to Queue/ }));
    expect(screen.getByRole('button', { name: 'Inspect Framing for 123 Maple St' })).toHaveFocus();
  });

  it('keeps a failed hearing decision on the form and marks the field', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method === 'PATCH') {
        throw Object.assign(new Error('Fine must be positive'), {
          detail: [{ loc: ['body', 'amount_due'], msg: 'Fine must be positive' }],
        });
      }
      return [{ id: 1, reference_number: 'CIT-1', payer_name: 'Ann', amount_due: '50.00', dispute_status: 'contested' }];
    });
    render(<CitationsContestsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Review / Resolve citation CIT-1' }));
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Fine must be positive');
    const amount = screen.getByLabelText('Adjusted Fine Amount ($)');
    expect(amount).toHaveAttribute('aria-invalid', 'true');
    expect(amount).toHaveFocus();
  });

  it('moves focus to the section heading when the focused row is removed', async () => {
    function List() {
      const ref = useKeepFocus();
      const [rows, setRows] = useState(['one']);
      return (
        <section ref={ref}>
          <h2>Rows</h2>
          <ul>{rows.map((r) => <li key={r}><button type="button" onClick={() => setRows([])}>Delete {r}</button></li>)}</ul>
        </section>
      );
    }
    render(<List />);
    const button = screen.getByRole('button', { name: 'Delete one' });
    button.focus();
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Rows' })).toHaveFocus());
  });
});
