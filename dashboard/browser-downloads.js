/* The Downloads panel of the Browse page. The page gives it an empty box and a
   few abilities; everything inside the box is drawn here.
   window.NaotaBrowserDownloads.open(box, host) -> { refresh(), again(), close() } */
(function () {
  'use strict';

  const AGES = [7, 30, 90, 0];
  const FIRST_AGE = 30;
  const ROWS = 200; // imposed: rows drawn in the panel
  const NAMES = 300; // imposed: names listed in the clean-up box
  const KINDS = [[/\.(csv|tsv|xlsx?|xlsm|ods|numbers)$/i, 'file-spreadsheet'], [/\.(pdf|docx?|odt|rtf|txt|md|pages)$/i, 'file-text']];

  function open(box, host) {
    const { t, el, say, words, icon, info, once, button, iconButton, head, fold, warning, ask, locale, size } = window.NaotaBrowserKit;
    const count = (n) => n.toLocaleString(locale());
    const dayOf = (seconds) => { const d = new Date(seconds * 1000); return new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime(); };
    let live = true, data = null, cleaning = false, turn = 0, question = null;
    const post = (action, body) => ask(`/browser/downloads/${action}`, { brain: host.brain, ...body });
    const fail = (error) => { if (live) host.toast(error.message, { error: true }); };
    const problem = (error) => warning(el('span', { role: 'alert', textContent: error.message }));
    const note = (key, vars) => words(key, vars, 'div.nb-note.nbd-note');

    const root = el('div.nbd', {}, top(), note('common.loading'));
    box.replaceChildren(root);

    // --- the list ---

    async function refresh() {
      const mine = ++turn;
      try {
        const answer = await ask(`/browser/downloads?brain=${encodeURIComponent(host.brain)}`);
        if (!live || mine !== turn) return;
        data = answer;
        if (!cleaning) drawList();
      } catch (error) {
        if (!live || mine !== turn) return;
        if (data) fail(error); // what is on screen stays
        else root.replaceChildren(top(), problem(error));
      }
    }

    function top() {
      const files = data ? data.files : [];
      return head('brw.downloads', () => host.close(),
        data && words('brw.dl_summary', { n: count(files.length), size: size(data.total_bytes) }, 'span.nb-sum'),
        files.length > 0 && button('button.nb-button.nb-small.nb-far', 'eraser', 'brw.dl_clean', showClean));
    }

    function drawList() {
      const frame = root.closest('.nb-panel') || box, from = frame.scrollTop, days = new Map(), now = document.activeElement;
      const kept = now && root.contains(now) ? now.dataset.keep : '';
      for (const file of data.files.slice(0, ROWS)) {
        const day = dayOf(file.mtime);
        if (!days.has(day)) days.set(day, []);
        days.get(day).push(row(file));
      }
      const hidden = data.files.length - ROWS;
      question = null;
      root.replaceChildren(top(), ...[
        !data.scan_complete && note('brw.dl_scan_partial'),
        !data.files.length && note('brw.dl_empty'),
        ...[...days].flatMap(([day, rows]) => [el('div.nbd-day', { textContent: dayName(day) }), ...rows]),
        hidden > 0 && note('brw.dl_more', { n: count(hidden) }),
        foot(),
      ].filter(Boolean));
      frame.scrollTop = from;
      const again = kept && [...root.querySelectorAll('button')].find((node) => node.dataset.keep === kept);
      if (again) again.focus({ preventScroll: true });
    }

    function dayName(day) {
      const now = new Date();
      const ago = (back) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - back).getTime();
      if (day === ago(0)) return t('brw.today');
      if (day === ago(1)) return t('brw.yesterday');
      return new Date(day).toLocaleDateString(locale(), { day: '2-digit', month: '2-digit' });
    }

    /** One of a row's two buttons: the file's name is part of what a screen reader says. */
    function act(name, key, file, run) {
      const node = iconButton('button.nb-icon.nb-mini', name, key, run);
      say(node, null, null, 'aria-label');
      node.setAttribute('aria-label', `${t(key)} ${file.name}`);
      node.dataset.keep = `${name} ${file.path}`;
      return node;
    }

    function row(file) {
      const kind = (KINDS.find(([test]) => test.test(file.name)) || [0, 'file'])[1];
      const time = new Date(file.mtime * 1000).toLocaleTimeString(locale(), { hour: '2-digit', minute: '2-digit' });
      const remove = act('trash-2', 'brw.delete', file, () => askDelete(item, remove, file));
      const item = el('div.nbd-file', {}, el('div.nbd-row', {}, el('span.nb-tile', {}, icon(kind)),
        el('span.nb-two', {}, el('span.nb-name', { textContent: file.name, title: file.name }),
          el('span.nbd-meta', {}, el('span', { textContent: `${size(file.size)} · ${time}` }), file.in_use && el('span.nbd-used', {}, icon('link'), words('brw.in_use')))),
        act('external-link', 'brw.open', file, () => window.NaotaOpenFiles(file.path)), remove));
      return item;
    }

    /** Right under the row, one question at a time. */
    function askDelete(item, from, file) {
      const same = question && question.parentNode === item;
      if (question) question.remove();
      question = null;
      if (same) return;
      const drop = () => { if (question) question.remove(); question = null; from.focus(); };
      const keep = button('button.nb-button.nb-small', null, 'brw.keep', drop);
      question = el('div.nbd-ask', { role: 'group', on: { keydown: (e) => { if (e.key === 'Escape') { e.stopPropagation(); drop(); } } } },
        words(file.in_use ? 'brw.del_confirm_used' : 'brw.del_confirm', null, 'span.nbd-question'), keep,
        button('button.nb-button.nb-small.nb-remove', null, 'brw.delete', async () => {
          try {
            const done = await post('delete', { paths: [file.path] });
            if (!live) return;
            if (done.refused.length) host.toast(t('brw.del_failed'), { error: true });
            await refresh();
          } catch (error) { fail(error); }
        }));
      item.append(question);
      keep.focus();
    }

    function foot() {
      const toggle = say(el('button.nbd-switch', { role: 'switch', 'aria-checked': String(data.auto_clean_days > 0) }, el('span.nbd-knob')), 'brw.auto_clean', null, 'aria-label');
      toggle.dataset.keep = 'auto';
      toggle.addEventListener('click', once(toggle, async () => {
        try {
          const done = await post('auto-clean', { days: data.auto_clean_days > 0 ? 0 : 30 });
          if (!live) return;
          data.auto_clean_days = done.auto_clean_days;
          toggle.setAttribute('aria-checked', String(done.auto_clean_days > 0));
        } catch (error) { fail(error); }
      }));
      return el('div.nbd-foot', {},
        el('div.nbd-auto', {}, words('brw.auto_clean'), info('brw.auto_clean_info'), toggle),
        el('div.nbd-folder', {}, icon('folder-tree'), el('span', { textContent: data.folder })));
    }

    // --- the clean-up box ---

    function showClean() {
      let asked = 0, preview = null;
      const result = el('div', { 'aria-live': 'polite' });
      const choices = AGES.map((days) => {
        const node = el('button.nbd-age', { 'aria-pressed': 'false', on: { click: () => choose(days) } }, el('span.nb-circle'), words(days ? 'brw.older' : 'brw.all', { n: days }));
        node.days = days;
        return node;
      });
      const remove = button('button.nb-button.nb-remove', 'trash-2', 'brw.clean_go', async () => {
        if (!preview || !preview.files.length) return;
        const asking = preview;
        try {
          const done = await post('cleanup', { older_than_days: asking.days, dry_run: false, only: asking.files.map((file) => file.path) });
          if (!live) return;
          host.toast(t('brw.deleted', { n: count(done.deleted), size: size(done.freed_bytes) }), {});
          back();
          await refresh();
        } catch (error) { fail(error); }
      }, { n: 0 });
      remove.hidden = true;

      async function choose(days) {
        const mine = ++asked;
        preview = null;
        for (const node of choices) node.setAttribute('aria-pressed', String(node.days === days));
        remove.hidden = true;
        result.replaceChildren(note('common.loading'));
        try {
          const answer = await post('cleanup', { older_than_days: days, dry_run: true });
          if (!live || mine !== asked || !cleaning) return;
          preview = { ...answer, days };
          drawPreview();
        } catch (error) {
          if (live && mine === asked && cleaning) result.replaceChildren(problem(error)); // choosing an age asks again
        }
      }

      function drawPreview() {
        const { files } = preview, n = count(files.length);
        const names = el('div.nbd-names', {}, ...files.slice(0, NAMES).map((file) => el('div.nbd-line', {}, el('span.nb-name', { textContent: file.name, title: file.name }), el('span', { textContent: size(file.size) }))),
          files.length > NAMES && note('brw.dl_more', { n: count(files.length - NAMES) }));
        result.replaceChildren(...[
          el('div.nbd-total', {}, files.length ? words('brw.clean_will', { n, size: size(preview.freed_bytes) }, 'strong') : words('brw.clean_none', null, 'strong'),
            preview.kept_in_use > 0 && words('brw.clean_kept', { n: count(preview.kept_in_use) }, 'div.nb-sub')),
          !preview.scan_complete && note('brw.dl_scan_partial'),
          files.length && fold(names, 'brw.clean_show', { n }),
          files.length && names,
        ].filter(Boolean));
        say(remove.lastChild, 'brw.clean_go', { n });
        remove.hidden = !files.length;
      }

      const back = () => { cleaning = false; host.view('list'); drawList(); };
      cleaning = true;
      host.view('clean');
      root.replaceChildren(head('brw.clean_title', () => host.close()), el('div.nbd-ages', { role: 'group' }, ...choices), result,
        el('div.nb-actions', {}, button('button.nb-button', null, 'brw.cancel', back), remove));
      choose(FIRST_AGE);
      choices[AGES.indexOf(FIRST_AGE)].focus();
    }

    refresh();
    return {
      refresh,
      /** The language changed: days, sizes and numbers read differently too. */
      again() { if (data && !cleaning) drawList(); },
      close() { live = false; root.remove(); },
    };
  }

  window.NaotaBrowserDownloads = { open };
})();
