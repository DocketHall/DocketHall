/** Small pages, each with one fault the checks must find. `GOOD` has none and must pass them all. */
const page = ({ lang = 'lang="en"', title = '<title>Planted fault</title>', head = '', header = '', main = '', end = '' } = {}) => `<!doctype html>
<html ${lang}>${title}<style>
  body { margin: 0; font: 16px/1.4 sans-serif; } .skip-link { position: absolute; top: -99px; } .skip-link:focus { top: 0; }
  :focus-visible { outline: 3px solid #1d4ed8; outline-offset: 2px; } main { padding: 20px; }
  button, input { min-height: 32px; margin: 6px; border: 1px solid #333; } h1, h2 { margin: 8px; }
</style>${head}<body><a class="skip-link" href="#main">Skip to main content</a><header><a href="/home">Home</a> ${header}</header>
<main id="main" tabindex="-1"><h1>Page</h1><h2>Part</h2><button type="button">Save</button><label>Name <input></label>${main}</main>${end}</body></html>`;

const picker = (style) => `<style>.pick { display: inline-block; padding: 8px; position: relative } .pick input { position: absolute; width: 1px; height: 1px; min-height: 0; margin: -1px; padding: 0; border: 0; overflow: hidden; clip: rect(0,0,0,0) } ${style}</style><label class="pick">Browse <input type="file"></label>`;

export const GOOD = page({ main: `${picker('.pick:focus-within { outline: 3px solid #1d4ed8 }')}` + '<img alt="A heron" src="data:,"><fieldset><legend>Size</legend><label><input type="radio" name="s"> Small</label></fieldset>' });

export const FAULTS = [
  { criterion: '1.1.1', name: 'picture without alt text', html: page({ main: '<img src="data:image/svg+xml,<svg xmlns=\'http://www.w3.org/2000/svg\' width=\'40\' height=\'40\'/>">' }) },
  { criterion: '1.3.1', name: 'skipped heading level', html: page({ main: '<h4>Deep</h4>' }) },
  { criterion: '1.3.1', name: 'radio buttons without a group', html: page({ main: '<label><input type="radio" name="s"> Small</label>' }) },
  { criterion: '1.3.4', name: 'nothing to use on a phone on its side', html: page({ head: '<style>@media (orientation: landscape) and (max-height: 500px) { main * { display: none } }</style>' }) },
  { criterion: '1.4.2', name: 'sound that plays by itself', html: page({ main: '<audio autoplay src="data:audio/wav;base64,"></audio>' }) },
  { criterion: '1.4.4', name: 'text cut off when zoomed', html: page({ head: '<style>@media (max-width: 700px) { .cut { display: block; width: 60px; overflow: hidden; white-space: nowrap } }</style>', main: '<span class="cut">A long sentence that no longer fits</span>' }) },
  { criterion: '1.4.10', name: 'page too wide for a phone', html: page({ main: '<div style="width: 500px">Wide</div>' }) },
  { criterion: '1.4.11', name: 'faint field edge', html: page({ main: '<input aria-label="Town" style="border-color: #ddd">' }) },
  { criterion: '1.4.11', name: 'faint focus ring', html: page({ main: '<button class="faint">Faint</button><style>.faint:focus-visible { outline-color: #ccc }</style>' }) },
  { criterion: '1.4.12', name: 'text cut off when spaced out', html: page({ main: '<button style="width: 96px; height: 32px; padding: 0; overflow: hidden; white-space: nowrap">Spaced words</button>' }) },
  { criterion: '2.1.1', name: 'works by mouse only', html: page({ main: '<div onclick="1">Open</div>' }) },
  { criterion: '2.1.2', name: 'two fields that send Tab to each other', html: page({ main: '<input id="a" aria-label="A"><input id="b" aria-label="B">', end: '<script>b.onkeydown = (e) => { if (e.key === "Tab") { e.preventDefault(); a.focus(); } }</script>' }) },
  { criterion: '2.1.4', name: 'single letter shortcut', html: page({ end: '<script>document.addEventListener("keydown", (e) => { if (e.key === "s" && e.target === document.body) document.querySelector("input").focus(); })</script>' }) },
  { criterion: '2.4.1', name: 'skip link that goes nowhere', html: page().replace('href="#main"', 'href="#nowhere"') },
  { criterion: '2.4.2', name: 'no title', html: page({ title: '' }) },
  { criterion: '2.4.7', name: 'no focus ring', html: page({ main: '<button class="none">None</button><style>.none:focus-visible { outline: none }</style>' }) },
  { criterion: '2.4.7', name: 'hidden file picker whose label shows no focus', html: page({ main: picker('') }) },
  { criterion: '2.4.7', name: 'invisible stop', html: page({ header: '<a href="/x" aria-label="Hidden home" style="display: inline-flex"></a>' }) },
  { criterion: '2.4.11', name: 'focus under a fixed bar', html: page({ main: '<button style="position: fixed; bottom: 10px">Under</button>', end: '<div style="position: fixed; bottom: 0; left: 0; right: 0; height: 80px; background: #eee; z-index: 9">Bar</div>' }) },
  { criterion: '2.5.4', name: 'reacts to shaking', html: page({ end: '<script>addEventListener("devicemotion", () => {})</script>' }) },
  { criterion: '2.5.8', name: 'tiny targets side by side', html: page({ main: '<style>.t { min-height: 0; width: 14px; height: 14px; margin: 0; padding: 0 }</style><button class="t" aria-label="Up"></button><button class="t" aria-label="Down"></button>' }) },
  { criterion: '2.5.8', name: 'tiny targets on a phone only', html: page({ main: '<style>@media (max-width: 500px) { .p { min-height: 0; width: 14px; height: 14px; margin: 0; padding: 0; overflow: visible } }</style><button class="p" aria-label="Up"></button><button class="p" aria-label="Down"></button>' }) },
  { criterion: '3.1.1', name: 'no language', html: page({ lang: '' }) },
  { criterion: '3.2.1', name: 'focus that leaves the page', html: page({ main: '<button onfocus="location.hash = \'moved\'">Go</button>' }) },
  { criterion: '4.1.2', name: 'button without a name', html: page({ main: '<button type="button"><i></i></button>' }) },
];
