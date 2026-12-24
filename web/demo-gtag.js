window.dataLayer = window.dataLayer || [];
function gtag() { dataLayer.push(arguments); }
// Links in emails carry one-time codes after the "?" or "#", so only the plain address is reported.
function plainAddress(address) {
  return address ? address.split(/[?#]/)[0] : '';
}
function setAnalyticsPage() {
  gtag('set', { page_location: plainAddress(location.href), page_referrer: plainAddress(document.referrer) });
}
// The pages change address without loading again. Analytics looks for that too, once configured
// below, so these run first.
['pushState', 'replaceState'].forEach(function (name) {
  const original = history[name];
  history[name] = function () {
    const result = original.apply(this, arguments);
    setAnalyticsPage();
    return result;
  };
});
window.addEventListener('popstate', setAnalyticsPage);
gtag('js', new Date());
setAnalyticsPage();
gtag('config', 'G-HTRLP62WB7');
