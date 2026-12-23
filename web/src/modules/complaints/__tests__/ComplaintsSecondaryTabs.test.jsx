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
import { api } from '../../../core/api.js';
import { reply, stubFetch } from '../../../test/fetch.js';
import { rowAction } from '../../../test/rowMenu.js';

vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: vi.fn() }));

const ORDER = { id: 5, work_order_number: 'WO-5', category: 'Streets', location: 'Elm St', status: 'open' };
const loaded = { loading: false, error: '', reload: vi.fn() };

function WorkOrders({ showToast, setEditingWo }) {
  const [orders, setOrders] = useState([ORDER]);
  return <WorkOrdersTab list={loaded} woList={orders} setWoList={setOrders} setEditingWo={setEditingWo} showToast={showToast} />;
}

beforeEach(() => vi.mocked(api).mockReset());
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('WorkOrdersTab', () => {
  it('saves a status as soon as it is chosen', async () => {
    vi.mocked(api).mockResolvedValue({ ...ORDER, status: 'completed' });
    const showToast = vi.fn();
    render(<WorkOrders showToast={showToast} setEditingWo={vi.fn()} />);
    const status = screen.getByRole('combobox', { name: 'Status for work order WO-5' });
    fireEvent.change(status, { target: { value: 'completed' } });
    await waitFor(() => expect(showToast).toHaveBeenCalledWith('Work order updated', 'ok'));
    expect(api).toHaveBeenCalledWith('/api/complaints/work-orders/5', { method: 'PATCH', body: '{"status":"completed"}' });
    expect(status).toHaveValue('completed');
  });

  it('opens a work order for editing', () => {
    const setEditingWo = vi.fn();
    render(<WorkOrders showToast={vi.fn()} setEditingWo={setEditingWo} />);
    fireEvent.click(screen.getByRole('button', { name: 'Edit work order WO-5' }));
    expect(setEditingWo).toHaveBeenCalledWith(expect.objectContaining({ id: 5, priority: 'normal' }));
  });

  it('deletes only after the question is answered yes', async () => {
    vi.mocked(api).mockResolvedValue({});
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    render(<WorkOrders showToast={vi.fn()} setEditingWo={vi.fn()} />);
    fireEvent.click(rowAction('Delete work order WO-5'));
    await waitFor(() => expect(confirm).toHaveBeenCalledTimes(1));
    expect(api).not.toHaveBeenCalled();
    confirm.mockReturnValue(true);
    fireEvent.click(rowAction('Delete work order WO-5'));
    expect(await screen.findByText('No Public Works work orders yet.')).toBeInTheDocument();
    expect(api).toHaveBeenCalledWith('/api/complaints/work-orders/5', { method: 'DELETE' });
  });
});

describe('ReinspectionQueueTab', () => {
  it('marks an overdue case and opens it', () => {
    const onOpen = vi.fn();
    const items = [{ id: 9, complaint_number: 'CMP-9', enforcement_stage: 'notice_of_violation', is_overdue: true }];
    render(<ReinspectionQueueTab list={{ ...loaded, items }} onOpen={onOpen} />);
    expect(screen.getByText('Overdue')).toBeInTheDocument();
    expect(screen.getByText('Notice Of Violation')).toBeInTheDocument();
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
  it('collects the complaint and submits it', () => {
    stubFetch({ '/api/complaints/settings': () => reply({ ordinance_presets: [] }) });
    const submit = vi.fn((e) => e.preventDefault());
    let latest;
    function Intake() {
      const [form, setForm] = useState({
        intake_channel: 'oral', complainant_name: '', complainant_phone: '',
        subject_property_address: '', ordinance_section: '', conduct_description: '',
      });
      latest = form;
      return <OralIntakeTab oralForm={form} setOralForm={setForm} handleLogOral={submit} saving={false} error={null} />;
    }
    render(<Intake />);
    fireEvent.change(screen.getByRole('combobox', { name: /^Intake Channel/ }), { target: { value: 'written' } });
    fireEvent.change(screen.getByRole('textbox', { name: /^Conduct Description/ }), { target: { value: 'Tall grass' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Complaint' }));
    expect(submit).toHaveBeenCalledTimes(1);
    expect(latest).toMatchObject({ intake_channel: 'written', conduct_description: 'Tall grass' });
  });
});
