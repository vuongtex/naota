// A pack's zip replaced on the Store while the page still holds an older catalog.
//
//     node tests/js/test_store_replaced_zip.js
//
// The old link answers 404, or the file no longer matches the old fingerprint. Install used to stop
// there with nothing the owner could do. Now the page reads a fresh catalog and tries once more, but
// only when the entry really changed, and the new file must match the NEW entry's fingerprint.
const fs = require('fs');
const path = require('path');

const source = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'packs.js'), 'utf8');
const failed = [];
function check(label, passed, detail) {
	console.log((passed ? 'ok   ' : 'FAIL ') + label + (passed ? '' : '  ' + JSON.stringify(detail)));
	if (!passed) failed.push(label);
}

const OLD = { url: 'https://store.test/a-1.0.0.zip', sha256: 'old' };
const NEW = { url: 'https://store.test/a-1.0.1.zip', sha256: 'new' };
const card = (download) => ({ id: 'naota.a', name: 'Pack A', version: '1', download });
const GONE = { ok: false, stage: 'download', status: 404, error: 'NOT FOUND ERROR' };
const MISMATCH = { ok: false, stage: 'verify', error: 'FINGERPRINT ERROR' };
const INSPECTED = {
	ok: true,
	id: 'naota.a',
	name: 'Pack A',
	version: '1.0.1',
	staging_id: 's',
	sha256: 'new',
	vault: { agents: [], workflows: [], skills: [] },
	provides: {},
};

// Runs caiGoiKho (the same installFromUrl as the Store page) against scripted answers. `answers` maps
// a download link to the reply of /packs/install-url.
async function install(freshDownload, answers) {
	const asked = [];
	let refreshes = 0;
	let screen = '';
	const element = () => ({
		style: {},
		dataset: {},
		classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
		children: [],
		appendChild() {},
		remove() {},
		setAttribute() {},
		getAttribute: () => null,
		addEventListener() {},
		focus() {},
		querySelector: () => element(),
		querySelectorAll: () => [],
		set innerHTML(html) {
			screen = html;
		},
		get innerHTML() {
			return screen;
		},
	});
	const document = {
		body: element(),
		activeElement: null,
		createElement: element,
		getElementById: () => element(),
		querySelector: () => null,
		querySelectorAll: () => [],
		addEventListener() {},
		removeEventListener() {},
	};
	const fetch = async (url, init) => {
		let reply;
		if (url.startsWith('/packs/install-url')) {
			const body = JSON.parse(init.body);
			asked.push(body);
			reply = answers[body.url](body);
		} else if (url.startsWith('/packs/store')) {
			const refresh = url.includes('refresh=1');
			if (refresh) refreshes += 1;
			reply = { packs: refresh ? (freshDownload ? [card(freshDownload)] : []) : [card(OLD)] };
		} else {
			throw new Error('unexpected call: ' + url);
		}
		return { json: async () => reply };
	};
	const window = { ic: () => '', t: (key) => key };
	new Function('window', 'document', 'fetch', source)(window, document, fetch);
	const result = await window.NaotaPacks.caiGoiKho('naota.a');
	return { asked, refreshes, screen, result };
}

const consentShown = (run) => run.screen.includes('id="pkCai"');

async function main() {
	let run = await install(NEW, { [OLD.url]: () => GONE, [NEW.url]: () => INSPECTED });
	check(
		'404 with a new link: retried once with the new link and the new fingerprint',
		run.refreshes === 1 &&
			run.asked.length === 2 &&
			run.asked[1].url === NEW.url &&
			run.asked[1].expect_sha256 === NEW.sha256,
		run,
	);
	check('... and the consent screen still comes first', consentShown(run), run.screen);

	run = await install(OLD, { [OLD.url]: () => GONE });
	check(
		'404 with the same link: no retry, the original error is shown',
		run.asked.length === 1 && run.screen.includes('NOT FOUND ERROR') && !consentShown(run),
		run,
	);

	run = await install(null, { [OLD.url]: () => GONE });
	check(
		'the pack left the Store: the original error is shown',
		run.asked.length === 1 && run.screen.includes('NOT FOUND ERROR'),
		run,
	);

	run = await install(
		{ url: OLD.url, sha256: 'new' },
		{ [OLD.url]: (body) => (body.expect_sha256 === 'new' ? INSPECTED : MISMATCH) },
	);
	check(
		'mismatch, and the Store published a new fingerprint: checked against that one',
		run.asked.length === 2 && run.asked[1].expect_sha256 === 'new' && consentShown(run),
		run,
	);

	run = await install(OLD, { [OLD.url]: () => MISMATCH });
	check(
		'mismatch with nothing new on the Store: stopped, no consent screen',
		run.asked.length === 1 && run.screen.includes('FINGERPRINT ERROR') && !consentShown(run),
		run,
	);

	run = await install(NEW, { [OLD.url]: () => MISMATCH, [NEW.url]: () => MISMATCH });
	check(
		'mismatch again after the refresh: stopped after exactly one retry',
		run.asked.length === 2 && run.refreshes === 1 && !consentShown(run),
		run,
	);

	run = await install({ url: NEW.url }, { [OLD.url]: () => MISMATCH });
	check(
		'a fresh entry without a fingerprint never replaces one that had it',
		run.asked.length === 1 && run.screen.includes('FINGERPRINT ERROR'),
		run,
	);

	run = await install(NEW, {
		[OLD.url]: () => ({ ok: false, stage: 'download', status: null, error: 'NO NETWORK' }),
	});
	check(
		'no network: no catalog refresh, the original error is shown',
		run.asked.length === 1 && run.refreshes === 0 && run.screen.includes('NO NETWORK'),
		run,
	);

	if (failed.length) {
		console.log(`\n${failed.length} FAILED`);
		process.exit(1);
	}
	console.log('\nAll passed.');
}
main();
