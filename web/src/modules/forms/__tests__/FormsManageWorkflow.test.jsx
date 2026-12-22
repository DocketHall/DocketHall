import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import FormsManagePage from '../FormsManagePage.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => mockToast,
}));

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({
  default: () => <div data-testid="notifications-card" />,
}));

describe('FormsManagePage workflow', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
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
            fields: [{ id: 'priority', label: 'Top Priority', type: 'text', required: true }],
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
            data: undefined,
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

  it('auto-commits pending question and options when saving a new form/poll', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [];
      if (path === '/api/forms' && opts?.method === 'POST') return { id: 9 };
      return [];
    });

    render(<FormsManagePage initialTab="create" />);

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

    fireEvent.click(screen.getByRole('button', { name: /edit form/i }));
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

    render(<FormsManagePage initialTab="create" />);

    fireEvent.change(screen.getByLabelText(/Title \(required\)/i), {
      target: { value: 'Mascot Poll' },
    });
    const typeSelects = screen.getAllByRole('combobox');
    fireEvent.change(typeSelects[1], { target: { value: 'radio' } });
    fireEvent.change(screen.getByPlaceholderText('Option 1'), { target: { value: 'red' } });
    fireEvent.change(screen.getByPlaceholderText('Option 2'), { target: { value: 'gray' } });

    fireEvent.click(screen.getByRole('button', { name: 'Create Form' }));

    expect(screen.getByRole('alert')).toHaveTextContent('Please enter a Question / Field Label for your options before saving.');
    const postCalls = mockApi.mock.calls.filter(([p, o]) => p === '/api/forms' && o?.method === 'POST');
    expect(postCalls).toHaveLength(0);
  });

  it('persists dropdown (select) options on create', async () => {
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/forms' && !opts) return [];
      if (path === '/api/forms' && opts?.method === 'POST') return { id: 10 };
      return [];
    });

    render(<FormsManagePage initialTab="create" />);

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
