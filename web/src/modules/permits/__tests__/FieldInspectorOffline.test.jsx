import React from 'react';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { forgetLoaded } from '../../../core/loaded.js';
import FieldInspectorPage from '../FieldInspectorPage.jsx';
import { NotConfirmed } from '../../../core/http.js';

const mockApi = vi.fn();
const stored = vi.hoisted(() => new Map());
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/fieldPhotoStore.js', () => ({
  fieldPhotoStore: {
    put: async (p) => { stored.set(p.id, p); },
    remove: async (id) => { stored.delete(id); },
    list: async (scope) => [...stored.values()].filter((p) => p.scope === scope),
  },
}));

const me = { id: 5, username: 'inspector' };
const draftsKey = `dockethall_inspector_drafts_v2_${location.host}_5`;
const readDrafts = () => JSON.parse(localStorage.getItem(draftsKey) || '{}');
const inspection = {
  id: 101, permit_id: 55, permit_number: 'PRM-55', property_address: '1 Elm', inspection_type: 'Framing', result: 'scheduled',
  checklist: [{ item: 'Hurricane ties', status: 'pending' }],
};
const rejected = Object.assign(new Error('Inspection is locked'), { status: 409 });
const offline = new TypeError('Failed to fetch');
const PATCH = '/api/permits/55/inspections/101';
const DOCS = '/api/permits/55/documents';
const sentTo = (path) => mockApi.mock.calls.filter(([p, o]) => p === path && o?.method);
let answers;

beforeEach(() => {
  localStorage.clear();
  stored.clear();
  answers = {};
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts) => {
    if (!opts) return path.includes('/queue') ? [inspection] : [];
    return answers[path] ? answers[path](opts) : {};
  });
});

afterEach(() => vi.restoreAllMocks());

async function open() {
  render(<FieldInspectorPage me={me} />, { at: '/app/field-inspector/scheduled' });
  fireEvent.click(await screen.findByRole('button', { name: 'Inspect Framing for 1 Elm' }));
}

const addPhotos = (...names) => fireEvent.change(
  screen.getByLabelText('Upload field inspection photos'),
  { target: { files: names.map((n) => new File(['x'], n, { type: 'image/jpeg' })) } },
);

// jsdom draws nothing and never finishes loading an Image.
beforeEach(() => {
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({ clearRect() {}, fillRect() {}, drawImage() {} });
  vi.stubGlobal('Image', class { set src(_v) { queueMicrotask(() => this.onerror?.()); } });
});

afterEach(() => vi.unstubAllGlobals());

const submit = (result) => {
  if (result) fireEvent.change(screen.getByLabelText('Inspection Result'), { target: { value: result } });
  fireEvent.click(screen.getByRole('button', { name: 'Submit Result' }));
};

