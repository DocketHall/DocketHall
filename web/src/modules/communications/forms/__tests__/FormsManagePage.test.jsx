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
import { ConfirmDialogHost } from '../../../../core/ConfirmDialog.jsx';
import { ToastProvider } from '../../../../core/toast.jsx';
import FormsManagePage from '../FormsManagePage.jsx';
import { findRowAction } from '../../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

describe('editing a saved form', () => {
  const field = (key) => ({ key, section: 'Form Details', label: `Question ${key}`, type: 'text', required: false });
  const forms = [
    { id: 1, title: 'Survey', form_kind: 'form', is_public: true, closes_at: '2030-01-01', fields: [field('a'), field('b'), field('c')] },
    { id: 2, title: 'Permit intake', form_kind: 'form', is_public: true, fields: [field('z')] },
  ];
  let failSubmissions;
  const patches = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH').map(([path, o]) => [path, JSON.parse(o.body)]);
  const show = (props) => render(<ToastProvider><FormsManagePage {...props} /></ToastProvider>);

  beforeEach(() => {
    failSubmissions = false;
    window.scrollTo = vi.fn();
    history.replaceState(null, '', '/app/forms-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return {};
      if (path === '/api/forms') return forms;
      if (failSubmissions) throw new Error('Server unavailable');
      if (path.startsWith('/api/forms/1/submissions')) {
        return [{ id: 10, submitter_name: 'Survey resident', status: 'new', responses: { a: 'Yes' }, created_at: '2030-01-01T00:00:00Z' }];
      }
      return [];
    });
  });

  it('calls a form past its closing date closed, not public', async () => {
    mockApi.mockImplementation(async (path) => (path === '/api/forms'
      ? [{ ...forms[0], is_closed: true }, forms[1], { ...forms[1], id: 3, title: 'Draft', is_public: false, is_closed: true }]
      : []));
    show();
    const row = async (name) => (await screen.findByText(name)).closest('tr');
    expect(await row('Survey')).toHaveTextContent('Closed');
    expect(await row('Permit intake')).toHaveTextContent('Public');
    expect(await row('Draft')).toHaveTextContent('Hidden');
  });

  it('updates the right question after an earlier one is removed', async () => {
    show();
    fireEvent.click(await findRowAction('Edit form Survey'));
    fireEvent.click(screen.getAllByRole('button', { name: /^Edit field:/ })[1]);
    fireEvent.click(screen.getByRole('button', { name: 'Remove question Question a' }));
    fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: 'Renamed b' } });
    fireEvent.click(screen.getByRole('button', { name: 'Update Question' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toHaveLength(1));
    const [path, body] = patches()[0];
    expect(path).toBe('/api/forms/1');
    expect(Object.keys(body)).toEqual(['fields']);
    expect(body.fields.map((f) => [f.key, f.label])).toEqual([['b', 'Renamed b'], ['c', 'Question c']]);
  });

  it('holds one date question to another, even with the same label', async () => {
    show();
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    const add = (label) => {
      fireEvent.change(screen.getByLabelText('Field format'), { target: { value: 'date' } });
      fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: label } });
    };
    add('Date');
    expect(screen.queryByLabelText('Not before')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: '+ Add Question' }));
    await screen.findByText('(Date)');
    add('Date');
    fireEvent.change(screen.getByLabelText('Not before'), { target: { value: 'date' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Add Question' }));
    expect(screen.getByText('(Date, not before Date)')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toHaveLength(1));
    expect(patches()[0][1].fields.slice(1).map((f) => [f.key, f.not_before])).toEqual([['date', undefined], ['date_3', 'date']]);
  });

  it('marks a question without words', async () => {
    show();
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: '  ' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Add Question' }));
    await waitFor(() => expect(screen.getByLabelText('Question / Field Label')).toHaveAttribute('aria-invalid', 'true'));
  });

  it('offers questions about the sender and says what they are for', async () => {
    show();
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    fireEvent.change(screen.getByLabelText('Field format'), { target: { value: 'phone' } });
    expect(screen.getByText(/For somebody else, such as an emergency contact, use Short Text/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: 'Your phone' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toHaveLength(1));
    expect(patches()[0][1].fields[1]).toMatchObject({ label: 'Your phone', type: 'phone' });
  });

  it('clears only the closing date and leaves the form address after saving', async () => {
    history.replaceState(null, '', '/app/forms-manage/1');
    show();
    await screen.findByRole('button', { name: 'Save Form' });
    fireEvent.change(screen.getByLabelText('Closes After Date'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toEqual([['/api/forms/1', { closes_at: null }]]));
    await waitFor(() => expect(location.pathname).toBe('/app/forms-manage'));
  });

  it('keeps the form and the question being typed when the server refuses them', async () => {
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method === 'PATCH') throw new Error('Titles must differ');
      return answer(path, opts);
    });
    show();
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Survey' } });
    fireEvent.change(screen.getByLabelText('Question / Field Label'), { target: { value: 'Height' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Titles must differ');
    expect(screen.getByLabelText('Title (required)')).toHaveValue('Survey');
    expect(screen.getByLabelText('Question / Field Label')).toHaveValue('Height');
    expect(screen.getByText('Form Questions (1)')).toBeInTheDocument();

    mockApi.mockImplementation(answer);
    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));
    await waitFor(() => expect(patches()).toHaveLength(2));
    expect(patches()[1][1]).toEqual({ title: 'Survey', fields: [field('z'), expect.objectContaining({ key: 'height', label: 'Height' })] });
  });

  it('asks before a question that was not added is lost, and not after only looking at one', async () => {
    render(<ToastProvider><FormsManagePage /><ConfirmDialogHost /></ToastProvider>);
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    fireEvent.click(screen.getByRole('button', { name: 'Edit field: Question z' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await findRowAction('Edit form Permit intake'));
    fireEvent.change(await screen.findByLabelText('Question / Field Label'), { target: { value: 'Height' } });
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    await findRowAction('Edit form Permit intake');
    expect(patches()).toEqual([]);
  });

  it('never shows one form\'s responses under another title', async () => {
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Responses for Survey' }));
    expect(await screen.findByText('Survey resident')).toBeInTheDocument();
    expect(screen.getByText('Question a:')).toBeInTheDocument();
    failSubmissions = true;
    fireEvent.click(screen.getByRole('button', { name: 'Responses for Permit intake' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    expect(screen.queryByText('Survey resident')).toBeNull();
    failSubmissions = false;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('No submissions yet.')).toBeInTheDocument();
  });

  it('closes the responses and their address together', async () => {
    history.replaceState(null, '', '/app/forms-manage/1/submissions');
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    expect(location.pathname).toBe('/app/forms-manage');
    expect(screen.queryByText('Survey resident')).toBeNull();
  });
});

describe('building forms and reading responses', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('lists forms and loads submissions for a form', async () => {
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/forms') {
        return [
          {
            id: 5,
            title: 'Park Improvement Survey',
            slug: 'park-survey',
            form_kind: 'form',
            is_public: true,
            submission_count: 1,
            fields: [{ key: 'priority', label: 'Top Priority', type: 'text', required: true }],
          },
        ];
      }
      if (path.startsWith('/api/forms/5/submissions?')) {
        return [
          {
            id: 100,
            created_at: '2026-12-01T12:00:00Z',
            submitter_name: 'Resident',
            status: 'new',
            responses: { priority: 'More shade trees' },
          },
        ];
      }
      return [];
    });

    render(<FormsManagePage />);

    await waitFor(() => {
      expect(screen.getByText('Park Improvement Survey')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /responses/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/forms/5/submissions?limit=500&offset=0');
      expect(screen.getByText(/More shade trees/i)).toBeInTheDocument();
    });
  });

  it('marks the responses that were not emailed', async () => {
    const response = (id, forward_status) => ({ id, forward_status, submitter_name: `Resident ${id}`, status: 'new', responses: {} });
    mockApi.mockImplementation(async (path) => {
      if (path === '/api/forms') return [{ id: 5, title: 'Survey', slug: 'survey', form_kind: 'form', is_public: true, fields: [] }];
      return path.startsWith('/api/forms/5/submissions?')
        ? [response(1, 'waiting'), response(2, 'not_sent'), response(3, 'sent'), response(4, '')]
        : [];
    });
    render(<FormsManagePage />);
    fireEvent.click(await screen.findByRole('button', { name: /responses/i }));
    const row = async (id) => (await screen.findByText(`Resident ${id}`)).closest('tr');
    expect(await row(1)).toHaveTextContent('Waiting to be forwarded by email');
    expect(await row(2)).toHaveTextContent('Not forwarded by email');
    expect(await row(3)).not.toHaveTextContent('forwarded');
    expect(await row(4)).not.toHaveTextContent('forwarded');
  });

  it('auto-commits pending question and options when saving a new form/poll', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [];
      if (path === '/api/forms' && opts?.method === 'POST') return { id: 9 };
      return [];
    });

    history.replaceState(null, '', '/app/forms-manage/create');
    render(<FormsManagePage />);

    fireEvent.change(screen.getByLabelText(/Title \(required\)/i), {
      target: { value: "choose Oakridge's mascot" },
    });
    fireEvent.change(screen.getByLabelText(/Type/i), {
      target: { value: 'poll' },
    });
    const typeSelects = screen.getAllByRole('combobox');
    fireEvent.change(typeSelects[1], { target: { value: 'radio' } });
    fireEvent.change(screen.getByPlaceholderText(/Question \/ Field Label/i), {
      target: { value: 'Favorite squirrel color?' },
    });
    fireEvent.change(screen.getByPlaceholderText('Option 1'), { target: { value: 'red' } });
    fireEvent.change(screen.getByPlaceholderText('Option 2'), { target: { value: 'gray' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Add Option' }));
    fireEvent.change(screen.getByPlaceholderText('Option 3'), { target: { value: 'black' } });

    fireEvent.click(screen.getByRole('button', { name: 'Create Form' }));

    await waitFor(() => {
      const postCall = mockApi.mock.calls.find(([p, o]) => p === '/api/forms' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      const body = JSON.parse(postCall[1].body);
      expect(body.fields).toHaveLength(1);
      expect(body.fields[0].label).toBe('Favorite squirrel color?');
      expect(body.fields[0].type).toBe('radio');
      expect(body.fields[0].options).toEqual(['red', 'gray', 'black']);
    });
  });

  it('allows editing an existing question and saving updated options', async () => {
    const existing = {
      id: 6,
      title: "choose Oakridge's mascot",
      slug: 'choose-oakridge-s-mascot',
      form_kind: 'poll',
      is_public: true,
      submission_count: 0,
      fields: [
        {
          key: 'favorite_squirrel',
          section: 'Form Details',
          label: 'Favorite squirrel?',
          type: 'radio',
          required: false,
          options: ['red', 'gray'],
        },
      ],
    };
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [existing];
      if (path === '/api/forms/6' && opts?.method === 'PATCH') return existing;
      return [];
    });

    render(<FormsManagePage />);
    await waitFor(() => {
      expect(screen.getByText("choose Oakridge's mascot")).toBeInTheDocument();
    });

    fireEvent.click(await findRowAction(/edit form/i));
    const editButtons = screen.getAllByRole('button', { name: /^Edit field:/ });
    fireEvent.click(editButtons[0]);

    const opt1 = screen.getByPlaceholderText('Option 1');
    const opt2 = screen.getByPlaceholderText('Option 2');
    expect(opt1.value).toBe('red');
    expect(opt2.value).toBe('gray');
    fireEvent.click(screen.getByRole('button', { name: '+ Add Option' }));
    fireEvent.change(screen.getByPlaceholderText('Option 3'), { target: { value: 'black' } });

    fireEvent.click(screen.getByRole('button', { name: 'Save Form' }));

    await waitFor(() => {
      const patchCall = mockApi.mock.calls.find(([p, o]) => p === '/api/forms/6' && o?.method === 'PATCH');
      expect(patchCall).toBeTruthy();
      const body = JSON.parse(patchCall[1].body);
      expect(body.fields).toHaveLength(1);
      expect(body.fields[0].options).toEqual(['red', 'gray', 'black']);
    });
  });

  it('warns and aborts save when options are entered without a question label', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [];
      return [];
    });

    history.replaceState(null, '', '/app/forms-manage/create');
    render(<FormsManagePage />);

    fireEvent.change(screen.getByLabelText(/Title \(required\)/i), {
      target: { value: 'Mascot Poll' },
    });
    const typeSelects = screen.getAllByRole('combobox');
    fireEvent.change(typeSelects[1], { target: { value: 'radio' } });
    fireEvent.change(screen.getByPlaceholderText('Option 1'), { target: { value: 'red' } });
    fireEvent.change(screen.getByPlaceholderText('Option 2'), { target: { value: 'gray' } });

    fireEvent.click(screen.getByRole('button', { name: 'Create Form' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Please enter a Question / Field Label for your options before saving.');
    const postCalls = mockApi.mock.calls.filter(([p, o]) => p === '/api/forms' && o?.method === 'POST');
    expect(postCalls).toHaveLength(0);
  });

  it('persists dropdown (select) options on create', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [];
      if (path === '/api/forms' && opts?.method === 'POST') return { id: 10 };
      return [];
    });

    history.replaceState(null, '', '/app/forms-manage/create');
    render(<FormsManagePage />);

    fireEvent.change(screen.getByLabelText(/Title \(required\)/i), {
      target: { value: 'Squirrel Survey' },
    });
    const typeSelects = screen.getAllByRole('combobox');
    fireEvent.change(typeSelects[1], { target: { value: 'select' } });
    fireEvent.change(screen.getByPlaceholderText(/Question \/ Field Label/i), {
      target: { value: 'Preferred Squirrel' },
    });
    fireEvent.change(screen.getByPlaceholderText('Option 1'), { target: { value: 'Red' } });
    fireEvent.change(screen.getByPlaceholderText('Option 2'), { target: { value: 'Gray' } });
    fireEvent.click(screen.getByRole('button', { name: '+ Add Option' }));
    fireEvent.change(screen.getByPlaceholderText('Option 3'), { target: { value: 'Fox' } });

    fireEvent.click(screen.getByRole('button', { name: 'Create Form' }));

    await waitFor(() => {
      const postCall = mockApi.mock.calls.find(([p, o]) => p === '/api/forms' && o?.method === 'POST');
      expect(postCall).toBeTruthy();
      const body = JSON.parse(postCall[1].body);
      expect(body.fields[0].type).toBe('select');
      expect(body.fields[0].options).toEqual(['Red', 'Gray', 'Fox']);
    });
  });
});
