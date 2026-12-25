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

const DB_NAME = 'dockethall_field_photos';
const STORE = 'photos';

export interface FieldPhoto {
  id: string;
  scope: string;
  inspectionId?: number | string;
  permitId?: number | string;
  name?: string;
  blob?: Blob;
  savedAt?: string;
}

let dbPromise: Promise<IDBDatabase> | null = null;

function openDb(): Promise<IDBDatabase> {
  if (typeof indexedDB === 'undefined') return Promise.reject(new Error('IndexedDB is not available'));
  if (!dbPromise) {
    dbPromise = new Promise((resolve, reject) => {
      const req = indexedDB.open(DB_NAME, 1);
      req.onupgradeneeded = () => req.result.createObjectStore(STORE, { keyPath: 'id' });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error || new Error('Photo storage could not be opened'));
    });
    dbPromise.catch(() => { dbPromise = null; });
  }
  return dbPromise;
}

async function run<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const db = await openDb();
  return new Promise((resolve, reject) => {
    const tx = db.transaction(STORE, mode);
    const req = action(tx.objectStore(STORE));
    tx.oncomplete = () => resolve(req.result);
    tx.onerror = () => reject(tx.error || new Error('Photo storage failed'));
    tx.onabort = () => reject(tx.error || new Error('Photo storage failed'));
  });
}

// Public pages look for old photos too, and must not create the database just by looking.
async function exists() {
  if (typeof indexedDB === 'undefined') return false;
  if (typeof indexedDB.databases !== 'function') return true;
  return (await indexedDB.databases()).some((d) => d.name === DB_NAME);
}

/**
 * Field photos waiting to be uploaded, kept on the device until the server has them.
 * Each photo is `{ id, scope, inspectionId, permitId, name, blob, savedAt }`; `scope` separates
 * staff members who share a device.
 */
export const fieldPhotoStore = {
  put: (photo: FieldPhoto) => run('readwrite', (s) => s.put(photo)),
  remove: (id: FieldPhoto['id']) => run('readwrite', (s) => s.delete(id)),
  listAll: async (): Promise<FieldPhoto[]> => (await exists() ? run('readonly', (s) => s.getAll()) : []),
  list: async (scope: string): Promise<FieldPhoto[]> => (await fieldPhotoStore.listAll()).filter((p) => p.scope === scope),
};
