/* editor-autosave.js: the file editors write by themselves, the way Google Docs does.

   Why it exists: someone was rewriting an email draft in the note editor when a two-finger touchpad swipe sent
   the browser Back, and everything typed after the last Save press vanished. That happened more than once in a
   single evening, because the editors only wrote the file on Save or Ctrl+S.

   For every open editor this module:
   - writes the file roughly a second after the typing stops (WRITE_PAUSE_MS); toolbar actions that change the
     text without firing an input event call poke() instead;
   - shortly after each change, keeps a copy of the unsaved text in this browser (localStorage). If the tab closes
     or crashes before the write lands, opening the same file again restores those words, but only while the file
     on disk is still the version the copy was taken from. When the file changed in the meantime (Naota edited it)
     the disk is shown and the copy is offered as a separate file;
   - never writes over a change made elsewhere: each write names the version it started from (`rev`), and when the
     file on disk is another one the person chooses which text stays;
   - sends one last write with fetch keepalive when the page is hidden or unloaded, and has the browser ask before
     leaving while anything is still unsaved;
   - puts the class nt-editing on html while an editor is open. style.css uses it to switch off horizontal
     overscroll, so a touchpad swipe can no longer turn into the Back gesture (Chrome, Edge).

   The editor itself does the writing (save(content, {keepalive, rev}) -> Promise<bool or the server's answer>, see
   post() below) and shows the status through
   onStatus ("idle", "dirty", "saving", "saved", "error"). hash and pickDraft have no side effects, so the node tests
   call them directly. */
