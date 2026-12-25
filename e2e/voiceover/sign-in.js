import { expect } from '@playwright/test';

/** Sign in as the administrator of the throwaway copy. */
export async function signIn(page) {
  const answer = await page.request.post('/api/login', {
    headers: { 'X-Requested-With': 'fetch' },
    data: { username: process.env.CIVICDESK_ADMIN_USER || 'admin', password: process.env.CIVICDESK_ADMIN_PASS || 'admin' },
  });
  expect(answer.status(), 'signing in').toBe(200);
}
