import fs from 'node:fs';
import net from 'node:net';
import path from 'node:path';

const SOCKET = '/tmp/at_driver_generic/driver.socket';  // where the silent voice sends what it is given

const ENTITIES = { '&amp;': '&', '&lt;': '<', '&gt;': '>', '&quot;': '"', '&apos;': "'" };

/** The words of one message from the voice, or null if it is not speech. */
export function spokenText(message) {
  const match = /^speech:([\s\S]*)$/.exec(message);
  if (!match) return null;
  const text = match[1]
    .replace(/<[^>]*>/g, ' ')
    .replace(/&(amp|lt|gt|quot|apos);/g, (entity) => ENTITIES[entity])
    .replace(/\s+/g, ' ')
    .trim();
  return text || null;
}

/** Everything VoiceOver says, in order, with the time each phrase arrived. */
export class Speech {
  phrases = [];
  raw = [];
  #server;

  async listen() {
    fs.mkdirSync(path.dirname(SOCKET), { recursive: true });
    fs.rmSync(SOCKET, { force: true });
    this.#server = net.createServer((socket) => {
      const at = Date.now();
      const chunks = [];
      socket.on('data', (chunk) => chunks.push(chunk));
      socket.on('error', () => {});
      socket.on('end', () => {
        const message = Buffer.concat(chunks).toString('utf8');
        this.raw.push({ at, message });
        const text = spokenText(message);
        if (text) this.phrases.push({ at, text });
      });
    });
    await new Promise((resolve, reject) => {
      this.#server.once('error', reject);
      this.#server.listen({ path: SOCKET, writableAll: true }, resolve);
    });
  }

  async close() {
    if (this.#server) await new Promise((resolve) => { this.#server.close(resolve); });
  }

  /** Run something and return what was said, once nothing new is said for `quiet` ms. */
  async during(action, { quiet = 1500, limit = 15_000 } = {}) {
    const from = this.phrases.length;
    await action();
    let last = Date.now();
    let seen = from;
    const end = last + limit;
    while (Date.now() < end && Date.now() - last < quiet) {
      await new Promise((resolve) => { setTimeout(resolve, 50); });
      if (this.phrases.length !== seen) {
        seen = this.phrases.length;
        last = Date.now();
      }
    }
    const said = this.phrases.slice(from).map((phrase) => phrase.text);
    console.log(JSON.stringify(said));
    return said;
  }
}
