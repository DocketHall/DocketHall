/** Small pages, each with one fault the checks must find. `GOOD` has none and must pass them all. */
const page = ({ lang = 'lang="en"', title = '<title>Planted fault</title>', head = '', header = '', main = '', end = '' } = {}) => `<!doctype html>
<html ${lang}>${title}<style>
  body { margin: 0; font: 16px/1.4 sans-serif; } .skip-link { position: absolute; top: -99px; } .skip-link:focus { top: 0; }
  :focus-visible { outline: 3px solid #1d4ed8; outline-offset: 2px; } main { padding: 20px; }
  button, input { min-height: 32px; margin: 6px; border: 1px solid #333; } h1, h2 { margin: 8px; }
</style>${head}<body><a class="skip-link" href="#main">Skip to main content</a><header><a href="/home">Home</a> ${header}</header>
<main id="main" tabindex="-1"><h1>Page</h1><h2>Part</h2><button type="button">Save</button><label>Name <input autocomplete="name"></label>${main}</main>${end}</body></html>`;

const picker = (style) => `<style>.pick { display: inline-block; padding: 8px; position: relative } .pick input { position: absolute; width: 1px; height: 1px; min-height: 0; margin: -1px; padding: 0; border: 0; overflow: hidden; clip: rect(0,0,0,0) } ${style}</style><label class="pick">Browse <input type="file"></label>`;

export const GOOD = page({ main: `${picker('.pick:focus-within { outline: 3px solid #1d4ed8 }')}` + '<img alt="A heron" src="data:,"><fieldset><legend>Size</legend><label><input type="radio" name="s"> Small</label></fieldset>' });

/** A dialog that is open from the start and takes the focus back when it is lost. */
const modal = (more = '') => `<div id="m" role="dialog" aria-modal="true" aria-label="Sign in"><button type="button" id="first">Cancel</button><button type="button" id="last" class="last">Go</button></div>${more}<script>
  const [m, first, last] = ['m', 'first', 'last'].map((id) => document.getElementById(id));
  first.focus();
  let at = first;
  m.addEventListener('focusin', (e) => { at = e.target; });
  m.addEventListener('focusout', () => { requestAnimationFrame(() => { if (document.activeElement === document.body) at.focus(); }); });
  m.onkeydown = (e) => { if (e.key === 'Tab') { e.preventDefault(); (document.activeElement === first ? last : first).focus(); } };
</script>`;
/** A panel beside the page that closes when Tab leaves it. */
const panel = (more = '') => `<div id="panel" role="dialog" aria-label="PDFs"><button type="button" id="one">Agenda</button><button type="button">Packet</button><button type="button">Notice</button></div><button type="button">After</button><script>
  const panel = document.getElementById('panel');
  document.getElementById('one').focus();
  panel.addEventListener('focusout', (e) => { if (e.relatedTarget && !panel.contains(e.relatedTarget)) panel.remove(); });
  ${more}
</script>`;
const forScreenReaders = '<div style="position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%)"><button type="button" tabindex="-1" aria-label="Dismiss"></button></div>';

/** Right as well, though each was once taken for a fault. */
export const ALSO_GOOD = [
  ['a dialog that takes the focus back', page({ main: modal() })],
  ['a panel that closes when Tab leaves it', page({ main: panel() })],
  ['a button for screen readers only, beside another', page({ main: `<button type="button">Menu</button>${forScreenReaders}${forScreenReaders}` })],
];

