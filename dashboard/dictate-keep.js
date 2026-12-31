/* dictate-keep.js: a dictated sentence is never lost once it was spoken.

   dictate.js turns speech into text; this file remembers the speech until its text is safely in a
   text box. Every second of audio and the words the browser heard so far go to IndexedDB while the
   owner talks. The entry (a "take") is erased as soon as the text was handed over or the owner
   pressed X. Whatever is left belongs to a sentence that got interrupted: the network dropped, the
   server failed, the page was reloaded or closed, or the chat was switched. Such a take is sent to
   POST /stt again by itself (when the network returns, when the page is shown, then every couple of
   minutes) and its text is put into the box it was spoken for. Nothing is ever sent to anyone.

   Each text box has a key ("chat" for the main composer, "team:<id>", "inbox:<id>"). A page
   registers a placer for the keys it owns: place(text, shown, key) returns true once the words are
   in the box, false when that box is not on screen now; then the words wait for the next offer().
   `shown` is the part that may already stand in the box (see mergeInto).

   Two tabs: the tab that records or retries a take holds a Web Lock named after it, so another tab
   leaves it alone. The browser frees the lock when the tab goes away. A take older than a day is
   erased: by then nobody expects the sentence. Without IndexedDB (private mode) everything works
   from memory, only a reload loses it. */
