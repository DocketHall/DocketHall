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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { browserRejections } from '../../../test/unhandled.js';
import { ApiError } from '../../../core/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import { refresh } from '../../../core/loaded.js';
import AgendaPrefsPage from '../AgendaPrefsPage.jsx';
import { itHasAnAddress } from '../../../test/editAddress.js';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const sent = (method) => mockApi.mock.calls
  .filter(([, opts]) => opts?.method === method)
  .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
const CATEGORIES = [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }];
const agendas = [
  { id: 1, title: 'March Meeting', body: 'City Council', meeting_date: '2020-03-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
  { id: 2, title: 'April Meeting', body: 'City Council', meeting_date: '2099-04-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
];
let routes;

beforeEach(() => {
  mockApi.mockReset();
  routes = {
    'GET /api/agendas': () => agendas,
    'GET /api/agendas/preferences': () => ({
      bodies: ['City Council'], sections: ['Consent'], categories: CATEGORIES, posting_notice_hours: 72,
      meeting_time: 'half past six', city_name: 'Testville', include_page_numbers: true,
    }),
  };
  mockApi.mockImplementation(async (path, opts = {}) => {
    const route = routes[`${opts.method || 'GET'} ${path}`];
    return route ? route(opts) : [];
  });
});

afterEach(() => { vi.useRealTimers(); });

// A success message is on the page and, a moment later, in the screen reader region too.
const onPage = { ignore: 'script, style, [data-announcer] > *' };
const spoken = () => document.getElementById('cd-announcer-polite');

describe('agenda preferences', () => {
  it('sends only what changed and keeps an unreadable meeting time', async () => {
    routes['PUT /api/agendas/preferences'] = ({ body }) => ({ ...routes['GET /api/agendas/preferences'](), ...JSON.parse(body) });
    render(<AgendaPrefsPage />);
    fireEvent.change(await screen.findByLabelText('City Name'), { target: { value: 'Newville' } });
    expect(screen.getByText(/half past six/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save Preferences' }));
    await screen.findByText('Preferences saved.', onPage);
    await waitFor(() => expect(spoken()).toHaveTextContent('Preferences saved.'));
    expect(sent('PUT')).toEqual([['/api/agendas/preferences', { city_name: 'Newville' }]]);
  });

  it('keeps what is being typed when the assistant has changed something', async () => {
    render(<AgendaPrefsPage />);
    fireEvent.change(await screen.findByLabelText('City Name'), { target: { value: 'Newville' } });
    await act(async () => { refresh(); });
    expect(screen.getByLabelText('City Name')).toHaveValue('Newville');
  });

  it('offers no form to save when the preferences did not load', async () => {
    routes['GET /api/agendas/preferences'] = () => { throw new Error('Preferences offline'); };
    render(<AgendaPrefsPage />);
    expect(await screen.findByText('Preferences offline')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save Preferences' })).not.toBeInTheDocument();
  });
});

describe('changing agenda settings', () => {
  const PREFS = '/api/agendas/preferences';
  const TEMPLATES = '/api/agendas/templates';
  const DOC_TEMPLATES = '/api/agendas/doc-templates';
  const saved = {
    include_item_cover_sheets: true, include_page_numbers: false, city_name: 'Oakridge', meeting_location: 'Town Hall', meeting_time: '18:00',
    other_notes: '', footer_disclosures: '', bodies: ['Town Council', 'Planning Board'], proposal_bodies: ['Town Council'], sections: ['Consent', 'New Business'],
    categories: [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }], posting_notice_hours: 72,
  };
  let meetingTemplates;
  let docTemplates;
  let table;
  let restore;

  beforeEach(() => {
    window.history.replaceState(null, '', '/');
    restore = browserRejections();
    meetingTemplates = [{ id: 1, name: 'Regular', body: 'Town Council', meeting_time: '18:00', items: [], item_count: 4 }];
    docTemplates = [
      { id: 1, name: 'Plain resolution', doc_kind: 'resolution', description: 'Built in', body_template: 'WHEREAS', is_system: true },
      { id: 2, name: 'Street ordinance', doc_kind: 'ordinance', description: '', body_template: 'BE IT ORDAINED', is_system: false },
    ];
    table = {
      [PREFS]: saved,
      [TEMPLATES]: () => meetingTemplates,
      [DOC_TEMPLATES]: () => docTemplates,
      [`PUT ${PREFS}`]: ({ body }) => ({ ...saved, ...JSON.parse(body) }),
    };
    serveApi(mockApi, table);
  });
  afterEach(() => restore());

  const button = (name) => screen.getByRole('button', { name });
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  const open = async (tab, ready) => {
    render(<ToastProvider><AgendaPrefsPage /></ToastProvider>, { at: tab && `/app/preferences-agenda/${tab}` });
    await screen.findByRole('button', { name: ready });
  };
  const save = () => fireEvent.click(button('Save Preferences'));

  it('loads the settings on Try again', async () => {
    table[PREFS] = new Error('Preferences offline');
    render(<AgendaPrefsPage />);
    await screen.findByText('Preferences offline');
    table[PREFS] = saved;
    fireEvent.click(button('Try Again'));
    expect(await screen.findByLabelText('City Name')).toHaveValue('Oakridge');
  });

  it('sends nothing when nothing changed', async () => {
    await open('cover', 'Save Preferences');
    save();
    expect(await screen.findByText('No changes to save.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('No changes to save.'));
    expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([]);
  });

  it('saves the cover sheet, page number, time and notice settings', async () => {
    await open('cover', 'Save Preferences');
    fireEvent.click(screen.getByRole('checkbox', { name: /Include a cover sheet/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Add agenda page numbers/ }));
    fill('Meeting Location', ' Library ');
    fill('Meeting Time', '19:30');
    fill('Other Notes / Standing Information', 'Three minutes each');
    fill('Page Footer / Accessibility & Legal Disclosures', 'Ask for aids');
    const notice = screen.getByRole('spinbutton', { name: /^Open-Meeting Posting Notice Window \(hours, 0 disables\)/ });
    expect(notice).toBeRequired(); // blank would have turned the warning off
    fireEvent.change(notice, { target: { value: '0' } });
    fill('Official Newspaper', ' Oakridge Press ');
    fill(/^Hearing Notice \(days before the hearing/, '14');
    fill('Closing Words of Ordinance Notices', 'As the law asks.');
    fill(/^City Code Updated Within/, '20');
    save();
    expect(await screen.findByText('Preferences saved.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Preferences saved.'));
    expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([{
      include_item_cover_sheets: false, include_page_numbers: true, meeting_location: 'Library', meeting_time: '19:30',
      other_notes: 'Three minutes each', footer_disclosures: 'Ask for aids', posting_notice_hours: 0,
      official_newspaper: 'Oakridge Press', hearing_notice_days: 14, ordinance_notice_closing: 'As the law asks.', code_update_days: 20,
    }]);
    save();
    expect(await screen.findByText('No changes to save.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('No changes to save.'));
  });

  it('says that a final category publishes the agenda', async () => {
    await open('structure', 'Save Preferences');
    expect(screen.getByText(/Moving an agenda into a category marked .Final. publishes it/)).toBeInTheDocument();
    expect(screen.getByLabelText('Final: Finalized Agendas')).toBeChecked();
  });

  it('adds and removes bodies, sections and categories, and ignores duplicates', async () => {
    await open('structure', 'Save Preferences');
    fill('Add governing body (e.g. Finance Committee)', ' Parks Board ');
    fireEvent.click(button('Add Body'));
    fill('Add governing body (e.g. Finance Committee)', 'Town Council');
    fireEvent.keyDown(screen.getByLabelText('Add governing body (e.g. Finance Committee)'), { key: 'Enter' });
    fireEvent.click(button('Remove Planning Board'));
    fill('Add section (e.g. Executive Session)', 'Closed Session');
    fireEvent.keyDown(screen.getByLabelText('Add section (e.g. Executive Session)'), { key: 'Enter' });
    fill('Add section (e.g. Executive Session)', 'New Business');
    fireEvent.click(button('Add Section'));
    fireEvent.click(button('Remove Consent'));
    fill('Add category (e.g. Archived Agendas)', 'Posted');
    fireEvent.click(screen.getByLabelText('Final: new category'));
    fireEvent.click(button('Add Category'));
    fireEvent.click(screen.getByLabelText('Final: In-Progress Agendas'));
    fireEvent.click(button('Remove Finalized Agendas'));
    expect(screen.getByLabelText('Final: new category')).not.toBeChecked();
    expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([]);
    save();
    await screen.findByText('Preferences saved.', onPage);
    await waitFor(() => expect(spoken()).toHaveTextContent('Preferences saved.'));
    expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([{
      bodies: ['Town Council', 'Parks Board'],
      proposal_bodies: ['Town Council'],
      sections: ['New Business', 'Closed Session'],
      categories: [{ name: 'In-Progress Agendas', warn_on_leave: true }, { name: 'Posted', warn_on_leave: true }],
    }]);
  });

  it('chooses the bodies that take proposals', async () => {
    await open('structure', 'Save Preferences');
    const taking = () => within(screen.getByRole('group', { name: 'Bodies that take proposals' })).getAllByRole('checkbox').map((b) => [b.parentElement.textContent, b.checked]);
    expect(taking()).toEqual([['Town Council', true], ['Planning Board', false]]);
    fireEvent.click(screen.getByLabelText('Planning Board'));
    save();
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([{ proposal_bodies: ['Town Council', 'Planning Board'] }]));
  });

  it('a new council takes proposals, another body does not, and a removed one is gone', async () => {
    await open('structure', 'Save Preferences');
    for (const name of ['Youth Council', 'Parks Board']) {
      fill('Add governing body (e.g. Finance Committee)', name);
      fireEvent.click(button('Add Body'));
    }
    fireEvent.click(button('Remove Town Council'));
    save();
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([{
      bodies: ['Planning Board', 'Youth Council', 'Parks Board'], proposal_bodies: ['Youth Council'],
    }]));
  });

  it('says so when a new council takes none', async () => {
    await open('structure', 'Save Preferences');
    fill('Add governing body (e.g. Finance Committee)', 'Youth Council');
    fireEvent.click(button('Add Body'));
    fireEvent.click(screen.getByLabelText('Youth Council'));
    save();
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', PREFS)).toEqual([{
      bodies: ['Town Council', 'Planning Board', 'Youth Council'], proposal_bodies: ['Town Council'],
    }]));
  });

  it.each([
    ['Add governing body (e.g. Finance Committee)', 'Add Body', 'town council', 'Type the name of the body first.', '"Town Council" is already on the list.'],
    ['Add section (e.g. Executive Session)', 'Add Section', 'New Business', 'Type the name of the section first.', '"New Business" is already on the list.'],
    ['Add category (e.g. Archived Agendas)', 'Add Category', 'Finalized Agendas', 'Type the name of the category first.', '"Finalized Agendas" is already on the list.'],
  ])('says why a name was not added: %s', async (box, add, taken, blank, duplicate) => {
    await open('structure', 'Save Preferences');
    fireEvent.click(button(add));
    expect(screen.getByRole('alert')).toHaveTextContent(blank);
    expect(screen.getByLabelText(box)).toHaveAccessibleDescription(blank);
    fill(box, taken);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    fireEvent.keyDown(screen.getByLabelText(box), { key: 'Enter' });
    expect(screen.getByRole('alert')).toHaveTextContent(duplicate);
    expect(screen.getByLabelText(box)).toHaveValue(taken);
  });

  it('does not offer to remove the last body or category', async () => {
    table[PREFS] = { ...saved, bodies: ['Town Council'], categories: [saved.categories[0]] };
    await open('structure', 'Save Preferences');
    expect(screen.queryByRole('button', { name: 'Remove Town Council' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove In-Progress Agendas' })).not.toBeInTheDocument();
  });

  it('keeps the changes when the server refuses to remove a category in use', async () => {
    const refusal = 'Cannot remove category "Finalized Agendas" while 2 agendas are assigned to it';
    table[`PUT ${PREFS}`] = new ApiError(refusal, 400);
    await open('structure', 'Save Preferences');
    fill('Add section (e.g. Executive Session)', 'Closed Session');
    fireEvent.click(button('Add Section'));
    fireEvent.click(button('Remove Finalized Agendas'));
    save();
    expect(await screen.findByRole('alert')).toHaveTextContent(refusal);
    expect(button('Remove Closed Session')).toBeInTheDocument();
    expect(screen.queryByText('Preferences saved.', onPage)).not.toBeInTheDocument();
  });

  describe('meeting templates', () => {
    const DELETE = 'Delete template Regular';

    it('lists templates and deletes one', async () => {
      table[`DELETE ${TEMPLATES}/1`] = () => { meetingTemplates = []; return { deleted: true, id: 1 }; };
      await open('templates', DELETE);
      expect(within(screen.getByRole('table', { name: 'Meeting Templates' })).getByRole('cell', { name: '4' })).toBeInTheDocument();
      fireEvent.click(button(DELETE));
      expect(await screen.findByText('No saved meeting templates.')).toBeInTheDocument();
      expect(screen.getByRole('tab', { name: 'Meeting Templates (0)' })).toBeInTheDocument();
    });

    it('shows a refused delete and keeps the template', async () => {
      table[`DELETE ${TEMPLATES}/1`] = new ApiError('Not available in the demo', 403);
      await open('templates', DELETE);
      fireEvent.click(button(DELETE));
      expect(await screen.findByRole('alert')).toHaveTextContent('Not available in the demo');
      expect(button(DELETE)).toBeInTheDocument();
    });

    it('shows why the templates did not load and tries again', async () => {
      table[TEMPLATES] = new Error('Templates offline');
      render(<AgendaPrefsPage />, { at: '/app/preferences-agenda/templates' });
      expect(await screen.findByText('Templates offline')).toBeInTheDocument();
      expect(screen.queryByText('No saved meeting templates.')).not.toBeInTheDocument();
      table[TEMPLATES] = meetingTemplates;
      fireEvent.click(button('Try Again'));
      expect(await screen.findByRole('button', { name: DELETE })).toBeInTheDocument();
    });
  });

  describe('document templates', () => {
    const DELETE = 'Delete Street ordinance';

    it('never offers to delete a built-in template', async () => {
      await open('templates', 'Edit Plain resolution');
      expect(screen.queryByRole('button', { name: 'Delete Plain resolution' })).not.toBeInTheDocument();
      expect(button(DELETE)).toBeInTheDocument();
    });

    it('loads the templates on Try again', async () => {
      const saved = table[DOC_TEMPLATES];
      table[DOC_TEMPLATES] = new Error('Templates offline');
      render(<AgendaPrefsPage />, { at: '/app/preferences-agenda/templates' });
      const problem = (await screen.findByText('Templates offline')).closest('[role="alert"]');
      table[DOC_TEMPLATES] = saved;
      fireEvent.click(within(problem).getByRole('button', { name: 'Try Again' }));
      expect(await screen.findByRole('button', { name: DELETE })).toBeInTheDocument();
      expect(screen.queryByText('Templates offline')).not.toBeInTheDocument();
    });

    it('saves an edited template, and keeps the edit when refused', async () => {
      table[`PATCH ${DOC_TEMPLATES}/2`] = new ApiError('Template name and body cannot be empty', 400);
      await open('templates', 'Edit Street ordinance');
      fireEvent.click(button('Edit Street ordinance'));
      fill('Name (required)', 'Road ordinance');
      fireEvent.change(document.getElementById('agendaprefspage-kind'), { target: { value: 'memo' } });
      fireEvent.click(button('Save Template'));
      expect(await screen.findByRole('alert')).toHaveTextContent('Template name and body cannot be empty');
      expect(screen.getByLabelText('Name (required)')).toHaveValue('Road ordinance');
      table[`PATCH ${DOC_TEMPLATES}/2`] = ({ body }) => { docTemplates = [docTemplates[0], { ...docTemplates[1], ...JSON.parse(body) }]; return docTemplates[1]; };
      fireEvent.click(button('Save Template'));
      expect(await screen.findByText('Saved "Road ordinance".')).not.toHaveAttribute('role');
      await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Saved "Road ordinance".'));
      expect(await screen.findByRole('button', { name: 'Edit Road ordinance' })).toBeInTheDocument();
      expect(sentBodies(mockApi, 'PATCH', `${DOC_TEMPLATES}/2`)[1]).toEqual({ name: 'Road ordinance', doc_kind: 'memo' });
    });

    it('drops an edit that is cancelled', async () => {
      await open('templates', 'Edit Street ordinance');
      fireEvent.click(button('Edit Street ordinance'));
      fill('Name (required)', 'Road ordinance');
      fireEvent.click(button('Cancel'));
      expect(button('Edit Street ordinance')).toBeInTheDocument();
      expect(apiCalls(mockApi, 'PATCH', `${DOC_TEMPLATES}/2`)).toHaveLength(0);
    });

    it('creates a template, and keeps the text when refused', async () => {
      table[`POST ${DOC_TEMPLATES}`] = new ApiError('Template name and body are required', 400);
      await open('templates', 'Edit Street ordinance');
      fill('Template Name (required)', ' Budget ');
      fireEvent.change(document.getElementById('agendaprefspage-kind-2'), { target: { value: 'memo' } });
      fill('Template Body (required)', 'To: Council');
      fireEvent.click(screen.getByText('Create Template'));
      expect(await screen.findByText('Template name and body are required')).toBeInTheDocument();
      expect(screen.getByLabelText('Template Body (required)')).toHaveValue('To: Council');
      table[`POST ${DOC_TEMPLATES}`] = () => { docTemplates = [...docTemplates, { ...docTemplates[1], id: 3, name: 'Budget' }]; return docTemplates[2]; };
      fireEvent.click(screen.getByText('Create Template'));
      expect(await screen.findByRole('button', { name: 'Edit Budget' })).toBeInTheDocument();
      expect(screen.getByText('Created document template.', { selector: '.ok-msg' })).not.toHaveAttribute('role');
      await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent('Created document template.'));
      expect(sentBodies(mockApi, 'POST', DOC_TEMPLATES)[1]).toEqual({ name: 'Budget', doc_kind: 'memo', body_template: 'To: Council' });
      expect(screen.getByLabelText('Template Name (required)')).toHaveValue('');
    });

    it('deletes a template', async () => {
      table[`DELETE ${DOC_TEMPLATES}/2`] = () => { docTemplates = docTemplates.slice(0, 1); return { deleted: true, id: 2 }; };
      await open('templates', DELETE);
      fireEvent.click(button(DELETE));
      await waitFor(() => expect(screen.queryByRole('button', { name: DELETE })).not.toBeInTheDocument());
    });
  });
});

describe('the address of a document template being edited', () => {
  const show = () => {
    serveApi(mockApi, {
      '/api/agendas/templates': [],
      '/api/agendas/doc-templates': [{ id: 2, name: 'Street ordinance', doc_kind: 'ordinance', description: '', body_template: 'BE IT ORDAINED', is_system: false }],
    });
    render(<ToastProvider><AgendaPrefsPage /></ToastProvider>);
  };
  itHasAnAddress({
    base: '/app/preferences-agenda/templates', edit: 'template-2', show, form: 'Name (required)',
    press: async () => fireEvent.click(await screen.findByRole('button', { name: 'Edit Street ordinance' })),
  });
});