(function () {
	'use strict';

	var WRITE_PAUSE_MS = 1200; // quiet time after typing before the file is written
	var COPY_PAUSE_MS = 500; // quiet time before the local copy is refreshed
	var RETRY_AFTER_MS = 5000; // wait before a failed write is attempted again
	var COPY_KEY_PREFIX = 'naota.draft.';
	var COPY_LIFETIME_MS = 7 * 24 * 3600 * 1000;
	var OLD_COPY = '#old'; // key suffix of words typed over a version of the file that is gone
	var KEEPALIVE_LIMIT = 60000; // browsers reject keepalive bodies over 64 KB

	function asText(value) {
		return String(value == null ? '' : value);
	}

	// A short fingerprint of some text, its length plus an FNV-1a hash. It tells whether the file on disk is still
	// the one a local copy started from, without storing the whole file a second time.
	function hash(value) {
		var text = asText(value).replace(/\r\n?/g, '\n'); // line ends change on the way to disk and back
		var acc = 0x811c9dc5;
		for (var at = 0; at < text.length; at++) {
			acc = Math.imul(acc ^ text.charCodeAt(at), 0x01000193) >>> 0;
		}
		return text.length + ':' + acc.toString(16);
	}

	// What to put back when a file opens: the stored copy, provided it was taken from exactly the current disk text,
	// is recent enough, and actually differs from the disk. Anything else gives null.
	function pickDraft(copy, disk, now) {
		var usable =
			!!copy &&
			typeof copy.text === 'string' &&
			typeof copy.base === 'string' &&
			copy.base === hash(disk) &&
			now - Number(copy.ts) < COPY_LIFETIME_MS &&
			copy.text !== asText(disk);
		return usable ? copy.text : null;
	}

	function isRecent(copy) {
		return typeof copy.text === 'string' && Date.now() - Number(copy.ts) < COPY_LIFETIME_MS;
	}

	// localStorage when the browser allows it, otherwise null (private mode, node).
	function localBox() {
		try {
			if (typeof localStorage === 'undefined') return null;
			return localStorage;
		} catch (err) {
			return null;
		}
	}

	// Runs fn(box, fullKey) when storage and a key are available; any storage error yields `fallback`.
	function withBox(key, fallback, fn) {
		var box = localBox();
		if (!box || !key) return fallback;
		try {
			return fn(box, COPY_KEY_PREFIX + key);
		} catch (err) {
			return fallback; // storage full or blocked: the server write still happens
		}
	}
	function loadCopy(key) {
		return withBox(key, null, function (box, full) {
			return JSON.parse(box.getItem(full) || 'null');
		});
	}
	function storeCopy(key, record) {
		return withBox(key, false, function (box, full) {
			box.setItem(full, JSON.stringify(record));
			return true;
		});
	}
	function forgetCopy(key) {
		withBox(key, undefined, function (box, full) {
			box.removeItem(full);
		});
	}

	// Words typed over versions of the file that are gone, oldest first: every one waits for an answer.
	function leftBehind(key) {
		var stored = loadCopy(key + OLD_COPY);
		var list = (stored && (stored.list || [stored])) || [];
		return list.filter(isRecent);
	}
	function addLeftBehind(key, copy) {
		var list = leftBehind(key).filter(function (one) {
			return one.text !== copy.text;
		});
		return storeCopy(key + OLD_COPY, { list: list.concat({ text: copy.text, ts: copy.ts }) });
	}

	// True when a body of this size can still be sent with keepalive.
	function fitsKeepalive(body) {
		var text = String(body || '');
		try {
			return new Blob([text]).size < KEEPALIVE_LIMIT;
		} catch (err) {
			return text.length < KEEPALIVE_LIMIT / 3;
		}
	}

	var openEditors = []; // controllers of the editors currently open

	function refreshPageClass() {
		try {
			document.documentElement.classList.toggle('nt-editing', openEditors.length > 0);
		} catch (err) {
			/* no document under node */
		}
	}

	// Treats a rejected or false save as a failure and anything else as success: {ok, rev, changed, content}.
	function settled(promise) {
		return promise.then(
			function (result) {
				if (!result || typeof result !== 'object') return { ok: result !== false };
				return {
					ok: !!result.ok,
					rev: result.rev,
					changed: !result.ok && result.code === 'changed',
					content: asText(result.content),
				};
			},
			function () {
				return { ok: false };
			},
		);
	}

	// Writes a file on the server; gives its answer, or {ok: false} when there was none.
	function post(brain, path, content, opts) {
		var cfg = opts || {};
		var form = new FormData();
		form.append('brain', brain);
		form.append('path', path);
		form.append('content', content);
		if (cfg.rev) form.append('rev', cfg.rev);
		if (cfg.aside) form.append('aside', cfg.aside);
		return fetch('/files/write', { method: 'POST', body: form, keepalive: !!cfg.keepalive })
			.then(function (response) {
				return response.json();
			})
			.then(
				function (answer) {
					return answer || { ok: false };
				},
				function () {
					return { ok: false };
				},
			);
	}

	function say(key, vars) {
		return typeof window !== 'undefined' && window.t ? window.t(key, vars) : key;
	}

	// Puts `text`, words typed into the file `path`, into the folder for kept copies. The server picks the
	// name: a copy beside the file would run as a second loop or show as a second assistant. `into` is the
	// copy to write again. Gives the copy's name, or '' when it was not written.
	function keepAside(brain, path, text, into) {
		return post(brain, path, text, { aside: into || 'new' }).then(function (answer) {
			return (answer.ok && answer.kept) || '';
		});
	}

	// The question shown above the text: ask(messageKey, [{label, run() -> Promise<note>}]). The buttons go once one
	// of them worked; a note it gives stays for a while.
	function barIn(host) {
		var bar = null;
		function drop() {
			if (bar) bar.remove();
			bar = null;
		}
		return function (messageKey, choices) {
			drop();
			if (!messageKey || !host || !host.parentNode) return;
			bar = document.createElement('div');
			bar.className = 'ed-chg';
			bar.setAttribute('role', 'alert');
			var words = document.createElement('span');
			words.textContent = say(messageKey);
			bar.appendChild(words);
			var mine = bar;
			choices.forEach(function (choice) {
				var button = document.createElement('button');
				button.type = 'button';
				button.textContent = say(choice.label);
				button.onclick = function () {
					var all = mine.querySelectorAll('button');
					all.forEach(function (one) {
						one.disabled = true;
					});
					var answer = Promise.resolve()
						.then(choice.run)
						.catch(function () {
							return { ok: false };
						});
					answer.then(function (result) {
						if (!result.ok) {
							words.textContent = say('ed.chg_failed');
							all.forEach(function (one) {
								one.disabled = false;
							});
							return;
						}
						if (bar !== mine) return;
						if (!result.name) return drop();
						words.textContent = say('ed.chg_kept', { name: result.name });
						all.forEach(function (one) {
							one.remove();
						});
						setTimeout(function () {
							if (bar === mine) drop();
						}, 9000);
					});
				};
				mine.appendChild(button);
			});
			host.parentNode.insertBefore(bar, host);
		};
	}

	// opts: key (brain + path), original (the file as read from disk), get() -> the text in the editor,
	//   baseline (text that counts as saved right now, defaults to get()), save(content, {keepalive}) -> Promise<bool>,
	//   sources (elements whose input events signal a change), apply(text) (loads a restored copy into the editor),
	//   onStatus(state), onRestored(), delay,
	//   rev (the version /files/read gave), ask (see barIn), aside(text, name) -> Promise<name of the kept copy or
	//   ''> (with `name`: that copy again), onTaken() (the editor now shows the newer file).
	function attach(opts) {
		var cfg = opts || {};
		var ended = false;
		var writeTimer = 0;
		var copyTimer = 0;
		var pending = null;
		var shown = '';
		var origin = hash(cfg.original);
		var rev = cfg.rev || '';
		var clash = null; // {content, rev}: the file as somebody else left it, until the person chooses
		var unsure = []; // texts sent without an answer: they may be on disk, and are then no change by others
		var lastSaved = null;
		try {
			lastSaved = String(cfg.baseline != null ? cfg.baseline : cfg.get());
		} catch (err) {
			lastSaved = null;
		}
		var pause = cfg.delay || WRITE_PAUSE_MS;

		function report(next) {
			if (next === shown) return;
			shown = next;
			if (!cfg.onStatus) return;
			try {
				cfg.onStatus(next);
			} catch (err) {
				/* a display problem must not stop saving */
			}
		}
		function readEditor() {
			try {
				var text = cfg.get();
				return text == null ? null : String(text);
			} catch (err) {
				return null;
			}
		}
		function hasChanges() {
			var text = readEditor();
			return text != null && lastSaved != null && text !== lastSaved;
		}
		function stopWriteTimer() {
			clearTimeout(writeTimer);
			writeTimer = 0;
		}

		function saveCopy() {
			clearTimeout(copyTimer);
			copyTimer = 0;
			var text = readEditor();
			if (text == null) return;
			if (text !== lastSaved) {
				storeCopy(cfg.key, { base: origin, text: text, ts: Date.now() });
			} else {
				forgetCopy(cfg.key);
			}
		}

		function save(text, keepalive) {
			return settled(
				Promise.resolve().then(function () {
					return cfg.save(text, { keepalive: !!keepalive && fitsKeepalive(text), rev: rev });
				}),
			).then(function (result) {
				if (result.ok) unsure = [];
				else if (!result.changed) unsure = [text].concat(unsure).slice(0, 8);
				var ours =
					result.changed &&
					unsure.some(function (sent) {
						return hash(sent) === hash(result.content);
					});
				if (!ours) return result;
				unsure = [];
				rev = result.rev; // our own earlier write: carry on from there
				return save(text, keepalive);
			});
		}

		// The person's text and the newer file both stay until one of the two buttons is pressed.
		function onClash(result) {
			clash = { content: result.content, rev: result.rev };
			stopWriteTimer();
			report('error');
			saveCopy();
			cfg.ask('ed.chg_ask', [
				{ label: 'ed.chg_keep', run: keepMine },
				{ label: 'ed.chg_take', run: takeNewer },
			]);
		}
		function keepMine() {
			var against = clash;
			if (!against || ended) return Promise.resolve({ ok: false });
			var text = readEditor();
			var before = rev;
			rev = against.rev;
			// The question stays open until the server has the words: without an answer nothing is decided, and the
			// other button must still work.
			return save(text, false).then(function (result) {
				if (clash !== against || ended) return { ok: false };
				if (result.ok) {
					clash = null;
					afterWrite(text, result);
					return { ok: true };
				}
				if (result.changed) {
					onClash(result); // changed once more: asks anew about the newest text
					return { ok: true };
				}
				rev = before;
				return { ok: false };
			});
		}
		function takeNewer() {
			var newer = clash;
			if (!newer || ended) return Promise.resolve({ ok: false });
			function keepThenShow(name) {
				var mine = readEditor();
				return cfg.aside(mine, name).then(function (kept) {
					if (!kept || ended || clash !== newer) return { ok: false };
					// Words typed while the copy was on its way go into the same copy before the editor changes.
					if (readEditor() !== mine) return keepThenShow(kept);
					cfg.apply(newer.content);
					lastSaved = readEditor();
					origin = hash(newer.content);
					rev = newer.rev;
					clash = null;
					forgetCopy(cfg.key);
					if (cfg.onTaken) cfg.onTaken();
					report('saved');
					// An earlier "Keep mine" without an answer may have reached the disk after all.
					if (unsure.length) putBack(newer.content);
					return { ok: true, name: kept };
				});
			}
			return keepThenShow('');
		}
		// Makes sure the file holds the text the person chose, however an unanswered write ended.
		function putBack(text) {
			var attempt = save(text, false).then(function (result) {
				if (pending === attempt) pending = null;
				if (ended) return result.ok;
				if (result.changed) onClash(result);
				else if (result.ok) rev = result.rev || rev;
				else
					setTimeout(function () {
						if (!ended && !clash && !pending && !hasChanges()) putBack(text);
					}, RETRY_AFTER_MS);
				return result.ok;
			});
			pending = attempt;
		}

		function afterWrite(text, result) {
			if (result.changed && !ended && cfg.ask) {
				onClash(result);
				return false;
			}
			if (!result.ok) {
				report('error');
				if (!ended) {
					saveCopy();
					planWrite(RETRY_AFTER_MS);
				}
				return false;
			}
			lastSaved = text;
			origin = hash(text);
			rev = result.rev || rev;
			if (readEditor() === text) {
				forgetCopy(cfg.key);
				report('saved');
			} else if (!ended) {
				report('dirty');
				saveCopy();
				planWrite(WRITE_PAUSE_MS);
			}
			return true;
		}

		function send(text, keepalive) {
			report('saving');
			var attempt = save(text, keepalive).then(function (result) {
				if (pending === attempt) pending = null;
				return afterWrite(text, result);
			});
			pending = attempt;
			return attempt;
		}

		// Writes right away when something changed. A write already under way is awaited first, then whatever is
		// newer than it goes out.
		function flushNow(keepalive) {
			stopWriteTimer();
			if (clash) return Promise.resolve(false);
			if (pending) {
				return pending.then(function (ok) {
					var text = readEditor();
					var newer = !clash && text != null && text !== lastSaved;
					return newer ? send(text, keepalive) : ok;
				});
			}
			var text = readEditor();
			if (text == null || lastSaved == null) return Promise.resolve(true);
			if (text !== lastSaved) return send(text, keepalive);
			forgetCopy(cfg.key);
			return Promise.resolve(true);
		}

		function planWrite(wait) {
			clearTimeout(writeTimer);
			writeTimer = setTimeout(function () {
				writeTimer = 0;
				if (!ended) flushNow(false);
			}, wait || pause);
		}

		function nudge() {
			if (ended) return;
			if (hasChanges()) {
				report('dirty');
				clearTimeout(copyTimer);
				copyTimer = setTimeout(saveCopy, COPY_PAUSE_MS);
				if (clash) report('error');
				else planWrite(pause);
			} else {
				stopWriteTimer();
			}
		}

		var watched = (cfg.sources || []).filter(Boolean);
		for (var w = 0; w < watched.length; w++) watched[w].addEventListener('input', nudge);

		function finalWrite(text) {
			return save(text, true).then(function (result) {
				if (result.ok) forgetCopy(cfg.key);
				return result.ok;
			});
		}

		// The editor is going away (closed, or another file opened): the last words get written and stay in the
		// local copy until that lands. With `discard` (the file was just deleted) nothing is written and the local copy
		// is dropped, so the deleted file does not come back.
		function shutDown(discard) {
			if (ended) return Promise.resolve(true);
			var unsaved = !discard && hasChanges();
			if (unsaved) saveCopy();
			if (discard) forgetCopy(cfg.key);
			ended = true;
			clearTimeout(writeTimer);
			clearTimeout(copyTimer);
			watched.forEach(function (node) {
				node.removeEventListener('input', nudge);
			});
			var slot = openEditors.indexOf(controller);
			if (slot !== -1) openEditors.splice(slot, 1);
			refreshPageClass();
			if (cfg.ask) cfg.ask('');
			if (clash) return Promise.resolve(false); // nothing chosen: the copy stays and is offered next time
			var nothingLeft = discard || (!unsaved && !pending);
			if (nothingLeft) return Promise.resolve(true);
			var text = readEditor();
			var before = pending || Promise.resolve(true);
			return before.then(function () {
				return text == null || text === lastSaved ? true : finalWrite(text);
			});
		}

		var controller = {
			flush: function () {
				return flushNow(false);
			},
			poke: nudge,
			close: shutDown,
			dirty: function () {
				return !ended && (hasChanges() || !!pending);
			},
			status: function () {
				return shown;
			},
			// The page is unloading: keep the words locally and push them out with keepalive.
			leaving: function () {
				if (ended || !hasChanges()) return;
				saveCopy();
				flushNow(true);
			},
		};
		openEditors.push(controller);
		refreshPageClass();
		report('idle');

		// Words left behind by a tab that closed before its last write landed.
		var stored = loadCopy(cfg.key);
		var restore = pickDraft(stored, cfg.original, Date.now());
		if (restore == null) {
			var leftover = loadCopy(cfg.key);
			if (leftover && leftover.base !== hash(cfg.original)) {
				var lost = cfg.ask && isRecent(leftover) && hash(leftover.text) !== hash(cfg.original);
				if (!lost || addLeftBehind(cfg.key, leftover)) forgetCopy(cfg.key);
				else
					cfg.aside(leftover.text).then(function () {
						/* no room in this browser: the words go to the server at once */
					});
			}
		} else if (cfg.apply && restore !== readEditor()) {
			try {
				unsure = [restore]; // the closing editor sent these words; they may land after this read
				cfg.apply(restore);
				if (cfg.onRestored) cfg.onRestored();
				nudge();
			} catch (err) {
				/* the editor keeps the text it read from disk */
			}
		}
		var old = cfg.ask ? leftBehind(cfg.key) : [];
		if (old.length) {
			cfg.ask('ed.chg_left', [
				{
					label: 'ed.chg_aside',
					run: function () {
						return asideAll(old, []);
					},
				},
				{
					label: 'ed.chg_drop',
					run: function () {
						forgetCopy(cfg.key + OLD_COPY);
						return Promise.resolve({ ok: true });
					},
				},
			]);
		}
		// One copy after the other; what is safe on the server leaves the browser at once.
		function asideAll(rest, names) {
			if (!rest.length) return Promise.resolve({ ok: true, name: names.join(', ') });
			return cfg.aside(rest[0].text).then(function (name) {
				if (!name) return { ok: false };
				old = rest.slice(1);
				if (old.length) storeCopy(cfg.key + OLD_COPY, { list: old });
				else forgetCopy(cfg.key + OLD_COPY);
				return asideAll(old, names.concat(name));
			});
		}
		return controller;
	}

	function anyUnsaved() {
		return openEditors.some(function (editor) {
			return editor.dirty();
		});
	}

	function everyoneLeaving() {
		openEditors.slice().forEach(function (editor) {
			editor.leaving();
		});
	}

	if (typeof window !== 'undefined' && window.addEventListener) {
		window.addEventListener('pagehide', everyoneLeaving);
		document.addEventListener('visibilitychange', function () {
			if (document.hidden) everyoneLeaving();
		});
		// With words still unsaved the browser asks before leaving (a Back swipe, a reload) while the write goes out.
		window.addEventListener('beforeunload', function (event) {
			var unsaved = anyUnsaved();
			everyoneLeaving();
			if (!unsaved) return;
			event.preventDefault();
			event.returnValue = '';
		});
	}

	var exported = {
		attach: attach,
		hash: hash,
		pickDraft: pickDraft,
		post: post,
		keepAside: keepAside,
		barIn: barIn,
		DELAY_MS: WRITE_PAUSE_MS,
		DRAFT_PREFIX: COPY_KEY_PREFIX,
	};
	if (typeof window !== 'undefined') window.NaotaAutosave = exported;
	if (typeof module !== 'undefined' && module.exports) module.exports = exported;
})();