(function () {
	'use strict';

	var DB_NAME = 'naota-dictate';
	var KEEP_MS = 24 * 3600 * 1000;
	var WORDS_EVERY_MS = 400;
	var RETRY_MS = [5000, 15000, 60000, 120000];
	// Without Web Locks a take may still be recording in another tab: wait out the longest recording.
	var NO_LOCK_WAIT_MS = 10 * 60000;

	var clean = function (value) {
		return String(value == null ? '' : value).trim();
	};

	// The box text once `words` are in it. A part of the sentence that is already there (`shown`) is
	// replaced; otherwise the words go after what is typed.
	function mergeInto(boxText, words, shown) {
		var typed = String(boxText == null ? '' : boxText);
		var text = clean(words);
		var part = clean(shown);
		var at = part ? typed.lastIndexOf(part) : -1;
		if (!text) return typed;
		if (at >= 0) return typed.slice(0, at) + text + typed.slice(at + part.length);
		return typed + (typed && !/\s$/.test(typed) ? ' ' : '') + text;
	}

	// ---- storage

	var dbPromise = null;
	function openDb() {
		if (dbPromise) return dbPromise;
		dbPromise = new Promise(function (resolve) {
			if (typeof indexedDB === 'undefined') {
				resolve(null);
				return;
			}
			try {
				var request = indexedDB.open(DB_NAME, 1);
				request.onupgradeneeded = function () {
					request.result.createObjectStore('takes', { keyPath: 'id' });
					request.result.createObjectStore('chunks', { keyPath: ['take', 'n'] });
				};
				request.onsuccess = function () {
					resolve(request.result);
				};
				request.onerror = request.onblocked = function () {
					resolve(null);
				};
			} catch (err) {
				resolve(null);
			}
		});
		return dbPromise;
	}

	// Runs `work(store)` in one transaction; resolves to the request's result, or null on any failure.
	function inStore(name, mode, work) {
		return openDb().then(function (db) {
			if (!db) return null;
			return new Promise(function (resolve) {
				try {
					var tx = db.transaction(name, mode);
					var request = work(tx.objectStore(name));
					tx.oncomplete = function () {
						resolve(request ? request.result : null);
					};
					tx.onerror = tx.onabort = function () {
						resolve(null);
					};
				} catch (err) {
					resolve(null);
				}
			});
		});
	}

	function chunkRange(id) {
		return IDBKeyRange.bound([id, 0], [id, Infinity]);
	}

	function saveNote(take) {
		var note = {
			id: take.id,
			key: take.key,
			at: take.at,
			session: take.session,
			words: take.words,
			deaf: take.deaf,
			text: take.text,
		};
		return inStore('takes', 'readwrite', function (store) {
			return store.put(note);
		});
	}

	function erase(id) {
		return Promise.all([
			inStore('takes', 'readwrite', function (store) {
				return store.delete(id);
			}),
			inStore('chunks', 'readwrite', function (store) {
				return store.delete(chunkRange(id));
			}),
		]);
	}

	// The saved chunks of a take, one Blob per recorder run, in the order they were spoken.
	function savedSegments(id) {
		return inStore('chunks', 'readonly', function (store) {
			return store.getAll(chunkRange(id));
		}).then(function (rows) {
			var runs = [];
			(rows || []).forEach(function (row) {
				var run = runs[runs.length - 1];
				if (!run || run.segment !== row.segment) {
					run = { segment: row.segment, type: row.type, parts: [] };
					runs.push(run);
				}
				run.parts.push(row.data);
			});
			return runs.map(function (run) {
				return new Blob(run.parts, { type: run.type });
			});
		});
	}

	// ---- locks

	function locksApi() {
		return typeof navigator !== 'undefined' && navigator.locks ? navigator.locks : null;
	}

	// Resolves to a release function, or null when another tab holds this take.
	function lockTake(id) {
		var locks = locksApi();
		if (!locks) return Promise.resolve(function () {});
		return new Promise(function (resolve) {
			locks
				.request('naota-dictate-' + id, { ifAvailable: true }, function (lock) {
					if (!lock) {
						resolve(null);
						return undefined;
					}
					return new Promise(function (release) {
						resolve(release);
					});
				})
				.catch(function () {
					resolve(function () {});
				});
		});
	}

	// ---- takes

	var mine = new Map(); // id -> take this tab records or retries
	var placers = [];
	var retryTimer = 0;
	var retryRound = 0;
	var working = false;

	function forget(take) {
		if (take.gone) return;
		take.gone = true;
		clearTimeout(take.wordsTimer);
		mine.delete(take.id);
		// The last chunk may still be on its way to the disk.
		take.writes
			.then(function () {
				return erase(take.id);
			})
			.then(function () {
				return take.lock;
			})
			.then(function (release) {
				if (release) release();
			});
	}

	function newTake(key, more) {
		var take = {
			id: Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 10),
			key: String(key),
			at: Date.now(),
			session: '',
			words: '',
			deaf: false,
			text: '',
			segments: null,
			waiting: false,
			gone: false,
			chunks: 0,
			wordsTimer: 0,
			writes: Promise.resolve(),
		};
		Object.assign(take, more);
		take.lock = lockTake(take.id);
		mine.set(take.id, take);
		return take;
	}

	// A new recording for the box `key`. dictate.js calls the returned handle as the run goes on.
	function begin(key, session) {
		var take = newTake(key, { session: String(session || '') });
		take.writes = saveNote(take);
		var queue = function (work) {
			take.writes = take.writes.then(function () {
				return take.gone ? null : work();
			});
		};
		return {
			id: take.id,
			chunk: function (blob, segment, type) {
				var n = ++take.chunks;
				queue(function () {
					return blob.arrayBuffer().then(
						function (data) {
							var row = { take: take.id, n: n, segment: segment, type: type, data: data };
							return inStore('chunks', 'readwrite', function (store) {
								return store.put(row);
							});
						},
						function () {},
					);
				});
			},
			heard: function (words) {
				take.words = clean(words);
				if (take.wordsTimer) return;
				take.wordsTimer = setTimeout(function () {
					take.wordsTimer = 0;
					queue(function () {
						return saveNote(take);
					});
				}, WORDS_EVERY_MS);
			},
			// The text is in the box, or the owner threw the recording away.
			done: function () {
				forget(take);
			},
			// The server could not be asked: keep the audio and try again later.
			retryLater: function (segments, words, deaf) {
				take.segments = segments;
				take.words = clean(words);
				take.deaf = !!deaf;
				take.waiting = true;
				queue(function () {
					return saveNote(take);
				});
				retryRound = 0;
				schedule();
			},
		};
	}

	// Finished words for a box that is not on screen now; `shown` as for a placer.
	function put(key, words, shown) {
		var text = clean(words);
		if (!text) return;
		var take = newTake(key, { text: text, words: clean(shown), waiting: true });
		take.writes = saveNote(take);
		offer();
	}

	// ---- giving the words back

	function offer() {
		Array.from(mine.values()).forEach(function (take) {
			if (!take.waiting || !take.text) return;
			var placed = placers.some(function (entry) {
				if (take.key.indexOf(entry.prefix) !== 0) return false;
				try {
					return entry.place(take.text, take.words, take.key) === true;
				} catch (err) {
					return false;
				}
			});
			if (placed) forget(take);
		});
	}

	function register(prefix, place) {
		placers.push({ prefix: prefix, place: place });
		offer();
	}

	// ---- trying again

	function schedule() {
		if (retryTimer) return;
		var unread = Array.from(mine.values()).some(function (take) {
			return take.waiting && !take.text;
		});
		if (!unread) return;
		var wait = RETRY_MS[Math.min(retryRound, RETRY_MS.length - 1)];
		retryTimer = setTimeout(function () {
			retryTimer = 0;
			retryRound++;
			retry();
		}, wait);
	}

	// One waiting take: hear its audio, or fall back to the words the browser had.
	function readTake(take) {
		var engine = window.NaotaDictate;
		if (!engine || !engine.hearAll) return Promise.resolve();
		var audio = take.segments ? Promise.resolve(take.segments) : savedSegments(take.id);
		return audio
			.then(function (segments) {
				take.segments = segments;
				if (!segments.length) return { text: '', again: false };
				return engine.hearAll(segments, { draft: take.deaf ? '' : take.words, session: take.session });
			})
			.then(function (heard) {
				if (heard.again && (take.deaf || !take.words)) return null; // the next round
				var text = heard.again ? take.words : heard.text || take.words;
				if (!text) {
					forget(take); // silence
					return null;
				}
				return engine.polishText(text, [], 12000, true, take.session).then(function (polished) {
					take.text = clean(polished) || text;
					return saveNote(take);
				});
			});
	}

	function retry() {
		if (working) return Promise.resolve();
		working = true;
		var chain = adopt();
		chain = chain.then(function () {
			var queue = Promise.resolve();
			Array.from(mine.values()).forEach(function (take) {
				if (!take.waiting) return;
				if (Date.now() - take.at > KEEP_MS) {
					forget(take);
					return;
				}
				if (take.text) return;
				queue = queue.then(function () {
					return readTake(take);
				});
			});
			return queue;
		});
		var finish = function () {
			working = false;
			offer();
			schedule();
		};
		return chain.then(finish, finish);
	}

	// Takes left behind by a page that is gone.
	function adopt() {
		return inStore('takes', 'readonly', function (store) {
			return store.getAll();
		}).then(function (notes) {
			var chain = Promise.resolve();
			(notes || []).forEach(function (note) {
				if (mine.has(note.id)) return;
				if (!locksApi() && Date.now() - note.at < NO_LOCK_WAIT_MS) return;
				chain = chain
					.then(function () {
						return lockTake(note.id);
					})
					.then(function (release) {
						if (!release) return undefined;
						// The tab that held it may have finished it a moment ago.
						return inStore('takes', 'readonly', function (store) {
							return store.get(note.id);
						}).then(function (still) {
							if (still) own(still, release);
							else release();
						});
					});
			});
			return chain;
		});
	}

	function own(note, release) {
		mine.set(note.id, {
			id: note.id,
			key: note.key,
			at: note.at,
			session: note.session || '',
			words: note.words || '',
			deaf: !!note.deaf,
			text: note.text || '',
			segments: null,
			waiting: true,
			gone: false,
			wordsTimer: 0,
			writes: Promise.resolve(),
			lock: Promise.resolve(release),
		});
	}

	function wake() {
		clearTimeout(retryTimer);
		retryTimer = 0;
		retryRound = 0;
		return retry();
	}

	var api = {
		begin: begin,
		put: put,
		register: register,
		offer: offer,
		retry: wake,
		mergeInto: mergeInto,
	};
	if (typeof window !== 'undefined') {
		window.NaotaDictateKeep = api;
		if (window.addEventListener) {
			window.addEventListener('online', wake);
			window.addEventListener('load', function () {
				setTimeout(wake, 1500);
			});
		}
		if (typeof document !== 'undefined' && document.addEventListener) {
			document.addEventListener('visibilitychange', function () {
				if (!document.hidden) wake();
			});
		}
	}
	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
