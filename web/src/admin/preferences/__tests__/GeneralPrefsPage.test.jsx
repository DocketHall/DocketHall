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

import React from 'react';
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { stubFetch } from '../../../test/fetch.js';
import { hasUnsavedChanges } from '../../../core/unsavedChanges.js';
import GeneralPrefsPage from '../GeneralPrefsPage.jsx';
import { refresh } from '../../../core/loaded.js';
import { useApi } from '../../../core/useApi.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const serve = (routes) => serveApi(mockApi, routes);
const calls = (method, path) => apiCalls(mockApi, method, path);
const sentBody = (method, path) => sentBodies(mockApi, method, path).at(-1);

// A success message is on the page and, a moment later, in the screen reader region too.
const onPage = { ignore: 'script, style, [data-announcer] > *' };
const spoken = () => document.getElementById('cd-announcer-polite');

beforeEach(() => {
  mockApi.mockReset();
  stubFetch({ '/api/modules/public': { pages: [] } });
  window.history.replaceState(null, '', '/app');
});

describe('GeneralPrefsPage', () => {
  it('sends only the changed setting', async () => {
    serve({ '/api/branding': { city_title: 'Millbrook', city_timezone: '', footer_text: 'Keep me' }, 'PUT /api/branding': { city_title: 'Newtown' } });
    render(<GeneralPrefsPage />);
    const title = await screen.findByDisplayValue('Millbrook');
    fireEvent.change(title, { target: { value: 'Newtown' } });
    fireEvent.submit(title.closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/branding')).toHaveLength(1));
    expect(sentBody('PUT', '/api/branding')).toEqual({ city_title: 'Newtown' });
  });

  it('has nothing unsaved until something is changed', async () => {
    serve({ '/api/branding': { city_title: 'Millbrook ', footer_text: 'Keep me' } });
    render(<GeneralPrefsPage />);
    const title = await screen.findByDisplayValue('Millbrook');
    expect(hasUnsavedChanges()).toBe(false);
    fireEvent.change(title, { target: { value: 'Newtown' } });
    expect(hasUnsavedChanges()).toBe(true);
  });

  it('keeps and saves what was typed before the saved settings came', async () => {
    let arrive;
    serve({
      '/api/branding': () => new Promise((resolve) => { arrive = () => resolve({ city_title: 'Millbrook', office_address: '', office_phone: '' }); }),
      'PUT /api/branding': { city_title: 'Millbrook', office_address: '1 Main St' },
    });
    render(<GeneralPrefsPage />);
    const address = await screen.findByLabelText('Office Address');
    fireEvent.change(address, { target: { value: '1 Main St' } });
    await act(async () => arrive());
    expect(await screen.findByDisplayValue('Millbrook')).toBeInTheDocument();
    expect(address).toHaveValue('1 Main St');
    fireEvent.submit(address.closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/branding')).toHaveLength(1));
    expect(sentBody('PUT', '/api/branding')).toEqual({ office_address: '1 Main St' });
  });

  it('cannot be saved when the current settings did not load', async () => {
    serve({ '/api/branding': new Error('Offline') });
    render(<GeneralPrefsPage />);
    expect(await screen.findByText(/Offline/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Save/ })).toHaveAttribute('aria-disabled', 'true');
  });
});

/* What GET and PUT /api/branding answer. */
const branding = {
  city_title: 'Oakridge', city_timezone: 'America/Chicago', city_timezone_effective: 'America/Chicago', has_city_logo: false, has_hero_image: false,
  alert_enabled: false, alert_level: 'danger', alert_title: '', alert_message: '', alert_link_url: '', alert_link_label: '',
  footer_text: 'City Hall, 1 Elm St', city_website_url: '', city_website_label: '', directory_url: '', directory_label: '',
  home_heading: '', home_intro_body: '', home_hidden_cards: ['blog'],
  theme_primary: '#1d4ed8', theme_secondary: '#1d4ed8', theme_tint: '#e6f0ff', theme_bg: '#f3f5f8', theme_surface: '#ffffff', theme_header_bg: '#ffffff',
};
// An answer is drawn a tick after it arrives.
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 10); }); });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const openTab = (name) => fireEvent.click(screen.getByRole('tab', { name }));
const save = () => press('Save General Preferences');
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');

