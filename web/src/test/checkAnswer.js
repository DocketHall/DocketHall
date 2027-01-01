/*
 * Checks a stand-in answer against openapi.json, which is made from the API. A test that answers with a field or a kind
 * of value that the API never sends would go on passing after the real screen has broken.
 */
import api from '../../openapi.json';
import { findRoute } from '../../build-tools/apiRoutes.js';

const KINDS = {
  string: (v) => typeof v === 'string',
  integer: (v) => Number.isInteger(v),
  number: (v) => typeof v === 'number',
  boolean: (v) => typeof v === 'boolean',
  null: (v) => v === null,
  array: Array.isArray,
  object: (v) => typeof v === 'object' && v !== null && !Array.isArray(v),
};

const shown = (v) => (JSON.stringify(v) ?? 'undefined').slice(0, 60);

/** What is wrong with `value`, as a list of sentences. A field that is left out is fine: a test names what it is about. */
function problems(value, schema, at) {
  if (schema.$ref) return problems(value, api.components.schemas[schema.$ref.split('/').pop()], at);
  const choices = schema.anyOf || schema.oneOf;
  if (choices) {
    const each = choices.map((choice) => problems(value, choice, at));
    return each.some((found) => !found.length) ? [] : each.sort((a, b) => b[0].length - a[0].length)[0];
  }
  if (value === undefined) return [];
  if (schema.const !== undefined) return value === schema.const ? [] : [`${at} is ${shown(value)}, not ${shown(schema.const)}`];
  if (schema.enum) return schema.enum.includes(value) ? [] : [`${at} is ${shown(value)}, not one of ${schema.enum.join(', ')}`];
  if (!schema.type) return [];
  if (!KINDS[schema.type](value)) return [`${at} is ${shown(value)}, not ${schema.type}`];
  if (schema.type === 'array') return value.flatMap((one, i) => problems(one, schema.items || {}, `${at}[${i}]`));
  if (schema.type !== 'object') return [];
  const fields = schema.properties || {};
  const others = schema.additionalProperties;
  return Object.entries(value).flatMap(([key, one]) => {
    if (fields[key]) return problems(one, fields[key], `${at}.${key}`);
    if (!schema.properties) return typeof others === 'object' ? problems(one, others, `${at}.${key}`) : [];
    return [`${at}.${key} is not in the answer`];
  });
}

/** The least that an answer of this kind can be: every field that is always there, with nothing in it. */
function emptyAnswer(schema) {
  if (schema.$ref) return emptyAnswer(api.components.schemas[schema.$ref.split('/').pop()]);
  const choices = schema.anyOf || schema.oneOf;
  if (choices) return choices.some((choice) => choice.type === 'null') ? null : emptyAnswer(choices[0]);
  if (schema.const !== undefined) return schema.const;
  if (schema.enum) return schema.enum[0];
  if (schema.type === 'object') {
    return Object.fromEntries((schema.required || []).map((name) => [name, emptyAnswer(schema.properties[name])]));
  }
  return { string: '', integer: 0, number: 0, boolean: false, array: [] }[schema.type] ?? null;
}

const isEmpty = (data) => typeof data === 'object' && data !== null && !Object.keys(data).length;

const wrong = [];

/**
 * Note an answer that the API cannot give. The test fails when it ends: a screen would catch an error thrown here.
 * `{}` or `[]` is from a test that is not about this request: it gets an answer with every field, and nothing in them.
 */
export function checkAnswer(method, address, data) {
  const path = String(address).replace(/^https?:\/\/[^/]+/, '');
  if (!path.startsWith('/api/')) return data;
  const route = findRoute(api, method, path);
  if (!route) {
    wrong.push(`The API has no ${method} ${path}`);
    return data;
  }
  if (route.answer && isEmpty(data)) return emptyAnswer(route.answer);
  const found = route.answer ? problems(data, route.answer, 'answer') : [];
  if (found.length) wrong.push(`${method} ${path} does not answer this:\n  ${found.slice(0, 8).join('\n  ')}`);
  return data;
}

/** For setup.js, after each test. */
export function failOnWrongAnswers() {
  const found = [...new Set(wrong.splice(0))];
  if (found.length) throw new Error(`The stand-ins for the API are not like web/openapi.json:\n${found.join('\n')}`);
}

/** `answer`, a stand-in for api(), with everything it gives back checked. */
export function checked(answer) {
  return (path, ...rest) => {
    const given = answer(path, ...rest);
    const check = (data) => checkAnswer(rest[0]?.method || 'GET', path, data);
    return typeof given?.then === 'function' ? given.then(check) : given;
  };
}