export const FAULTS = [
  { criterion: '1.1.1', name: 'picture without alt text', html: page({ main: '<img src="data:image/svg+xml,<svg xmlns=\'http://www.w3.org/2000/svg\' width=\'40\' height=\'40\'/>">' }) },
  { criterion: '1.3.1', name: 'skipped heading level', html: page({ main: '<h4>Deep</h4>' }) },
  { criterion: '1.3.1', name: 'radio buttons without a group', html: page({ main: '<label><input type="radio" name="s"> Small</label>' }) },
  { criterion: '1.3.4', name: 'nothing to use on a phone on its side', html: page({ head: '<style>@media (orientation: landscape) and (max-height: 500px) { main * { display: none } }</style>' }) },
  { criterion: '1.4.2', name: 'sound that plays by itself', html: page({ main: '<audio autoplay src="data:audio/wav;base64,"></audio>' }) },
  { criterion: '1.4.4', name: 'text cut off when zoomed', html: page({ head: '<style>@media (max-width: 700px) { .cut { display: block; width: 60px; overflow: hidden; white-space: nowrap } }</style>', main: '<span class="cut">A long sentence that no longer fits</span>' }) },
  { criterion: '1.4.10', name: 'page too wide for a phone', html: page({ main: '<div style="width: 500px">Wide</div>' }) },
  { criterion: '1.4.11', name: 'faint field edge', html: page({ main: '<label>Town <input style="border-color: #ddd"></label>' }) },
  { criterion: '1.4.11', name: 'faint focus ring', html: page({ main: '<button class="faint">Faint</button><style>.faint:focus-visible { outline-color: #ccc }</style>' }) },
  { criterion: '1.4.12', name: 'text cut off when spaced out', html: page({ main: '<button style="width: 96px; height: 32px; padding: 0; overflow: hidden; white-space: nowrap">Spaced words</button>' }) },
  { criterion: '2.1.1', name: 'works by mouse only', html: page({ main: '<div onclick="1">Open</div>' }) },
  { criterion: '2.1.2', name: 'two fields that send Tab to each other', html: page({ main: '<label>A <input id="a"></label><label>B <input id="b"></label>', end: '<script>b.onkeydown = (e) => { if (e.key === "Tab") { e.preventDefault(); a.focus(); } }</script>' }) },
  { criterion: '2.1.4', name: 'single letter shortcut', html: page({ end: '<script>document.addEventListener("keydown", (e) => { if (e.key === "s" && e.target === document.body) document.querySelector("input").focus(); })</script>' }) },
  { criterion: '2.4.1', name: 'skip link that goes nowhere', html: page().replace('href="#main"', 'href="#nowhere"') },
  { criterion: '2.4.2', name: 'no title', html: page({ title: '' }) },
  { criterion: '2.4.7', name: 'no focus ring', html: page({ main: '<button class="none">None</button><style>.none:focus-visible { outline: none }</style>' }) },
  { criterion: '2.4.7', name: 'no focus ring in a dialog that takes the focus back', html: page({ main: modal('<style>.last:focus-visible { outline: none }</style>') }) },
  { criterion: '2.1.2', name: 'panel that closes before Tab reached all of it', html: page({ main: panel("document.getElementById('one').onkeydown = (e) => { if (e.key === 'Tab') panel.remove(); };") }) },
  { criterion: '2.4.7', name: 'hidden file picker whose label shows no focus', html: page({ main: picker('') }) },
  { criterion: '2.4.7', name: 'invisible stop', html: page({ header: '<a href="/x" aria-label="Hidden home" style="display: inline-flex"></a>' }) },
  { criterion: '2.4.11', name: 'focus under a fixed bar', html: page({ main: '<button style="position: fixed; bottom: 10px">Under</button>', end: '<div style="position: fixed; bottom: 0; left: 0; right: 0; height: 80px; background: #eee; z-index: 9">Bar</div>' }) },
  { criterion: '2.5.4', name: 'reacts to shaking', html: page({ end: '<script>addEventListener("devicemotion", () => {})</script>' }) },
  { criterion: '2.5.8', name: 'tiny targets side by side', html: page({ main: '<style>.t { min-height: 0; width: 14px; height: 14px; margin: 0; padding: 0 }</style><button class="t" aria-label="Up"></button><button class="t" aria-label="Down"></button>' }) },
  { criterion: '2.5.8', name: 'tiny targets on a phone only', html: page({ main: '<style>@media (max-width: 500px) { .p { min-height: 0; width: 14px; height: 14px; margin: 0; padding: 0; overflow: visible } }</style><button class="p" aria-label="Up"></button><button class="p" aria-label="Down"></button>' }) },
  { criterion: '3.1.1', name: 'no language', html: page({ lang: '' }) },
  { criterion: '3.2.1', name: 'focus that leaves the page', html: page({ main: '<button onfocus="location.hash = \'moved\'">Go</button>' }) },
  { criterion: '4.1.2', name: 'button without a name', html: page({ main: '<button type="button"><i></i></button>' }) },
  { criterion: '1.3.2', name: 'drawn in another order than it is read', html: page({ main: '<div style="display: flex; flex-direction: column-reverse"><p>First</p><p>Second</p></div>' }) },
  { criterion: '1.3.5', name: 'email field that browsers cannot fill in', html: page({ main: '<label>Email <input type="email"></label>' }) },
  { criterion: '1.4.1', name: 'link told apart by color alone', html: page({ main: '<p>Read the rules about <a href="/dogs" style="text-decoration: none; color: #00c">dogs in parks</a> before you go there.</p>' }) },
  { criterion: '1.4.3', name: 'pale text', html: page({ main: '<p style="color: #999">Pale words</p>' }) },
  { criterion: '1.4.3', name: 'pale text over a gradient', html: page({ main: '<p style="color: #fff; background: linear-gradient(#bbb, #ccc)">Pale words</p>' }) },
  { criterion: '2.4.3', name: 'tabindex that jumps the order', also: ['2.1.2'], html: page({ main: '<button type="button" tabindex="3">Jump</button>' }) },
  { criterion: '2.5.3', name: 'name without the words on the button', html: page({ main: '<button type="button" aria-label="Transmit">Send</button>' }) },
  { criterion: '3.1.2', name: 'Spanish that is not marked', html: page({ main: '<p>Los perros deben estar con una correa en todos los parques de la ciudad y no pueden entrar en el lago.</p>' }) },
  { criterion: '3.3.2', name: 'field with no label to see', html: page({ main: '<input aria-label="Parcel">' }) },
  { criterion: '3.3.2', name: 'required field that does not show it', html: page({ main: '<label>Parcel <input required></label>' }) },
];

