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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { AdoptToCodeForm, ArchiveToRecordsForm, InlineTemplateDocForm, InlineTextDocForm } from '../AgendaItemForms.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const FINAL = 'This agenda is published and cannot be changed. An administrator can reopen it.';
const agenda = { id: 7, title: 'June Meeting', meeting_date: '2030-06-04', items: [] };
const item = { id: 3, title: 'Elm St paving', ordinance_number: 'ORD-1' };
const ITEM = '/api/agendas/7/items/3';
let routes;

// A success message is on the page and, a moment later, in the screen reader region too.
const onPage = { ignore: 'script, style, [data-announcer] > *' };
const spoken = () => document.getElementById('cd-announcer-polite');

beforeEach(() => {
  mockApi.mockReset();
  routes = { '/api/agendas/7': agenda };
  serveApi(mockApi, routes);
});

const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name) => fireEvent.click(screen.getByRole('button', { name }));

describe('adding a text document', () => {
  const send = (onUploaded = vi.fn()) => {
    render(<InlineTextDocForm agendaId={7} itemId={3} onUploaded={onUploaded} />);
    fill('Document title (required)', ' Staff report ');
    fill('Document text content (required)', 'Pave two blocks.\n');
    click('Add Text Document');
    return onUploaded;
  };

  it('sends the text as typed, then clears the form', async () => {
    routes[`POST ${ITEM}/text-documents`] = agenda;
    const onUploaded = send();
    await waitFor(() => expect(onUploaded).toHaveBeenCalledWith(agenda));
    expect(sentBodies(mockApi, 'POST', `${ITEM}/text-documents`)).toEqual([{ title: 'Staff report', content: 'Pave two blocks.\n' }]);
    expect(screen.getByLabelText('Document text content (required)')).toHaveValue('');
  });

  it('keeps the text when the agenda is finalized', async () => {
    routes[`POST ${ITEM}/text-documents`] = new Error(FINAL);
    const onUploaded = send();
    expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
    expect(screen.getByLabelText('Document text content (required)')).toHaveValue('Pave two blocks.\n');
    expect(onUploaded).not.toHaveBeenCalled();
  });
});

