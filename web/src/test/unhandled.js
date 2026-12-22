/**
 * Pass promise rejections that nothing caught to `window`, as a browser does, for the rest of the
 * test. ToastProvider shows those messages, but jsdom never raises the event and Vitest fails the
 * run instead. A rejection no listener accepts is still an error. Returns a function that undoes it.
 */
export function browserRejections() {
  const before = process.listeners('unhandledRejection');
  const forward = (reason, promise) => {
    const event = Object.assign(new Event('unhandledrejection', { cancelable: true }), { reason, promise });
    window.dispatchEvent(event);
    if (!event.defaultPrevented) before.forEach((listener) => listener(reason, promise));
  };
  process.removeAllListeners('unhandledRejection');
  process.on('unhandledRejection', forward);
  return () => {
    process.off('unhandledRejection', forward);
    before.forEach((listener) => process.on('unhandledRejection', listener));
  };
}