const dialog = (open, more = '') => `<div id="d" role="dialog" aria-modal="true" aria-label="Rename" hidden><button type="button" id="in">Close</button>${more}</div>
<button type="button" id="open">Rename it</button><script>
  const d = document.getElementById('d'), opener = document.getElementById('open'), inner = document.getElementById('in');
  const close = () => { d.hidden = true; opener.focus(); };
  opener.onclick = () => { d.hidden = false; ${open} };
  inner.onclick = close; d.onkeydown = (e) => { if (e.key === 'Escape') close(); };
</script>`;
const form = (refuse) => `<form novalidate><label>Parcel * <input id="p" required aria-describedby="e"></label><span id="e" role="alert"></span><button>Send</button></form>
<script>document.querySelector('form').onsubmit = (e) => { e.preventDefault(); const p = document.getElementById('p'), told = document.getElementById('e'); ${refuse} }</script>`;
const says = (words) => `p.setAttribute('aria-invalid', 'true'); told.textContent = '${words}'; p.focus();`;

export const GOOD_IN_USE = page({ main: dialog('inner.focus();') + form(says('Enter the parcel number from your tax bill.')) });

/** What React keeps beside an element: that it handles the start of a drag. */
const dragStart = (id) => `<script>document.getElementById('${id}').__reactProps$x = { onDragStart() {} };</script>`;
const late = (then) => dialog(`import('/planted-late.js').then(() => { ${then} })`).replace('d.hidden = false;', '') + '<button type="button">Another</button>';

