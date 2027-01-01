import js from '@eslint/js';
import globals from 'globals';
import reactPlugin from 'eslint-plugin-react';
import reactHooks from 'eslint-plugin-react-hooks';
import tseslint from 'typescript-eslint';
import apiAnswer from './eslint-rules/apiAnswer.js';
import moduleFolders from './eslint-rules/moduleFolders.js';
import waitForFocus from './eslint-rules/waitForFocus.js';

const unused = { argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_' };

const NEVER = [
  {
    selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
    message: 'Avoid dangerouslySetInnerHTML; render structured React elements instead.',
  },
  {
    selector: "AssignmentExpression[left.property.name='innerHTML']",
    message: 'Avoid direct .innerHTML assignment; use textContent or React elements.',
  },
];
const HTTP_REGEX = {
  selector: "CallExpression[callee.property.name='test'][callee.object.regex.pattern='^\\\\^https\\\\?:\\\\/\\\\/']",
  message: 'Use safeHttpUrl() / isExternalHttpUrl() from core/safeUrl.js instead of inline HTTP regexes.',
};
// A number written beside a filter by hand is counted by other code than the list, and the two drift apart.
const COUNTED_FILTERS = [
  {
    selector: ":matches(Literal[value=/category-chip(?!-bar)/], TemplateElement[value.raw=/category-chip(?!-bar)/])",
    message: 'Use FilterChips from core/, which counts and shows the rows with the same test.',
  },
  {
    selector: "JSXElement[openingElement.name.name='option'] > JSXExpressionContainer MemberExpression[property.name='length']:not(CallExpression MemberExpression)",
    message: 'Use FilterSelect from core/, which counts and shows the rows with the same test.',
  },
];
// A stored code such as "needs_info" is not for people.
const CODE = '/^(status|payment_status|payment_method|dispute_status|bill_type|item_type|entry_type|result|last_result|condition|priority|stance|outcome|enforcement_stage|doc_kind|due_status|as_built_status|survey_type|todo_status)$/';
const CODE_WORDS = [
  `:matches(JSXElement, JSXFragment) > JSXExpressionContainer > MemberExpression[computed=false][property.name=${CODE}]:not([object.name=/^(agenda|action)$/])`,
  `:matches(JSXElement, JSXFragment) > JSXExpressionContainer > LogicalExpression[operator='||'] > MemberExpression.left[computed=false][property.name=${CODE}]`,
  `CallExpression[callee.property.name=/^(replace|replaceAll|toUpperCase)$/] > MemberExpression.callee > MemberExpression[property.name=${CODE}]`,
].map((selector) => ({ selector, message: 'This shows a stored code. Use inWords, inSentence or WordOptions from core/.' }));
// The clock of a visitor's computer is not the city's.
const OWN_CLOCK = [
  'CallExpression[callee.property.name=/^(getHours|getMinutes|getDate|setHours|toLocaleDateString|toLocaleTimeString)$/]',
  "MemberExpression[property.name='getFullYear'] > NewExpression[callee.name='Date'][arguments.length=0]",
].map((selector) => ({ selector, message: "This reads the visitor's clock. Use core/cityTime.ts or core/format.ts." }));
// How a question is worded: docs/decisions/0004-one-owner-per-rule.md, "Asking before going on".
const ASKED = "CallExpression[callee.name='confirmAction']";
const QUESTIONS = [
  [`${ASKED} Property[key.name='title'] > Literal[value=/[^?]$/]`, 'The title is the question: "Delete permit PRM-12?".'],
  [`${ASKED} Property[key.name='title'] > TemplateLiteral > TemplateElement[tail=true][value.raw=/(^|[^?])$/]`, 'The title is the question: "Delete permit PRM-12?".'],
  [`${ASKED} Property[key.name='confirmLabel'] > Literal[value=/^(ok|okay|yes|confirm|continue|submit|proceed)$/i]`, 'The button says what is done: "Delete permit".'],
].map(([selector, message]) => ({ selector, message }));
// Which role may do what is decided on the server, which sends the permissions and facts such as `has_workspace`.
const OWN = 'MemberExpression[property.name="role"][object.name=/^(me|user|viewer)$/]';
const BY_ROLE = [
  `BinaryExpression ${OWN}`, `CallExpression[callee.property.name=/^(has|includes)$/] ${OWN}`, `JSXAttribute > JSXExpressionContainer > ${OWN}`,
  "MemberExpression[property.name=/^(includes|some)$/][object.property.name='permissions']",
  "MemberExpression[property.name=/^(includes|some)$/] > LogicalExpression.object > MemberExpression[property.name='permissions']",
].map((selector) => ({ selector, message: 'Use hasPermission or isAdministrator from core/roles.js, or a fact that /api/me sends.' }));
// A row that keeps its own copy of a saved value goes on showing it after a cancel, a failure or somebody else's change.
const ROW_COPIES = {
  selector: "JSXAttribute[name.name='defaultValue'] > JSXExpressionContainer",
  message: 'The box would keep this value after the row is loaded again. Use RowTextBox or useRowDraft from core/.',
};
const ROW_STATE = {
  selector: "CallExpression[callee.name='useState'] > :matches(MemberExpression, LogicalExpression[left.type='MemberExpression'])",
  message: 'A row shows the saved value. Use useRowDraft from core/ for a choice that waits for Save.',
};

/** A dialog's own close button would skip the question about changes that are not saved. */
const DIALOG_CLOSE = [
  {
    selector: "JSXElement[openingElement.name.name='ModalDialog'] JSXElement[openingElement.name.name=/^(button|BusyButton)$/] > JSXText[value=/^\\s*(Cancel|Close)\\s*$/]",
    message: 'Use CloseDialogButton from core/. It asks before changes are lost.',
  },
  { selector: "ImportDeclaration[source.value=/DialogShell/]", message: 'Use ModalDialog from core/. DialogShell is for a question.' },
  { selector: "JSXAttribute[name.name='aria-label'][value.value='Close dialog']", message: 'Use ModalHeader from core/. Its close button asks before changes are lost.' },
];

const KEPT_BY_DIALOG = 'Give the dialog its own component, drawn only while it is open. What was typed in it must go when it closes.';
const DIALOG_STATE = [
  { selector: "LogicalExpression > JSXElement[openingElement.name.name='ModalDialog'] JSXOpeningElement[name.name=/^(input|select|textarea|form|Field|\\w*Form|\\w*Fields)$/]", message: KEPT_BY_DIALOG },
  { selector: "Program:has(ImportDeclaration[source.value=/\\/ModalDialog/]) IfStatement[test.operator='!'][test.argument.name='open'] > ReturnStatement", message: KEPT_BY_DIALOG },
];

const SPOKEN_CODE = {
  selector: "CallExpression[callee.name='announce'] > TemplateLiteral > :matches(MemberExpression[property.name='status'], Identifier[name='status'])",
  message: 'A screen reader would say the code. Use inWords() from core/words.js.',
};

const SUBMIT_BUTTON = [
  {
    selector: "JSXOpeningElement[name.name='button']:has(> JSXAttribute[name.name='type'][value.value='submit'])",
    message: 'A second press would send the form again. Use BusyButton with the `busy` of useAppForm.',
  },
  {
    selector: "JSXOpeningElement[name.name='BusyButton']:has(> JSXAttribute[name.name='type'][value.value='submit']):not(:has(> JSXAttribute[name.name='busy']))",
    message: 'Give it the `busy` of useAppForm, or busy={false} where nothing is sent to the server.',
  },
];

const BADGE = {
  selector: "JSXAttribute[name.name='className'] :matches(Literal[value=/(^|\\s)badge(\\s|$)/], TemplateElement[value.raw=/(^|\\s)badge(\\s|$)/]), JSXAttribute[name.name='className'][value.value=/(^|\\s)badge(\\s|$)/]",
  message: 'Use StatusBadge from core/ for the status of a record, so that it has the same words and color everywhere, and Tag for anything else.',
};

const REQUIRED_MARK = [
  {
    selector: ":matches(JSXText, Literal, TemplateElement):matches([value=/\\(required( unless.*)?\\)/i], [value.raw=/\\(required( unless.*)?\\)/i])",
    message: 'Use Field with `required`, or RequiredMark, from core/. A screen reader would say "required" twice.',
  },
  {
    selector: "JSXElement[openingElement.name.name=/^(label|legend|span)$/] > :matches(JSXText[value=/\\*\\s*$/], JSXExpressionContainer > ConditionalExpression > Literal[value=/\\s\\*$/])",
    message: 'Use Field with `required`, or RequiredMark, from core/. A star has to be explained on every form.',
  },
  {
    selector: "JSXElement:not([openingElement.name.name='Field']):not(:has(JSXOpeningElement[name.name='RequiredMark'])) > JSXElement[openingElement.name.name=/^(input|select|textarea)$/]:not(:matches(JSXElement[openingElement.name.name='Question'], JSXElement[openingElement.name.name='fieldset']:has(JSXOpeningElement[name.name='RequiredMark'])) *) > JSXOpeningElement > JSXAttribute[name.name='required']",
    message: 'Use Field with `required`, or RequiredMark, from core/. The label must say that the field is required.',
  },
];

const FORM = {
  selector: "JSXOpeningElement[name.name='form']",
  message: 'Use Form and useAppForm from core/. They say what went wrong, send once, and ask before typing is lost. A search box can say why it needs neither.',
};

const TABS = {
  selector: "JSXAttribute[name.name='role'][value.value=/^(tab|tablist)$/]",
  message: 'Use TabList from core/. It has the keys, the names and the selected state that screen readers need.',
};

const WIDGET = {
  selector: "JSXAttribute[name.name='role'][value.value=/^(dialog|alertdialog|menu|menuitem|listbox|option|combobox)$/]",
  message: 'Use ModalDialog, Popover or ActionMenu from core/, or a component of React Aria. They have the keys, the focus and the names that screen readers need.',
};

const TRY_AGAIN = {
  selector: "JSXElement[openingElement.name.name=/^(button|BusyButton)$/] > JSXText[value=/^\\s*(try again|retry loading)\\s*$/i]",
  message: 'Use LoadError from core/. It has the wording, and keeps the focus when the button goes away.',
};

/** A request that only reads: it has an address and nothing else. */
const READ = 'CallExpression[callee.name=/^(api|publicFetch|fetchAllPages)$/][arguments.length=1]';
const FAILED_LOAD = 'Use useLoad and LoadError from core/, so that the person sees what is missing and can try again. If nothing is lost by it: .catch(notNeeded(why)) from core/notNeeded.js.';
const LOST_LOADS = [
  { selector: `CallExpression[callee.property.name='catch']:has(${READ}) > ArrowFunctionExpression:matches([body.type='BlockStatement'][body.body.length=0], :has(CallExpression[callee.name='showToast']))`, message: FAILED_LOAD },
  { selector: "CallExpression[callee.name='useEffect'] CallExpression[callee.property.name='catch'][callee.object.callee.name=/^(load|read|fetch)/] CallExpression[callee.name='showToast']", message: FAILED_LOAD },
  { selector: ':matches(JSXText[value=/(reload|refresh) the page to try again/i], Literal[value=/(reload|refresh) the page to try again/i])', message: FAILED_LOAD },
];

const HAND_LOADED = {
  // One argument is a request that only reads.
  selector: "CallExpression[callee.name='useEffect'] CallExpression[callee.name=/^(api|publicFetch|fetchAllPages)$/][arguments.length=1]",
  message: 'Load with useApi, useRows or usePages from core/useApi.js, or their public twins in core/usePublicApi.js.',
};

const FETCH = {
  // Only another website's address may be asked directly.
  selector: "CallExpression[callee.name='fetch']:not([arguments.0.quasis.0.value.raw=/^https:/])",
  message: 'Use api() on staff pages, or publicFetch from core/publicFetch.js where anyone may look.',
};

const LATE_CONTACT = {
  selector: "CallExpression[callee.name='useEffect'] > ArrayExpression MemberExpression[property.name='email']",
  message: 'Use useLateContact from core/contactPrefill.js.',
};

/** The files that own what the others may not write for themselves. */
const OWNERS = ['src/core/contactPrefill.ts', 'src/core/{http,publicFetch}.ts', 'src/core/safeUrl.{js,ts}', 'src/core/{FilterChips,SearchForm,Tag,RequiredMark,TabList,LoadError,Form,Popover}.tsx', 'src/core/shell/ViewTabs.tsx', 'src/core/{ModalHeader,ModalDialog,ConfirmDialog,ReauthDialog}.tsx'];
// Outside React Router's own history, no screen hears of the change.
const ADDRESS_BY_HAND = [
  { selector: 'CallExpression[callee.property.name=/^(pushState|replaceState)$/]', message: 'Change the address with `useNavigate` or a hook of core/address.ts, so that every screen follows it.' },
  { selector: "CallExpression[callee.property.name='addEventListener'][arguments.0.value='popstate']", message: 'Read the address with `useLocation`, or a hook of core/address.ts.' },
];
const ONE_OWNER = [...NEVER, ...ADDRESS_BY_HAND, HTTP_REGEX, ...COUNTED_FILTERS, ...CODE_WORDS, ...OWN_CLOCK, ...QUESTIONS, ...BY_ROLE, ROW_COPIES, ...DIALOG_CLOSE, ...DIALOG_STATE, SPOKEN_CODE, ...SUBMIT_BUTTON, BADGE, ...REQUIRED_MARK, FORM, TABS, WIDGET, TRY_AGAIN, ...LOST_LOADS, HAND_LOADED, FETCH, LATE_CONTACT];

export default [
  { ignores: ['dist/**', 'node_modules/**', 'scripts/**', 'src/core/apiTypes/**'] },
  js.configs.recommended,
  {
    files: ['src/**/*.{js,jsx,ts,tsx}'],
    languageOptions: {
      ecmaVersion: 2024,
      sourceType: 'module',
      parserOptions: { ecmaFeatures: { jsx: true } },
      globals: {
        ...globals.browser,
        ...globals.node,
      },
    },
    plugins: {
      react: reactPlugin,
      'react-hooks': reactHooks,
    },
    settings: {
      react: { version: 'detect' },
    },
    rules: {
      'react-hooks/rules-of-hooks': 'error',
      'react-hooks/exhaustive-deps': 'error',
      'react-hooks/refs': 'error',
      'react-hooks/purity': 'error',
      'react-hooks/immutability': 'error',
      'react/jsx-uses-react': 'error',
      'react/jsx-uses-vars': 'error',
      'react/jsx-no-undef': 'error',
      'no-unused-vars': ['error', unused],
      'no-empty': ['error', { allowEmptyCatch: true }],
      'no-eval': 'error',
      'no-implied-eval': 'error',
      'no-new-func': 'error',
      'no-restricted-syntax': ['error', ...NEVER],
    },
  },
  {
    // TypeScript files get every rule above and below. Only the rules that cannot read types are swapped out.
    files: ['src/**/*.{ts,tsx}'],
    languageOptions: { parser: tseslint.parser },
    plugins: { '@typescript-eslint': tseslint.plugin },
    rules: {
      // Turns off core rules such as no-undef that misread types; tsc reports each of those mistakes.
      ...tseslint.configs.eslintRecommended.rules,
      'no-unused-vars': 'off',
      '@typescript-eslint/no-unused-vars': ['error', unused],
      '@typescript-eslint/no-explicit-any': 'error',
      '@typescript-eslint/ban-ts-comment': ['error', { 'ts-ignore': true, 'ts-nocheck': true, 'ts-expect-error': 'allow-with-description' }],
    },
  },
  {
    // Rules that ask tsc what a value is. A refused request that no screen handles is shown by ToastProvider, so
    // `void` before a call says that nothing waits for it, and an async function may be a button's action.
    files: ['src/**/*.{ts,tsx}'],
    languageOptions: { parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname } },
    plugins: { api: { rules: { answer: apiAnswer } } },
    rules: {
      'api/answer': 'error',
      '@typescript-eslint/await-thenable': 'error',
      '@typescript-eslint/no-floating-promises': 'error',
      '@typescript-eslint/no-misused-promises': ['error', { checksVoidReturn: false }],
      '@typescript-eslint/no-unnecessary-type-assertion': 'error',
    },
  },
  {
    files: ['src/**/*.{js,jsx,ts,tsx}'],
    ignores: [...OWNERS, 'src/**/*.test.{js,jsx,ts,tsx}', 'src/**/__tests__/**', 'src/test/**'],
    rules: { 'no-restricted-syntax': ['error', ...ONE_OWNER] },
  },
  {
    files: ['src/**/*{Row,Rows,Table,List}.tsx'],
    ignores: OWNERS,
    rules: { 'no-restricted-syntax': ['error', ...ONE_OWNER, ROW_STATE] },
  },
  {
    // Nothing outside a module's folder imports from it. Each exception is two modules that share their pages.
    // Nothing but main.jsx imports from admin/.
    files: ['src/**/*.{js,jsx,ts,tsx}'],
    ignores: ['src/**/__tests__/**'],
    plugins: { local: { rules: { 'module-folders': moduleFolders } } },
    rules: {
      'local/module-folders': ['error', { allowed: { reservations: ['calendar'] } }],
    },
  },
  {
    files: ['src/**/*.test.{js,jsx,ts,tsx}'],
    plugins: { tests: { rules: { 'wait-for-focus': waitForFocus } } },
    rules: { 'tests/wait-for-focus': 'error' },
  },
  {
    // Size and complexity limits for production code. Existing offenders are counted
    // in eslint-suppressions.json; only remove from that file, never add.
    files: ['src/**/*.{js,jsx,ts,tsx}'],
    ignores: ['src/**/*.test.{js,jsx,ts,tsx}', 'src/**/__tests__/**', 'src/test/**'],
    rules: {
      'max-lines-per-function': ['error', { max: 200, skipBlankLines: true, skipComments: true, IIFEs: true }],
      complexity: ['error', 20],
    },
  },
];