/** Open the page with these settings, saving into them as the server does. The answers may be changed later. */
async function openPage(settings = {}, routes = {}, { at = '/app/preferences-general', ...props } = {}) {
  const table = { '/api/branding': { ...branding, ...settings }, ...routes };
  table['PUT /api/branding'] ??= (opts) => { table['/api/branding'] = { ...table['/api/branding'], ...JSON.parse(opts.body) }; return table['/api/branding']; };
  serve(table);
  render(<GeneralPrefsPage {...props} />, { at });
  await settle();
  return table;
}

describe('saving general settings', () => {
  it('saves edits made on several tabs together and tells the rest of the app', async () => {
    await openPage();
    const { result: header } = renderHook(() => useApi('/api/branding'));
    type(/^City Title/, ' Oakridge Village ');
    type('City Time Zone', 'America/Denver');
    type('Office Address', '1 Town Sq');
    type('Office Phone', '651-555-0100');
    type('Public Records Law Name (optional)', 'Open Records Act');
    openTab('Homepage Text & Alerts');
    type('Portal Welcome Heading (blank uses default)', 'Hello');
    fireEvent.click(screen.getByLabelText('Show urgent alert banner on Public Portal'));
    type('Severity', 'warning');
    type('Short Title (optional)', 'Snow');
    type('Alert Message', 'No parking on Elm St.');
    type('Alert Link URL (optional)', 'https://oakridge.example/snow');
    type('Link Label (optional)', 'Details');
    save();
    expect(await screen.findByText('General preferences saved.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('General preferences saved.'));
    expect(sentBody('PUT', '/api/branding')).toEqual({
      city_title: 'Oakridge Village', city_timezone: 'America/Denver', office_address: '1 Town Sq', office_phone: '651-555-0100', records_law_name: 'Open Records Act', home_heading: 'Hello', alert_enabled: true, alert_level: 'warning',
      alert_title: 'Snow', alert_message: 'No parking on Elm St.', alert_link_url: 'https://oakridge.example/snow', alert_link_label: 'Details',
    });
    expect(header.current.data.city_title).toBe('Oakridge Village');
    save();
    expect(await screen.findByText('No changes to save.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('No changes to save.'));
    expect(writes()).toHaveLength(1);
  });

  it('sends every footer setting that was changed', async () => {
    await openPage();
    type('Footer Contact / Office Hours Text', 'Open 8 to 4');
    type('Main City Website URL (optional)', 'https://oakridge.example/');
    type('Website Link Label (optional)', 'Main site');
    type(/^Contact \/ Directory URL/, 'https://oakridge.example/staff');
    type('Contact / Directory Label (optional)', 'Staff');
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({
      footer_text: 'Open 8 to 4', city_website_url: 'https://oakridge.example/', city_website_label: 'Main site',
      directory_url: 'https://oakridge.example/staff', directory_label: 'Staff',
    });
  });

  it('can turn an alert off and clear a setting', async () => {
    await openPage({ alert_enabled: true, alert_message: 'Water is off' });
    openTab('Homepage Text & Alerts');
    fireEvent.click(screen.getByLabelText('Show urgent alert banner on Public Portal'));
    type('Alert Message', '');
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({ alert_enabled: false, alert_message: '' });
  });

  it('shows a refusal and keeps what was typed', async () => {
    await openPage({}, { 'PUT /api/branding': new Error('Main city website URL must start with http:// or https://') });
    type('Main City Website URL (optional)', 'ftp://oakridge.example/');
    save();
    expect(await screen.findByRole('alert')).toHaveTextContent('Main city website URL must start with http:// or https://');
    expect(screen.getByLabelText('Main City Website URL (optional)')).toHaveValue('ftp://oakridge.example/');
    expect(screen.queryByText('General preferences saved.', onPage)).not.toBeInTheDocument();
  });

  it('can be edited after a failed load is tried again', async () => {
    const routes = await openPage({}, { '/api/branding': new Error('Offline') });
    save();
    await settle();
    expect(writes()).toEqual([]);
    routes['/api/branding'] = branding;
    press('Try Again');
    expect(await screen.findByDisplayValue('Oakridge')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save General Preferences' })).not.toHaveAttribute('aria-disabled');
  });

  it('keeps unsaved edits when the assistant changes another setting', async () => {
    const routes = await openPage();
    type(/^City Title/, 'Half typed');
    routes['/api/branding'] = { ...branding, footer_text: 'Changed by the assistant' };
    act(() => { void refresh(); });
    expect(await screen.findByDisplayValue('Changed by the assistant')).toBeInTheDocument();
    expect(screen.getByLabelText(/^City Title/)).toHaveValue('Half typed');
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({ city_title: 'Half typed' });
  });
});

describe('cards on the public home page', () => {
  it('hides and shows single cards', async () => {
    await openPage();
    expect(screen.getByLabelText('Blog & Community Updates')).not.toBeChecked();
    expect(screen.getByLabelText('City Code')).toBeChecked();
    fireEvent.click(screen.getByLabelText('Blog & Community Updates'));
    fireEvent.click(screen.getByLabelText('City Code'));
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({ home_hidden_cards: ['codification'] });
  });

  it('hides or shows them all', async () => {
    await openPage();
    press('Uncheck All');
    const cards = screen.getAllByRole('checkbox');
    for (const card of cards) expect(card).not.toBeChecked();
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding').home_hidden_cards).toHaveLength(cards.length);
    press('Check All');
    for (const card of cards) expect(card).toBeChecked();
    save();
    await waitFor(() => expect(sentBody('PUT', '/api/branding')).toEqual({ home_hidden_cards: [] }));
    await settle();
  });
});

describe('the colour theme', () => {
  const boxes = (label) => {
    const found = screen.getAllByLabelText(label);
    return { picker: found.find((el) => el.type === 'color'), text: found.find((el) => el.type === 'text') };
  };
  const siteColour = (name) => document.documentElement.style.getPropertyValue(name);
  afterEach(() => document.documentElement.removeAttribute('style'));

  it('previews a preset at once and saves only the colours that differ', async () => {
    await openPage();
    openTab('Color Theme');
    press('Woodland Forest');
    expect(siteColour('--cd-bg')).toBe('#f4f7f4');
    expect(writes()).toEqual([]);
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({ theme_primary: '#2d4a2d', theme_secondary: '#3a6647', theme_tint: '#e8f0e8', theme_bg: '#f4f7f4' });
  });

  it('ends a preview that was not saved when leaving the page', async () => {
    await openPage();
    openTab('Color Theme');
    press('Woodland Forest');
    expect(siteColour('--cd-bg')).toBe('#f4f7f4');
    cleanup();
    expect(siteColour('--cd-bg')).toBe(branding.theme_bg);
  });

  it('takes a colour from the picker or as text, previewing text only when complete', async () => {
    await openPage();
    openTab('Color Theme');
    const { picker, text } = boxes('Page Background');
    fireEvent.change(picker, { target: { value: '#eeeeee' } });
    expect(siteColour('--cd-bg')).toBe('#eeeeee');
    expect(text).toHaveValue('#eeeeee');
    fireEvent.change(text, { target: { value: '#ddd' } });
    expect(siteColour('--cd-bg')).toBe('#eeeeee');
    fireEvent.change(text, { target: { value: '#dddddd' } });
    expect(siteColour('--cd-bg')).toBe('#dddddd');
    save();
    await screen.findByText('General preferences saved.', onPage);
    expect(sentBody('PUT', '/api/branding')).toEqual({ theme_bg: '#dddddd' });
  });

  it('warns when text would be hard to read', async () => {
    await openPage();
    openTab('Color Theme');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    fireEvent.change(boxes(/^Primary Accent/).text, { target: { value: '#ffee00' } });
    expect(screen.getByRole('alert')).toHaveTextContent('Primary Accent (#ffee00) with white button text');
  });
});

describe('the logo and banner', () => {
  const picture = () => new File(['x'], 'picture.png', { type: 'image/png' });
  const kinds = [
    ['logo', '/api/branding/logo', 'has_city_logo', /^City Logo \(prints/, 'City Logo', 'Remove Logo', 'City logo uploaded.', 'City logo removed.'],
    ['banner', '/api/branding/hero', 'has_hero_image', /^Public Portal Hero Banner Image/, 'Public Portal Hero Banner', 'Remove Banner', 'Hero banner image uploaded.', 'Hero banner image removed.'],
  ];

  it.each(kinds)('uploads a %s and shows it', async (kind, path, flag, label, alt, remove, uploaded) => {
    const routes = await openPage({}, { [`POST ${path}`]: new Error('Uploaded file is not a valid image') });
    expect(screen.queryByAltText(alt)).not.toBeInTheDocument();
    const file = picture();
    fireEvent.change(screen.getByLabelText(label), { target: { files: [file] } });
    expect(await screen.findByRole('alert')).toHaveTextContent('Uploaded file is not a valid image');
    expect(screen.queryByAltText(alt)).not.toBeInTheDocument();
    routes[`POST ${path}`] = { city_title: 'Oakridge', [flag]: true, logo_version: 'b2', hero_version: 'b2' };
    fireEvent.change(screen.getByLabelText(label), { target: { files: [file] } });
    expect(await screen.findByText(uploaded, onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent(uploaded));
    expect(screen.getByAltText(alt).getAttribute('src')).toMatch(new RegExp(`^${path}\\?v=b2$`));
    const sent = calls('POST', path).at(-1)[1].body.get('file');
    expect(sent.name).toBe('picture.png');
  });

  it.each(kinds)('removes the %s only after confirming', async (kind, path, flag, label, alt, remove, uploaded, removed) => {
    const routes = await openPage({ [flag]: true }, { [`DELETE ${path}`]: new Error('Try later') });
    window.confirm = vi.fn(() => false);
    press(remove);
    await settle();
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('upload it again to restore it'));
    expect(writes()).toEqual([]);
    window.confirm = vi.fn(() => true);
    press(remove);
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByAltText(alt)).toBeInTheDocument();
    routes[`DELETE ${path}`] = { city_title: 'Oakridge', [flag]: false };
    press(remove);
    expect(await screen.findByText(removed, onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent(removed));
    expect(screen.queryByAltText(alt)).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: remove })).not.toBeInTheDocument();
  });

  it.each(kinds)('offers a way out when the saved %s cannot be shown', async (kind, path, flag, label, alt, remove) => {
    await openPage({ [flag]: true });
    fireEvent.error(screen.getByAltText(alt));
    expect(screen.getByText(/image unavailable — upload a replacement or remove/).closest('[role="status"]')).not.toBeNull();
    expect(screen.getByRole('button', { name: remove })).toBeInTheDocument();
  });

  it('takes a logo dropped on the page', async () => {
    await openPage({}, { 'POST /api/branding/logo': { city_title: 'Oakridge', has_city_logo: true, logo_version: 'b2' } });
    fireEvent.drop(screen.getByText(/^Drag & drop a city logo/), { dataTransfer: { files: [picture()] } });
    expect(await screen.findByText('City logo uploaded.', onPage)).toBeInTheDocument();
    expect(screen.getByAltText('City Logo')).toBeInTheDocument();
  });
});

describe('system updates', () => {
  const info = {
    repo: 'example/dockethall', current_commit: 'aaa1111', latest_commit: 'bbb2222', update_available: true, github_error: '', upgrade_supported: true,
    upgrade_status: { state: 'idle' }, recent_commits: [{ sha: 'bbb2222', full_sha: 'bbb2222ffff', message: 'Fix the fee table', date: '', url: '' }],
  };
  const UPDATES = '/api/system/updates';
  const openUpdates = (answer, props = {}) => openPage({}, { [UPDATES]: answer }, { at: '/app/preferences-general/updates', ...props });
  afterEach(() => vi.useRealTimers());

  it('is not offered to someone the server would refuse', async () => {
    await openUpdates(info, { user: { can_manage_infra: false } });
    expect(screen.queryByRole('tab', { name: 'System Updates' })).not.toBeInTheDocument();
    expect(calls('GET', UPDATES)).toHaveLength(0);
    expect(screen.getByRole('tab', { name: 'Identity & Footer' })).toHaveAttribute('aria-selected', 'true');
  });

  it('compares versions, and reports a failed check', async () => {
    const routes = await openUpdates(info);
    expect(screen.getByText('Update Available')).toBeInTheDocument();
    expect(screen.getByText('aaa1111')).toBeInTheDocument();
    expect(screen.getByRole('listitem', { hidden: true })).toHaveTextContent('bbb2222 — Fix the fee table');
    routes[UPDATES] = { ...info, current_commit: 'bbb2222', update_available: false };
    press('Check for Updates');
    expect(await screen.findByText('Up to Date')).toBeInTheDocument();
    routes[UPDATES] = new Error('Infrastructure access required');
    press('Check for Updates');
    expect(await screen.findByRole('alert')).toHaveTextContent('Infrastructure access required');
  });

  it('cannot upgrade a site that does not support it, or claim it is up to date when GitHub did not answer', async () => {
    await openUpdates({ ...info, latest_commit: 'unknown', update_available: false, github_error: 'Unable to reach GitHub API', upgrade_supported: false, recent_commits: [] });
    expect(screen.queryByRole('button', { name: 'Upgrade Now' })).not.toBeInTheDocument();
    expect(screen.queryByText('Up to Date')).not.toBeInTheDocument();
    expect(screen.getByText(/Unable to reach GitHub API/)).toBeInTheDocument();
  });

  it('upgrades only after confirming, then follows it until it is done', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] });
    const routes = await openUpdates(info, {});
    routes['POST /api/system/upgrade'] = new Error('An upgrade is already in progress.');
    window.confirm = vi.fn(() => false);
    press('Upgrade Now');
    await settle();
    expect(window.confirm).toHaveBeenCalledTimes(1);
    expect(writes()).toEqual([]);
    window.confirm = vi.fn(() => true);
    press('Upgrade Now');
    expect(await screen.findByRole('alert')).toHaveTextContent('An upgrade is already in progress.');

    routes['POST /api/system/upgrade'] = () => { routes[UPDATES] = { ...info, upgrade_status: { state: 'queued', message: 'Waiting for the host' } }; return { queued: true }; };
    press('Upgrade Now');
    expect(await screen.findByText(/queued — Waiting for the host/)).toBeInTheDocument();
    await settle(); // the page starts checking only after it has drawn this
    expect(screen.getByRole('button', { name: 'Upgrading…' })).toHaveAttribute('aria-disabled', 'true');
    routes[UPDATES] = { ...info, current_commit: 'bbb2222', update_available: false, upgrade_status: { state: 'done', message: '' } };
    await act(async () => { vi.advanceTimersByTime(3000); });
    expect(await screen.findByText('Up to Date')).toBeInTheDocument();
    const checks = calls('GET', UPDATES).length;
    await act(async () => { vi.advanceTimersByTime(9000); });
    expect(calls('GET', UPDATES)).toHaveLength(checks);
  });
});
