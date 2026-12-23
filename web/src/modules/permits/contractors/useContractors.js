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

import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from '../../../core/api.js';
import { useToast } from '../../../core/toast.jsx';
import { useUrlTab } from '../../../core/useUrlTab.js';
import { useEditAddress } from '../../../core/useEditAddress.js';
import { changedRecordFields } from '../../../core/recordForm.js';
import { useViewFocus } from '../../../core/useViewFocus.js';
import { fetchAllPages } from '../../../core/fetchAllPages.js';
import { CONTRACTOR_TABS, EMPTY_FORM } from './constants.js';

export function useContractors(initialTab) {
  const [items, setItems] = useState([]);
  const [tab, setTab] = useUrlTab('contractors', CONTRACTOR_TABS, 'directory', initialTab);
  const [q, setQ] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [docCategory, setDocCategory] = useState('Certificate of Insurance');
  const [form, setForm] = useState({ ...EMPTY_FORM });
  const [editId, setEditId] = useState(null);
  const editHeadingRef = useViewFocus(editId);
  const [saveError, setSaveError] = useState(null);
  useEffect(() => { setSaveError(null); }, [editId]);
  const [original, setOriginal] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [busy, setBusy] = useState(false);
  const [openPermitsId, setOpenPermitsId] = useState(null);
  const [permitsByCid, setPermitsByCid] = useState({});
  const showToast = useToast();

  const [loaded, setLoaded] = useState(false);
  const loadSeqRef = useRef(0);
  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    const params = new URLSearchParams();
    if (q.trim()) params.set('q', q.trim());
    if (statusFilter) params.set('status', statusFilter);
    const qs = params.toString() ? `?${params.toString()}` : '';
    const rows = await fetchAllPages(`/api/permits/contractors${qs}`, { firstPageBare: true });
    if (seq !== loadSeqRef.current) return;
    setItems(Array.isArray(rows) ? rows : []);
    setLoaded(true);
  }, [q, statusFilter]);

  useEffect(() => {
    let active = true;
    load()
      .then(() => { if (active) setLoadError(''); })
      .catch((e) => { if (active) setLoadError(e.message || 'The list could not be loaded.'); });
    return () => { active = false; };
  }, [load]);

  useEffect(() => {
    const onAiAction = () => load().catch(() => {}); // a background refresh: what is on screen stays
    window.addEventListener('dockethall:ai-action', onAiAction);
    return () => window.removeEventListener('dockethall:ai-action', onAiAction);
  }, [load]);

  const openContractor = (c) => {
    setEditId(c.id);
    setOriginal(c);
    setTab('add');
    setForm({
      license_number: c.license_number || '',
      business_name: c.business_name || '',
      license_type: c.license_type || 'General Contractor',
      contact_name: c.contact_name || '',
      email: c.email || '',
      phone: c.phone || '',
      address: c.address || '',
      license_expires_at: c.license_expires_at || '',
      insurance_carrier: c.insurance_carrier || '',
      insurance_policy_no: c.insurance_policy_no || '',
      insurance_expires_at: c.insurance_expires_at || '',
      bond_amount: c.bond_amount || '',
      bond_expires_at: c.bond_expires_at || '',
      status: c.status || 'active',
      notes: c.notes || '',
    });
  };
  useEditAddress('contractor', {
    rows: items, editingId: editId, open: openContractor, replace: true,
    close: () => { setEditId(null); setForm({ ...EMPTY_FORM }); },
  });

  const handleSave = async (e) => {
    e.preventDefault();
    setSaveError(null);
    if (!form.license_number.trim() || !form.business_name.trim()) return;
    setBusy(true);
    try {
      const payload = {
        ...form,
        license_number: form.license_number.trim(),
        business_name: form.business_name.trim(),
        contact_name: form.contact_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        address: form.address.trim(),
        insurance_carrier: form.insurance_carrier.trim(),
        insurance_policy_no: form.insurance_policy_no.trim(),
        bond_amount: form.bond_amount.trim(),
        notes: form.notes.trim(),
      };
      if (editId) {
        await api(`/api/permits/contractors/${editId}`, { method: 'PATCH', body: JSON.stringify(changedRecordFields(payload, original)) });
        showToast('Contractor license updated', 'ok');
      } else {
        await api('/api/permits/contractors', { method: 'POST', body: JSON.stringify(payload) });
        showToast('Contractor license added', 'ok');
      }
      setForm({ ...EMPTY_FORM });
      setEditId(null);
      setTab('directory');
      await load();
    } catch (err) {
      setSaveError(err);
    } finally {
      setBusy(false);
    }
  };

  const compliantCount = items.filter((i) => i.compliant).length;
  const editingContractor = editId ? items.find((i) => i.id === editId) : null;
  const nonCompliantCount = items.filter((i) => !i.compliant).length;
  const expiringCount = items.filter((i) => i.expiring_soon).length;

  return { editHeadingRef, showToast, loadSeqRef, load, openContractor, handleSave, compliantCount, editingContractor, nonCompliantCount, expiringCount, items, setItems, tab, setTab, q, setQ, statusFilter, setStatusFilter, docCategory, setDocCategory, form, setForm, editId, setEditId, saveError, setSaveError, original, setOriginal, loadError, setLoadError, busy, setBusy, openPermitsId, setOpenPermitsId, permitsByCid, setPermitsByCid, loaded, setLoaded };
}