describe('drafting a document from a template', () => {
  const TEMPLATES = '/api/agendas/doc-templates';
  const templates = [
    { id: 1, name: 'Plain resolution', doc_kind: 'resolution', description: '', body_template: 'WHEREAS {{title}}', is_system: true },
    { id: 2, name: 'Street ordinance', doc_kind: 'ordinance', description: '', body_template: 'BE IT ORDAINED', is_system: false },
  ];
  const open = async () => {
    routes[TEMPLATES] = templates;
    const onGenerated = vi.fn();
    render(<InlineTemplateDocForm agenda={agenda} item={item} onGenerated={onGenerated} />);
    expect(mockApi).not.toHaveBeenCalled();
    fireEvent.focus(screen.getByLabelText('Template'));
    await screen.findByRole('option', { name: 'Street ordinance (Ordinance)' });
    return onGenerated;
  };
  const body = () => screen.getByLabelText(/^Body \(supports/);

  it('starts with the first template and attaches the chosen one', async () => {
    const onGenerated = await open();
    await waitFor(() => expect(body()).toHaveValue('WHEREAS {{title}}'));
    fill('Template', '2');
    expect(body()).toHaveValue('BE IT ORDAINED');
    fill('Document Number', 'ORD-2');
    fill('Effective Date (optional)', '2030-07-01');
    routes[`POST ${ITEM}/generate-document`] = agenda;
    click('Generate & Attach PDF');
    await waitFor(() => expect(onGenerated).toHaveBeenCalledWith(agenda));
    expect(sentBodies(mockApi, 'POST', `${ITEM}/generate-document`)).toEqual([{
      doc_kind: 'ordinance', doc_number: 'ORD-2', title: 'Elm St paving', body: 'BE IT ORDAINED', effective_date: '2030-07-01',
    }]);
  });

  it('offers the next number of that kind for the year of the meeting', async () => {
    await open();
    fill('Template', '2');
    routes['/api/agendas/next-number?kind=ordinance&year=2030'] = { number: '2030-05' };
    click('Use Next Number');
    await waitFor(() => expect(screen.getByLabelText('Document Number')).toHaveValue('2030-05'));
    routes['/api/agendas/next-number?kind=ordinance&year=2030'] = new Error('No connection');
    click('Use Next Number');
    expect(await screen.findByRole('alert')).toHaveTextContent('No connection');
    expect(screen.getByLabelText('Document Number')).toHaveValue('2030-05');
  });

  it('keeps the draft when the agenda is finalized', async () => {
    const onGenerated = await open();
    fireEvent.change(body(), { target: { value: 'My draft' } });
    routes[`POST ${ITEM}/generate-document`] = new Error(FINAL);
    click('Generate & Attach PDF');
    expect(await screen.findByRole('alert')).toHaveTextContent(FINAL);
    expect(body()).toHaveValue('My draft');
    expect(onGenerated).not.toHaveBeenCalled();
  });

  const BODY = /^Body \(supports/;

  it('keeps what was typed while the templates were loading', async () => {
    let loaded;
    routes[TEMPLATES] = () => new Promise((resolve) => { loaded = () => resolve(templates); });
    render(<InlineTemplateDocForm agenda={agenda} item={item} onGenerated={vi.fn()} />);
    const body = screen.getByLabelText(BODY);
    fireEvent.focus(body);
    fireEvent.change(body, { target: { value: 'My own words' } });
    await waitFor(() => expect(loaded).toBeTruthy());
    loaded();
    await screen.findByRole('option', { name: 'Plain resolution (Resolution)' });
    expect(body).toHaveValue('My own words');
    expect(screen.getByLabelText('Template')).toHaveValue('');
  });

  it('asks before a template replaces typed text, and not when nothing was typed', async () => {
    routes[TEMPLATES] = templates;
    render(<InlineTemplateDocForm agenda={agenda} item={item} onGenerated={vi.fn()} />);
    const body = screen.getByLabelText(BODY);
    fireEvent.focus(body);
    await waitFor(() => expect(body).toHaveValue('WHEREAS {{title}}'));
    fill('Template', '2');
    await waitFor(() => expect(body).toHaveValue('BE IT ORDAINED'));
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.change(body, { target: { value: 'My own words' } });
    fill('Template', '1');
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(body).toHaveValue('My own words');
    fill('Template', '1');
    fireEvent.click(await screen.findByRole('button', { name: 'Replace Text' }));
    await waitFor(() => expect(body).toHaveValue('WHEREAS {{title}}'));
  });

  it('shows why the templates did not load and tries again on the next visit', async () => {
    routes[TEMPLATES] = new Error('Templates offline');
    render(<InlineTemplateDocForm agenda={agenda} item={item} onGenerated={vi.fn()} />);
    fireEvent.focus(screen.getByLabelText('Template'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Templates offline');
    routes[TEMPLATES] = templates;
    // Showing the error moves focus into the form, which may already have started another try.
    await waitFor(() => {
      fireEvent.click(screen.getByLabelText('Template'));
      expect(screen.getByRole('option', { name: 'Plain resolution (Resolution)' })).toBeInTheDocument();
    });
  });

  it('saves the draft as a new template under the name given', async () => {
    await open();
    fireEvent.change(body(), { target: { value: 'My draft' } });
    routes[`POST ${TEMPLATES}`] = { id: 3, name: 'Paving', doc_kind: 'resolution', body_template: 'My draft' };
    click('Save as New Template');
    let dialog = within(await screen.findByRole('dialog'));
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(apiCalls(mockApi, 'POST', TEMPLATES)).toHaveLength(0);
    click('Save as New Template');
    dialog = within(await screen.findByRole('dialog'));
    fireEvent.change(dialog.getByLabelText('New template name (required)'), { target: { value: ' Paving ' } });
    fireEvent.click(dialog.getByRole('button', { name: 'Save Template' }));
    expect(await screen.findByText('Saved template "Paving".', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Saved template "Paving".'));
    expect(sentBodies(mockApi, 'POST', TEMPLATES)).toEqual([{ name: 'Paving', doc_kind: 'resolution', description: '', body_template: 'My draft' }]);
    expect(screen.getByLabelText('Template')).toHaveValue('3');
  });

  it('updates the selected template, and shows a refusal', async () => {
    await open();
    fill('Template', '2');
    fireEvent.change(body(), { target: { value: 'Shorter' } });
    routes[`PATCH ${TEMPLATES}/2`] = new Error('Document template not found');
    click('Update Selected Template');
    expect(await screen.findByRole('alert')).toHaveTextContent('Document template not found');
    expect(body()).toHaveValue('Shorter');
    routes[`PATCH ${TEMPLATES}/2`] = { ...templates[1], body_template: 'Shorter' };
    click('Update Selected Template');
    expect(await screen.findByText('Updated template "Street ordinance".', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Updated template "Street ordinance".'));
    expect(sentBodies(mockApi, 'PATCH', `${TEMPLATES}/2`)[1]).toEqual({ doc_kind: 'ordinance', body_template: 'Shorter' });
  });
});

describe('adopting an ordinance into the code', () => {
  const PATH = `${ITEM}/adopt-to-code`;
  const open = async () => {
    // Staff see chapters that are not published yet, and with the public City Code card off.
    routes['/api/codification/admin'] = { chapters: [{ id: 5, code_prefix: '3', title: 'Streets' }, { id: 6, code_prefix: '4', title: 'Parks' }] };
    const onCodified = vi.fn();
    render(<AdoptToCodeForm agenda={agenda} item={item} onCodified={onCodified} />);
    fireEvent.focus(screen.getByLabelText('Code Chapter (required)'));
    await screen.findByRole('option', { name: '4 — Parks' });
    // Staff choose the chapter; none is chosen for them.
    expect(screen.getByLabelText('Code Chapter (required)')).toHaveValue('');
    fill('Code Chapter (required)', '6');
    fill('Section Number (required)', ' 4.05 ');
    return onCodified;
  };

  it('sends the section with the item\'s ordinance and meeting date, and an empty text to keep the old one', async () => {
    const onCodified = await open();
    routes[`POST ${PATH}`] = { action: 'updated', section_number: '4.05', ordinance_ref: 'ORD-1' };
    click('Adopt & Tag City Code');
    expect(await screen.findByText('Code section 4.05 updated and tagged with Ordinance ORD-1.', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Code section 4.05 updated and tagged with Ordinance ORD-1.'));
    expect(sentBodies(mockApi, 'POST', PATH)).toEqual([{
      chapter_id: 6, section_number: '4.05', section_title: 'Elm St paving', ordinance_number: 'ORD-1', effective_date: '2030-06-04', body: '',
    }]);
    await waitFor(() => expect(onCodified).toHaveBeenCalledWith(agenda));
  });

  it('says when the text shows before it takes effect', async () => {
    await open();
    fill('Effective Date', '2099-01-01');
    expect(screen.getByText(/marked as not in effect until/)).toBeInTheDocument();
    fill('Effective Date', '2020-01-01');
    expect(screen.queryByText(/marked as not in effect until/)).not.toBeInTheDocument();
  });

  it('shows why an item that did not pass is refused and keeps the text', async () => {
    const onCodified = await open();
    fill('Adopted Code Text', 'New text');
    routes[`POST ${PATH}`] = new Error('The recorded outcome shows this item did not pass.');
    click('Adopt & Tag City Code');
    expect(await screen.findByRole('alert')).toHaveTextContent('did not pass');
    expect(screen.getByLabelText('Adopted Code Text')).toHaveValue('New text');
    expect(screen.getByLabelText('Section Number (required)')).toHaveValue(' 4.05 ');
    expect(onCodified).not.toHaveBeenCalled();
  });
});

describe('archiving to public records', () => {
  const PATH = `${ITEM}/archive-to-records`;
  const open = (fields = { status: 'Finalized Agendas' }) => {
    const onArchived = vi.fn();
    render(<ArchiveToRecordsForm agenda={{ ...agenda, ...fields }} item={item} onArchived={onArchived} />);
    fill('Record Category', 'Contract');
    fill('Counterparty / Vendor (optional)', ' Oakridge Paving ');
    fill('Expiration Date (optional)', '2031-06-04');
    return onArchived;
  };

  it('sends the record and says how many files were copied', async () => {
    const onArchived = open();
    fireEvent.click(screen.getByLabelText('Publish to Public Records portal'));
    routes[`POST ${PATH}`] = { record_id: 9, title: 'Elm St paving', category: 'Contract', copied_files: 2 };
    click('Archive to Public Records');
    expect(await screen.findByText('Archived "Elm St paving" to Public Records (Contract, 2 attached files copied).', onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Archived "Elm St paving" to Public Records (Contract, 2 attached files copied).'));
    expect(sentBodies(mockApi, 'POST', PATH)).toEqual([{
      category: 'Contract', doc_number: 'ORD-1', title: 'Elm St paving', counterparty: 'Oakridge Paving',
      effective_date: '2030-06-04', expiration_date: '2031-06-04', is_public: false,
    }]);
    await waitFor(() => expect(onArchived).toHaveBeenCalledWith(agenda));
  });

  it('does not publish an item of a draft agenda', async () => {
    open({ status: 'Draft Agendas' });
    expect(screen.getByLabelText('Publish to Public Records portal')).toBeDisabled();
    expect(screen.getByText('Items can be published once the agenda is published.')).toBeInTheDocument();
    routes[`POST ${PATH}`] = { record_id: 9, title: 'Elm St paving', category: 'Contract', copied_files: 0 };
    click('Archive to Public Records');
    expect(await screen.findByText(/^Archived "Elm St paving"/, onPage)).toBeInTheDocument();
    await waitFor(() => expect(spoken()).toHaveTextContent('Archived "Elm St paving"'));
    expect(sentBodies(mockApi, 'POST', PATH)[0].is_public).toBe(false);
  });

  it('keeps the form and shows a refusal', async () => {
    const onArchived = open();
    routes[`POST ${PATH}`] = new Error('Insufficient permissions: records.manage required');
    click('Archive to Public Records');
    expect(await screen.findByRole('alert')).toHaveTextContent('records.manage required');
    expect(screen.getByLabelText('Counterparty / Vendor (optional)')).toHaveValue(' Oakridge Paving ');
    expect(onArchived).not.toHaveBeenCalled();
  });
});
