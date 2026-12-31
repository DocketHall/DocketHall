/** Makes src/core/apiTypes/ from openapi.json. Git leaves that folder out; `npm run types` makes it, and so do lint and typecheck. */
export default {
  input: './openapi.json',
  output: { path: 'src/core/apiTypes', clean: true, postProcess: [] },
  plugins: ['@hey-api/typescript'],
  logs: { level: 'warn', file: false },
};
