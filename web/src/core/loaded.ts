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

import { QueryClient, focusManager, useInfiniteQuery, useQuery } from '@tanstack/react-query';
import type { Query, QueryKey } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState, useSyncExternalStore } from 'react';

/**
 * What the pages have loaded, by its address. A page that opens shows what was loaded before and asks again
 * behind it; two parts that need the same address ask once; an answer to an older search is never shown.
 *
 * Read with `useApi`, `useRows` and `usePages` (signed in) or `usePublicApi` and its companions (public pages).
 * After a change, call `refresh('/api/blog')`: everything on screen from an address that begins so is asked again.
 */
export const loadedData = new QueryClient({
  defaultOptions: {
    // Without a connection a request must fail and say so, not wait in silence.
    queries: { retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false, networkMode: 'always' },
  },
});

// Coming back to the window counts, not only to the tab.
focusManager.setEventListener((cameBack) => {
  const listen = () => cameBack();
  window.addEventListener('visibilitychange', listen);
  window.addEventListener('focus', listen);
  return () => {
    window.removeEventListener('visibilitychange', listen);
    window.removeEventListener('focus', listen);
  };
});
loadedData.mount();

/** The library tells the page of an answer a moment after it has it. Wait for that, so that what follows finds it on screen. */
const shown = () => new Promise<void>((resolve) => { setTimeout(resolve); });

/** One object or list, every page of a list, or a list page by page: the same address answers each differently. */
export type Shape = 'one' | 'rows' | 'pages';

const covers = (address: string, start: string) => address === start || (address.startsWith(start) && /^[/?]/.test(address.slice(start.length)));

/**
 * Ask again for what begins with one of these addresses, or for everything when none is named. What is on screen is
 * asked for now, and the rest when it is next shown. Resolves when the screen is up to date; a failure is shown there.
 */
export async function refresh(...starts: string[]): Promise<void> {
  const named = ({ queryKey, meta }: Query) => !meta?.once && (!starts.length || starts.some((start) => covers(String(queryKey[1]), start)));
  // A first answer that is still on its way is from before the change. The library would take it for the new one.
  const first = (query: Query) => named(query) && query.state.data === undefined;
  if (loadedData.isFetching({ predicate: first })) await loadedData.cancelQueries({ predicate: first });
  await loadedData.invalidateQueries({ predicate: named });
  await shown();
}

/** Forget everything, for when somebody signs out. */
export const forgetLoaded = () => loadedData.clear();

/** Somebody else is signed in now: empty what is on screen and ask again. */
export const loadForSomebodyElse = () => loadedData.resetQueries();

/** `value`, once it has not changed for `ms`: what to search for while somebody types. An emptied box is not waited for. */
export function useSettled<T>(value: T, ms: number): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setSettled(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return value === '' ? value : settled;
}

export interface LoadOptions {
  /** Said when a failure has no words of its own. */
  fallback?: string;
  /** Keep showing the answer of the last address until the next one is here, also when it does not come. */
  keep?: boolean;
  /** For a form that is filled in from the answer: asked each time the form opens, and never again while it is open. */
  once?: boolean;
  /** Ask again after this many milliseconds, as long as it is on screen, and when the person comes back to the window. */
  every?: number;
}

/** What a part of a page has loaded. After a failure `data` is still what it had before. */
export interface Loaded<T> {
  data: T | undefined;
  error: string;
  /** The failure itself, for a page that tells "not found" from others. */
  failure: Error | null;
  /** Nothing to show yet. */
  loading: boolean;
  /** Asking, also when there is something to show. */
  asking: boolean;
  /** With `keep`: what is shown still answers the last address. */
  stale: boolean;
  reload: () => Promise<void>;
  /** Put a changed record in place without asking again, such as the answer to a save. */
  change: (next: (now: T) => T) => void;
}

const wordsOf = (error: Error | null, fallback = 'The city did not answer.') => (error ? error.message || fallback : '');

/** Put a change in place. An answer that is still on its way is from before the change, and is dropped. */
async function changeLoaded<D>(queryKey: QueryKey, next: (now: D) => D) {
  if (loadedData.getQueryData(queryKey) === undefined) return;
  if (loadedData.isFetching({ queryKey, exact: true })) await loadedData.cancelQueries({ queryKey, exact: true });
  loadedData.setQueryData<D>(queryKey, (now) => (now === undefined ? undefined : next(now)));
}

const onAnyAnswer = (tell: () => void) => loadedData.getQueryCache().subscribe(tell);

/** With `keep`, the last answer there was, until this address has its own. It stays in step with changes, and goes when somebody else signs in. */
function useKept<D>(keep: boolean | undefined, queryKey: QueryKey, address: string | null, data: D | undefined): D | undefined {
  const [answered, setAnswered] = useState(address);
  if (data !== undefined && answered !== address) setAnswered(address);
  const before = useSyncExternalStore(onAnyAnswer, () => loadedData.getQueryData<D>([queryKey[0], answered, ...queryKey.slice(2)]));
  return data === undefined && keep ? before : data; // null is an answer
}

