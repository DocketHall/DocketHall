/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

import React, { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { OralIntakeTab, ReinspectionQueueTab, WorkOrdersTab } from '../ComplaintsSecondaryTabs.jsx';
import { sentBodies } from '../../../test/api.js';
import { reply, stubFetch } from '../../../test/fetch.js';
import { rowAction } from '../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const ORDER = { id: 5, work_order_number: 'WO-5', category: 'Streets', location: 'Elm St', status: 'open' };
const loaded = { loading: false, error: '', reload: vi.fn() };

function WorkOrders({ showToast, setEditingWo }) {
  const [orders, setOrders] = useState([ORDER]);
  return <WorkOrdersTab list={loaded} woList={orders} setWoList={setOrders} setEditingWo={setEditingWo} canDelete showToast={showToast} />;
}

beforeEach(() => { mockApi.mockReset(); });
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('WorkOrdersTab', () => {
  it('saves a status as soon as it is chosen', async () => {
    mockApi.mockResolvedValue({ ...ORDER, status: 'completed' });
    const showToast = vi.fn();
    render(<WorkOrders showToast={showToast} setEditingWo={vi.fn()} />);
    const status = screen.getByRole('combobox', { name: 'Status for work order WO-5' });
    fireEvent.change(status, { target: { value: 'completed' } });
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('Work order updated', 'ok'));
    expect(mockApi).toHaveBeenCalledWith('/api/complaints/work-orders/5', { method: 'PATCH', body: '{"status":"completed"}' });
    expect(status).toHaveValue('completed');
  });

  it('opens a work order for editing', () => {
    const setEditingWo = vi.fn();
    render(<WorkOrders showToast={vi.fn()} setEditingWo={setEditingWo} />);
    fireEvent.click(screen.getByRole('button', { name: 'Edit work order WO-5' }));
    expect(setEditingWo).toHaveBeenCalledWith(expect.objectContaining({ id: 5, work_order_number: 'WO-5' }));
  });

  it('takes a deleted order out of the list', async () => {
    mockApi.mockResolvedValue({});
    render(<WorkOrders showToast={vi.fn()} setEditingWo={vi.fn()} />);
    fireEvent.click(rowAction('Delete work order WO-5'));
    expect(await screen.findByText('No Public Works work orders yet.')).toBeInTheDocument();
    expect(mockApi).toHaveBeenCalledWith('/api/complaints/work-orders/5', { method: 'DELETE' });
  });
});

describe('ReinspectionQueueTab', () => {
  it('marks an overdue case and opens it', () => {
    const onOpen = vi.fn();
    const items = [{ id: 9, complaint_number: 'CMP-9', enforcement_stage: 'formal_nov', is_overdue: true }];
    render(<ReinspectionQueueTab list={{ ...loaded, items }} onOpen={onOpen} />);
    expect(screen.getByText('Overdue')).toBeInTheDocument();
    expect(screen.getByText('Formal Notice of Violation')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Open reinspection CMP-9' }));
    expect(onOpen).toHaveBeenCalledWith(9);
  });

  it('does not call a failed load an empty queue', () => {
    render(<ReinspectionQueueTab list={{ ...loaded, items: [], error: 'Queue unavailable' }} onOpen={vi.fn()} />);
    expect(screen.getByRole('alert')).toHaveTextContent('Queue unavailable');
    expect(screen.queryByText(/No open cases/)).not.toBeInTheDocument();
  });
});

describe('OralIntakeTab', () => {
  beforeEach(() => { stubFetch({ '/api/complaints/settings': () => reply({ ordinance_presets: [] }) }); });

  const log = () => {
    const onCreated = vi.fn();
    render(<OralIntakeTab showToast={vi.fn()} onCreated={onCreated} />);
    fireEvent.change(screen.getByRole('combobox', { name: /^Intake Channel/ }), { target: { value: 'written' } });
    fireEvent.change(screen.getByRole('textbox', { name: /^Conduct Description/ }), { target: { value: 'Tall grass' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complaint' }));
    return onCreated;
  };

  it('collects the complaint, submits it and starts blank again', async () => {
    mockApi.mockResolvedValue({ id: 4, complaint_number: 'CMP-4' });
    const onCreated = log();
    await waitFor(() => expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ complaint_number: 'CMP-4' })));
    const posts = sentBodies(mockApi, 'POST', '/api/complaints');
    expect(posts).toHaveLength(1);
    expect(posts[0]).toMatchObject({ intake_channel: 'written', conduct_description: 'Tall grass' });
    expect(screen.getByRole('textbox', { name: /^Conduct Description/ })).toHaveValue('');
  });

  it('keeps the typing when it is refused', async () => {
    mockApi.mockImplementation(async () => { throw new Error('Try later'); });
    const onCreated = log();
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByRole('textbox', { name: /^Conduct Description/ })).toHaveValue('Tall grass');
    expect(onCreated).not.toHaveBeenCalled();
  });
});

describe('WorkOrdersTab: where and who', () => {
  const orders = [
    { ...ORDER, location: '', latitude: 45.1, longitude: -92.9, description: 'Broken bench', created_at: '2026-05-01T12:00:00Z', reporter_name: 'Pat Doe', reporter_email: 'pat@example.com' },
    { id: 6, work_order_number: 'WO-6', category: 'Streets', location: 'Oak Ave', description: 'Pothole', status: 'completed', latitude: null, longitude: null, reporter_name: '', reporter_email: '' },
  ];
  const show = () => render(<WorkOrdersTab list={loaded} woList={orders} setWoList={vi.fn()} setEditingWo={vi.fn()} canDelete showToast={vi.fn()} />);

  it('shows the pin, the reporter and the day it came in', () => {
    show();
    expect(screen.getByText('Map pin only')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open Map for WO-5 (opens in new tab)' })).toHaveAttribute('href', 'https://www.openstreetmap.org/?mlat=45.1&mlon=-92.9#map=18/45.1/-92.9');
    expect(screen.getByRole('link', { name: 'pat@example.com' })).toHaveAttribute('href', 'mailto:pat@example.com');
    expect(screen.getByText(/Reported by Pat Doe/)).toBeInTheDocument();
    expect(screen.getByText(/Received 1 May 2026/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Open Map for WO-6/ })).not.toBeInTheDocument();
  });

  it('narrows the list by words and by status', () => {
    show();
    const box = screen.getByRole('searchbox', { name: 'Search work orders' });
    fireEvent.change(box, { target: { value: 'bench pat' } });
    expect(screen.getByRole('heading', { name: /1 of 2/ })).toBeInTheDocument();
    expect(screen.queryByText('WO-6')).not.toBeInTheDocument();
    fireEvent.change(box, { target: { value: '' } });
    fireEvent.change(screen.getByRole('combobox', { name: 'Filter work orders by status' }), { target: { value: 'completed' } });
    expect(screen.getByText('WO-6')).toBeInTheDocument();
    expect(screen.queryByText('WO-5')).not.toBeInTheDocument();
    fireEvent.change(box, { target: { value: 'nothing like it' } });
    expect(screen.getByText('No work orders match your search.')).toBeInTheDocument();
  });
});
