import { expect } from '@playwright/test';
import { API_CSRF_HEADERS } from './auth.js';

/**
 * A new city starts without sample records, so a test that needs one adds it here,
 * signed in as staff. A record that is already there is left as it is.
 */

async function read(page, path) {
  const res = await page.request.get(path);
  expect(res.status(), `GET ${path}`).toBe(200);
  return res.json();
}

async function add(page, path, data) {
  const res = await page.request.post(path, { data, headers: API_CSRF_HEADERS });
  expect(res.status(), `POST ${path}`).toBe(201);
  return res.json();
}

export async function ensurePermitUse(page, typeName, useName) {
  const catalog = await read(page, '/api/permits/public/catalog');
  const type = catalog.types.find((t) => t.name === typeName)
    ?? await add(page, '/api/permits/admin/types', { name: typeName });
  if (!catalog.uses.some((u) => u.permit_type_id === type.id)) {
    await add(page, '/api/permits/admin/uses', { permit_type_id: type.id, name: useName });
  }
}

export async function ensureBlogCategory(page, name) {
  const categories = await read(page, '/api/blog/categories');
  if (!categories.length) await add(page, '/api/blog/categories', { name });
}

export async function ensureForm(page, title, fields) {
  const forms = await read(page, '/api/forms');
  if (!forms.some((f) => f.title === title)) await add(page, '/api/forms', { title, fields });
}