/** Right as well, though each was once taken for a fault. */
export const ALSO_GOOD_IN_USE = [
  ['a dialog whose code is fetched first', page({ main: late('d.hidden = false; inner.focus();') })],
  ['a button and a link that only listen for a drag', page({ main: `<button type="button" id="b">Menu</button><a href="#main" id="a">Bill</a>${dragStart('b')}${dragStart('a')}` })],
  ['a part of the page that React draws on the body', page({ main: '<script>document.body._reactListeningx = true; document.body.addEventListener("touchmove", () => {}, { passive: true });</script>' })],
];

/** Faults that only show when the page is used. */
export const FAULTS_IN_USE = [
  { criterion: '1.4.13', name: 'tip that goes away when pointed at', html: page({ main: '<style>.tip { position: absolute; top: 300px; left: 300px; display: none } .has:hover + .tip { display: block }</style><button type="button" class="has">Fee</button><span class="tip">What it costs</span>' }) },
  { criterion: '2.2.2', name: 'moves without end', html: page({ main: '<style>@keyframes slide { to { transform: translateX(90px) } } .news { animation: slide 3s infinite }</style><p class="news">News</p>' }) },
  { criterion: '2.2.2', name: 'text that changes by itself', html: page({ main: '<p id="n">0</p><script>setInterval(() => { document.getElementById("n").textContent += "1"; }, 60000)</script>' }) },
  { criterion: '2.3.1', name: 'blinks fast', html: page({ main: '<style>@keyframes blink { 50% { opacity: 0 } } .b { animation: blink .1s 20 }</style><p class="b">Alarm</p>' }) },
  { criterion: '2.4.3', name: 'dialog that does not take the focus', html: page({ main: dialog('') }) },
  { criterion: '2.4.3', name: 'dialog whose code is fetched first, and that does not take the focus', html: page({ main: late('d.hidden = false;') }) },
  { criterion: '2.5.1', name: 'page that follows fingers', html: page({ main: '<script>document.addEventListener("touchmove", () => {});</script>' }) },
  { criterion: '2.5.7', name: 'link that has to be dragged to its place', html: page({ main: `<a href="#main" id="a">Roads</a><p ondrop="1" id="p">Order</p>${dragStart('a')}` }).replace('<button type="button">Save</button>', '') },
  { criterion: '2.5.1', name: 'has to be drawn', html: page({ main: '<div onpointermove="1">Signature</div>' }).replace('<button type="button">Save</button>', '') },
  { criterion: '2.5.2', name: 'acts as soon as it is pressed', html: page({ main: '<button type="button" onmousedown="location.hash = \'gone\'">Pay</button>' }) },
  { criterion: '2.5.7', name: 'can only be dragged', html: page({ main: '<ul><li draggable="true">Roads</li></ul>' }) },
  { criterion: '3.2.2', name: 'menu that leaves the page', html: page({ main: '<label>Year <select onchange="history.pushState(0, 0, \'/other\')"><option>2026</option><option>2025</option></select></label>' }) },
  { criterion: '3.3.1', name: 'form refused without a word', html: page({ main: form('') }) },
  { criterion: '3.3.3', name: 'message that says only Invalid', html: page({ main: form(says('Invalid')) }) },
  { criterion: '3.3.4', name: 'deletes without asking', html: page({ main: '<button type="button" onclick="fetch(\'/api/things/1\', { method: \'DELETE\' })">Delete</button>' }) },
  { criterion: '4.1.2', name: 'chosen tab that does not say so', html: page({ main: '<div role="tablist"><button type="button" role="tab" aria-selected="false">Bills</button></div>' }) },
  { criterion: '4.1.3', name: 'message that is only shown', html: page({ main: '<button type="button" onclick="this.insertAdjacentHTML(\'afterend\', \'<p class=success>Your request was sent</p>\')">Ask</button>' }) },
];
