// The VoiceOver tests use this file too, on a computer without the rest of this folder: it must import nothing.
export const API_CSRF_HEADERS = { 'X-Requested-With': 'fetch' };

/**
 * Sends a request as whoever is signed in on `page`, says yes to every question the server asks, as
 * `tests/support/questions.py` does, with a reason where one is asked for, and returns the last answer. `options` are Playwright's: `data` or `multipart`.
 */
export async function agree(page, method, path, options = {}) {
  const answers = {};
  const once = () => page.request[method](path, {
    ...options, headers: { ...API_CSRF_HEADERS, 'X-Confirmed': encodeURIComponent(JSON.stringify(answers)) },
  });
  let res = await once();
  for (let asked = 0; asked < 5 && res.status() === 409; asked += 1) {
    const { question } = await res.json();
    if (!question) break;
    answers[question.key] = { seen: question.seen, reason: question.reason ? 'Made up for a test' : '' };
    res = await once();
  }
  return res;
}
