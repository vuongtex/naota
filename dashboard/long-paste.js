// A very long paste into a chat box: show all of it and let the owner choose.
(function () {
  'use strict';

  const MAX_CHARS = 12000; // Both limits are quoted in the customer guide.
  const MAX_LINES = 150;

  // Shown when the page's word file has not arrived.
  const FALLBACK = {
    'paste.title': 'Long text pasted',
    'paste.note': 'Characters: {chars}. Lines: {lines}. Nothing is cut off.',
    'paste.preview': 'Pasted text',
    'paste.cancel': 'Cancel',
    'paste.attach': 'Send as .txt file',
    'paste.inline': 'Paste into chat',
  };

  let active = null; // { dialog, promise, finish } while a box is open

  function measure(text) {
    let chars = 0;
    for (const _ of text) chars++; // code points, so an emoji is not two
    // A final newline ends the last line, it does not start another.
    const lines = text.split('\n').length - (text.endsWith('\n') ? 1 : 0);
    return { chars, lines };
  }

  function formatNumber(n, locale) {
    const options = { useGrouping: 'always' };
    try {
      return n.toLocaleString(locale || undefined, options);
    } catch (_) { // a malformed lang attribute
      return n.toLocaleString(undefined, options);
    }
  }

  function word(key, numbers = {}) {
    const fill = (locale) => Object.fromEntries(
      Object.entries(numbers).map(([name, n]) => [name, formatNumber(n, locale)]));
    const found = window.t(key, fill(document.documentElement.lang));
    if (found && found !== key) return found;
    const english = fill('en');
    return FALLBACK[key].replace(/\{(\w+)\}/g, (_, name) => english[name]);
  }

  function make(tag, className, props) {
    return Object.assign(document.createElement(tag), { className }, props);
  }

  function toFile(text) {
    const now = new Date();
    const stamp = [now.getHours(), now.getMinutes(), now.getSeconds()]
      .map((n) => String(n).padStart(2, '0')).join('');
    return new File([text], `van-ban-dan-${stamp}.txt`, { type: 'text/plain' });
  }

  function build(text, size) {
    const dialog = make('dialog', 'paste-ask');
    const frame = make('div', 'paste-ask-frame');
    const title = make('h2', 'paste-ask-title', { id: 'paste-ask-title', textContent: word('paste.title') });
    const note = make('p', 'paste-ask-note', { id: 'paste-ask-note', textContent: word('paste.note', size) });
    const preview = make('textarea', 'paste-ask-preview', { readOnly: true, spellcheck: false, value: text });
    const actions = make('div', 'paste-ask-actions');
    const button = (key, className) => make('button', className, { type: 'button', textContent: word(key) });
    const cancel = button('paste.cancel', 'gcard-btn ghost');
    const attach = button('paste.attach', 'gcard-btn ghost');
    const inline = button('paste.inline', 'gcard-btn');

    preview.setAttribute('aria-label', word('paste.preview'));
    preview.setSelectionRange(0, 0); // otherwise focusing it jumps to the end
    dialog.setAttribute('aria-modal', 'true');
    dialog.setAttribute('aria-labelledby', title.id);
    dialog.setAttribute('aria-describedby', note.id);
    actions.append(cancel, attach, inline);
    frame.append(title, note, preview, actions);
    dialog.append(frame);
    return { dialog, preview, cancel, attach, inline };
  }

  // Cancels only when the press and the release are both on the dimmed area:
  // a drag across the edge also ends in a click whose target is the dialog.
  function onDimClick(dialog, run) {
    let pressed = false;
    let released = false;
    dialog.addEventListener('mousedown', (e) => { pressed = e.target === dialog; released = false; });
    dialog.addEventListener('mouseup', (e) => { released = e.target === dialog; });
    dialog.addEventListener('click', (e) => {
      if (e.target === dialog && pressed && released) run();
    });
  }

  /**
   * Returns null when the text is short: let the browser paste it.
   * Otherwise opens the box and returns a promise of what happened:
   * 'inline', 'file', 'cancel', or 'stale' (the chat box is no longer the right place).
   *   text       pasted plain text
   *   box        the chat <textarea>
   *   attach     receives the File
   *   isCurrent  optional; false once the owner has moved to another conversation
   */
  function askLongPaste({ text, box, attach, isCurrent = () => true }) {
    const clean = String(text || '').replace(/\r\n?/g, '\n');
    const size = measure(clean);
    if (size.chars <= MAX_CHARS && size.lines <= MAX_LINES) return null;
    if (active) {
      if (active.dialog.isConnected) return active.promise;
      active.finish('cancel'); // the page threw the old box away
    }

    const before = {
      value: box.value, start: box.selectionStart, end: box.selectionEnd, direction: box.selectionDirection,
    };
    const ui = build(clean, size);
    const stops = [ui.preview, ui.cancel, ui.attach, ui.inline];
    let settle;
    const promise = new Promise((resolve) => { settle = resolve; });

    function finish(choice) {
      if (active !== self) return;
      active = null;
      window.removeEventListener('keydown', onKey, true);
      // Not close(): that gives focus back without scrolling to the caret.
      ui.dialog.remove();
      const usable = box.isConnected && isCurrent();
      const outcome = choice === 'cancel' || usable ? choice : 'stale';
      if (box.isConnected) {
        if (box.value === before.value) box.setSelectionRange(before.start, before.end, before.direction);
        if (outcome === 'inline') box.setRangeText(clean, box.selectionStart, box.selectionEnd, 'end');
        box.focus();
        if (outcome === 'inline') box.dispatchEvent(new Event('input', { bubbles: true }));
      }
      settle(outcome);
      if (outcome === 'file') attach(toFile(clean));
    }

    // On window, capturing, so that no other panel sees this Escape.
    function onKey(e) {
      if (!ui.dialog.isConnected) return;
      if (e.key === 'Escape') {
        e.preventDefault();
        e.stopImmediatePropagation();
        finish('cancel');
      } else if (e.key === 'Tab' && !e.ctrlKey && !e.metaKey) {
        // Done by hand: browsers let Tab out to their toolbar and Safari skips buttons.
        e.preventDefault();
        const at = stops.indexOf(document.activeElement);
        const next = e.shiftKey ? (at < 0 ? stops.length : at) - 1 : at + 1;
        stops[(next + stops.length) % stops.length].focus();
      }
    }

    const self = { dialog: ui.dialog, promise, finish };
    ui.cancel.addEventListener('click', () => finish('cancel'));
    ui.attach.addEventListener('click', () => finish('file'));
    ui.inline.addEventListener('click', () => finish('inline'));
    ui.dialog.addEventListener('cancel', (e) => { e.preventDefault(); finish('cancel'); }); // Android back
    onDimClick(ui.dialog, () => finish('cancel'));

    document.body.append(ui.dialog);
    ui.dialog.showModal();
    active = self;
    window.addEventListener('keydown', onKey, true);
    ui.inline.focus(); // Enter pastes straight away
    return promise;
  }

  window.askLongPaste = askLongPaste;
})();
