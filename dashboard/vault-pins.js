// vault-pins.js: pinned folders in the Vault tree, and folders the tree unfolds on its own
// (requested 2026-11-11).
//
// The owner wanted to pin a folder and to pick folders that start open, so that the wiki folder
// is pinned and already unfolded. The server keeps two lists per brain (GET/POST
// /files/tree-prefs, server/vault_tree_prefs.py), so the phone and the laptop draw the same tree:
//   - pinned: shown first, above the rest of the tree, wherever they sit inside the brain;
//   - open:   unfolded as soon as the tree loads.
// Paths in both lists are relative to the BRAIN ROOT. Tree paths are relative to the browse
// ceiling instead (`home` is the brain root seen from that ceiling, "" when the ceiling is the
// brain), and toTree / toBrain convert between the two.
// console.js draws the rows and the menu; this file only holds the lists and the pure rules,
// which node tests import directly.
(() => {
	'use strict';

	const NO_PREFS = { pinned: [], open: [] };

	// Forward slashes only, no slash at either end.
	function tidyPath(value) {
		const text = value == null ? '' : String(value);
		return text.replace(/\\/g, '/').replace(/^\/+|\/+$/g, '');
	}

	// Tidy every entry, drop empty ones and repeats, keep the first-seen order.
	function uniqueFolders(list) {
		if (!Array.isArray(list)) return [];
		const seen = {};
		const result = [];
		for (const entry of list) {
			const folder = tidyPath(entry);
			if (!folder || seen[folder]) continue;
			seen[folder] = true;
			result.push(folder);
		}
		return result;
	}

	function clean(prefs) {
		const { pinned, open } = prefs || NO_PREFS;
		return { pinned: uniqueFolders(pinned), open: uniqueFolders(open) };
	}

	// Tree path (from the browse ceiling) to brain path. null means the brain root itself or a
	// place outside the brain.
	function toBrain(rel, home) {
		const treePath = String(rel || '');
		if (!home) return treePath || null;
		const inside = `${home}/`;
		if (!treePath.startsWith(inside)) return null;
		return treePath.slice(inside.length);
	}

	const toTree = (path, home) => (home ? `${home}/${path}` : path);

	function has(list, path) {
		if (!path) return false;
		const entries = list || [];
		return entries.indexOf(path) !== -1;
	}

	// New prefs with `path` added to one list ("pinned" or "open"), or taken out when already there.
	// The prefs passed in are left untouched.
	function toggled(prefs, field, path) {
		const updated = clean(prefs);
		const list = updated[field];
		const at = list.indexOf(path);
		if (at === -1) {
			list.push(path);
		} else {
			list.splice(at, 1);
		}
		return updated;
	}

	// The root listing split in two. `pinned` comes first, in pin order, each entry a row that
	// `_vtRowEl` can draw under `parent`. `rest` is the root listing minus folders already pinned.
	function splitRoot(items, prefs, home) {
		const pinnedAtRoot = {};
		const pinned = uniqueFolders(prefs && prefs.pinned).map((folder) => {
			const cut = folder.lastIndexOf('/');
			const name = folder.slice(cut + 1);
			let parent;
			if (cut === -1) {
				pinnedAtRoot[folder] = true;
				parent = home || '';
			} else {
				parent = toTree(folder.slice(0, cut), home);
			}
			return { path: folder, parent, item: { name, type: 'dir', ext: '' } };
		});
		const isPinnedRootDir = (entry) => entry && entry.type === 'dir' && pinnedAtRoot[entry.name];
		const rest = (items || []).filter((entry) => !isPinnedRootDir(entry));
		return { pinned, rest };
	}

	// Tree paths to unfold, top first, so that the brain path `path` comes into view. The list
	// starts over at each pinned folder on the way down: a pin has its own row at the top, so
	// nothing above it has to open.
	function chain(path, prefs, home) {
		const pins = prefs && prefs.pinned;
		const parts = String(path || '')
			.split('/')
			.filter(Boolean);
		let steps = [];
		let sofar = '';
		for (const part of parts) {
			sofar = sofar === '' ? part : `${sofar}/${part}`;
			if (has(pins, sofar)) steps = [];
			steps.push(toTree(sofar, home));
		}
		return steps;
	}

	const levels = (treePath) => treePath.split('/').length;

	// Each folder the tree opens on load, listed once, parents before children.
	function openPlan(prefs, home) {
		const listed = {};
		const plan = [];
		for (const folder of uniqueFolders(prefs && prefs.open)) {
			for (const treePath of chain(folder, prefs, home)) {
				if (listed[treePath]) continue;
				listed[treePath] = true;
				plan.push(treePath);
			}
		}
		return plan.sort((left, right) => levels(left) - levels(right));
	}

	const pure = { clean, toBrain, toTree, has, toggled, splitRoot, chain, openPlan };
	if (typeof module !== 'undefined' && module.exports) module.exports = pure;
	if (typeof window === 'undefined') return;

	const savedLists = {}; // brain -> the lists as last read from or saved to the server
	const pending = {}; // brain -> read in progress, shared by every draw of that tree

	async function bodyOf(responsePromise) {
		const response = await responsePromise;
		return response.ok ? response.json() : null;
	}

	function current(brain) {
		return savedLists[brain] || clean(NO_PREFS);
	}

	async function readFromServer(brain) {
		try {
			const body = await bodyOf(fetch('/files/tree-prefs?brain=' + encodeURIComponent(brain)));
			if (body && body.ok) savedLists[brain] = clean(body);
		} catch (err) {
			// Offline, or a server without this route yet: keep whatever is cached.
		}
		delete pending[brain];
		return current(brain);
	}

	// This brain's saved lists, read once per page load; `force` reads again (Refresh, after a
	// rename). A failed read answers with what is cached, or empty lists, so the tree still draws.
	function load(brain, force) {
		if (savedLists[brain] && !force) return Promise.resolve(savedLists[brain]);
		if (!pending[brain]) pending[brain] = readFromServer(brain);
		return pending[brain];
	}

	// Save both lists. The new lists show at once; resolves true when the server keeps them, and
	// puts the old lists back (resolving false) when it does not.
	async function save(brain, prefs) {
		const earlier = current(brain);
		const lists = clean(prefs);
		savedLists[brain] = lists;
		const form = new FormData();
		form.append('brain', brain);
		form.append('pinned', JSON.stringify(lists.pinned));
		form.append('open', JSON.stringify(lists.open));
		try {
			const body = await bodyOf(fetch('/files/tree-prefs', { method: 'POST', body: form }));
			if (body && body.ok) {
				savedLists[brain] = clean(body);
				return true;
			}
		} catch (err) {
			// Treated like a refusal below.
		}
		savedLists[brain] = earlier;
		return false;
	}

	window.NaotaVaultPins = { ...pure, load, current, save };
})();
