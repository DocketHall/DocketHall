import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FieldInspectorPage from '../FieldInspectorPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)),
  todayIso: () => '2026-11-21',
}));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

describe('inspection queue', () => {
  beforeEach(() => {
    localStorage.clear();
    mockApi.mockReset();
  });

  it('caches fetched inspections and renders offline queue status cleanly', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path.includes('/permits/inspections/queue')) {
        return [
          {
            id: 101,
            permit_id: 55,
            permit_number: 'PRM-2026-0055',
            property_address: '123 Maple St',
            inspection_type: 'Framing',
            scheduled_date: '2026-11-21',
            result: 'scheduled',
          },
        ];
      }
      if (path.includes('/permits/parcels/map')) {
        return [];
      }
      return [];
    });

    render(<FieldInspectorPage />);

    await waitFor(() => {
      expect(screen.getByText(/Framing — 123 Maple St/i)).toBeInTheDocument();
    });
    const cacheKey = Object.keys(localStorage).find((k) => k.startsWith('dockethall_inspector_queue_cache_v2_'));
    expect(cacheKey).toBeTruthy();
    expect(localStorage.getItem(cacheKey)).toBeTruthy();
  });
});

describe('finished visits', () => {
  it('keeps cancelled visits apart from completed ones', async () => {
    const visit = { id: 1, permit_id: 55, permit_number: 'PRM-55', property_address: '1 Elm', inspection_type: 'Framing', scheduled_date: '', result: 'passed' };
    mockApi.mockReset();
    mockApi.mockImplementation(async (path) => (path.includes('inspections/queue') ? [visit, { ...visit, id: 2, inspection_type: 'Final', result: 'cancelled' }] : []));
    const { unmount } = render(<FieldInspectorPage />, { at: '/app/field-inspector/completed' });
    expect(await screen.findByRole('button', { name: 'Inspect Framing for 1 Elm' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Inspect Final for 1 Elm' })).toBeNull();
    unmount();
    render(<FieldInspectorPage />, { at: '/app/field-inspector/cancelled' });
    expect(await screen.findByRole('button', { name: 'Inspect Final for 1 Elm' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Inspect Framing for 1 Elm' })).toBeNull();
  });
});

describe('inspection focus and signature', () => {
  const inspection = {
    id: 101, permit_id: 55, permit_number: 'PRM-55', property_address: '123 Maple St',
    inspection_type: 'Framing', scheduled_date: '2026-11-21', result: 'scheduled',
  };

  beforeEach(() => {
    localStorage.clear();
    mockApi.mockReset();
    window.confirm = vi.fn(() => false);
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
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Framing' })).toHaveFocus());

    expect(screen.getByRole('img', { name: 'Signature: empty' })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Type full name to sign'), { target: { value: 'Sam Lee' } });
    fireEvent.click(screen.getByRole('button', { name: 'Apply Typed Signature' }));
    expect(screen.getByRole('img', { name: 'Signature: signed as Sam Lee' })).toBeInTheDocument();
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('signed as Sam Lee'));

    fireEvent.click(screen.getByRole('button', { name: /Back to Queue/ }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalledTimes(1));
    expect(screen.getByRole('img', { name: 'Signature: signed as Sam Lee' })).toBeInTheDocument();
    window.confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: /Back to Queue/ }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Inspect Framing for 123 Maple St' })).toHaveFocus());

    fireEvent.click(screen.getByRole('button', { name: 'Inspect Framing for 123 Maple St' }));
    fireEvent.click(screen.getByRole('button', { name: /Back to Queue/ }));
    expect(window.confirm).toHaveBeenCalledTimes(2);
    expect(screen.getByRole('button', { name: 'Inspect Framing for 123 Maple St' })).toBeInTheDocument();
  });
});
