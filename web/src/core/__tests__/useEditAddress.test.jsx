import { act, renderHook } from '@testing-library/react';
import { useState } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { getWorkspaceRoute } from '../shell/routes.js';
import { useEditAddress } from '../useEditAddress.js';

const ROWS = [{ id: 3 }, { id: 4 }];

function useScreen({ rows, replace = false }) {
  const [editingId, setEditingId] = useState(null);
  useEditAddress('page', { rows, editingId, open: (r) => setEditingId(r.id), close: () => setEditingId(null), replace });
  return { editingId, setEditingId };
}

const at = (url) => window.history.replaceState(null, '', url);
const back = (url) => act(() => { at(url); window.dispatchEvent(new PopStateEvent('popstate')); });
const address = () => `${location.pathname}${location.search}`;

afterEach(() => at('/'));

describe('useEditAddress', () => {
  it('writes the row being edited into the address and takes it out again', () => {
    at('/app/pages-manage');
    const { result } = renderHook(useScreen, { initialProps: { rows: ROWS } });
    act(() => result.current.setEditingId(3));
    expect(address()).toBe('/app/pages-manage?edit=page-3');
    act(() => result.current.setEditingId(4));
    expect(address()).toBe('/app/pages-manage?edit=page-4');
    act(() => result.current.setEditingId(null));
    expect(address()).toBe('/app/pages-manage');
    expect(result.current.editingId).toBeNull();
  });

  it('opens the row in the address once the rows arrive', () => {
    at('/app/pages-manage?edit=page-4');
    const { result, rerender } = renderHook(useScreen, { initialProps: { rows: [] } });
    expect(result.current.editingId).toBeNull();
    rerender({ rows: ROWS });
    expect(result.current.editingId).toBe(4);
    expect(address()).toBe('/app/pages-manage?edit=page-4');
  });

  it('closes the form on Back and reopens it on Forward', () => {
    at('/app/pages-manage');
    const { result } = renderHook(useScreen, { initialProps: { rows: ROWS } });
    act(() => result.current.setEditingId(3));
    back('/app/pages-manage');
    expect(result.current.editingId).toBeNull();
    back('/app/pages-manage?edit=page-3');
    expect(result.current.editingId).toBe(3);
  });

  it('ignores another kind of row', () => {
    at('/app/pages-manage?edit=link-3');
    const { result } = renderHook(useScreen, { initialProps: { rows: ROWS } });
    expect(result.current.editingId).toBeNull();
    expect(address()).toBe('/app/pages-manage?edit=link-3');
  });
});

describe('the workspace route', () => {
  it('leaves the row being edited out, so the page still matches', () => {
    at('/app/pages-manage/links?edit=link-3');
    expect(getWorkspaceRoute()).toBe('pages-manage/links');
    at('/app/properties?parcel=12&edit=page-1');
    expect(getWorkspaceRoute()).toBe('properties?parcel=12');
    at('/app/properties?parcel=12');
    expect(getWorkspaceRoute()).toBe('properties?parcel=12');
  });
});
