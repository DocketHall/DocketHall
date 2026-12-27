import crypto from 'node:crypto';
import { test, expect } from '@playwright/test';
import { attachErrorListeners } from '../fixtures/assertions.js';
import { API_CSRF_HEADERS } from '../fixtures/auth.js';

/**
 * Paying a citation online, from the lookup to the receipt. Stripe is the stand-in in fake-stripe/;
 * everything on this side of it is the real app.
 */

const STRIPE_URL = process.env.FAKE_STRIPE_URL;
const WEBHOOK_SECRET = 'whsec_browser_tests';

async function send(page, method, path, data) {
  const res = await page.request[method](path, { data, headers: API_CSRF_HEADERS });
  expect(res.ok(), `${method} ${path}: ${res.status()} ${await res.text()}`).toBe(true);
  return res.json();
}

test.describe('Online checkout', () => {
  test.skip(!STRIPE_URL, 'Needs the stand-in for Stripe: see e2e/fake-stripe/start.sh');

  let staff;

  test.beforeAll(async ({ browser }) => {
    staff = await browser.newPage();
    // A new sign-in, because the Stripe settings ask for a recently confirmed password.
    await send(staff, 'post', '/api/login', {
      username: process.env.CIVICDESK_ADMIN_USER || 'admin',
      password: process.env.CIVICDESK_ADMIN_PASS || 'admin',
    });
    await send(staff, 'put', '/api/payments/admin/stripe', {
      secret_key: 'sk_test_browser', publishable_key: 'pk_test_browser', webhook_secret: WEBHOOK_SECRET, enabled: true,
    });
  });

  test.afterAll(async () => {
    // The other tests expect a city that takes no online payments.
    await send(staff, 'put', '/api/payments/admin/stripe', { secret_key: '', enabled: false });
    await staff.close();
  });

  const newCitation = () => send(staff, 'post', '/api/payments/bills', {
    bill_type: 'citation', payer_name: 'Pat Payer', description: 'Parking', amount_due: '$75.00', service_address: '12 Elm St',
  });
  const billNow = async (ref) => (await (await staff.request.get(`/api/payments/bills?q=${ref}`)).json())
    .find((b) => b.reference_number === ref);

  /** Finds the citation as the public does, and goes to the payment page. */
  async function startPaying(page, ref) {
    await page.goto('/pay');
    await page.getByLabel(/^Account # or Reference/).fill(ref);
    await page.getByLabel('Second detail from your bill').fill('Payer');
    await page.getByRole('button', { name: 'Look Up Balance' }).click();
    await page.getByRole('button', { name: `Pay Online for bill ${ref}` }).click();
    // Nothing is charged until the payer agrees on the card page, which names the bill and the amount.
    await page.waitForURL(`${STRIPE_URL}/pay/**`);
    await expect(page.getByText(ref)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Pay $75.00' })).toBeVisible();
  }

  test('a resident pays a citation and it is settled once', async ({ page }) => {
    const { reference_number: ref } = await newCitation();
    const errors = attachErrorListeners(page, { allowedConsolePatterns: [/status of 401 \(Unauthorized\)/] });
    await startPaying(page, ref);
    await page.getByRole('button', { name: 'Pay $75.00' }).click();

    await expect(page.getByRole('status').filter({ hasText: 'Payment received. Thank you!' })).toBeVisible();
    await expect(page).not.toHaveURL(/session_id/);
    // The paid citation is shown again, without its second detail in the address.
    await expect(page.getByRole('link', { name: `PDF receipt for bill ${ref}` })).toBeVisible();
    await expect(page).not.toHaveURL(/Payer/);
    errors.assertClean('the return from checkout');

    const bill = await billNow(ref);
    expect([bill.payment_status, bill.amount_paid]).toEqual(['paid', '$75.00']);
    const payments = await (await staff.request.get(`/api/payments/bills/${bill.id}/transactions`)).json();
    expect(payments.map((p) => [p.kind, p.amount_cents, p.payment_method])).toEqual([['payment', 7500, 'stripe']]);
  });

  test('a resident who goes back has paid nothing', async ({ page }) => {
    const { reference_number: ref } = await newCitation();
    await startPaying(page, ref);
    await page.getByRole('link', { name: 'Go back' }).click();
    await page.waitForURL(/payment=cancelled/);
    expect((await billNow(ref)).payment_status).toBe('unpaid');
  });

  test('a payment is recorded when the payer never returns to the site', async ({ page }) => {
    const { id, reference_number: ref } = await newCitation();
    await startPaying(page, ref);
    const session = new URL(page.url()).pathname.split('/').pop();
    await page.close();

    // Stripe reports the payment itself, signed with the webhook's secret.
    const event = JSON.stringify({
      type: 'checkout.session.completed',
      data: { object: {
        id: session, payment_status: 'paid', amount_total: 7500, currency: 'usd',
        metadata: { item_type: 'bill', item_id: String(id), tenant_slug: 'default' },
      } },
    });
    const report = (secret) => {
      const time = Math.floor(Date.now() / 1000);
      const signature = crypto.createHmac('sha256', secret).update(`${time}.${event}`).digest('hex');
      return staff.request.post('/api/payments/webhook', {
        data: Buffer.from(event), headers: { 'Content-Type': 'application/json', 'Stripe-Signature': `t=${time},v1=${signature}` },
      });
    };
    expect((await report('whsec_wrong')).status()).toBe(400);
    expect((await billNow(ref)).payment_status).toBe('unpaid');
    expect((await report(WEBHOOK_SECRET)).status()).toBe(200);
    expect((await report(WEBHOOK_SECRET)).status(), 'Stripe may report it twice').toBe(200);
    const bill = await billNow(ref);
    expect([bill.payment_status, bill.amount_paid]).toEqual(['paid', '$75.00']);
  });
});
