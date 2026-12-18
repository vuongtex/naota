/* editor-cmds.js - the one command table of the .md editor (file tree editor and the edit
   panel opened from chat).

   A single CMDS list drives three things at once, so a new command shows up everywhere:
     1) its toolbar button        (console.js _neBuildToolbar reads the list)
     2) its keyboard shortcut     (caught on document, works in both Edit and Source mode)
     3) its entry in the "/" menu (only inside the editable render pane .ne-wys)
   The buttons used to be defined inside _neBuildToolbar. They live here so the "/" menu and the
   shortcuts do not keep a second copy that drifts.

   The editor has two very different modes, so a command has one action for each:
     wys  the contenteditable render pane, driven through document.execCommand
     src  the raw markdown textarea, where real characters are typed in
   ctx.mode() tells which one runs.

   The file loads in the browser and under node (tests require it). Everything touching the DOM
   sits inside `if (typeof document !== 'undefined')`; the pure logic stays outside for tests.
   No em dash character anywhere in this file. */
(function () {
	'use strict';

	var ic =
		typeof window !== 'undefined' && window.ic
			? window.ic
			: function () {
					return '';
				};

	// Command labels hold i18n KEYS and are translated when drawn, not when the table is built:
	// this file loads before the dictionary arrives, and under node there is no window at all.
	function dich(k) {
		try {
			if (typeof window !== 'undefined' && window.t) return window.t(k);
			var bundled = require('./i18n/vi.json');
			return bundled[k] || k;
		} catch (e) {}
		return k;
	}
	function labelOf(command) {
		return dich(command && command.label);
	}

	var HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	function esc(s) {
		var text = s == null ? '' : String(s);
		return text.replace(/[&<>"']/g, function (ch) {
			return HTML_ENTITIES[ch];
		});
	}

	// Shortcut labels say "Cmd" on Apple devices and "Ctrl" elsewhere. Words on purpose, not the
	// Apple symbols: icon glyphs are banned from the UI (test_icons.py) and screen readers read words
	// properly. Node has no navigator, so tests always see the non-Mac labels whatever runs them.
	var IS_MAC =
		typeof navigator !== 'undefined' &&
		/Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || '');

	// Edits in the two modes

	function exec(ctx, command, value) {
		try {
			ctx.wys.focus();
			document.execCommand(command, false, value == null ? null : value);
		} catch (e) {}
	}

	// Put `before` and `after` around the selection (or the placeholder when nothing is selected).
	function wrapTa(ctx, before, after, placeholder) {
		var area = ctx.ta;
		var from = area.selectionStart;
		var to = area.selectionEnd;
		var picked = area.value.slice(from, to) || placeholder || '';
		area.value = area.value.slice(0, from) + before + picked + after + area.value.slice(to);
		area.selectionStart = from + before.length;
		area.selectionEnd = from + before.length + picked.length;
		area.focus();
	}

	// Prefix every selected line ("# ", "- ", "- [ ] "...). "{n}" in the prefix becomes the line number.
	function lineTa(ctx, prefix) {
		var area = ctx.ta;
		var text = area.value;
		var to = area.selectionEnd;
		var firstLineStart = text.lastIndexOf('\n', area.selectionStart - 1) + 1;
		var lines = text.slice(firstLineStart, to).split('\n');
		var prefixed = [];
		for (var n = 0; n < lines.length; n++) prefixed.push(prefix.replace('{n}', n + 1) + lines[n]);
		area.value = text.slice(0, firstLineStart) + prefixed.join('\n') + text.slice(to);
		area.focus();
	}

	function insTa(ctx, inserted) {
		var area = ctx.ta;
		var at = area.selectionStart;
		area.value = area.value.slice(0, at) + inserted + area.value.slice(at);
		area.selectionStart = area.selectionEnd = at + inserted.length;
		area.focus();
	}

	// A checkbox in the render pane. It has the exact shape task-suggest.js produces ("- [ ]" and a
	// space), so both ways in give the same markup and saving back to markdown matches.
	var CB_HTML = '<input type="checkbox" class="md-cb" contenteditable="false"> ';

	function placeCaret(range) {
		var selection = window.getSelection();
		selection.removeAllRanges();
		selection.addRange(range);
	}

	function caretEnd(el) {
		try {
			var range = document.createRange();
			range.selectNodeContents(el);
			range.collapse(false);
			placeCaret(range);
		} catch (e) {}
	}

	// The li that holds the caret in the render pane. The checkbox button, Enter and Tab all use
	// this one lookup; separate copies would drift apart.
	function liAtCaret(wys) {
		var selection = window.getSelection();
		var node = selection && selection.anchorNode;
		var el = node && (node.nodeType === 1 ? node : node.parentElement);
		if (!el || !el.closest || !wys || !wys.contains(el)) return null;
		return el.closest('li');
	}

	function wysTask(ctx) {
		var wys = ctx.wys;
		try {
			wys.focus();
		} catch (e) {}
		var li = liAtCaret(wys);
		// Outside a list, make the list first and then add the checkbox. The other way round,
		// execCommand swallows the checkbox that was just inserted.
		if (!li) {
			try {
				document.execCommand('insertUnorderedList');
			} catch (e) {}
			li = liAtCaret(wys);
		}
		if (!li) {
			try {
				document.execCommand('insertHTML', false, CB_HTML);
			} catch (e) {}
			return;
		}
		// Already a task: a second press must not add a second box.
		if (li.classList.contains('task-item')) return;
		li.classList.add('task-item');
		li.insertAdjacentHTML('afterbegin', CB_HTML);
		caretEnd(li);
	}

	// Lists in the raw source: pure helpers that node can run. The key listeners are further down,
	// in the DOM part.

	// Four spaces, the indent Turndown writes for a nested item.
	var INDENT = '    ';

	var TASK_LINE = /^(\s*)([-*+]) \[([ xX])\](?: (.*))?$/;
	// The space after the bullet is required, which keeps "---" (a rule) and "-5" out.
	var BULLET_LINE = /^(\s*)([-*+]) (.*)$/;
	var NUMBERED_LINE = /^(\s*)(\d{1,9})([.)]) (.*)$/;

	// Describe the list marker of one markdown line, or return null for a line that is not a list item.
	//   kind    'task', 'ul' or 'ol'
	//   marker  the marker as written, indent included; the caret has to be past it to be in the text
	//   next    the marker for the following line: tasks restart unchecked, numbers count up by one
	// Tasks are tried before bullets because "- [ ] x" would also pass as the bullet "- x".
	function parseListLine(line) {
		var text = String(line == null ? '' : line).replace(/\u00a0/g, ' ');
		var found = TASK_LINE.exec(text);
		if (found) {
			var indent = found[1];
			var bullet = found[2];
			return {
				kind: 'task',
				indent: indent,
				content: found[4] || '',
				marker: indent + bullet + ' [' + found[3] + '] ',
				next: indent + bullet + ' [ ] ',
			};
		}
		found = BULLET_LINE.exec(text);
		if (found) {
			var same = found[1] + found[2] + ' ';
			return { kind: 'ul', indent: found[1], content: found[3], marker: same, next: same };
		}
		found = NUMBERED_LINE.exec(text);
		if (!found) return null;
		var number = parseInt(found[2], 10);
		return {
			kind: 'ol',
			indent: found[1],
			content: found[4],
			marker: found[1] + found[2] + found[3] + ' ',
			next: found[1] + (number + 1) + found[3] + ' ',
		};
	}

	// Whether the line starting at `lineStart` is inside a ``` or ~~~ fence, meaning an odd number
	// of fence lines precede it.
	function insideCodeFence(text, lineStart) {
		var fenceCount = 0;
		var earlier = text.slice(0, lineStart).split('\n');
		for (var i = 0; i < earlier.length; i++) {
			if (/^ {0,3}(```|~~~)/.test(earlier[i])) fenceCount++;
		}
		return fenceCount % 2 === 1;
	}

	function isCaretIndex(pos, length) {
		return typeof pos === 'number' && pos === Math.floor(pos) && pos >= 0 && pos <= length;
	}

	// Enter in the source textarea. Gives an edit {s, e, text}: replace [s, e) with text and leave
	// the caret after it. null means the browser should just insert its own newline.
	function continueList(value, pos) {
		var text = String(value == null ? '' : value);
		if (!isCaretIndex(pos, text.length)) return null;
		var lineStart = text.lastIndexOf('\n', pos - 1) + 1;
		var lineEnd = text.indexOf('\n', pos);
		if (lineEnd < 0) lineEnd = text.length;
		// Inside a code block "- a" is code, not a list item.
		if (insideCodeFence(text, lineStart)) return null;
		var item = parseListLine(text.slice(lineStart, lineEnd));
		// No list here, or the caret still sits inside the marker.
		if (!item || pos - lineStart < item.marker.length) return null;
		// A line holding only a marker: Enter clears the marker, which is how one leaves the list.
		if (!item.content.trim()) return { s: lineStart, e: lineEnd, text: '' };
		return { s: pos, e: pos, text: '\n' + item.next };
	}

	// Shift whole lines by one indent (or back by up to one). Gives the new block and the change
	// in length of its first line and of the whole block.
	function shiftBlock(block, outdent) {
		var firstChange = 0;
		var totalChange = 0;
		var shifted = block.split('\n').map(function (line, index) {
			var change;
			if (outdent) {
				var lead = /^( {1,4}|\t)/.exec(line);
				change = lead ? -lead[1].length : 0;
				if (lead) line = line.slice(lead[1].length);
			} else {
				change = INDENT.length;
				line = INDENT + line;
			}
			if (index === 0) firstChange = change;
			totalChange += change;
			return line;
		});
		return { text: shifted.join('\n'), first: firstChange, total: totalChange };
	}

	// Tab and Shift+Tab in the source textarea. Gives {s, e, text, selS, selE}: replace [s, e)
	// with text, then select [selS, selE). null means there is nothing to do.
	//   - On a list line, or with several lines selected, whole lines move by 4 spaces.
	//   - On a plain line with just a caret, 4 spaces are typed at the caret like any editor does.
	function indentLines(value, s, e, outdent) {
		var text = String(value == null ? '' : value);
		if (typeof s !== 'number' || typeof e !== 'number') return null;
		if (s < 0 || e > text.length || s > e) return null;
		var lineStart = text.lastIndexOf('\n', s - 1) + 1;
		// A selection that ends right at the start of a line does not take that line along.
		var lastChar = e > s && text.charAt(e - 1) === '\n' ? e - 1 : e;
		var lineEnd = text.indexOf('\n', lastChar);
		if (lineEnd < 0) lineEnd = text.length;
		var block = text.slice(lineStart, lineEnd);
		if (!outdent && s === e && !parseListLine(block)) {
			var after = s + INDENT.length;
			return { s: s, e: s, text: INDENT, selS: after, selE: after };
		}
		var moved = shiftBlock(block, outdent);
		if (!moved.total) return null;
		// When the selection began at the line start, the new indent stays inside it.
		var keepsLineStart = s === lineStart && s !== e;
		return {
			s: lineStart,
			e: lineEnd,
			text: moved.text,
			selS: keepsLineStart ? lineStart : Math.max(lineStart, s + moved.first),
			selE: Math.max(lineStart, e + moved.total),
		};
	}

	// A marker typed at the start of a paragraph in the render pane turns it into a list:
	// "-", "*" or "+" gives bullets, "1." or "3)" a numbered list starting at that number.
	// null when the text is not such a marker.
	function typedListMarker(text) {
		var typed = String(text == null ? '' : text).replace(/\u00a0/g, ' ');
		if (/^[-*+] $/.test(typed)) return { kind: 'ul' };
		var numbered = /^(\d{1,9})[.)] $/.exec(typed);
		if (!numbered) return null;
		return { kind: 'ol', start: parseInt(numbered[1], 10) };
	}

	// The command table.
	// key describes the shortcut. The platform modifier (Ctrl, or Cmd on a Mac) is always needed,
	// so it is not written down.
	//   code    matched against e.code, for digits and punctuation: with Alt held or another layout
	//           e.key changes (Alt+1 gives a symbol on a Mac) while e.code stays "Digit1".
	//   letter  matched against e.key, for letters, because people remember the letter, not its place.
	//   show    the character shown in the shortcut label.
	// slash: false keeps a command out of the "/" menu. Bold and italic act on the SELECTED text
	// instead of inserting at the caret like the rest, and after typing "/" nothing is selected.
	// They keep their toolbar buttons and Ctrl+B / Ctrl+I, which everybody knows anyway.
	var CMDS = [
		{
			id: 'bold',
			label: 'ecmd.bold',
			slash: false,
			btn: { text: 'B', style: 'font-weight:700' },
			key: { letter: 'b', show: 'B' },
			wys: function (ctx) {
				exec(ctx, 'bold');
			},
			src: function (ctx) {
				wrapTa(ctx, '**', '**', dich('ecmd.ph_bold'));
			},
		},
		{
			id: 'italic',
			label: 'ecmd.italic',
			slash: false,
			btn: { text: 'I', style: 'font-style:italic' },
			key: { letter: 'i', show: 'I' },
			wys: function (ctx) {
				exec(ctx, 'italic');
			},
			src: function (ctx) {
				wrapTa(ctx, '*', '*', dich('ecmd.ph_italic'));
			},
		},
		heading(1, 'heading tieu de lon'),
		heading(2, 'heading tieu de'),
		heading(3, 'heading tieu de nho'),
		{
			id: 'ul',
			label: 'ecmd.ul',
			kw: 'bullet danh sach list',
			btn: { text: '•' },
			key: { shift: true, code: 'Digit8', show: '8' },
			wys: function (ctx) {
				exec(ctx, 'insertUnorderedList');
			},
			src: function (ctx) {
				lineTa(ctx, '- ');
			},
		},
		{
			id: 'ol',
			label: 'ecmd.ol',
			kw: 'so thu tu numbered list',
			btn: { text: '1.' },
			key: { shift: true, code: 'Digit7', show: '7' },
			wys: function (ctx) {
				exec(ctx, 'insertOrderedList');
			},
			src: function (ctx) {
				lineTa(ctx, '{n}. ');
			},
		},
		// Placed right after the two list kinds because a task list is one of the family.
		{
			id: 'task',
			label: 'ecmd.task',
			kw: 'task viec can lam todo o vuong tick',
			btn: { icon: 'list-todo' },
			key: { shift: true, code: 'Digit9', show: '9' },
			wys: wysTask,
			src: function (ctx) {
				lineTa(ctx, '- [ ] ');
			},
		},
		{
			id: 'quote',
			label: 'ecmd.quote',
			kw: 'blockquote trich',
			btn: { icon: 'quote' },
			// Ctrl+Shift+. is easy to remember: Shift+. types ">", the markdown quote mark.
			key: { shift: true, code: 'Period', show: '.' },
			wys: function (ctx) {
				exec(ctx, 'formatBlock', 'BLOCKQUOTE');
			},
			src: function (ctx) {
				lineTa(ctx, '> ');
			},
		},
		{
			id: 'code',
			label: 'ecmd.code',
			kw: 'ma nguon inline',
			btn: { text: '</>' },
			key: { letter: 'e', show: 'E' },
			wys: function (ctx) {
				exec(ctx, 'insertHTML', '<code>code</code>');
			},
			src: function (ctx) {
				wrapTa(ctx, '`', '`', 'code');
			},
		},
		{
			id: 'link',
			label: 'ecmd.link',
			kw: 'lien ket url',
			btn: { icon: 'link' },
			key: { letter: 'k', show: 'K' },
			run: function (ctx) {
				var url = prompt('URL:', 'https://');
				if (!url) return;
				if (ctx.mode() === 'wys') exec(ctx, 'createLink', url);
				else wrapTa(ctx, '[', '](' + url + ')', dich('ecmd.ph_text'));
			},
		},
		// Image insert: note-images.js compresses the file, uploads it to images/ and embeds
		// ![[..]]. There is deliberately no shortcut, since Ctrl+Shift+I (and Cmd+Option+I on
		// macOS) opens the developer tools. The button, "/image" and pasting cover it.
		{
			id: 'image',
			label: 'ecmd.image',
			kw: 'chen anh hinh image picture photo',
			btn: { icon: 'image' },
			run: function (ctx) {
				var images = typeof window !== 'undefined' && window.NaotaNoteImages;
				if (images && images.pickFiles) images.pickFiles(ctx);
			},
		},
		{
			id: 'hr',
			label: 'ecmd.hr',
			kw: 'duong ke ngan cach',
			btn: { text: '―' },
			wys: function (ctx) {
				exec(ctx, 'insertHorizontalRule');
			},
			src: function (ctx) {
				insTa(ctx, '\n---\n');
			},
		},
	];

	// The three headings differ only in their level.
	function heading(level, keywords) {
		var name = 'H' + level;
		var hashes = '#'.repeat(level) + ' ';
		return {
			id: 'h' + level,
			label: 'ecmd.h' + level,
			kw: keywords,
			btn: { text: name },
			key: { alt: true, code: 'Digit' + level, show: String(level) },
			wys: function (ctx) {
				exec(ctx, 'formatBlock', name);
			},
			src: function (ctx) {
				lineTa(ctx, hashes);
			},
		};
	}

	// Pure helpers (tested under node)

	function keyLabel(c) {
		if (!c || !c.key) return '';
		var parts = [IS_MAC ? 'Cmd' : 'Ctrl'];
		if (c.key.shift) parts.push('Shift');
		if (c.key.alt) parts.push(IS_MAC ? 'Opt' : 'Alt');
		parts.push(c.key.show);
		return parts.join('+');
	}

	function keyFits(shortcut, e) {
		if (Boolean(shortcut.shift) !== Boolean(e.shiftKey)) return false;
		if (Boolean(shortcut.alt) !== Boolean(e.altKey)) return false;
		if (shortcut.code) return e.code === shortcut.code;
		if (shortcut.letter) return String(e.key || '').toLowerCase() === shortcut.letter;
		return false;
	}

	// The command a key press stands for, or null.
	function matchCmd(e) {
		if (!e || !(e.ctrlKey || e.metaKey)) return null;
		for (var i = 0; i < CMDS.length; i++) {
			if (CMDS[i].key && keyFits(CMDS[i].key, e)) return CMDS[i];
		}
		return null;
	}

	function foldAccents(s) {
		return String(s == null ? '' : s)
			.normalize('NFD')
			.replace(/[\u0300-\u036f]/g, '')
			.replace(/\u0111/g, 'd')
			.replace(/\u0110/g, 'D')
			.toLowerCase();
	}

	// The commands listed in the "/" menu. Filtering on slash !== false means taking a command out
	// of the menu is a change in exactly one place, the CMDS table.
	function menuCmds() {
		return CMDS.filter(function (c) {
			return c.slash !== false;
		});
	}

	// Narrow the "/" menu to what was typed; typing without accents works ("tieu de" finds "Tiêu đề 1").
	// The search runs over the TRANSLATED label, never c.label: that field is an i18n key
	// ("ecmd.bold"), so every command would contain "ecmd." and any of those letters would match
	// everything, which made the filter useless.
	function filterCmds(q) {
		var listed = menuCmds();
		var wanted = foldAccents(q).trim();
		if (!wanted) return listed;
		return listed.filter(function (c) {
			var haystack = foldAccents(labelOf(c)) + ' ' + c.id + ' ' + (c.kw || '');
			return haystack.indexOf(wanted) !== -1;
		});
	}

	// "/" opens the menu only at the start of a word (line start or after whitespace), so dates
	// like "12/2026", "và/hoặc" and paths like "a/b" type normally.
	function slashTrigger(textBefore) {
		var text = String(textBefore == null ? '' : textBefore).replace(/\u00a0/g, ' ');
		return /(^|\s)$/.test(text);
	}

	function findCmd(id) {
		for (var i = 0; i < CMDS.length; i++) {
			if (CMDS[i].id === id) return CMDS[i];
		}
		return null;
	}

	function run(id, ctx) {
		var command = findCmd(id);
		if (!command || !ctx) return false;
		if (command.run) {
			command.run(ctx);
		} else if (ctx.mode() === 'wys') {
			if (command.wys) command.wys(ctx);
		} else if (command.src) {
			command.src(ctx);
		}
		return true;
	}

	var api = {
		CMDS: CMDS,
		run: run,
		keyLabel: keyLabel,
		matchCmd: matchCmd,
		menuCmds: menuCmds,
		filterCmds: filterCmds,
		slashTrigger: slashTrigger,
		esc: esc,
		parseListLine: parseListLine,
		continueList: continueList,
		indentLines: indentLines,
		typedListMarker: typedListMarker,
		// What a toolbar button shows: the SVG when it has an icon, else its escaped text.
		btnHtml: function (c) {
			return c.btn.icon ? ic(c.btn.icon) : esc(c.btn.text);
		},
		btnTitle: function (c) {
			var shortcut = keyLabel(c);
			return labelOf(c) + (shortcut ? ' (' + shortcut + ')' : '');
		},
	};

	// The DOM part
	if (typeof document !== 'undefined') {
		// Work out which editor an event happened in. Listening on document (as task-suggest.js
		// does) means no editor needs its own setup: anything using the .ne-wys / .ne-src classes works.
		function editorContext(target) {
			if (!target || !target.closest) return null;
			var wys = target.closest('.ne-wys');
			if (wys) {
				var host = wys.parentElement;
				return {
					mode: function () {
						return 'wys';
					},
					wys: wys,
					ta: host ? host.querySelector('.ne-src textarea') : null,
				};
			}
			if (!target.closest('.ne-src') || target.tagName !== 'TEXTAREA') return null;
			var panes = target.closest('.ne-panes');
			return {
				mode: function () {
					return 'source';
				},
				ta: target,
				wys: panes ? panes.querySelector('.ne-wys') : null,
			};
		}
		// note-images.js uses this same lookup rather than keeping a copy of its own.
		api.contextFor = editorContext;

		// Keyboard shortcuts
		document.addEventListener(
			'keydown',
			function (e) {
				var command = matchCmd(e);
				if (!command) return;
				var ctx = editorContext(e.target);
				if (!ctx) return;
				e.preventDefault();
				e.stopPropagation();
				run(command.id, ctx);
			},
			true,
		);

		// The "/" menu, only in the editable render pane.
		// menu.node and menu.at locate the "/" that opened it; menu.typed is the filter text so far.
		var pop = null;
		var menu = { items: [], picked: 0, node: null, at: -1, ctx: null, typed: '' };

		function closeMenu() {
			if (pop) {
				pop.remove();
				pop = null;
			}
			menu = { items: [], picked: 0, node: null, at: -1, ctx: null, typed: '' };
		}

		function menuRow(c, index) {
			var cls = index === menu.picked ? 'ec-item sel' : 'ec-item';
			return (
				'<div class="' +
				cls +
				'" data-i="' +
				index +
				'">' +
				'<span class="ec-ic">' +
				api.btnHtml(c) +
				'</span>' +
				'<span class="ec-lb">' +
				esc(labelOf(c)) +
				'</span>' +
				'<span class="ec-key">' +
				esc(keyLabel(c)) +
				'</span></div>'
			);
		}

		function drawMenu() {
			pop.innerHTML = menu.items.map(menuRow).join('');
			// The menu can be taller than its box: keep the highlighted row in view, otherwise
			// arrowing down past the edge leaves the user unable to see where they are.
			try {
				var current = pop.querySelector('.ec-item.sel');
				if (current && current.scrollIntoView) current.scrollIntoView({ block: 'nearest' });
			} catch (e) {}
		}

		function createPopup() {
			pop = document.createElement('div');
			pop.className = 'ec-pop';
			document.body.appendChild(pop);
			// Keep the caret in the editor while clicking the menu.
			pop.addEventListener('mousedown', function (e) {
				e.preventDefault();
			});
			pop.addEventListener('click', function (e) {
				var row = e.target.closest('.ec-item');
				if (row) pickItem(+row.dataset.i);
			});
		}

		// Where the caret is on screen; an empty line reports a zero box, so its element is used then.
		function caretPoint(selection) {
			var box = selection.getRangeAt(0).getBoundingClientRect();
			var point = { left: box.left || 0, top: box.bottom || 0 };
			if (point.left || point.top || !selection.anchorNode) return point;
			var anchor = selection.anchorNode;
			var el = anchor.nodeType === 1 ? anchor : anchor.parentElement;
			if (el && el.getBoundingClientRect) {
				var elBox = el.getBoundingClientRect();
				point = { left: elBox.left, top: elBox.bottom };
			}
			return point;
		}

		function openMenu() {
			if (!pop) createPopup();
			drawMenu();
			try {
				var point = caretPoint(window.getSelection());
				pop.style.left = Math.max(8, Math.min(point.left, window.innerWidth - 280)) + 'px';
				pop.style.top = Math.min(point.top + 4, window.innerHeight - 300) + 'px';
			} catch (e) {}
		}

		// Delete the typed "/word" before running the command, otherwise the "/" stays in the note.
		//
		// The trap: typing "/" on an EMPTY line leaves a text node holding only that "/". Once it is
		// deleted the node is empty, Chromium removes it, the range inside dies with it and the caret
		// falls back to the wrapper (.ne-wys). formatBlock then still returns true but changes nothing
		// because it has no block to work on; picking "Heading 3" visibly did nothing. So the caret is
		// put back on a node that still exists: the text node itself, or else the block around it.
		function deleteSlashText() {
			try {
				var selection = window.getSelection();
				var slashNode = menu.node;
				var slashAt = menu.at;
				var onSlashNode = selection && selection.rangeCount && selection.anchorNode === slashNode;
				var end = onSlashNode ? selection.anchorOffset : slashNode.length;
				// Take the parent block BEFORE deleting anything.
				var parentBlock = slashNode.parentNode;
				var doomed = document.createRange();
				doomed.setStart(slashNode, slashAt);
				doomed.setEnd(slashNode, Math.max(slashAt, end));
				doomed.deleteContents();
				var caret = document.createRange();
				if (slashNode.isConnected && slashNode.parentNode) {
					caret.setStart(slashNode, Math.min(slashAt, slashNode.length));
				} else if (parentBlock && parentBlock.isConnected) {
					caret.selectNodeContents(parentBlock);
				} else {
					return;
				}
				caret.collapse(true);
				selection.removeAllRanges();
				selection.addRange(caret);
			} catch (e) {}
		}

		function pickItem(index) {
			var command = menu.items[index];
			var ctx = menu.ctx;
			if (!command || !ctx) {
				closeMenu();
				return;
			}
			deleteSlashText();
			closeMenu();
			run(command.id, ctx);
		}

		// The keydown handler below fully owns these keys while the menu is open. Letting keyup see
		// them too reset the highlight to the first row on every arrow press, so it could never
		// move down (a bug that really happened).
		var MENU_KEYS = { ArrowDown: 1, ArrowUp: 1, Enter: 1, Tab: 1, Escape: 1 };

		// Whether the caret is still right after the "/" that opened the menu.
		function stillAfterSlash(node, selection) {
			return (
				node === menu.node &&
				menu.node.textContent.charAt(menu.at) === '/' &&
				selection.anchorOffset > menu.at
			);
		}

		// A "/" just typed at the start of a word opens the menu.
		function maybeOpenMenu(e, node, selection, ctx) {
			if (e.key !== '/') return;
			// The "/" has to be inside a text node.
			if (!node || node.nodeType !== 3) return;
			var slashAt = selection.anchorOffset - 1;
			if (slashAt < 0 || node.textContent.charAt(slashAt) !== '/') return;
			if (!slashTrigger(node.textContent.slice(0, slashAt))) return;
			menu = { items: filterCmds(''), picked: 0, node: node, at: slashAt, ctx: ctx, typed: '' };
			openMenu();
		}

		document.addEventListener('keyup', function (e) {
			if (pop && MENU_KEYS[e.key]) return;
			var ctx = editorContext(e.target);
			var selection = ctx && ctx.mode() === 'wys' ? window.getSelection() : null;
			if (!selection || !selection.rangeCount || !selection.isCollapsed) {
				if (pop) closeMenu();
				return;
			}
			var node = selection.anchorNode;
			// The caret left the "/" (another line, or the "/" was deleted): close. The key is still
			// looked at afterwards, since it may itself be a "/" opening a NEW menu at the new spot;
			// returning here would swallow it and the user would have to type "/" twice.
			if (pop && !stillAfterSlash(node, selection)) closeMenu();
			if (!pop) {
				maybeOpenMenu(e, node, selection, ctx);
				return;
			}
			var typed = menu.node.textContent.slice(menu.at + 1, selection.anchorOffset);
			// Whitespace ends the search.
			if (/\s/.test(typed)) {
				closeMenu();
				return;
			}
			// Filter again (and jump to the top) only when the text really changed. Keys that do not
			// change it (Shift, Ctrl, left and right arrows...) keep the row the user is aiming at.
			if (typed === menu.typed) return;
			menu.typed = typed;
			menu.items = filterCmds(typed);
			menu.picked = 0;
			if (!menu.items.length) {
				closeMenu();
				return;
			}
			drawMenu();
		});

		// Moving through the menu. Capture phase and stopImmediatePropagation keep Enter and Esc
		// away from the editor.
		document.addEventListener(
			'keydown',
			function (e) {
				if (!pop) return;
				var count = menu.items.length;
				if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
					var step = e.key === 'ArrowDown' ? 1 : count - 1;
					menu.picked = (menu.picked + step) % count;
					drawMenu();
					e.preventDefault();
					e.stopImmediatePropagation();
				} else if (e.key === 'Enter' || e.key === 'Tab') {
					e.preventDefault();
					e.stopImmediatePropagation();
					pickItem(menu.picked);
				} else if (e.key === 'Escape') {
					e.preventDefault();
					e.stopImmediatePropagation();
					closeMenu();
				}
			},
			true,
		);

		document.addEventListener('mousedown', function (e) {
			if (pop && !e.target.closest('.ec-pop')) closeMenu();
		});

		// Enter continues list / task lines, Tab indents, typing "- " makes a list.
		// In the render pane (.ne-wys) Chromium already continues bullets and numbered lists on
		// Enter, so only tasks need help (the new li lacks a checkbox), plus leaving an empty task.
		// In the source pane everything is done here.

		// Edit the textarea through execCommand so Ctrl+Z can undo it. When the browser refuses, the
		// value is written directly and an "input" event fires so the unsaved mark and autosave
		// still notice.
		function editTextarea(ta, edit) {
			try {
				ta.focus();
			} catch (x) {}
			ta.selectionStart = edit.s;
			ta.selectionEnd = edit.e;
			var undoable = false;
			try {
				undoable = document.execCommand('insertText', false, edit.text);
			} catch (x) {}
			if (!undoable) {
				ta.value = ta.value.slice(0, edit.s) + edit.text + ta.value.slice(edit.e);
				ta.dispatchEvent(new Event('input', { bubbles: true }));
			}
			var selStart = edit.selS != null ? edit.selS : edit.s + edit.text.length;
			ta.selectionStart = selStart;
			ta.selectionEnd = edit.selE != null ? edit.selE : selStart;
		}

		function markEdited(wys) {
			try {
				wys.dispatchEvent(new Event('input', { bubbles: true }));
			} catch (x) {}
		}

		// Moving a node pulls the selection back onto its parent. The caret is remembered by its text
		// node, which survives the move, and put back afterwards.
		function saveCaret() {
			var selection = window.getSelection();
			if (!selection || !selection.rangeCount) return null;
			return { node: selection.anchorNode, offset: selection.anchorOffset };
		}

		function restoreCaret(saved) {
			if (!saved || !saved.node || !saved.node.isConnected) return;
			try {
				var range = document.createRange();
				range.setStart(saved.node, saved.offset);
				range.collapse(true);
				placeCaret(range);
			} catch (x) {}
		}

		function isList(el) {
			return !!el && (el.tagName === 'UL' || el.tagName === 'OL');
		}

		function checkboxOf(li) {
			for (var child = li.firstElementChild; child; child = child.nextElementSibling) {
				if (child.tagName === 'INPUT' && child.classList.contains('md-cb')) return child;
			}
			return null;
		}

		// An li with no text of its own; its checkbox and nested lists do not count.
		function liIsEmpty(li) {
			var ownText = '';
			for (var child = li.firstChild; child; child = child.nextSibling) {
				var counts =
					child.nodeType === 3 ||
					(child.nodeType === 1 &&
						!isList(child) &&
						child.tagName !== 'INPUT' &&
						child.tagName !== 'BR');
				if (counts) ownText += child.textContent;
			}
			return !ownText.replace(/[\s\u00a0\u200b]/g, '');
		}

		function caretAfterCheckbox(li) {
			var box = checkboxOf(li);
			var following = box && box.nextSibling;
			try {
				var range = document.createRange();
				if (following && following.nodeType === 3) {
					range.setStart(following, Math.min(1, following.length));
				} else if (box) {
					range.setStartAfter(box);
				} else {
					range.setStart(li, 0);
				}
				range.collapse(true);
				placeCaret(range);
			} catch (x) {}
		}

		function caretAtStart(node) {
			try {
				var range = document.createRange();
				range.setStart(node, 0);
				range.collapse(true);
				placeCaret(range);
			} catch (x) {}
		}

		// Make an li an unchecked task. An li that already has a checkbox is left as it is.
		function addCheckbox(li) {
			if (!li || li.tagName !== 'LI' || checkboxOf(li)) return false;
			li.classList.add('task-item');
			// Chromium copies the old li's classes onto the new one, so continuing from a finished task
			// would hand the new task its strike-through.
			li.classList.remove('task-done');
			// Pressing Enter mid-line moves the rest of the text down with its leading space (as nbsp
			// in Chromium); left there it would save as "- [ ]  text" with an extra space.
			var leading = li.firstChild;
			if (leading && leading.nodeType === 3) {
				leading.textContent = leading.textContent.replace(/^[ \u00a0]+/, '');
			}
			li.insertAdjacentHTML('afterbegin', CB_HTML);
			return true;
		}

		// Runs AFTER Chromium has split the li. `previous` is the li that sat above the old one when
		// Enter was pressed.
		function fillNewTask(wys, previous) {
			var li = liAtCaret(wys);
			if (!li) return;
			if (addCheckbox(li)) caretAfterCheckbox(li);
			// Enter at the START of a line puts the new line ABOVE and leaves the caret on the old
			// one, so the new line is whatever sits between `previous` and the caret's li.
			var lineAbove = li.previousElementSibling;
			if (lineAbove && lineAbove !== previous && lineAbove.tagName === 'LI') addCheckbox(lineAbove);
			markEdited(wys);
		}

		function removeCheckbox(li) {
			var box = checkboxOf(li);
			if (!box) return;
			var following = box.nextSibling;
			box.remove();
			var loneSpace =
				following && following.nodeType === 3 && /^[ \u00a0]$/.test(following.textContent);
			if (loneSpace) following.remove();
		}

		// Enter on an empty task: the checkbox goes, then a nested item moves out a level and a
		// top-level item turns into a normal paragraph. True means handled (browser Enter blocked).
		function exitList(li) {
			removeCheckbox(li);
			li.classList.remove('task-item', 'task-done');
			if (!li.firstChild) li.appendChild(document.createElement('br'));
			caretAtStart(li);
			if (outdentLi(li)) return true;
			var list = li.parentNode;
			var numbered = list && list.tagName === 'OL';
			try {
				document.execCommand(numbered ? 'insertOrderedList' : 'insertUnorderedList');
			} catch (x) {}
			return true;
		}

		// The last child of `owner` when it is a list of the given tag, otherwise a new one appended.
		function nestedListIn(owner, tagName) {
			var nested = owner.lastElementChild;
			if (isList(nested) && nested.tagName === tagName) return nested;
			nested = document.createElement(tagName);
			owner.appendChild(nested);
			return nested;
		}

		// Tab in an li: move it into the nested list of the li above. execCommand's indent is not
		// used because Chromium places the nested <ul> BESIDE the <li> rather than inside it, which
		// Turndown does not read as nesting, so the item would fall back a level when saved.
		function indentLi(li) {
			var above = li.previousElementSibling;
			var list = li.parentNode;
			if (!above || above.tagName !== 'LI' || !isList(list)) return false;
			var saved = saveCaret();
			nestedListIn(above, list.tagName).appendChild(li);
			restoreCaret(saved);
			return true;
		}

		// Shift+Tab: move the li out a level, right after its parent li. The items after it in the
		// same nested list come along as its own children, so the order from top to bottom holds.
		function outdentLi(li) {
			var list = li.parentNode;
			var parentLi = list && list.parentNode;
			if (!isList(list) || !parentLi || parentLi.tagName !== 'LI') return false;
			var saved = saveCaret();
			if (li.nextElementSibling) {
				var adopted = nestedListIn(li, list.tagName);
				while (li.nextSibling) adopted.appendChild(li.nextSibling);
			}
			parentLi.parentNode.insertBefore(li, parentLi.nextSibling);
			if (!list.firstElementChild) list.remove();
			restoreCaret(saved);
			return true;
		}

		// Keys that belong to someone else right now: an IME (Vietnamese typing) still composing,
		// or the "/" menu or the task suggestion menu being open.
		function yieldKey(e) {
			if (e.isComposing || e.keyCode === 229) return true;
			return Boolean(pop || document.querySelector('.ts-pop'));
		}

		function enterInSource(e, ta) {
			if (!ta || ta.selectionStart !== ta.selectionEnd) return;
			var edit = continueList(ta.value, ta.selectionStart);
			if (!edit) return;
			e.preventDefault();
			editTextarea(ta, edit);
		}

		document.addEventListener(
			'keydown',
			function (e) {
				if (e.key !== 'Enter' || e.defaultPrevented) return;
				var withModifier = e.shiftKey || e.ctrlKey || e.metaKey || e.altKey;
				if (e.isComposing || e.keyCode === 229 || withModifier) return;
				if (pop || document.querySelector('.ts-pop')) return;
				var ctx = editorContext(e.target);
				if (!ctx) return;
				if (ctx.mode() === 'source') {
					enterInSource(e, ctx.ta);
					return;
				}
				var selection = window.getSelection();
				if (!selection || !selection.isCollapsed) return;
				var li = liAtCaret(ctx.wys);
				// Bullets and numbers are continued by Chromium itself.
				if (!li || !li.classList.contains('task-item')) return;
				if (liIsEmpty(li)) {
					if (exitList(li)) {
						e.preventDefault();
						markEdited(ctx.wys);
					}
					return;
				}
				var previous = li.previousElementSibling;
				var wys = ctx.wys;
				setTimeout(function () {
					fillNewTask(wys, previous);
				}, 0);
			},
			true,
		);

		document.addEventListener(
			'keydown',
			function (e) {
				if (e.key !== 'Tab' || e.defaultPrevented) return;
				if (e.ctrlKey || e.metaKey || e.altKey || yieldKey(e)) return;
				var ctx = editorContext(e.target);
				if (!ctx) return;
				if (ctx.mode() === 'source') {
					var ta = ctx.ta;
					if (!ta) return;
					// Swallow Tab even with nothing to outdent; otherwise focus leaves the editor.
					e.preventDefault();
					var edit = indentLines(ta.value, ta.selectionStart, ta.selectionEnd, e.shiftKey);
					if (edit) editTextarea(ta, edit);
					return;
				}
				var li = liAtCaret(ctx.wys);
				if (li) {
					e.preventDefault();
					var moved = e.shiftKey ? outdentLi(li) : indentLi(li);
					if (moved) markEdited(ctx.wys);
					return;
				}
				if (e.shiftKey) return;
				// Outside a list Tab inserts nothing (non-breaking spaces would land in the saved
				// markdown as invisible characters); swallowing it keeps focus in the editor.
				e.preventDefault();
			},
			true,
		);

		// The paragraph the caret is in, when it may become a list: a plain P, or a DIV without a
		// class (DIVs with a class are special blocks such as frontmatter or code).
		function plainParagraphAtCaret(wys, selection) {
			var node = selection.anchorNode;
			var el = node && (node.nodeType === 1 ? node : node.parentElement);
			if (!el || !wys.contains(el) || el.closest('li,pre,code,blockquote')) return null;
			var block = el.closest('p,div,h1,h2,h3,h4,h5,h6');
			if (!block || block === wys || !/^(P|DIV)$/.test(block.tagName)) return null;
			if (block.tagName === 'DIV' && block.className) return null;
			return block;
		}

		// "- ", "* " or "1. " typed at the start of a render-pane paragraph becomes a real list.
		// Otherwise the paragraph keeps the literal "- ", Turndown saves it as "\- " and Enter cannot
		// continue it.
		document.addEventListener('keyup', function (e) {
			if (e.key !== ' ' || e.isComposing) return;
			var ctx = editorContext(e.target);
			if (!ctx || ctx.mode() !== 'wys') return;
			var selection = window.getSelection();
			if (!selection || !selection.rangeCount || !selection.isCollapsed) return;
			var block = plainParagraphAtCaret(ctx.wys, selection);
			if (!block) return;
			var marker = typedListMarker(block.textContent);
			if (!marker) return;
			block.innerHTML = '<br>';
			try {
				var range = document.createRange();
				range.setStart(block, 0);
				range.collapse(true);
				selection.removeAllRanges();
				selection.addRange(range);
			} catch (x) {}
			try {
				document.execCommand(marker.kind === 'ol' ? 'insertOrderedList' : 'insertUnorderedList');
			} catch (x) {}
			if (marker.kind === 'ol' && marker.start !== 1) {
				var li = liAtCaret(ctx.wys);
				var ol = li && li.parentNode;
				if (ol && ol.tagName === 'OL') ol.setAttribute('start', String(marker.start));
			}
			markEdited(ctx.wys);
		});

		window.NaotaEditorCmds = api;
	}

	if (typeof module !== 'undefined' && module.exports) module.exports = api;
})();
