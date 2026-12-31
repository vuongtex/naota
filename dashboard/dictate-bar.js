/* dictate-bar.js: the recording bar of the other composers (team chat, reply to a customer, talk with
   an agent). Same bar as the main chat (composer-dictate.js): X, level meter, timer, stop; the
   composer's own Send stays beside it. Same classes, same words.

   NaotaDictateBar.open({ stop, cancel, send }) must run inside the mic press (iOS only lets an
   AudioContext start there). It returns { attach(row), phase(name), stream, heard, close }. `row` is
   the flex line holding the textarea and Send; a page that redraws its composer attaches again.
   While attached the row carries `dict-on` (style.css) and its textarea is read only. */
(function () {
	'use strict';
	if (typeof document === 'undefined') return;

	var CROSS =
		'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M18 6 6 18M6 6l12 12"/></svg>';
	var SQUARE =
		'<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="5" width="14" height="14" rx="2"/></svg>';
	var audio = null; // one AudioContext for every bar; browsers allow only a few

	function translate(key) {
		return window.t ? window.t(key) : key;
	}

	function wakeAudio() {
		try {
			var AudioCtor = window.AudioContext || window.webkitAudioContext;
			if (!audio && AudioCtor) audio = new AudioCtor();
			if (audio && audio.state !== 'running' && audio.resume) audio.resume();
		} catch (err) {
			audio = null;
		}
	}

	function iconButton(classes, labelKey, icon, action) {
		var button = document.createElement('button');
		button.type = 'button';
		button.className = classes;
		button.title = translate(labelKey);
		button.setAttribute('aria-label', button.title);
		button.innerHTML = icon;
		button.addEventListener('click', action);
		return button;
	}

	function part(tag, classes) {
		var node = document.createElement(tag);
		node.className = classes;
		return node;
	}

	function open(actions) {
		var shared = window.NaotaComposerDictate;
		var startedAt = Date.now();
		var levels = [];
		var row = null;
		var source = null;
		var analyser = null;
		var samples = null;
		var hearsSound = false;
		var resultAt = 0;
		var lastPush = 0;
		var frame = 0;
		var listening = true;
		var closed = false;

		var bar = part('div', 'doc-thanh');
		var wave = part('canvas', 'doc-song2');
		wave.setAttribute('aria-hidden', 'true');
		var busy = part('span', 'doc-ban');
		busy.textContent = translate('dict.busy');
		busy.hidden = true;
		var clock = part('span', 'doc-gio');
		var stopButton = iconButton('doc-dung', 'dict.stop', SQUARE, function () {
			actions.stop();
		});
		bar.appendChild(
			iconButton('doc-huy2', 'dict.cancel', CROSS, function () {
				actions.cancel();
			}),
		);
		[wave, busy, clock, stopButton].forEach(function (node) {
			bar.appendChild(node);
		});

		function tick() {
			var elapsed = (Date.now() - startedAt) / 1000;
			clock.textContent = shared.fmtTime(elapsed);
			if (listening && elapsed >= shared.MAX_SECONDS) actions.stop();
		}

		function animate(now) {
			frame = 0;
			if (closed || !listening) return;
			if (wave.clientWidth) {
				if (now - lastPush > 70) {
					lastPush = now;
					if (analyser) {
						analyser.getByteTimeDomainData(samples);
						levels.push(shared.levelOf(samples));
					} else {
						// No mic stream (a phone on the browser's recognizer): its events move the wave.
						levels.push(shared.waveLevel(hearsSound, resultAt ? Date.now() - resultAt : -1, now));
					}
				}
				shared.paintWave(wave, levels);
			}
			frame = requestAnimationFrame(animate);
		}

		function stream(media) {
			try {
				if (source) source.disconnect();
			} catch (err) {
				// already gone
			}
			source = analyser = null;
			if (!media || closed) return;
			wakeAudio();
			if (!audio) return;
			try {
				var meter = audio.createAnalyser();
				meter.fftSize = 512;
				source = audio.createMediaStreamSource(media);
				source.connect(meter);
				samples = new Uint8Array(meter.fftSize);
				analyser = meter;
			} catch (err) {
				source = analyser = null;
			}
		}

		function detach() {
			if (!row) return;
			var box = row.querySelector('textarea');
			if (box) box.readOnly = false;
			row.classList.remove('dict-on', 'dict-busy-on');
			if (bar.parentNode) bar.parentNode.removeChild(bar);
			row = null;
		}

		function attach(nextRow) {
			if (closed || !nextRow) return;
			if (row !== nextRow) detach();
			row = nextRow;
			var box = row.querySelector('textarea');
			if (box) box.readOnly = true;
			row.classList.add('dict-on');
			row.classList.toggle('dict-busy-on', !listening);
			if (bar.parentNode !== row) row.insertBefore(bar, row.lastElementChild);
		}

		function phase(name) {
			if (name === 'idle') {
				close();
				return;
			}
			listening = name === 'listening';
			busy.hidden = listening;
			stopButton.disabled = !listening;
			if (row) row.classList.toggle('dict-busy-on', !listening);
		}

		// The mic button is hidden, so focus rests on the page: Enter there sends, as in the main chat.
		function onKey(event) {
			if (!row || !document.contains(row)) return;
			var target = event.target;
			var tag = String((target && target.tagName) || '').toUpperCase();
			if (tag !== 'BODY' && tag !== 'HTML' && !(target && row.contains(target))) return;
			if (event.key === 'Escape') {
				event.preventDefault();
				event.stopPropagation();
				actions.cancel();
				return;
			}
			if (tag === 'BUTTON') return; // Enter on a button presses that button
			var acts = window.NaotaActs;
			if (acts ? !acts.enterSends(event, false) : event.key !== 'Enter' || event.shiftKey) return;
			event.preventDefault();
			event.stopPropagation();
			actions.send();
		}

		function close() {
			if (closed) return;
			closed = true;
			stream(null);
			clearInterval(timer);
			if (frame) cancelAnimationFrame(frame);
			window.removeEventListener('keydown', onKey, true);
			detach();
		}

		// On a phone the keyboard goes down while recording (see composer-dictate.js).
		var focused = document.activeElement;
		var touch = window.matchMedia && window.matchMedia('(pointer: coarse)').matches;
		if (touch && focused && focused.tagName === 'TEXTAREA') focused.blur();

		wakeAudio();
		window.addEventListener('keydown', onKey, true);
		var timer = setInterval(tick, 250);
		tick();
		frame = requestAnimationFrame(animate);
		return {
			attach: attach,
			phase: phase,
			stream: stream,
			heard: function (kind) {
				if (kind === 'result') resultAt = Date.now();
				else hearsSound = kind === 'sound';
			},
			close: close,
		};
	}

	window.NaotaDictateBar = { open: open };
})();
