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
		withBox(key, undefined, function (box, full) {
			box.setItem(full, JSON.stringify(record));
		});
	}
	function forgetCopy(key) {
		withBox(key, undefined, function (box, full) {
			box.removeItem(full);
		});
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
		if (cfg.create) form.append('create', '1');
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

	// "notes/plan.md" -> "notes/plan (<label> 2026-12-23 14-05-09).md"
	function asidePath(path, label, when) {
		var two = function (n) {
			return String(n).padStart(2, '0');
		};
		var day = [when.getFullYear(), two(when.getMonth() + 1), two(when.getDate())].join('-');
		var clock = [two(when.getHours()), two(when.getMinutes()), two(when.getSeconds())].join('-');
		var cut = path.lastIndexOf('.') > path.lastIndexOf('/') + 1 ? path.lastIndexOf('.') : path.length;
		return path.slice(0, cut) + ' (' + label + ' ' + day + ' ' + clock + ')' + path.slice(cut);
	}

	// Puts `text` into a new file beside `path`. Gives that file's name, or '' when it was not written.
	function keepAside(brain, path, text) {
		var target = asidePath(path, say('ed.chg_mine'), new Date());
		return post(brain, target, text, { create: true }).then(function (answer) {
			return answer.ok ? target.slice(target.lastIndexOf('/') + 1) : '';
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
					choice.run().then(function (result) {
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
	//   rev (the version /files/read gave), ask (see barIn), aside(text) -> Promise<file name or ''>, onTaken()
	//   (the editor now shows the newer file).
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
		var sentTexts = []; // what this editor sent lately: a lost answer must not look like someone else's change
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
			sentTexts = [text].concat(sentTexts).slice(0, 5);
			return settled(
				Promise.resolve().then(function () {
					return cfg.save(text, { keepalive: !!keepalive && fitsKeepalive(text), rev: rev });
				}),
			).then(function (result) {
				var ours =
					result.changed &&
					sentTexts.some(function (sent) {
						return hash(sent) === hash(result.content);
					});
				if (!ours) return result;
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
			rev = clash.rev;
			clash = null;
			// Sent even when it equals what was last saved here: the file on disk is the other text.
			return send(readEditor(), false).then(function (ok) {
				return { ok: ok || !!clash }; // a new clash has asked its own question
			});
		}
		function takeNewer() {
			var newer = clash;
			var mine = readEditor();
			return cfg.aside(mine).then(function (name) {
				if (!name || ended || clash !== newer) return { ok: false };
				cfg.apply(newer.content);
				lastSaved = readEditor();
				origin = hash(newer.content);
				rev = newer.rev;
				clash = null;
				forgetCopy(cfg.key);
				if (cfg.onTaken) cfg.onTaken();
				report('saved');
				return { ok: true, name: name };
			});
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
				if (cfg.ask && isRecent(leftover) && hash(leftover.text) !== hash(cfg.original))
					storeCopy(cfg.key + OLD_COPY, leftover);
				forgetCopy(cfg.key);
			}
		} else if (cfg.apply && restore !== readEditor()) {
			try {
				cfg.apply(restore);
				if (cfg.onRestored) cfg.onRestored();
				nudge();
			} catch (err) {
				/* the editor keeps the text it read from disk */
			}
		}
		var old = cfg.ask ? loadCopy(cfg.key + OLD_COPY) : null;
		if (old && !isRecent(old)) forgetCopy(cfg.key + OLD_COPY);
		else if (old) {
			cfg.ask('ed.chg_left', [
				{
					label: 'ed.chg_aside',
					run: function () {
						return cfg.aside(old.text).then(function (name) {
							if (name) forgetCopy(cfg.key + OLD_COPY);
							return { ok: !!name, name: name };
						});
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
		asidePath: asidePath,
		barIn: barIn,
		DELAY_MS: WRITE_PAUSE_MS,
		DRAFT_PREFIX: COPY_KEY_PREFIX,
	};
	if (typeof window !== 'undefined') window.NaotaAutosave = exported;
	if (typeof module !== 'undefined' && module.exports) module.exports = exported;
})();
