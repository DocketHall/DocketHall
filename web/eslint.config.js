import js from '@eslint/js';
import globals from 'globals';
import reactPlugin from 'eslint-plugin-react';
import reactHooks from 'eslint-plugin-react-hooks';

export default [
  { ignores: ['dist/**', 'node_modules/**', 'scripts/**'] },
  js.configs.recommended,
  {
    files: ['src/**/*.{js,jsx}'],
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
      'react-hooks/exhaustive-deps': 'warn',
      'react-hooks/refs': 'error',
      'react-hooks/purity': 'error',
      'react-hooks/immutability': 'error',
      'react/jsx-uses-react': 'error',
      'react/jsx-uses-vars': 'error',
      'react/jsx-no-undef': 'error',
      'no-unused-vars': ['error', { argsIgnorePattern: '^_', varsIgnorePattern: '^_', caughtErrorsIgnorePattern: '^_' }],
      'no-empty': ['error', { allowEmptyCatch: true }],
      'no-eval': 'error',
      'no-implied-eval': 'error',
      'no-new-func': 'error',
      'no-restricted-syntax': [
        'error',
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: 'Avoid dangerouslySetInnerHTML; render structured React elements instead.',
        },
        {
          selector: "AssignmentExpression[left.property.name='innerHTML']",
          message: 'Avoid direct .innerHTML assignment; use textContent or React elements.',
        },
      ],
    },
  },
  {
    files: ['src/**/*.{js,jsx}'],
    ignores: ['src/core/safeUrl.js', 'src/**/*.test.{js,jsx}', 'src/**/__tests__/**'],
    rules: {
      'no-restricted-syntax': [
        'error',
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: 'Avoid dangerouslySetInnerHTML; render structured React elements instead.',
        },
        {
          selector: "AssignmentExpression[left.property.name='innerHTML']",
          message: 'Avoid direct .innerHTML assignment; use textContent or React elements.',
        },
        {
          selector: "CallExpression[callee.property.name='test'][callee.object.regex.pattern='^\\\\^https\\\\?:\\\\/\\\\/']",
          message: 'Use safeHttpUrl() / isExternalHttpUrl() from core/safeUrl.js instead of inline HTTP regexes.',
        },
      ],
    },
  },
  {
    // core/ does not depend on features; the module registry is the only link to them.
    files: ['src/core/**/*.{js,jsx}'],
    ignores: ['src/core/registry.js', 'src/core/registrySlots.js', 'src/core/registryPages.js', 'src/**/__tests__/**'],
    rules: {
      'no-restricted-imports': ['error', { patterns: [{ group: ['**/modules/**'], message: 'Link to features through core/registry.js.' }] }],
    },
  },
  {
    // Size and complexity limits for production code. Existing offenders are counted
    // in eslint-suppressions.json; only remove from that file, never add.
    files: ['src/**/*.{js,jsx}'],
    ignores: ['src/**/*.test.{js,jsx}', 'src/**/__tests__/**', 'src/test/**'],
    rules: {
      'max-lines-per-function': ['error', { max: 200, skipBlankLines: true, skipComments: true, IIFEs: true }],
      complexity: ['error', 20],
    },
  },
];
