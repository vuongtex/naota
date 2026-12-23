// The Auto block of an assistant: the switch on its row, its side panel, and the block on the Settings
// page. window.NaotaResonanceAgent; load after chat-resonance.js. In Node, require() gives create(env, cards).
(function (root) {
  'use strict';

  const CHANGED = 'naota:resonance-agents-changed';

  function create(env, cards) {
    const win = env.window || env;
    const doc = env.document || win.document;
    const { esc, word, t, te, api, works, trouble, list, settings } = cards.tools;

    const shown = (row) => row.name || row.slug || '';
    const isOn = (row) => Boolean(row.enabled) && row.status === 'active';
    const gone = (row) => row.status === 'missing' || row.status === 'retired';
    const stateText = (row) => t('t0_state_' + (gone(row) ? row.status : isOn(row) ? 'on' : 'off'));

    // Explanations go behind the app's (i) button when it has one.
    function info(html) {
      const box = win.NaotaInfo;
      if (box && box.btn && box.body) return { btn: box.btn(word('info.more')), body: box.body(html) };
      return { btn: '', body: `<div class="chuthich-than">${html}</div>` };
    }

    // ---------------------------------------------------------------- the row and the pack line

    function rowToggleHtml(row, opts) {
      if (!row) return '';
      const { saving, locked } = opts || {};
      if (gone(row)) {
        return `<button type="button" class="kgian-rs kgian-rs-chot" data-rs-open="${esc(row.slug)}">`
          + `<span class="kgian-rs-chu">${esc(stateText(row))}</span></button>`;
      }
      const on = isOn(row);
      const aria = `${stateText(row)} · ${t('t0_toggle_aria', { name: shown(row) })}`;
      return `<label class="kgian-rs kgian-auto${on ? ' is-on' : ''}${saving ? ' is-saving' : ''}" `
        + `title="${esc(aria)}"><span class="kgian-rs-chu">${te(saving ? 't0_saving' : 'auto_label')}</span>`
        + `<span class="toggle bat-nho5"><input type="checkbox" class="ws-rs-toggle" data-rs="${esc(row.slug)}" `
        + `role="switch" aria-checked="${on}" aria-label="${esc(aria)}"${on ? ' checked' : ''}`
        + `${saving || locked ? ' disabled' : ''}><span></span></span></label>`;
    }

    const onConfirmText = (row) => (row && !isOn(row) ? t('t0_on_confirm', { name: shown(row) }) : '');
    const offConfirmText = (row) => (row && row.goals_open
      ? t('t0_off_confirm', { name: shown(row), n: row.goals_open }) : '');

    // [{pack, name, n, rows}] for packs with two or more assistants waiting to be confirmed.
    function missingByPack(rows) {
      const packs = new Map();
      list(rows).filter((row) => row.status === 'missing' && row.pack).forEach((row) => {
        if (!packs.has(row.pack)) packs.set(row.pack, { pack: row.pack, name: row.pack_name || row.pack, rows: [] });
        packs.get(row.pack).rows.push(row);
      });
      return Array.from(packs.values()).filter((pack) => pack.rows.length > 1)
        .map((pack) => ({ ...pack, n: pack.rows.length }));
    }

    function packConfirmHtml(groups, busy) {
      return list(groups).map((group) => {
        const more = info(`<div class="cong-duoi">${te('pack_confirm_info')}</div>`);
        const sending = Boolean((busy || {})[group.pack]);
        return '<div class="kgian-nhan-ghi kgian-pack-chot" role="status"><span class="kgian-pack-chot-chu">'
          + `${te('pack_confirm_text', { n: group.n, pack: group.name })}${more.btn}</span>${more.body}`
          + `<button type="button" class="kgian-nut primary kgian-pack-chot-nut" data-pack-confirm="${esc(group.pack)}"`
          + `${sending ? ' disabled' : ''}>${te(sending ? 't0_saving' : 'pack_confirm_btn')}</button></div>`;
      }).join('');
    }

    // ---------------------------------------------------------------- sending

    // {ok, error, confirmed?}. Tells every place to read the real state again, also after a failure.
    async function send(path, body) {
      const answer = await api(path, body);
      const error = trouble(answer);
      const result = { ok: !error, error };
      if (typeof answer.body.confirmed === 'number') result.confirmed = answer.body.confirmed;
      try {
        win.dispatchEvent(new win.CustomEvent(CHANGED));
      } catch (_) { /* a listener's fault must not reach the caller */ }
      return result;
    }

    const toggleAgent = (slug, enabled) => send('/resonance/agents/toggle', { slug, enabled: Boolean(enabled) });
    const confirmPack = (pack) => send('/resonance/agents/confirm', { pack, same: true });

    // ---------------------------------------------------------------- the side panel of one assistant

    const panel = { box: null, slug: '', sessionId: '', onNewSession: null, turn: 0, row: null, note: '',
      asked: '' };
    // The open session may change after the panel was mounted; the page knows it best.
    const sessionNow = () => (settings.session && settings.session()) || panel.sessionId || '';

    function mount(box, given) {
      Object.assign(panel, { box, onNewSession: null, sessionId: '', slug: '', row: null, note: '' }, given || {});
      box.innerHTML = '';
      return refresh();
    }

    async function refresh() {
      const { box, slug } = panel;
      if (!box || box.isConnected === false) return;
      panel.asked = sessionNow();
      const turn = panel.turn += 1;                  // a late answer for an earlier assistant is dropped
      const current = () => turn === panel.turn && box === panel.box;
      const answer = await api(`/resonance/agents?slug=${encodeURIComponent(slug || '')}`
        + `&session_id=${encodeURIComponent(panel.asked)}`);
      if (!current()) return;
      if (!works(answer)) {
        box.innerHTML = `<div class="rs-note">${te('unavailable')}</div>`;
        return;
      }
      const row = list(answer.body.agents).find((item) => item.slug === slug);
      if (!row) { box.innerHTML = ''; return; }
      let goals = [];
      if (row.agent_key) {
        const found = await api('/resonance/goals?agent_key=' + encodeURIComponent(row.agent_key));
        if (!current()) return;
        goals = list(found.body.goals);
      }
      panel.row = row;
      const opened = new Set(Array.from(box.querySelectorAll('.rs-card'))    // by hand: stays open
        .filter((el) => el.querySelector('.rs-tog[aria-expanded="true"]'))
        .map((el) => el.getAttribute('data-goal')));
      box.innerHTML = panelHtml(row, answer.body.session, goals, opened);
    }

    // How results reach the goal; without goal support the warning outside the (i) block says it all.
    function handInKey(support) {
      if (support.goal === false) return '';
      if (support.chat_output === false) return 'a1_engine_no_chat_output';
      return support.submit_tool === true ? 'a4_engine_submit' : '';
    }

    function panelHtml(row, session, goals, opened) {
      const on = isOn(row);
      const support = row.support || {};
      const handIn = handInKey(support);
      const usable = session == null || session === 'ready';
      const state = gone(row) ? 'a1_' + row.status : !on ? 'a1_off_note' : usable ? 'a1_on_note' : 'a1_needs_new_session';
      const say = (key, cls) => `<div class="cong-duoi${cls ? ' ' + cls : ''}">${te(key)}</div>`;
      const more = info(say('auto_desc', 'rsa-desc') + say('t0_where') + say('auto_full', 'rsa-note')
        + say(state, 'rsa-note')
        + (handIn ? say(handIn) : '')
        + (on ? say('verify_note', 'rsa-verify rsa-note') : ''));
      let html = `<div class="cong-dau"><span class="cong-tde">${te('a1_title')}${more.btn}</span>`
        + `<span class="cong-trthai">${esc(stateText(row))}</span></div>${more.body}`;
      if (on && !usable) {
        html += `<button type="button" class="kgian-nut cong-moi-phien">${te('a1_open_new')}</button>`;
      }
      if (row.status === 'missing') {
        const choice = (same, key) => `<button type="button" class="kgian-nut rsa-confirm" data-same="${same}">${te(key)}</button>`;
        html += `<div class="cong-lam">${choice(1, 'a1_confirm_same')}${choice(0, 'a1_confirm_new')}</div>`;
      }
      if (support.goal === false) html += `<div class="rsa-warn">${te('a1_engine_no_goal')}</div>`;
      if (panel.note) html += `<div class="rs-note" role="status">${esc(panel.note)}</div>`;
      if (goals.length) {
        html += `<div class="cong-goals-tde">${te('a1_goals_title')}</div>`
          + goals.map((goal) => cards.viewHtml(goal, '', { open: opened.has(goal.goal_id), panel: true })).join('');
      }
      return html;
    }

    async function newSession() {
      try {
        await panel.onNewSession(panel.slug);
      } catch (_) {
        panel.note = t('failed');
      }
      await refresh();
    }

    async function confirmOne(same) {
      const row = panel.row;
      if (!row || (!same && !(env.confirm || win.confirm.bind(win))(t('a1_confirm_new_q')))) return;
      const result = await send('/resonance/agents/confirm', { agent_key: row.agent_key, same });
      if (panel.row !== row && panel.slug !== row.slug) return;
      panel.note = result.error;
      await refresh();
    }

    // ---------------------------------------------------------------- the block on the Settings page

    const block = { turn: 0, goals: [], picks: {}, note: '', drawing: false, pressed: '' };
    const blockBox = () => doc.getElementById('resonanceTroly2');

    async function refreshSettings() {
      if (!blockBox()) return;
      const turn = block.turn += 1;
      const answer = await api('/resonance/agents');
      if (turn !== block.turn) return;
      if (!works(answer)) {
        paintBlock(`<div class="rs-note">${te('unavailable')}</div>`);
        return;
      }
      const loose = answer.body.unassigned;
      const waiting = Array.isArray(loose) ? loose.length : loose;
      block.goals = waiting ? list((await api('/resonance/goals?unassigned=1')).body.goals) : [];
      if (turn === block.turn) paintBlock(blockHtml(answer.body, block.goals));
    }

    // Draw again without losing the keyboard position; the focus we set ourselves is not a visit.
    function paintBlock(html) {
      const box = blockBox();
      if (!box) return;
      const held = doc.activeElement && box.contains(doc.activeElement) ? doc.activeElement : null;
      const all = () => Array.from(box.querySelectorAll('button, select'));
      const place = held ? all().indexOf(held) : -1;
      block.drawing = true;
      box.innerHTML = html;
      box.querySelectorAll('select').forEach((pick) => {
        const chosen = block.picks[pick.getAttribute('data-goal')];
        if (chosen) pick.value = chosen;
      });
      if (block.pressed) {                       // that button was locked while its request ran
        const again = all().find((item) => item.classList.contains('rsa-assign')
          && item.getAttribute('data-goal') === block.pressed);
        (again || all()[0] || box).focus();
        block.pressed = '';
      } else if (place >= 0 && all().length) all()[Math.min(place, all().length - 1)].focus();
      block.drawing = false;
    }

    function blockHtml(data, goals) {
      const rows = list(data.agents);
      const n = rows.filter(isOn).length;
      const explain = (key) => info(`<div class="tuychon-duoi">${te(key)}</div>`);
      const more = explain('a1_settings_desc');
      let html = rows.length ? `<div class="tuychon-duoi rsa-summary">${te('t0_settings_summary', { n })}`
        + `${more.btn}</div>${more.body}`
        + `<button type="button" class="kgian-nut rsa-goto-ws">${te('t0_settings_manage')}</button>`
        : `<div class="tuychon-duoi rsa-summary">${te('a1_settings_empty')}</div>`;
      if (block.note) html += `<div class="rs-note" role="status">${esc(block.note)}</div>`;
      rows.filter((row) => row.status === 'missing').forEach((row) => {
        html += `<div class="tuychon-duoi rsa-warn">${esc(shown(row))} ${te('a1_missing_short')}`
          + `${row.goals_open > 0 ? ' · ' + te('a1_goals_open', { n: row.goals_open }) : ''}</div>`;
      });
      list(data.orphans).forEach((item) => {
        html += `<div class="tuychon-duoi rsa-warn">${te('a1_orphan', { slug: item.slug, n: item.goals_open || 0 })}</div>`;
      });
      if (goals.length) {
        const why = explain('a1_unassigned_desc');
        const options = rows.filter((row) => row.status === 'active' && row.agent_key)
          .map((row) => `<option value="${esc(row.agent_key)}">${esc(shown(row))}</option>`).join('');
        html += `<div class="noi2-nhan2 cong-cho-tde">${te('a1_unassigned_title')}${why.btn}</div>${why.body}`
          + goals.map((goal) => `<div class="cong-cho"><span class="cong-cho-chu">`
            + `${esc(goal.understanding || goal.goal_id)}</span>`
            + `<select class="rsa-assign-pick" data-goal="${esc(goal.goal_id)}" aria-label="${te('a1_pick_agent')}">`
            + `<option value="">${te('a1_pick_agent')}</option>${options}</select>`
            + `<button type="button" class="kgian-nut rsa-assign" data-goal="${esc(goal.goal_id)}" `
            + `data-rev="${esc(goal.revision)}">${te('a1_assign')}</button></div>`).join('');
      }
      if (data.legacy_brain_switch) html += `<div class="tuychon-duoi cong-duoi">${te('a1_legacy_note')}</div>`;
      return html;
    }

    async function assign(pressed) {
      const id = pressed.getAttribute('data-goal');
      const key = block.picks[id];
      if (!key) return;
      pressed.disabled = true;
      block.pressed = id;
      const answer = await api(`/goals/${encodeURIComponent(id)}/assign`,
        { agent_key: key, expected_revision: Number(pressed.getAttribute('data-rev')) });
      block.note = trouble(answer);              // stays readable after the list is loaded again
      if (!block.note) delete block.picks[id];
      win.dispatchEvent(new win.CustomEvent(CHANGED));
    }

    // ---------------------------------------------------------------- events

    function onClick(event) {
      const pressed = event.target && event.target.closest && event.target.closest('button');
      if (!pressed || pressed.disabled) return undefined;
      const is = (name) => pressed.classList.contains(name);
      if (panel.box && panel.box.contains(pressed)) {
        if (is('cong-moi-phien') && panel.onNewSession) return newSession();
        if (is('rsa-confirm')) return confirmOne(pressed.getAttribute('data-same') === '1');
      }
      if (is('rsa-assign')) return assign(pressed);
      if (is('rsa-goto-ws')) {
        if (settings.openAgents) return settings.openAgents();
        win.dispatchEvent(new win.CustomEvent('naota:open-agents'));
      }
      return undefined;
    }

    // Entering the block with the mouse or the keyboard, not moving about inside it.
    function onEnter(event) {
      const box = event.target && event.target.closest && event.target.closest('#resonanceKhoi');
      if (!box || block.drawing || (event.relatedTarget && box.contains(event.relatedTarget))) return undefined;
      return refreshSettings();
    }

    if (doc && doc.addEventListener) {
      doc.addEventListener('click', onClick);
      doc.addEventListener('mouseover', onEnter);
      doc.addEventListener('focusin', onEnter);
      doc.addEventListener('change', (event) => {
        const pick = event.target;
        if (pick && pick.classList && pick.classList.contains('rsa-assign-pick')) {
          block.picks[pick.getAttribute('data-goal')] = pick.value;
        }
      });
      win.addEventListener(CHANGED, () => { refresh(); refreshSettings(); });
      win.addEventListener('naota:sessions-changed', () => {
        if (sessionNow() !== panel.asked) refresh();
      });
      if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', refreshSettings);
      else refreshSettings();
    }

    return { mount, refresh, configure: cards.configure, refreshSettings, rowToggleHtml, onConfirmText, offConfirmText, toggleAgent,
      missingByPack, packConfirmHtml, confirmPack, onClick, onEnter };
  }

  if (typeof module === 'object' && module.exports) module.exports = create;
  else root.NaotaResonanceAgent = create(root, root.NaotaResonance);
})(typeof window === 'undefined' ? globalThis : window);
