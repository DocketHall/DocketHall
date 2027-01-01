const isCall = (node, name) => node?.type === 'CallExpression' && node.callee.name === name;

/** Whether the code of this node, without the functions it defines, matches. */
function has(node, matches, keys) {
  if (!node || /Function/.test(node.type)) return false;
  return matches(node) || (keys[node.type] ?? []).some((key) => [node[key]].flat().some((child) => has(child, matches, keys)));
}

const waits = (node) => node.type === 'AwaitExpression' || (node.type === 'ForOfStatement' && node.await);

/** `press('Save')`, `fireEvent.click(await found)`, `button.focus()`: done last, and not a check. */
const acts = ({ type, expression }) => type === 'ExpressionStatement' && expression.type !== 'AwaitExpression'
  && !(expression.type === 'CallExpression' && isExpect(expression));

/** `expect(a).toBe(b)`, `expect(a).not.toBe(b)`. */
function isExpect(call) {
  let node = call.callee;
  while (node.type === 'MemberExpression') node = node.object;
  return isCall(node, 'expect');
}

/**
 * In a test, the focus that moves after an answer, a closing dialog or a timer may come a moment later than what the
 * test waited for. So where the last thing before `expect(x).toHaveFocus()` is an `await`, it must wait for the focus too.
 *
 * Right after a click or a key the test may look at once: nothing else can have run in between, so the focus either
 * moved with it, every time, or the test fails every time.
 */
export default {
  meta: {
    type: 'problem',
    schema: [],
    messages: {
      wait: 'The focus may come a moment later: `await waitFor(() => expect(…).toHaveFocus())`. Where it must have stayed, compare it with `document.activeElement`.',
    },
  },
  create(context) {
    const { visitorKeys } = context.sourceCode;
    return {
      "CallExpression[callee.property.name='toHaveFocus'][callee.object.callee.name='expect']"(node) {
        let at = node;
        while (at.parent && !/Function|Program/.test(at.parent.type)) {
          const { parent } = at;
          if (parent.type === 'BlockStatement') {
            for (const before of parent.body.slice(0, parent.body.indexOf(at)).reverse()) {
              if (acts(before)) return undefined;
              if (has(before, waits, visitorKeys)) return context.report({ node, messageId: 'wait' });
            }
          }
          at = parent;
        }
        return undefined;
      },
    };
  },
};
