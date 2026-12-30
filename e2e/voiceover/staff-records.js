import { expect } from '@playwright/test';
import { day } from '../fixtures/days.js';
import { agree } from '../fixtures/agree.js';

/** Records of their own for the staff tasks, so that no test depends on what another one saved. */
/** Answers the questions that the server asks first, as its owner in fixtures/ does. */
export async function send(page, method, url, data) {
  const answer = await agree(page, method.toLowerCase(), url, { data });
  expect(answer.ok(), `${method} ${url}: ${answer.status()} ${await answer.text()}`).toBeTruthy();
  return answer.json();
}

const post = (page, url, data) => send(page, 'POST', url, data);

export async function newPermit(page) {
  const type = await post(page, '/api/permits/admin/types', { name: `Listening permit ${Date.now()}` });
  const use = await post(page, '/api/permits/admin/uses', { permit_type_id: type.id, name: 'Deck' });
  return post(page, '/api/permits', {
    permit_type_id: type.id, permit_use_id: use.id, applicant_name: 'Sam Sample', applicant_email: 'sam@example.com',
    property_address: '12 Test Street', project_description: 'A backyard deck', accepted_terms: true,
  });
}

export const newComplaint = (page) => post(page, '/api/complaints', {
  subject_property_address: '14 Test Street', conduct_description: 'Brush piled on the sidewalk',
});

export async function newWorkOrder(page) {
  return post(page, '/api/complaints/work-orders', { category: 'Other', location: '16 Test Street', description: 'A fallen sign' });
}

export const newAgenda = (page, title, ...items) => agendaOn(page, day(60), title, items);
/** Its meeting is over, so what comes after the vote is shown. */
export const newHeldAgenda = (page, title, ...items) => agendaOn(page, day(-2), title, items);

async function agendaOn(page, date, title, items) {
  let agenda = await post(page, '/api/agendas', { title, body: 'City Council', meeting_date: date });
  for (const item of items) agenda = await post(page, `/api/agendas/${agenda.id}/items`, { title: item });
  return agenda;
}

/** The copy of a meeting that is over, which has no date yet. */
export async function newPastAgenda(page, title, item) {
  const over = await newHeldAgenda(page, title, item);
  return post(page, `/api/agendas/${over.id}/clone`);
}

export const newBill = (page) => post(page, '/api/payments/bills', {
  bill_type: 'utility', account_number: '900-01', payer_name: 'Sam Sample', service_address: '12 Test Street',
  amount_due: '$40.00', due_date: day(60),
});

/** Start from the settings of a new site, whatever an earlier run saved. */
export async function turnOffLateFees(page) {
  const saved = await send(page, 'GET', '/api/payments/automation-settings');
  await send(page, 'PUT', '/api/payments/automation-settings', { ...saved, auto_late_fees_enabled: false, own_rules: undefined });
}

export const newUser = (page) => {
  const email = `listening-${Date.now()}@example.com`;
  return post(page, '/api/users', { email, role: 'read_only' }).then(() => email);
};
