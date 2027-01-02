/**
 * Made-up records, so that the pages of one permit, complaint or agenda can be checked, and accounts with fewer
 * rights than an administrator's. All of it goes through the app's own API.
 */
import fs from 'node:fs';
import path from 'node:path';
import { API_CSRF_HEADERS } from '../fixtures/auth.js';
import { ensurePermitUse } from '../fixtures/cityRecords.js';
import { day } from '../fixtures/days.js';
import { send } from '../fixtures/staffTasks.js';

const FILE = path.join(import.meta.dirname, '..', 'wcag-samples.json');  // not in test-results, which each run empties

/** The number of each sample record, and the cookies of each account. */
export const samples = () => JSON.parse(fs.readFileSync(FILE, 'utf8'));

/** `/app/permits-review/{permit}` with the number of the sample permit. */
export const address = (url) => url.replace(/\{(\w+)\}/g, (_, kind) => samples().ids[kind]);

export async function makeSamples(page, browser, baseURL) {
  const api = (method, url, data) => send(page, method, url, data);
  const post = (url, data) => api('post', url, data);

  const accounts = {};
  // A password an administrator was shown opens nothing until the person replaces it.
  const signIn = async (username, password) => {
    const context = await browser.newContext({ baseURL });
    const res = await context.request.post('/api/login', { headers: API_CSRF_HEADERS, data: { username, password } });
    if (!res.ok()) throw new Error(`${username} could not sign in: ${res.status()}`);
    const changed = await context.request.post('/api/change-password', {
      headers: API_CSRF_HEADERS, data: { current_password: password, new_password: 'Sample-Own-Passw0rd-7' },
    });
    if (!changed.ok()) throw new Error(`${username} could not choose a password: ${changed.status()}`);
    const cookies = await context.cookies();
    await context.close();
    return cookies;
  };
  const users = await api('get', '/api/users');
  for (const [name, role, permissions] of [['clerk', 'non_admin_staff', ['permits.manage', 'complaints.manage', 'complaints.work_orders']], ['council', 'council_member'], ['resident', 'applicant']]) {
    const username = `sample-${name}`;
    const before = (users.users || users).find((u) => u.username === username);
    const user = before ? await post(`/api/users/${before.id}/reset-password`)
      : await post('/api/users', { username, role, ...(permissions && { permissions }), first_name: 'Sam', last_name: 'Sample', email: `${name}@example.com` });
    accounts[name] = await signIn(user.username, user.generated_password);
  }

  await ensurePermitUse(page, 'Fence Permit', 'New fence');
  const catalog = await api('get', '/api/permits/public/catalog');
  const use = catalog.uses[0];
  const permit = await post('/api/permits', {
    permit_type_id: use.permit_type_id, permit_use_id: use.id, applicant_name: 'Pat Doe', applicant_email: 'pat@example.com',
    applicant_phone: '555-0100', property_address: '12 Test Street', owner_name: 'Pat Doe', project_description: 'A wooden fence along the back yard',
    estimated_value: '2500', accepted_terms: true, contractor_name: 'Test Fences',
  });
  await post(`/api/permits/${permit.id}/fees`, { description: 'Plan review', amount_dollars: 50 });
  await post(`/api/permits/${permit.id}/workflow`, { step_name: 'Zoning review', department: 'Planning' });
  await post(`/api/permits/${permit.id}/messages`, { body: 'Please send a drawing of the fence.' });
  await post(`/api/permits/${permit.id}/inspections`, { inspection_type: 'Final Inspection', scheduled_date: day(60), inspector: 'Lee Test' });

  const complaint = await post('/api/complaints', {
    complainant_name: 'Kim Doe', complainant_email: 'kim@example.com', subject_property_address: '14 Test Street',
    conduct_description: 'Brush piled on the sidewalk', date_observed: '2026-12-01',
  });
  await post(`/api/complaints/${complaint.id}/messages`, { body: 'An inspector will visit this week.' });
  await post('/api/complaints/work-orders', { description: 'Deep pothole', location: '20 Test Street', category: 'Potholes' });
  await post('/api/records/requests/public', { requester_name: 'Kim Doe', requester_email: 'kim@example.com', subject: '2025 road paving contracts' });
  const record = await post('/api/records', { title: 'Snow plowing contract', category: 'Contract', counterparty: 'Test Plows', is_public: true });

  const bodies = (await api('get', '/api/agendas/preferences')).bodies || ['City Council'];
  const agenda = await post('/api/agendas', { title: 'Sample meeting', body: bodies[0], meeting_date: day(20) });
  for (const title of ['Approve the minutes', 'Road repair budget']) await post(`/api/agendas/${agenda.id}/items`, { title, section: 'New Business', recommended_motion: 'Move to approve.' });

  // The resident's own, which only they can open.
  const theirs = await browser.newContext({ baseURL });
  await theirs.addCookies(accounts.resident);
  const own = async (url, data, multipart) => {
    const res = await theirs.request.post(url, { headers: API_CSRF_HEADERS, data, multipart });
    if (!res.ok()) throw new Error(`${url} for the resident: ${res.status()} ${(await res.text()).slice(0, 300)}`);
    return res.json();
  };
  const ownPermit = await own('/api/permits', {
    permit_type_id: use.permit_type_id, permit_use_id: use.id, applicant_name: 'Sam Sample', applicant_email: 'sam@example.com',
    applicant_phone: '555-0101', property_address: '18 Test Street', owner_name: 'Sam Sample', project_description: 'A new front fence', estimated_value: '900', accepted_terms: true,
  });
  await own('/api/complaints', { conduct_description: 'A streetlight is out', subject_property_address: '18 Test Street' });
  await fillMyAccount({ api, post, own, summary: async () => (await theirs.request.get('/api/my-account/summary')).json() });
  await theirs.close();

  const section = await codeSection({ api, post });
  const stages = await agendaStages({ api, post, body: bodies[0] });

  const notice = await post('/api/notices', { title: 'Water main work on Test Street', summary: 'Expect low pressure on Monday.', body: 'Crews replace a valve.', is_published: true });
  const form = await post('/api/forms', { title: 'Park survey', is_public: true, fields: [{ id: 'park', label: 'Which park do you visit most?', type: 'text', required: true }] });
  const approval = await post('/api/spending/approvals', { purpose: 'Resurface Test Street', vendor: 'Test Paving', decided_on: day(-30), reference: 'Resolution 7', limit: '1000' });
  await post(`/api/spending/approvals/${approval.id}/invoices`, { number: 'T-1', invoiced_on: day(-10), amount: '850', note: 'First half' });
  const album = await post('/api/gallery/albums', { title: 'Summer concerts', description: 'Music in the park', is_public: true });
  const known = async (url) => { const all = await api('get', url); return all.items || all.accounts || all.contractors || all; };
  if (!(await known('/api/permits/contractors')).length) await post('/api/permits/contractors', { license_number: 'T-100', business_name: 'Test Fences', contact_name: 'Lee Test', email: 'lee@example.com', license_expires_at: day(180) });
  await post('/api/permits/compliance-programs', { property_address: '16 Test Street', owner_name: 'Pat Doe', unit_count: 4, next_inspection_date: day(40) });
  await post('/api/calendar/events', { title: 'Skating party', event_date: day(25), location: 'Test Park', is_public: true });
  if (!(await known('/api/utilities/accounts')).some((a) => a.account_number === 'U-100')) await post('/api/utilities/accounts', { account_number: 'U-100', customer_name: 'Pat Doe', service_address: '12 Test Street' });

  await post('/api/pages/seed-legal-templates');
  const statement = (await api('get', '/api/pages')).find((p) => p.slug === 'accessibility-statement');
  await api('patch', `/api/pages/${statement.id}`, { is_public: true });

  const idOf = (made) => made.id ?? made.item?.id;
  const ids = Object.fromEntries(Object.entries({ permit, ownPermit, complaint, record, agenda, notice, form, album, approval, ...stages }).map(([kind, made]) => [kind, idOf(made)]));
  ids.section = section;  // its number, which is its address
  const missing = Object.keys(ids).filter((kind) => !ids[kind]);
  if (missing.length) throw new Error(`No number for the sample ${missing.join(', ')}`);
  fs.writeFileSync(FILE, JSON.stringify({ ids, accounts }), { mode: 0o600 });
  return ids;
}

