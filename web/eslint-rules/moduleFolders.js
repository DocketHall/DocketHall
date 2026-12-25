import path from 'node:path';

const SRC = path.resolve(import.meta.dirname, '../src');
const WORKSPACE_ENTRIES = ['main.jsx', 'main.tsx'].map((name) => path.join(SRC, name));

/** The folder under src/modules/ that a file is in, or null. */
function moduleOf(file) {
  const [top, name, ...rest] = path.relative(SRC, file).split(path.sep);
  return top === 'modules' && rest.length ? name : null;
}

const isAdmin = (file) => path.relative(SRC, file).split(path.sep)[0] === 'admin';

/**
 * Only a module's own files import from its folder, so the web app still builds without it. Shared code finds
 * modules with import.meta.glob. `allowed` lists the modules that may import another: { [module]: [others] }.
 *
 * Only main.jsx imports the administration screens in admin/, which keeps them out of residents' pages.
 */
export default {
  meta: {
    type: 'problem',
    schema: [{ type: 'object', properties: { allowed: { type: 'object' } }, additionalProperties: false }],
    messages: {
      other: 'This imports from modules/{{target}}/. Move what is shared to core/ or public/, or find it with import.meta.glob.',
      admin: 'This imports from admin/, which only main.jsx may do. Move what is shared to core/.',
    },
  },
  create(context) {
    const own = moduleOf(context.filename);
    const allowed = context.options[0]?.allowed?.[own] || [];
    const check = ({ source }) => {
      if (typeof source?.value !== 'string' || !source.value.startsWith('.')) return;
      const file = path.resolve(path.dirname(context.filename), source.value);
      if (isAdmin(file) && !isAdmin(context.filename) && !WORKSPACE_ENTRIES.includes(context.filename)) {
        context.report({ node: source, messageId: 'admin' });
      }
      const target = moduleOf(file);
      if (target && target !== own && !allowed.includes(target)) {
        context.report({ node: source, messageId: 'other', data: { target } });
      }
    };
    return {
      ImportDeclaration: check, ExportNamedDeclaration: check, ExportAllDeclaration: check, ImportExpression: check,
    };
  },
};
