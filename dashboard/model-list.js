/* model-list.js - the MODEL PICKER list, written once and shared.

   It is needed in two spots: the model bar below the chat box (model-picker.js) and the Model
   field of an assistant's settings (studio.js). That field was once a bare <select> with no
   search, and it DROPPED providers without a key rather than showing them locked, so nobody found
   out such a provider existed and only had to be unlocked.

   Copying the markup over would have worked, but two copies part ways at the next change. So the
   body (search box, one group per provider, model rows, locked rows) is built here and each caller
   adds what is its own: the chat bar its Effort row and session pin, the assistant a "Default"
   row and a "saved model" row.

   Styling stays with the .mb-* classes of style.css; nothing is duplicated. */
(() => {
	"use strict";

	const CACHE = {}; // provider id -> {models, ts, why}
	const CACHE_MS = 5 * 60 * 1000; // an old catalog is not kept for as long as the tab lives
	// 2026-11-13: an EMPTY answer is no list to hold on to. One stayed cached for five minutes and
	// was served again during the refresh, so a single slow gateway (or a card repaired seconds
	// earlier on the Models page) kept the picker on "no model list" long after a list was there.
	// An empty entry is asked for again on the next open, and keeps the server's reason so the
	// picker can tell WHY (`why`).
	const EMPTY_MS = 4000; // just saves the server a burst of repeats while one popup redraws
	const IN_FLIGHT = {}; // provider id -> the request running now (repeat calls join it)
	let GEN = 0; // raised by clearCache: answers asked for before that are thrown away

	const HTML_ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
	const esc = (v) => String(v == null ? "" : v).replace(/[&<>"']/g, (c) => HTML_ESC[c]);
	const T = (key) => (window.t ? window.t(key) : key);
	const IC = (name, opts) => (window.ic ? window.ic(name, opts) : "");
	const age = (entry) => Date.now() - (entry.ts || 0);

	// One provider's model list. Failing gives an empty array rather than an error: a single dead
	// provider must not break the whole picker.
	//
	// A cache past its age answers right away with the old list and refreshes behind the scenes
	// (stale-while-revalidate). Earlier the first click after 5 minutes sat through a full live
	// load, which for Codex (always refresh=1) meant seconds of an empty popup.
	const load = (pid) => {
		const running = IN_FLIGHT[pid];
		if (running) return running;
		const round = GEN;
		// Codex has an empty static catalog, so its live list is always requested.
		const force = pid === "openai-oauth" ? "&refresh=1" : "";
		const url = "/provider/models?provider=" + encodeURIComponent(pid) + force;
		const settle = (entry) => {
			if (IN_FLIGHT[pid] === pending) delete IN_FLIGHT[pid];
			// The key was changed on the Models page in between: the answer is for the old setup.
			if (round === GEN) CACHE[pid] = entry;
			return entry.models;
		};
		const pending = fetch(url)
			.then((r) => r.json())
			.then((data) => {
				const list = (data && data.models) || [];
				return {
					models: list,
					ts: Date.now(),
					why: list.length ? "" : String((data && data.error) || ""),
				};
			})
			.catch(() => {
				// Offline: a list already held is better than none, and it is retried at the normal
				// rhythm instead of on each open.
				const c = round === GEN ? CACHE[pid] : null;
				// prettier-ignore
				return c && c.models.length ? { models: c.models, ts: Date.now(), why: "" } : { models: [], ts: Date.now(), why: "" };
			})
			.then(settle);
		IN_FLIGHT[pid] = pending;
		return pending;
	};

	const emptyAndDue = (entry) => !entry.models.length && Date.now() - entry.ts >= EMPTY_MS;

	const models = async (pid) => {
		const entry = CACHE[pid];
		if (!entry) return load(pid);
		if (entry.models.length) {
			if (Date.now() - entry.ts >= CACHE_MS) load(pid);
			return entry.models;
		}
		return emptyAndDue(entry) ? load(pid) : entry.models;
	};

	/** Ask the server once more, right NOW, cache or not, and resolve with the fresh list.
	 *  The Models page picker used to open on `peek` and asked only when nothing was cached, so an
	 *  earlier list (3 models of an account turned off since) never left the screen. A picker that
	 *  has to show the truth paints what `peek` has, then paints again with this. A request that is
	 *  already running is joined, not sent a second time. */
	const refresh = load;

	/** The list held now (stale or not), or null if it was never loaded, so the caller knows to wait
	 *  for the network or to paint the frame first. An empty answer due for a retry counts as "not
	 *  loaded": the caller paints "loading" and asks again instead of showing the empty list again. */
	const peek = (pid) => {
		const entry = CACHE[pid];
		return entry && !emptyAndDue(entry) ? entry.models : null;
	};

	/** The server's own sentence on why this provider's last answer was empty, or "". */
	const why = (pid) => (CACHE[pid] && CACHE[pid].why) || "";

	const clearCache = () => {
		GEN += 1;
		[CACHE, IN_FLIGHT].forEach((table) => Object.keys(table).forEach((k) => delete table[k]));
	};

	// Connected providers come first and locked ones after, each group in its original order.
	// Locked ones used to be mixed in, so the usable ones were only found by scrolling past them.
	const connectedFirst = (list) => {
		const ready = list.filter((p) => p.configured);
		return ready.concat(list.filter((p) => !p.configured));
	};

	/* Returns the picker body as an HTML string; the caller sets it in its own frame and owns the
	   events (both callers already run a click loop, so a second one here would fire twice).

	   Options (`options` below):
	     providers     : [{id, label, configured, ...}] - EVERY provider, the locked ones too
	                     (drawn with a lock, which is just what people need to notice)
	     connectedOnly : only list connected providers (the chat composer)
	     expanded      : id of the provider that is open
	     filter        : the search text
	     selected      : {provider, model} picked now, or null
	     searchId      : id of the search box (one per frame, else two open frames collide)
	     short         : (id) => how a model is labelled; as is by default
	     mark          : (p)  => HTML after the provider name (the chat bar flags the main model)
	     limit         : at most this many models per provider, 60 unless set
	     extraTop      : HTML just below the search box ("Default" row, "saved model" row...)
	     noWait        : the open provider has no list yet: paint "loading" rather than wait

	   Afterwards options.cho has the Promises of providers that are still loading (during a search, or
	   with noWait). The caller awaits them and paints again; the picker NEVER waits on the network.

	   Rules: an empty `expanded` leaves everything shut (a click on the open provider shuts it, so
	   OpenRouter's 300+ models never stand in the way of the rest). Search text looks through EVERY
	   connected provider, not just the open one; text matching a provider's name lists all of it. */
	const render = async (options) => {
		const opt = options || {};
		opt.cho = [];
		// Callers wanting the locked rows with their "add a key" exit (the assistant's model list)
		// leave connectedOnly unset.
		const given = opt.providers || [];
		const providers = connectedFirst(opt.connectedOnly ? given.filter((p) => p.configured) : given);
		const pick = opt.selected || {};
		const shortName = opt.short || ((id) => id);
		const mark = opt.mark || (() => "");
		const limit = opt.limit || 60;
		const query = (opt.filter || "").trim().toLowerCase();

		// A locked provider gets NO data-prov (a click cannot open it), a lock, and a line that
		// points to where it is unlocked: what the old <select> was missing.
		const header = (p, open) => {
			const name = `<span>${p.label}${mark(p)}</span>`;
			if (p.configured) {
				const arrow = IC(open ? "chevron-down" : "chevron-right");
				return `<div class="mauchon-prov " data-prov="${esc(p.id)}">${name}<span>${arrow}</span></div>`;
			}
			return (
				`<div class="mauchon-prov off" data-prov="">${name}<span>${IC("lock", { cls: "ic-dim" })}</span></div>` +
				`<div class="mauchon-lk" data-goto="models">+ ${esc(T("mpick.add_key"))}</div>`
			);
		};
		const modelRow = (p, id) => {
			const isPick = p.id === pick.provider && id === pick.model;
			return (
				`<div class="mauchon-muc ${isPick ? "cur" : ""}" data-prov="${esc(p.id)}" data-model="${esc(id)}">` +
				`<span class="tick">${isPick ? IC("check", { cls: "hinh-on" }) : ""}</span>` +
				`<span>${esc(shortName(id))}</span></div>`
			);
		};
		const rows = (p, ids) => {
			const html = ids
				.slice(0, limit)
				.map((id) => modelRow(p, id))
				.join("");
			if (ids.length <= limit) return html;
			const rest = T("mpick.more").replace("{n}", String(ids.length - limit));
			return html + `<div class="mauchon-trong">${esc(rest)}</div>`;
		};
		const loadingRow = `<div class="mauchon-trong pg-loading">${esc(T("mpick.loading"))}</div>`;
		// No list: give the reason (the server's sentence: a bad address, a refused key, a seller
		// that lists nothing) and point to the Models page, where the address is fixed or a model
		// typed in. Both callers already send a click on [data-goto] there.
		const noList = (p) => {
			const reason = why(p.id);
			return (
				`<div class="mauchon-trong">${esc(T("mpick.no_list"))}${reason ? " " + esc(reason) : ""}</div>` +
				`<div class="mauchon-lk" data-goto="models">${esc(T("mpick.fix_on_models"))}</div>`
			);
		};

		const out = [
			`<input class="mauchon-tim" id="${esc(opt.searchId || "mlSearch")}" ` +
				`placeholder="${esc(T("mpick.search_ph"))}" value="${esc(opt.filter || "")}">`,
			opt.extraTop || "",
		];

		if (query) {
			const has = (text) => (text || "").toLowerCase().includes(query);
			// One provider's share of the search result, or "" when it has nothing to show.
			// Search reads the cache, an empty answer too: asking a dead gateway on every key press
			// would flicker "loading" under the box. Opening the provider asks again.
			const searchPart = (p) => {
				const byName = has(p.label) || has(p.id);
				if (!p.configured) return byName ? header(p, false) : "";
				const entry = CACHE[p.id];
				if (!entry) {
					opt.cho.push(models(p.id));
					return header(p, true) + loadingRow;
				}
				if (age(entry) >= CACHE_MS) models(p.id); // refresh behind the scenes
				const hits = byName
					? entry.models
					: entry.models.filter((id) => id.toLowerCase().includes(query));
				return hits.length ? header(p, true) + rows(p, hits) : "";
			};
			const found = providers.map(searchPart).filter(Boolean);
			out.push(...found);
			if (!found.length) out.push(`<div class="mauchon-trong">${esc(T("mpick.no_match"))}</div>`);
			return out.join("");
		}

		for (const p of providers) {
			const open = !!opt.expanded && p.id === opt.expanded;
			out.push(header(p, open));
			if (!(p.configured && open)) continue;
			// noWait: no list yet, so paint "loading" instead of holding up the whole picker.
			const waiting = opt.noWait && !peek(p.id);
			if (waiting) opt.cho.push(models(p.id));
			const list = waiting ? null : await models(p.id);
			out.push(list ? (list.length ? "" : noList(p)) + rows(p, list) : loadingRow);
		}
		return out.join("");
	};

	// Whether a freshly opened list may take the cursor into its search box. On a touch screen that raises the
	// keyboard over half the list, while most people only tap a model.
	const mayFocusSearch = () => {
		try {
			return !window.matchMedia("(pointer: coarse)").matches;
		} catch (e) {
			return true;
		}
	};

	window.NaotaModelList = { models, peek, refresh, why, render, clearCache, mayFocusSearch };
})();
