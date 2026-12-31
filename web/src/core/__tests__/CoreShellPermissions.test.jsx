import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { findAdminPage } from '../../admin/routes.js';
import CoreShell from '../CoreShell.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../toast.jsx', () => ({ useToast: () => vi.fn() }));
vi.mock('../registry.js', async (importOriginal) => {
  const { loadEnabledFrontendModules } = await importOriginal();
  return { loadEnabledFrontendModules };
});
vi.mock('../../admin/preferences/GeneralPrefsPage.jsx', () => ({ default: () => <div>Branding page</div> }));
vi.mock('../../admin/deadlines/SlaEscalationPage.jsx', () => ({ default: () => <div>SLA page</div> }));
vi.mock('../../admin/backup/BackupRestorePage.jsx', () => ({ default: () => <div>Backup page</div> }));
vi.mock('../../admin/pdfAccessibility/PdfAccessibilityPage.jsx', () => ({ default: () => <div>PDF page</div> }));

const PAGES = { 'preferences-general': 'Branding page', 'sla-rules': 'SLA page', 'preferences-backup': 'Backup page', 'pdf-accessibility': 'PDF page' };
const LABELS = ['General & Branding', 'SLA & Escalations', 'Backup & Restore', 'PDF Accessibility'];

async function open(permission, path) {
  window.history.replaceState(null, '', `/app/${path}`);
  mockApi.mockImplementation(async (url) => {
    if (url === '/api/me') return { id: 2, username: 'clerk', role: 'non_admin_staff', permissions: [permission] };
    if (url === '/api/modules') return { modules: [] };
    if (url === '/api/branding') return { city_title: 'Oakridge' };
    return [];
  });
  render(<CoreShell findAdminPage={findAdminPage} />);
  await screen.findByRole('button', { name: /Compliance & System/ });
}

describe('administration pages by permission', () => {
  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    localStorage.setItem('dockethall.uiMode', 'full');
  });

  it.each([
    ...['agendas.manage', 'codification.manage', 'notices.manage', 'records.manage'].map((permission) => [permission, ['PDF Accessibility']]),
    ['settings.manage', LABELS],
  ])('%s shows only its own pages in the menu', async (permission, expected) => {
    await open(permission, 'my-account');
    for (const group of screen.queryAllByRole('button', { name: /Site & Access|Compliance & System/ })) {
      if (group.getAttribute('aria-expanded') === 'false') fireEvent.click(group);
    }
    await waitFor(() => expect(LABELS.filter((l) => screen.queryByRole('link', { name: l })).sort()).toEqual([...expected].sort()));
  });

  it.each(Object.entries(PAGES).flatMap(([path, text]) => [
    ['agendas.manage', path, text, path === 'pdf-accessibility'],
    ['records.manage', path, text, path === 'pdf-accessibility'],
    ['settings.manage', path, text, true],
  ]))('%s opening %s by its address', async (permission, path, text, allowed) => {
    await open(permission, path);
    if (allowed) expect(await screen.findByText(text)).toBeInTheDocument();
    else expect(screen.queryByText(text)).not.toBeInTheDocument();
  });
});

describe('Ask City Hall in the workspace', () => {
  beforeEach(() => {
    mockApi.mockReset();
    localStorage.clear();
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ enabled: true, configured: true }) }));
  });
  afterEach(() => vi.unstubAllGlobals());

  async function openAsResident(publicFrontPage) {
    window.history.replaceState(null, '', '/app/my-account');
    mockApi.mockImplementation(async (url) => {
      if (url === '/api/me') return { id: 3, username: 'pat', role: 'applicant', permissions: [], browses_as_resident: true };
      if (url === '/api/modules') return { modules: [{ id: 'ai_assistant', name: 'Ask City Hall (AI)', enabled_features: { public_front_page: publicFrontPage } }] };
      if (url === '/api/branding') return { city_title: 'Oakridge' };
      return [];
    });
    render(<CoreShell findAdminPage={findAdminPage} />);
    await screen.findByRole('button', { name: /pat/i });
  }

  it('is offered to a resident', async () => {
    await openAsResident(true);
    expect(await screen.findByTestId('public-ai-launcher')).toBeInTheDocument();
  });

  it('is left out when the city has not turned it on for the public', async () => {
    await openAsResident(false);
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(screen.queryByTestId('public-ai-launcher')).not.toBeInTheDocument();
  });
});