/** One of each thing that My Account lists for a resident. A second run adds none, or the days and spots would run out. */
async function fillMyAccount({ api, post, own, summary }) {
  const email = 'resident@example.com';
  const before = await summary();
  if (!before.user.email_verified) throw new Error('The sample resident\'s email is not confirmed. Load e2e/a11y/sample.sql first.');
  if (!before.reservations?.length) {
    const facility = await post('/api/calendar/facilities', { name: `Picnic shelter ${Date.now()}`, description: 'Tables for 40 people.', daily_fee: '$75.00' });
    const booked = await own('/api/calendar/reservations/public', { facility_id: facility.id, event_date: day(40), event_title: 'Family picnic', requester_name: 'Sam Sample', requester_email: email });
    const made = (await summary()).reservations.find((r) => r.reservation_number === booked.reservation_number);
    await api('patch', `/api/calendar/reservations/${made.id}`, { status: 'approved' });
  }
  if (!before.spot_orders?.length) {
    const { periods } = await api('get', '/api/calendar/spots/public');
    const period = periods.find((p) => p.name === 'Next season');
    const { groups } = await api('get', `/api/calendar/spots/public/periods/${period.id}/maps/${period.maps[0].id}`);
    const [first, second] = groups.flatMap((g) => g.spots).filter((s) => s.state === 'open');
    await post('/api/calendar/spots/orders', { period_id: period.id, spot_ids: [first.id], name: 'Sam Sample', email, application_received: true, payment_method: 'check', payment_ref: '1024' });
    // One that still has to be paid, which the page shows in another way.
    const orders = '/api/calendar/spots/public/orders';
    const { order_number: number } = await own(orders, { period_id: period.id, spot_ids: [second.id], name: 'Sam Sample', email });
    const res = await own(`${orders}/${number}/details`, undefined, { payload: JSON.stringify({ address: '', waiver_accepted: true, answers: {} }) });
    if (!res.details_complete) throw new Error('The sample spot rental has no details');
    await own(`${orders}/${number}/pay-later`);
  }
  if (!before.bills?.length) {
    const bill = { payer_name: 'Sam Sample', payer_email: email, service_address: '18 Test Street', due_date: day(30), send_email: false };
    await post('/api/payments/bills', { ...bill, bill_type: 'utility', account_number: 'U-200', amount_due: '$42.10' });
    await post('/api/payments/bills', { ...bill, bill_type: 'citation', description: 'Parked overnight', amount_due: '$25.00' });
  }
  const now = await summary();
  const kinds = new Set(now.bills.map((b) => b.bill_type));
  const empty = [
    !now.reservations.length && 'reservations', now.spot_orders.length < 2 && 'spot rentals', !kinds.has('utility') && 'utility bills', !kinds.has('citation') && 'citations',
  ].filter(Boolean);
  if (empty.length) throw new Error(`My Account shows the sample resident no ${empty.join(', ')}`);
}

