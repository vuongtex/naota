// What the owner is told after a pack went in differently from what the consent screen showed.
//
//     node tests/js/test_pack_install_result.js
//
// The server answers /packs/install with `warning` when files of the source were left out for safety.
// The page used to drop that sentence, so the owner believed everything had been installed.
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..', '..');
const source = fs.readFileSync(path.join(root, 'dashboard', 'packs.js'), 'utf8');
const words = (lang) => JSON.parse(fs.readFileSync(path.join(root, 'dashboard', 'i18n', lang + '.json'), 'utf8'));
const failed = [];
function check(label, passed, detail) {
	console.log((passed ? 'ok   ' : 'FAIL ') + label + (passed ? '' : '  ' + JSON.stringify(detail)));
	if (!passed) failed.push(label);
}

const PACK = { id: 'naota.a', name: 'Pack A', version: '1', download: { url: 'https://s.test/a.zip', sha256: 'x' } };
const INSPECTED = { ok: true, id: 'naota.a', name: 'Pack A', version: '1', staging_id: 's', sha256: 'x', provides: {} };

// Opens the consent screen of PACK, presses the install button, returns the last dialog drawn.
async function lastDialog(reply, lang) {
	const byId = {};
	const dialogs = [];
	const element = () => {
		const el = {
			style: {},
			dataset: {},
			classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
			appendChild() {},
			remove() {},
			setAttribute() {},
			removeAttribute() {},
			getAttribute: () => null,
			addEventListener() {},
			focus() {},
			querySelector: () => element(),
			querySelectorAll: () => [],
		};
		let html = '';
		Object.defineProperty(el, 'innerHTML', {
			get: () => html,
			set: (value) => {
				html = value;
				if (String(value).includes('goim-than')) dialogs.push(value);
			},
		});
		return el;
	};
	const document = {
		body: element(),
		activeElement: null,
		createElement: element,
		getElementById: (id) => (id === 'pkLic' ? null : (byId[id] = byId[id] || element())),
		querySelector: () => null,
		querySelectorAll: () => [],
		addEventListener() {},
		removeEventListener() {},
	};
	const answers = { '/packs/store': { packs: [PACK] }, '/packs/install-url': INSPECTED, '/packs/install': reply };
	const fetch = async (url) => ({ json: async () => answers[url.split('?')[0]] || {} });
	const table = words(lang);
	const t = (key, vars) =>
		String(table[key] || key).replace(/\{(\w+)\}/g, (_m, name) => String((vars || {})[name] ?? ''));
	const window = { ic: () => '', t };
	new Function('window', 'document', 'fetch', source)(window, document, fetch);
	await window.NaotaPacks.caiGoiKho('naota.a', { sauKhiCai() {} });
	const before = dialogs.length;
	await byId.pkCai.onclick();
	return dialogs.slice(before).pop() || '';
}

async function main() {
	for (const lang of ['vi', 'en']) {
		const table = words(lang);
		const html = await lastDialog({ ok: true, vault: {}, warning: 'left out 2 files: a.py <b>' }, lang);
		check(
			`${lang}: the warning is shown, escaped, under its own title`,
			html.includes('left out 2 files: a.py &lt;b&gt;') && html.includes(table['store.installed_note.title']),
			html,
		);
	}
	const renamed = { doi_ten: [{ goc: 'old-name', slug: 'new-name' }] };
	let html = await lastDialog({ ok: true, vault: renamed, warning: 'LEFT OUT' }, 'en');
	check(
		'a warning and new names share one dialog',
		html.includes('LEFT OUT') && html.includes('new-name') && html.includes(words('en')['store.installed_renamed.title']),
		html,
	);
	html = await lastDialog({ ok: true, vault: renamed, warning: '' }, 'en');
	check('new names alone show no warning box', html.includes('new-name') && !html.includes('left out'), html);
	html = await lastDialog({ ok: true, vault: {}, warning: '' }, 'en');
	check('a plain install shows nothing more', html === '', html);

	if (failed.length) {
		console.log(`\n${failed.length} FAILED`);
		process.exit(1);
	}
	console.log('\nAll passed.');
}
main();