/** Load an address and show it. `null` loads nothing yet. */
export function useLoaded<T>(shape: Shape, address: string | null, load: (address: string) => Promise<T>, { fallback, keep, once, every }: LoadOptions = {}): Loaded<T> {
  // A form is filled in from an answer of its own, never from one that another part of the page had already.
  const queryKey = once ? [shape, address, 'once'] : [shape, address];
  const query = useQuery<T>({
    queryKey,
    queryFn: () => load(address as string), // not asked for while it is null
    enabled: address !== null,
    ...(every && { refetchInterval: every, refetchOnWindowFocus: 'always' as const }),
    ...(once && { staleTime: Infinity, gcTime: 0, meta: { once } }),
  }, loadedData);
  const { refetch } = query;
  const data = useKept<T>(keep, queryKey, address, query.data);
  const reload = useCallback(async () => {
    if (address === null) return;
    await refetch();
    await shown();
  }, [refetch, address]);
  const change = useCallback((next: (now: T) => T) => {
    void changeLoaded<T>(once ? [shape, address, 'once'] : [shape, address], next);
  }, [shape, address, once]);
  return {
    data, error: wordsOf(query.error, fallback), failure: query.error,
    loading: data === undefined && query.isFetching, asking: query.isFetching, stale: data !== query.data, reload, change,
  };
}

interface Row { id?: unknown }

export type PagesOptions = Pick<LoadOptions, 'fallback' | 'keep'>;

/** How to read an answer that wraps its rows, and how it says that there are more. */
export interface PageShape<R, A> {
  /** Without it the server sends pages of its own size. */
  size?: number;
  rowsOf: (answer: A) => R[];
  moreAfter: (answer: A) => boolean;
}

/** A list that is shown page by page. */
export interface LoadedPages<R, A = R[]> {
  items: R[];
  /** The first answer, for what it says beside the rows. */
  first: A | undefined;
  error: string;
  /** The failure itself, for a page that tells "not found" from others. */
  failure: Error | null;
  /** Said when the rows so far are fine and only the next page could not be loaded. */
  moreError: string;
  /** Nothing to show yet. */
  loading: boolean;
  /** Asking, also when there is something to show. */
  asking: boolean;
  /** With `keep`: what is shown still answers the last address. */
  stale: boolean;
  hasMore: boolean;
  reload: () => Promise<void>;
  loadMore: () => Promise<void>;
  /** Change each answer in place, without asking again. */
  change: (next: (answer: A) => A) => void;
}

/** Load a list that the server sends a page at a time. A row that moves to a later page while loading is shown once. */
export function useLoadedPages<R extends Row, A = R[]>(
  address: string | null, { size, rowsOf, moreAfter }: PageShape<R, A>, load: (address: string) => Promise<A>,
  { fallback = 'The list could not be loaded.', keep }: PagesOptions = {},
): LoadedPages<R, A> {
  const query = useInfiniteQuery({
    queryKey: ['pages', address],
    queryFn: ({ pageParam }) => {
      const query = [...(size ? [`limit=${size}`] : []), ...(size || pageParam ? [`offset=${pageParam}`] : [])].join('&');
      return load(`${address}${query && (address?.includes('?') ? '&' : '?')}${query}`);
    },
    initialPageParam: 0,
    getNextPageParam: (last: A, all: A[]) => (moreAfter(last) ? all.reduce((n, answer) => n + rowsOf(answer).length, 0) : undefined),
    enabled: address !== null,
  }, loadedData);
  const { refetch, fetchNextPage } = query;
  const reload = useCallback(async () => {
    if (address === null) return;
    await refetch();
    await shown();
  }, [refetch, address]);
  const loadMore = useCallback(() => fetchNextPage().then(shown), [fetchNextPage]);
  const change = useCallback((next: (answer: A) => A) => {
    void changeLoaded<{ pages: A[]; pageParams: number[] }>(['pages', address], (now) => ({ ...now, pages: now.pages.map(next) }));
  }, [address]);
  const data = useKept(keep, ['pages', address], address, query.data);
  const answers = data?.pages;
  const items = useMemo(() => onceEach((answers ?? []).flatMap(rowsOf)), [answers, rowsOf]);
  return {
    items, first: answers?.[0], error: query.isFetchNextPageError ? '' : wordsOf(query.error, fallback),
    moreError: query.isFetchNextPageError ? wordsOf(query.error, fallback) : '', loading: data === undefined && query.isFetching, asking: query.isFetching,
    failure: query.error, stale: data !== query.data, hasMore: query.hasNextPage, reload, loadMore, change,
  };
}

function onceEach<R extends Row>(rows: R[]): R[] {
  const byId = new Map<unknown, R>();
  for (const row of rows) byId.set(row.id ?? row, row);
  return [...byId.values()];
}

/** A page is a plain list: there is more when it is full. */
const plain = <R extends Row>(answer: R[]) => answer;
export const fullPages = <R extends Row>(size: number): PageShape<R, R[]> => ({ size, rowsOf: plain, moreAfter: (rows) => rows.length >= size });

const NOTHING: never[] = [];

/** The rows of a list, none until they are here. The same empty list each time, so that nothing is worked out again for it. */
export const listOf = <T>(rows: T[] | undefined): T[] => rows ?? NOTHING;

/** Several loads that a page shows as one: loading until all are here, with the first failure, and one retry. */
export function together(...parts: Pick<Loaded<unknown>, 'error' | 'loading' | 'reload'>[]) {
  return {
    loading: parts.some((part) => part.loading),
    error: parts.find((part) => part.error)?.error ?? '',
    reload: () => Promise.all(parts.filter((part) => part.error).map((part) => part.reload())),
  };
}