/** The number of a section with the parts that a section can have, for its own page. */
async function codeSection({ api, post }) {
  const number = '900.10';
  const { chapters } = await api('get', '/api/codification/admin');
  if (!chapters.some((c) => c.code_prefix === '900')) {
    const chapter = await post('/api/codification/chapters', { code_prefix: '900', title: 'Sample signs', is_published: true });
    await post('/api/codification/sections', {
      chapter_id: chapter.id, section_number: number, title: 'Signs that need a permit', is_published: true, ordinance_ref: 'Ord. 2026-04',
      body: '1. A sign over 6 square feet needs a permit.\na. Temporary signs too.\nb. Street numbers do not.\n\n| Sign | Fee |\n|---|---|\n| Wall | $40 |\n| Banner | $15 |',
    });
  }
  return number;
}

/** Agendas at the stages where the clerk's screens differ: one with things to fix, one that residents can read, and one cancelled. */
async function agendaStages({ api, post, body }) {
  const draft = async (title, fields) => {
    const made = await post('/api/agendas', { title, body, ...fields });
    return post(`/api/agendas/${made.id}/items`, { title: 'Bridge repair', section: 'New Business' });
  };
  const publish = async (made) => {
    const { categories } = await api('get', '/api/agendas/preferences');
    return api('patch', `/api/agendas/${made.id}`, { status: categories.find((c) => c.warn_on_leave || /final/i.test(c.name)).name });
  };
  // The copy of a meeting that is over has no date yet.
  const over = await draft('Meeting with no date', { meeting_date: day(-40) });
  const unready = await post(`/api/agendas/${over.id}/clone`);
  const published = await publish(await draft('Published meeting', { meeting_date: day(30), meeting_time: '18:30' }));
  const cancelled = await publish(await draft('Cancelled meeting', { meeting_date: day(33), meeting_time: '18:30' }));
  await post(`/api/agendas/${cancelled.id}/cancel`);
  return { unready, published, cancelled };
}
