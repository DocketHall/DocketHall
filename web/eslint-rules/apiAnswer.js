import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import { VARIES, possibleRoutes } from '../build-tools/apiRoutes.js';

const WEB = path.resolve(import.meta.dirname, '..');
const API = JSON.parse(readFileSync(path.join(WEB, 'openapi.json'), 'utf8'));
const TYPES = path.join(WEB, 'src/core/apiTypes/index.js');
/** The functions that ask the API, and what each is given to say about the answer. */
const CALLS = {
  api: {},
  publicFetch: { method: publicMethodOf },
  usePublicResource: { method: () => 'GET' },
  useApi: { method: () => 'GET' },
  usePublicApi: { method: () => 'GET' },
  usePublicFeed: { method: () => 'GET' },
  useStatusLookup: { method: () => 'GET' },
  uploadFile: { method: () => 'POST' },
  fetchAllPages: { method: () => 'GET', ofRows: true },
  useRows: { method: () => 'GET', ofRows: true },
  usePages: { method: () => 'GET', ofRows: true },
  usePublicRows: { method: () => 'GET', ofRows: true },
  usePublicPages: { method: () => 'GET', ofRows: true },
};

/** What a name stands for when it is a constant of the file, such as the start that several addresses share. */
function constantOf(node, scope) {
  if (node?.type !== 'Identifier') return null;
  for (let at = scope; at; at = at.upper) {
    const [made] = at.set.get(node.name)?.defs ?? [];
    if (made) return made.type === 'Variable' && made.parent.kind === 'const' ? made.node.init : null;
  }
  return null;
}

/** The address as it reads with a value in each place, or null when it is worked out elsewhere. */
function addressOf(given, scope) {
  const node = constantOf(given, scope) ?? given;
  if (node?.type === 'ConditionalExpression') {
    // `open ? '/api/x' : null` loads nothing until it is open.
    const [one, other] = [node.consequent, node.alternate].filter((side) => side.type !== 'Literal' || side.value !== null);
    return other ? null : addressOf(one, scope);
  }
  if (node?.type === 'Literal' && typeof node.value === 'string') return node.value;
  if (node?.type !== 'TemplateLiteral') return null;
  let text = '';
  for (const [i, part] of node.quasis.entries()) {
    text += part.value.cooked;
    if (i === node.expressions.length) break;
    const start = i === 0 && !text ? constantOf(node.expressions[0], scope) : null;
    if (start?.type === 'Literal' && typeof start.value === 'string') {
      text = start.value;
      continue;
    }
    // What follows a name without a slash is a query, such as `/api/audit${query}`.
    const next = node.quasis[i + 1].value.cooked;
    if (!text.includes('?') && !text.endsWith('/')) return next ? null : text;
    text += text.includes('?') ? '' : VARIES;
  }
  return text;
}

function methodOf(node) {
  if (!node) return 'GET';
  if (node.type !== 'ObjectExpression') return null;
  const given = node.properties.find((p) => p.key?.name === 'method');
  if (node.properties.some((p) => p.type === 'SpreadElement') && !given) return null;
  if (!given) return 'GET';
  return given.value.type === 'Literal' ? given.value.value : null;
}

/** publicFetch() sends with POST what it is given to send. */
function publicMethodOf(node) {
  if (node && node.type !== 'ObjectExpression') return null;
  const names = (node?.properties || []).map((p) => p.key?.name);
  const method = methodOf(node);
  return method === 'GET' && !names.includes('method') && names.includes('body') ? 'POST' : method;
}

/** The name of the type, as `npm run types` makes it. Null for one that has no name of its own. */
function typeOf(schema) {
  if (schema?.$ref) return schema.$ref.split('/').pop();
  if (schema?.type === 'array') {
    const each = typeOf(schema.items);
    return each && `${each}[]`;
  }
  if (schema?.anyOf?.length === 2 && schema.anyOf[1].type === 'null') {
    const one = typeOf(schema.anyOf[0]);
    return one && `${one} | null`;
  }
  return null;
}

/** A request names an address that the API has, and the type of what it answers there. */
export default {
  meta: { type: 'problem', fixable: 'code', schema: [] },
  create(context) {
    const imported = new Map(); // the name in this file, to the name in apiTypes
    let lastImport = null;
    const folder = path.dirname(context.filename);
    let from = path.relative(folder, TYPES);
    if (!from.startsWith('.')) from = `./${from}`;
    return {
      ImportDeclaration(node) {
        lastImport = node;
        if (!node.source.value.endsWith('/apiTypes/index.js')) return;
        for (const one of node.specifiers) imported.set(one.local.name, one.imported.name);
      },
      CallExpression(node) {
        const call = Object.hasOwn(CALLS, node.callee.name ?? '') ? CALLS[node.callee.name] : null;
        if (!call) return;
        const address = addressOf(node.arguments[0], context.sourceCode.getScope(node));
        const method = (call.method ?? methodOf)(node.arguments[1]);
        if (!address?.startsWith('/api/') || !method) return;
        const [route] = possibleRoutes(API, method, address);
        if (!route) {
          context.report({ node: node.arguments[0], message: `The API has no ${method} ${address}. After a change to it, run scripts/describe_api.py.` });
          return;
        }
        // A list in parts is named by its rows. One wrapped in an answer is taken out by `rowsOf`, which names it.
        const right = typeOf(call.ofRows ? route.answer?.items : route.answer);
        if (!right) return;
        const given = node.typeArguments;
        const text = given && context.sourceCode.getText(given.params[0]).replace(/\w+/g, (name) => imported.get(name) ?? name);
        const ignored = !given && node.parent.type === 'AwaitExpression' && node.parent.parent.type === 'ExpressionStatement';
        // `ifRefused` may stand in with nothing, or with less.
        if ([right, `${right} | null`, `Partial<${right}>`].includes(text) || ignored) return;
        const name = right.replace(/\W.*/, '');
        context.report({
          node: given ?? node.callee,
          message: `${method} ${route.path} answers ${right}. Take the type from core/apiTypes/.`,
          fix(fixer) {
            const fixes = [given ? fixer.replaceText(given, `<${right}>`) : fixer.insertTextAfter(node.callee, `<${right}>`)];
            if (![...imported.values()].includes(name) && lastImport) fixes.push(fixer.insertTextAfter(lastImport, `\nimport type { ${name} } from '${from}';`));
            return fixes;
          },
        });
      },
      'Program:exit'(node) {
        if (imported.size && !existsSync(path.dirname(TYPES))) context.report({ node, message: 'Run `npm run types` first.' });
      },
    };
  },
};
