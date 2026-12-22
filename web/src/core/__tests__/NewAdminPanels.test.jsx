import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { api } from '../api.js';
import PdfAccessibilityPage from '../PdfAccessibilityPage.jsx';
import StorageFilesPanel from '../StorageFilesPanel.jsx';
import ProgramsManageTab from '../../modules/calendar/ProgramsManageTab.jsx';
import SpeakerQueuePanel from '../../modules/agendas/SpeakerQueuePanel.jsx';
import AssetsManageTab from '../../modules/complaints/AssetsManageTab.jsx';
import WebhooksTab from '../WebhooksTab.jsx';

const mockShowToast = vi.fn();

vi.mock('../toast.jsx', () => ({
  useToast: () => mockShowToast,
}));

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

describe('New admin panels & api() JSON serialization', () => {
  let fetchSpy;
  let origConfirm;

  beforeEach(() => {
    mockShowToast.mockReset();
    origConfirm = window.confirm;
    window.confirm = vi.fn(() => true);
    if (!HTMLDialogElement.prototype.showModal) {
      HTMLDialogElement.prototype.showModal = function showModal() { this.open = true; };
    }
    if (!HTMLDialogElement.prototype.close) {
      HTMLDialogElement.prototype.close = function close() { this.open = false; };
    }
  });

  afterEach(() => {
    fetchSpy?.mockRestore();
    window.confirm = origConfirm;
  });

  it('api() automatically serializes plain object bodies as valid JSON', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce(jsonResponse({ ok: true }));
    await api('/api/test', { method: 'POST', body: { a: 1, b: 'two' } });
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    const [, opts] = fetchSpy.mock.calls[0];
    expect(typeof opts.body).toBe('string');
    expect(JSON.parse(opts.body)).toEqual({ a: 1, b: 'two' });
  });

  it('PdfAccessibilityPage sends valid JSON when clicking Remediate', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).startsWith('/api/pdf/audit?')) {
        return jsonResponse({
          summary: { total: 1, average_score: 50, compliant: 0, needs_attention: 0, non_compliant: 1 },
          items: [{
            source_type: 'agenda_packet',
            source_id: 7,
            module: 'Agendas',
            title: 'Oakridge Connections Committee — 2026-11-09 — Packet',
            filename: 'packet.pdf',
            page_count: 4,
            summary: 'Non-Compliant',
            score: 50,
            checks: [{ id: 'title', label: 'Document Title', status: 'fail', detail: 'Missing' }],
          }],
        });
      }
      if (url === '/api/pdf/audit/remediate') {
        return jsonResponse({ before: { score: 50 }, after: { score: 92 }, actions_taken: ['Set /Title'] });
      }
      return jsonResponse({});
    });

    render(<PdfAccessibilityPage />);
    const remBtn = await screen.findByRole('button', { name: /Fix metadata and OCR/i });
    fireEvent.click(remBtn);

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u]) => u === '/api/pdf/audit/remediate');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({
        source_type: 'agenda_packet',
        source_id: 7,
      });
    });
  });

  it('StorageFilesPanel sends valid JSON when purging orphans', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
      if (String(url).startsWith('/api/backup/storage?')) {
        return jsonResponse({
          summary: {
            total_count: 1, total_bytes: 120,
            referenced_count: 0, referenced_bytes: 0,
            orphaned_count: 1, orphaned_bytes: 120,
            recent_count: 0, recent_bytes: 0,
          },
          items: [{
            key: 'agendas/old.pdf',
            module: 'Agendas & Minutes',
            size_bytes: 120,
            last_modified: '2026-01-01T00:00:00Z',
            status: 'orphaned',
            references: [],
          }],
        });
      }
      if (url === '/api/backup/storage/purge-orphans') {
        return jsonResponse({ dry_run: true, count: 1, total_bytes: 120, deleted_count: 1, freed_bytes: 120 });
      }
      return jsonResponse({});
    });

    render(<StorageFilesPanel />);
    const purgeBtn = await screen.findByRole('button', { name: /Purge Orphaned \(1\)/i });
    fireEvent.click(purgeBtn);

    await waitFor(() => {
      const postCalls = fetchSpy.mock.calls.filter(([u]) => u === '/api/backup/storage/purge-orphans');
      expect(postCalls.length).toBeGreaterThanOrEqual(1);
      expect(typeof postCalls[0][1].body).toBe('string');
      expect(JSON.parse(postCalls[0][1].body)).toMatchObject({ dry_run: true });
    });
  });

  it('ProgramsManageTab sends valid JSON when creating a program', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/calendar/programs' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse([]);
      }
      if (url === '/api/calendar/programs' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, title: 'Swim Lessons' }, 201);
      }
      return jsonResponse({});
    });

    render(<ProgramsManageTab />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Youth Soccer Clinic'), { target: { value: 'Swim Lessons' } });
    const dateInputs = document.querySelectorAll('input[type="date"]');
    fireEvent.change(dateInputs[0], { target: { value: '2026-12-20' } });
    fireEvent.click(screen.getByRole('button', { name: 'Create Program' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/calendar/programs' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ title: 'Swim Lessons' });
    });
  });

  it('SpeakerQueuePanel sends valid JSON when calling up a speaker', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/agendas/1/speakers' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse([{ id: 5, queue_order: 1, speaker_name: 'Jordan', status: 'waiting', speaking_seconds: 180 }]);
      }
      if (url === '/api/agendas/1/speakers/5' && opts?.method === 'PATCH') {
        return jsonResponse({ id: 5, status: 'speaking' });
      }
      return jsonResponse({});
    });

    const onCall = vi.fn();
    render(<SpeakerQueuePanel agendaId={1} items={[]} onCallSpeaker={onCall} />);
    const callBtn = await screen.findByRole('button', { name: /^Call Up:/ });
    fireEvent.click(callBtn);

    await waitFor(() => {
      const patchCall = fetchSpy.mock.calls.find(([u]) => u === '/api/agendas/1/speakers/5');
      expect(patchCall).toBeTruthy();
      expect(typeof patchCall[1].body).toBe('string');
      expect(JSON.parse(patchCall[1].body)).toEqual({ status: 'speaking' });
    });
  });

  it('AssetsManageTab sends valid JSON when creating an asset', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (String(url).startsWith('/api/complaints/assets?') && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse({ summary: { total: 0, operational: 0, needs_attention: 0, pm_due: 0 }, items: [] });
      }
      if (url === '/api/complaints/assets' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, asset_tag: 'AST-0001', name: 'Culvert #4' }, 201);
      }
      return jsonResponse({});
    });

    render(<AssetsManageTab />);
    fireEvent.click(screen.getByRole('button', { name: '+ Add Asset' }));
    fireEvent.change(screen.getByPlaceholderText('e.g. Oak & Main Fire Hydrant'), { target: { value: 'Culvert #4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Asset' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/complaints/assets' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ name: 'Culvert #4' });
    });
  });

  it('WebhooksTab sends valid JSON when creating a webhook', async () => {
    fetchSpy = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, opts) => {
      if (url === '/api/integrations/webhooks' && (!opts || !opts.method || opts.method === 'GET')) {
        return jsonResponse({ events: [{ key: 'work_order.created', label: 'WO Created' }], webhooks: [], recent_deliveries: [] });
      }
      if (url === '/api/integrations/webhooks' && opts?.method === 'POST') {
        return jsonResponse({ id: 1, name: 'Zapier', signing_secret: 'whsec_test' }, 201);
      }
      return jsonResponse({});
    });

    render(<WebhooksTab />);
    fireEvent.change(screen.getByPlaceholderText('e.g. Accounting / Zapier Sync'), { target: { value: 'Zapier' } });
    fireEvent.change(screen.getByPlaceholderText('https://hooks.example.com/dockethall'), { target: { value: 'https://hooks.example.com/test' } });
    fireEvent.click(screen.getByRole('button', { name: 'Add Outbound Webhook' }));

    await waitFor(() => {
      const postCall = fetchSpy.mock.calls.find(([u, o]) => u === '/api/integrations/webhooks' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      expect(typeof postCall[1].body).toBe('string');
      expect(JSON.parse(postCall[1].body)).toMatchObject({ name: 'Zapier', target_url: 'https://hooks.example.com/test' });
    });
  });
});
