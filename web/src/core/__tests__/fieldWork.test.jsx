import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { FIELD_WORK_MAX_AGE_DAYS, expireFieldWork, signOutWithFieldWork } from '../fieldWork.js';

const photos = vi.hoisted(() => new Map());
vi.mock('../../modules/permits/fieldPhotoStore.js', () => ({
  fieldPhotoStore: {
    put: async (p) => { photos.set(p.id, p); },
    remove: async (id) => { photos.delete(id); },
    listAll: async () => [...photos.values()],
    list: async (scope) => [...photos.values()].filter((p) => p.scope === scope),
  },
}));

const me = { id: 5 };
const scopeOf = (id) => `${location.host}_${id}`;
const draftsKey = (id) => `dockethall_inspector_drafts_v2_${scopeOf(id)}`;
const daysAgo = (n) => new Date(Date.now() - n * 86400000).toISOString();
const saveDraft = (id, savedAt) => localStorage.setItem(draftsKey(id), JSON.stringify({ 101: { permit_id: 1, signature_data: 'data:', saved_at: savedAt } }));
const savePhoto = (id, user, savedAt) => photos.set(id, { id, scope: scopeOf(user), savedAt });

beforeEach(() => {
  localStorage.clear();
  photos.clear();
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200 })));
});
afterEach(() => vi.unstubAllGlobals());

describe('signing out with unsent inspection work', () => {
  const start = () => {
    render(<ConfirmDialogHost />);
    return signOutWithFieldWork(me);
  };

  it('does not ask when nothing is waiting', async () => {
    saveDraft(6, daysAgo(1)); // a colleague's work is not this user's to decide on
    expect(await start()).toBe('signed-out');
    expect(localStorage.getItem(draftsKey(6))).toBeTruthy();
  });

  it('keeps the work when asked to', async () => {
    saveDraft(5, daysAgo(1));
    savePhoto('a', 5, daysAgo(1));
    const outcome = start();
    expect(await screen.findByText(/1 inspection draft and 1 photo saved on this device/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Keep and sign out' }));
    expect(await outcome).toBe('signed-out');
    expect(localStorage.getItem(draftsKey(5))).toBeTruthy();
    expect(photos.has('a')).toBe(true);
  });

  it('deletes only this user\'s work when asked to', async () => {
    saveDraft(5, daysAgo(1));
    saveDraft(6, daysAgo(1));
    savePhoto('a', 5, daysAgo(1));
    savePhoto('b', 6, daysAgo(1));
    const outcome = start();
    fireEvent.click(await screen.findByRole('button', { name: 'Delete and sign out' }));
    expect(await outcome).toBe('signed-out');
    expect(localStorage.getItem(draftsKey(5))).toBeNull();
    expect(localStorage.getItem(draftsKey(6))).toBeTruthy();
    expect([...photos.keys()]).toEqual(['b']);
  });

  it('stays signed in on cancel, and keeps the work if sign-out fails', async () => {
    saveDraft(5, daysAgo(1));
    const outcome = start();
    fireEvent.click(await screen.findByRole('button', { name: 'Stay signed in' }));
    expect(await outcome).toBe('cancelled');
    expect(fetch).not.toHaveBeenCalled();

    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')));
    const second = signOutWithFieldWork(me);
    fireEvent.click(await screen.findByRole('button', { name: 'Delete and sign out' }));
    expect(await second).toBe('failed');
    expect(localStorage.getItem(draftsKey(5))).toBeTruthy();
  });
});

describe('expiring old inspection work', () => {
  it('deletes old work left by others, but never the signed-in user\'s', async () => {
    const old = daysAgo(FIELD_WORK_MAX_AGE_DAYS + 1);
    saveDraft(5, old);
    saveDraft(6, old);
    saveDraft(7, daysAgo(FIELD_WORK_MAX_AGE_DAYS - 1));
    savePhoto('mine', 5, old);
    savePhoto('old', 6, old);
    savePhoto('recent', 6, daysAgo(1));
    await expireFieldWork(me);
    expect(localStorage.getItem(draftsKey(5))).toBeTruthy();
    expect(localStorage.getItem(draftsKey(6))).toBeNull();
    expect(localStorage.getItem(draftsKey(7))).toBeTruthy();
    expect([...photos.keys()]).toEqual(['mine', 'recent']);
    await expireFieldWork(null);
    expect(localStorage.getItem(draftsKey(5))).toBeNull();
    expect(photos.has('mine')).toBe(false);
  });

  it('dates undated work instead of deleting it', async () => {
    saveDraft(6, undefined);
    savePhoto('p', 6, undefined);
    await expireFieldWork(null);
    await waitFor(() => expect(Date.parse(photos.get('p').savedAt)).toBeGreaterThan(0));
    expect(Date.parse(JSON.parse(localStorage.getItem(draftsKey(6)))[101].saved_at)).toBeGreaterThan(0);
  });
});
