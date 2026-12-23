import path from 'node:path';

const SRC = path.resolve(import.meta.dirname, '../src');

/** The folder under src/modules/ that a file is in, or null. */
function moduleOf(file) {
  const [top, name, ...rest] = path.relative(SRC, file).split(path.sep);
  return top === 'modules' && rest.length ? name : null;
}

/**
 * Only a module's own files import from its folder, so the web app still builds without it. Shared code finds
 * modules with import.meta.glob. `allowed` lists the modules that may import another: { [module]: [others] }.
 */
export default {
  meta: {
    type: 'problem',
    schema: [{ type: 'object', properties: { allowed: { type: 'object' } }, additionalProperties: false }],
    messages: {
      other: 'This imports from modules/{{target}}/. Move what is shared to core/ or public/, or find it with import.meta.glob.',
    },
  },
  create(context) {
    const own = moduleOf(context.filename);
    const allowed = context.options[0]?.allowed?.[own] || [];
    const check = ({ source }) => {
      if (typeof source?.value !== 'string' || !source.value.startsWith('.')) return;
      const target = moduleOf(path.resolve(path.dirname(context.filename), source.value));
      if (target && target !== own && !allowed.includes(target)) {
        context.report({ node: source, messageId: 'other', data: { target } });
      }
    };
    return {
      ImportDeclaration: check, ExportNamedDeclaration: check, ExportAllDeclaration: check, ImportExpression: check,
    };
  },
};