describe('Field Inspector drafts and photos', () => {
  it('does not file a visit as finished when the question about it is answered with No', async () => {
    answers[PATCH] = async () => { throw new NotConfirmed(); };
    await open();
    submit('passed');
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(1));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Submit Result' })).toBeEnabled());
    expect(readDrafts()).toEqual({});
    expect(screen.getByLabelText('Inspection Result')).toHaveValue('passed');
  });

  it('sends the result that was chosen, and asks for one when none was', async () => {
    await open();
    submit();
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose the result before you submit');
    await waitFor(() => expect(screen.getByLabelText('Inspection Result')).toHaveFocus());
    expect(sentTo(PATCH)).toHaveLength(0);
    submit('failed');
    expect(await screen.findByRole('alert')).toHaveTextContent('Write in the notes what must be corrected');
    expect(sentTo(PATCH)).toHaveLength(0);
    fireEvent.change(screen.getByLabelText(/^Field Notes/), { target: { value: 'Ties missing' } });
    submit();
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(1));
    expect(JSON.parse(sentTo(PATCH)[0][1].body).result).toBe('failed');
    await screen.findByRole('button', { name: 'Inspect Framing for 1 Elm' });
  });

  it('names each checklist item and sends only what changed', async () => {
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Pass: Hurricane ties' }));
    submit('passed');
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(1));
    expect(JSON.parse(sentTo(PATCH)[0][1].body)).toEqual({
      result: 'passed', signed_by: 'inspector', checklist: [{ item: 'Hurricane ties', status: 'pass' }],
    });
    await screen.findByRole('button', { name: 'Inspect Framing for 1 Elm' });
  });

  it('shows a server rejection instead of saving it as an offline draft', async () => {
    answers[PATCH] = () => { throw rejected; };
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Pass: Hurricane ties' }));
    submit('passed');
    expect(await screen.findByRole('alert')).toHaveTextContent('Inspection is locked');
    expect(readDrafts()).toEqual({});
    expect(screen.getByLabelText('Inspection Result')).toHaveValue('passed');
    expect(screen.getByRole('button', { name: 'Pass: Hurricane ties' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('does not say that a visit is saved when this device has no room for it', async () => {
    answers[PATCH] = () => { throw offline; };
    await open();
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new DOMException('full', 'QuotaExceededError'); });
    submit('passed');
    expect(await screen.findByRole('alert')).toHaveTextContent('storage is full, so the visit was not saved');
    expect(screen.getByLabelText('Inspection Result')).toHaveValue('passed');
    fireEvent.click(screen.getByRole('button', { name: 'Save Offline Draft' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('storage is full');
  });

  it('leaves what was typed alone when the queue is refreshed', async () => {
    await open();
    fireEvent.change(screen.getByLabelText(/^Field Notes/), { target: { value: 'Ties missing' } });
    mockApi.mockImplementation(async (path) => (path.includes('/queue') ? [{ ...inspection, scheduled_date: '2026-12-01', notes: 'Theirs', signed_by: 'Ann' }] : []));
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText(/Permit PRM-55 · (?!Unscheduled)/)).toBeInTheDocument();
    expect(screen.getByLabelText(/^Field Notes/)).toHaveValue('Ties missing');
    expect(screen.getByLabelText(/^Signed By/)).toHaveValue('inspector');
  });

  it('saves a draft when the server cannot be reached', async () => {
    answers[PATCH] = () => { throw offline; };
    await open();
    fireEvent.click(screen.getByRole('button', { name: 'Pass: Hurricane ties' }));
    submit('passed');
    await waitFor(() => expect(readDrafts()['101']?.result).toBe('passed'));
  });

  it('says days later what the inspection held when the visit was written down', async () => {
    answers[PATCH] = () => { throw offline; };
    await open();
    submit('passed');
    await waitFor(() => expect(readDrafts()['101']?.result).toBe('passed'));
    cleanup();

    delete answers[PATCH];
    const theirs = { ...inspection, notes: 'Another inspector was here' };
    mockApi.mockImplementation(async (path, opts) => (opts ? {} : path.includes('/queue') ? [theirs] : []));
    await open(); // filling the form again does not count as having seen the other notes
    fireEvent.click(screen.getByRole('button', { name: 'Pass: Hurricane ties' }));
    submit();
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(2));
    expect(sentTo(PATCH)[1][1].opened).toEqual({ result: 'scheduled', checklist: inspection.checklist });
  });

  it('keeps a captured photo across a reload until it is uploaded', async () => {
    answers[DOCS] = () => { throw offline; };
    await open();
    addPhotos('a.jpg');
    await waitFor(() => expect(stored.size).toBe(1));
    await waitFor(() => expect(sentTo(DOCS)).toHaveLength(1));
    cleanup();

    delete answers[DOCS];
    await open();
    expect(await screen.findByText(/1 photo on this device/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Sync 1 Saved Visit' }));
    await waitFor(() => expect(stored.size).toBe(0));
    expect(sentTo(DOCS)).toHaveLength(2);
  });

  it('does not send a photo twice when another one fails', async () => {
    answers[DOCS] = (o) => { if (o.body.get('title') === 'b.jpg') throw offline; return {}; };
    await open();
    addPhotos('a.jpg', 'b.jpg');
    await waitFor(() => expect([...stored.values()].map((p) => p.name)).toEqual(['b.jpg']));
    delete answers[DOCS];
    const sync = await screen.findByRole('button', { name: 'Sync 1 Saved Visit' });
    fireEvent.click(sync);
    await waitFor(() => expect(stored.size).toBe(0));
    expect(sentTo(DOCS).map(([, o]) => o.body.get('title'))).toEqual(['a.jpg', 'b.jpg', 'b.jpg']);
  });

  it('keeps a newer draft saved while an older one is syncing', async () => {
    localStorage.setItem(draftsKey, JSON.stringify({ 101: { owner_user_id: 5, permit_id: 55, result: 'failed', finished: true, saved_at: 'old' } }));
    let finish;
    answers[PATCH] = () => new Promise((resolve) => { finish = () => resolve({}); });
    await open();
    await waitFor(() => expect(finish).toBeTypeOf('function'));
    fireEvent.change(screen.getByLabelText(/Field Notes/), { target: { value: 'Newer note' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Offline Draft' }));
    await act(async () => { finish(); });
    expect(readDrafts()['101'].notes).toBe('Newer note');
  });

  it('lists drafts the server refused and keeps them', async () => {
    localStorage.setItem(draftsKey, JSON.stringify({ 101: { owner_user_id: 5, permit_id: 55, result: 'failed', finished: true, saved_at: 'old' } }));
    answers[PATCH] = () => { throw rejected; };
    render(<FieldInspectorPage me={me} />, { at: '/app/field-inspector/scheduled' });
    expect(await screen.findByRole('alert')).toHaveTextContent('Inspection is locked');
    expect(readDrafts()['101'].result).toBe('failed');
  });

  it('never sends a draft, and sends the visit once it is submitted', async () => {
    await open();
    fireEvent.change(screen.getByLabelText('Inspection Result'), { target: { value: 'failed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Offline Draft' }));
    expect(readDrafts()['101']).toMatchObject({ result: 'failed', finished: false });
    cleanup();

    render(<FieldInspectorPage me={me} />, { at: '/app/field-inspector/scheduled' });
    expect(await screen.findByText('Offline Draft')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Sync/ })).toBeNull();
    fireEvent(window, new Event('offline'));
    fireEvent(window, new Event('online'));
    await act(async () => {});
    expect(sentTo(PATCH)).toHaveLength(0);

    fireEvent.click(screen.getByRole('button', { name: 'Inspect Framing for 1 Elm' }));
    submit();
    expect(await screen.findByRole('alert')).toHaveTextContent('Write in the notes what must be corrected');
    fireEvent.change(screen.getByLabelText(/^Field Notes/), { target: { value: 'Ties missing' } });
    submit();
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(1));
    await waitFor(() => expect(readDrafts()).toEqual({}));
  });

  it('sends a visit submitted offline once the connection is back', async () => {
    await open();
    fireEvent(window, new Event('offline'));
    submit('passed');
    await waitFor(() => expect(readDrafts()['101']).toMatchObject({ result: 'passed', finished: true }));
    expect(sentTo(PATCH)).toHaveLength(0);
    fireEvent(window, new Event('online'));
    await waitFor(() => expect(sentTo(PATCH)).toHaveLength(1));
    await waitFor(() => expect(readDrafts()).toEqual({}));
  });

  it('makes a visit a draft again when the inspector decides not to pass it', async () => {
    localStorage.setItem(draftsKey, JSON.stringify({ 101: { owner_user_id: 5, permit_id: 55, result: 'passed', finished: true, saved_at: 'old' } }));
    answers[PATCH] = () => { throw new NotConfirmed(); };
    render(<FieldInspectorPage me={me} />, { at: '/app/field-inspector/scheduled' });
    expect(await screen.findByRole('alert')).toHaveTextContent('kept as a draft');
    expect(readDrafts()['101']).toMatchObject({ result: 'passed', finished: false });
    expect(screen.queryByRole('button', { name: /^Sync/ })).toBeNull();
  });

  it('opens an inspection from the copy on this device when the server cannot be reached', async () => {
    await open();
    cleanup();
    forgetLoaded(); // the page is opened again later, with only what the device kept
    mockApi.mockImplementation(async () => { throw offline; });
    await open();
    expect(await screen.findByRole('alert')).toHaveTextContent('Showing the inspections last saved on this device');
    expect(screen.getByLabelText('Inspection Result')).toBeInTheDocument();
  });

  it('says when the list could not be refreshed', async () => {
    mockApi.mockImplementation(async () => { throw offline; });
    render(<FieldInspectorPage me={me} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('cannot be reached');
  });
});
