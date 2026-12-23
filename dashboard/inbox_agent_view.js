// HTML of the assistant face: header, assistant picker, messages, cards, composer. Pure drawing.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc, safeUrl, same } = kit;

  const COUNT_MAX = 30; // the server reads at most this many messages of the chat
  const STAGES = { read: 'ib.aiw_read', think: 'ib.aiw_think', tool: 'ib.aiw_tool', write: 'ib.aiw_write' };
  const STEER = {
    sent: 'ib.ag_steer_sent', live: 'ib.ag_steer_live', after: 'ib.ag_steer_after', read: 'ib.ag_steer_read',
    turn: 'ib.ag_steer_turn', dropped: 'ib.ag_steer_dropped', failed: 'ib.ag_steer_failed',
  };

  function plain(s) {
    return String(s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  }

  // Used only when the app hands in no filter of its own.
  function filterList(items, q) {
    const w = plain(q).trim();
    if (!w) return items;
    const byName = items.filter((x) => plain(x.name).includes(w));
    return byName.concat(items.filter((x) => !byName.includes(x) && plain(x.desc).includes(w)));
  }

  const secondsOf = (run) => Math.max(0, Math.floor((Date.now() - run.since) / 1000));
  const cardId = (m, i) => m.uid + '-' + i;

  function createView(k, ports) {
    const { t, T, ic, btn } = k;
    const convOf = (talk) => (ports.conv ? ports.conv(talk.id) : null);

    function drawnFace(place, who, size) {
      if (!ports.face) return '';
      return k.cached(`face|${place}|${who.slug}|${who.avatar}|${size}`, () => ports.face({ slug: who.slug, avatar: who.avatar, size, pose: 'idle' }) || '');
    }

    function face(place, agent, size) {
      const cls = 'trolyc-anhdd2' + (size === 24 ? ' sm' : '');
      const html = agent ? drawnFace(place, agent, size) : '';
      if (html) return `<span class="${cls} is-face">${html}</span>`;
      const icon = agent && agent.bot_icon;
      const known = icon && icon !== 'bot' && (!ports.hasIcon || ports.hasIcon(icon));
      return `<span class="${cls}">${(known && ic(icon)) || ic('sparkles')}</span>`;
    }

    function count(talk) {
      const c = convOf(talk);
      const n = ports.messageCount ? ports.messageCount(talk.id) : (c && ((c.messages && c.messages.length) || c.message_count));
      return Math.min(Number(n) || 0, COUNT_MAX);
    }

    function header(talk, choosing) {
      const a = talk.agent;
      const name = a ? a.name : t(talk.loaded ? 'ib.ag_tab' : 'common.loading');
      const hint = k.info('agent', t('ib.ag_info'));
      let sub = '';
      if (a) {
        sub = a.picked ? `<small class="ag-sub-picked">${T('ib.ag_sub_picked', { own: a.bot_partner_name })}</small>`
          : `<small>${T('ib.ag_sub', { bot: a.bot_name || t('ht.bot') })}</small>`;
      }
      return face('head', a, 38) + `<span class="trolyc-tt"><b title="${esc(name)}">${esc(name)}</b>${sub}</span>` + hint.button
        + (a ? btn('s-btn-ghost trolyc-swap', {
          icon: 'arrow-right-left', text: t('ib.ag_swap'), span: true, label: t('ib.ag_swap_aria'), attrs: `aria-expanded="${choosing}"`,
        }) : '')
        + (a && talk.session ? btn('s-btn-ghost trolyc-ws', { icon: 'external-link', text: t('ib.ag_open_ws') }) : '')
        + hint.panel
        + (a ? `<div class="trolyc-canh2">${ic('circle-check')} <span>${T('ib.ag_ctx', { n: count(talk) })}</span></div>` : '');
    }

    // ---- assistant picker ----
    function pickRow(item) {
      const f = item.back ? `<span class="bot-nl-cong2">${ic('undo-2')}</span>` : (() => {
        const html = drawnFace('pick', { slug: item.value, avatar: item.avatar }, 36);
        return html ? `<span class="trolyc-chon-mat2">${html}</span>` : `<span class="bot-nl-av">${esc([...item.name][0] || '')}</span>`;
      })();
      return `<div role="listitem" data-key="pick-${esc(item.value)}"><button type="button" class="bot-nl-hit ag-pick-hit${item.back ? ' trolyc-chon-lui' : ''}" data-slug="${esc(item.value)}">`
        + `${f}<span class="bot-nl-ai"><span class="bot-nl-ten">${esc(item.name)}</span><small>${esc(item.desc)}</small></span></button></div>`;
    }

    function pickItems(talk, ch) {
      const a = talk.agent;
      const q = ch.q.trim();
      const back = a.picked && !q;
      const list = (ch.list || []).filter((x) => !same(x.slug, a.slug) && !(back && same(x.slug, a.bot_partner)))
        .map((x) => ({ value: x.slug, name: x.name || x.slug, desc: x.role || '', avatar: x.avatar }));
      const hits = q ? (ports.filterList || filterList)(list, q) : list;
      return back ? [{ value: '', back: true, name: t('ib.ag_pick_back'), desc: a.bot_partner_name || '' }, ...hits] : hits;
    }

    function chooser(talk, ch) {
      const a = talk.agent;
      if (!ch.open || !a) return '';
      const items = pickItems(talk, ch);
      let rows = items.map(pickRow).join('');
      const say = (words) => `<div class="bot-nl-trong">${esc(words)}</div>`;
      if (ch.err) rows += say(ch.err);
      else if (!ch.list) rows += say(t('common.loading'));
      else if (!items.length) rows = say(ch.q.trim() ? t('cb2.ag_none_q', { q: ch.q.trim() }) : t('ib.ag_pick_none'));
      return `<div class="bot-nl-tim3"><div class="bot-nl-thanh">${ic('search')}<input type="text" class="cb-nl-q ag-pick-q" autocomplete="off" placeholder="${T('cb2.ag_find_ph')}" aria-label="${T('cb2.ag_find_ph')}" value="${esc(ch.q)}">`
        + btn('bot-nl-dong ag-pick-x', { icon: 'x', label: t('common.close') }) + '</div>'
        + `<div class="trolyc-chon-ghi">${T('ib.ag_pick_note', { own: a.bot_partner_name || a.name })}</div>`
        + `<div class="bot-nl-kq trolyc-chon-kq" role="list">${rows}</div></div>`;
    }

    // ---- messages ----
    const clock = (ts) => `<time>${esc(k.time(ts))}</time>`;
    const drawn = new WeakMap(); // formatting eighty answers on every redraw would be felt
    const lines = (s) => esc(s).replace(/\n/g, '<br>');

    function rich(p) {
      if (!drawn.has(p)) drawn.set(p, ports.markdown ? ports.markdown(String(p.text || '')) : lines(p.text));
      return drawn.get(p);
    }

    function sentFile(f) {
      const link = f.kind === 'image' ? safeUrl(f.url) : '';
      return link ? `<a class="trolyc-mimg" href="${esc(link)}" target="_blank" rel="noopener" title="${esc(f.name)}"><img src="${esc(link)}" alt="${esc(f.name)}" loading="lazy"></a>`
        : `<span class="trolyc-mfile" title="${esc(f.name)}">${ic('paperclip')} <span>${esc(f.name)}</span></span>`;
    }

    function mine(m) {
      const note = m.steer && STEER[m.steer];
      return `<div class="trolyc-m me${note ? ' is-steer' : ''}" data-key="m${m.uid}">`
        + (m.files.length ? `<div class="trolyc-mfiles">${m.files.map(sentFile).join('')}</div>` : '')
        + (m.text ? `<div class="trolyc-bub">${lines(m.text)}</div>` : '') + clock(m.ts)
        + (note ? `<div class="trolyc-steer-ghi">${T(note, m.steer === 'failed' ? { err: m.err } : undefined)}</div>` : '') + '</div>';
    }

    const cardText = (talk, id, p) => (talk.edits.has(id) ? talk.edits.get(id) : String(p.text || ''));

    function replyCard(talk, m, p, i, open) {
      const id = cardId(m, i);
      const head = `<div class="trolyc-the3-dauh">${ic('reply')} ${T('ib.ag_reply_h')}</div>`;
      if (p.state === 'sent') {
        return `<div class="trolyc-the3 trolyc-dap sent" data-key="c${id}">${head}<p class="trolyc-q">${lines(p.sent_text || p.text)}</p>`
          + `<div class="trolyc-sent">${ic('circle-check')} ${T(open ? 'ib.ag_sent_pub' : 'ib.ag_sent')}${p.sent_at ? ' · ' + esc(k.time(p.sent_at)) : ''}</div></div>`;
      }
      const busy = talk.sending === id;
      const words = cardText(talk, id, p);
      return `<div class="trolyc-the3 trolyc-dap" data-key="c${id}" data-card="${id}">${head}`
        + `<textarea class="trolyc-q trolyc-sua" rows="1" aria-label="${T('ib.ag_edit')}"${busy ? ' disabled' : ''}>\n${esc(words)}</textarea><div class="trolyc-lam">`
        + btn('s-btn trolyc-sendc', {
          icon: 'send', busy, span: true, text: t(busy ? 'ib.ag_sending' : (open ? 'ib.ag_send_pub' : 'ib.ag_send')),
          off: !!talk.sending || !p.key || !words.trim(),
        }) + btn('s-btn-ghost ag-copy', { icon: 'copy', span: true, text: t('ib.ag_copy'), off: busy }) + '</div></div>';
    }

    function ruleCard(talk, m, p, i) {
      const id = cardId(m, i);
      const busy = talk.rules.has(id);
      const undo = btn('trolyc-lk ag-undo', { text: t('ib.ag_undo'), off: busy });
      let foot;
      if (p.state === 'saved') {
        foot = `<div class="trolyc-daluu">${ic('circle-check')} ${p.where === 'one' ? T('ib.ag_saved_one') : T('ib.ag_saved_all', { name: talk.agent ? talk.agent.name : '' })} ${undo}</div>`;
      } else if (p.state === 'dropped') foot = `<div class="trolyc-daluu off">${T('ib.ag_dropped')} ${undo}</div>`;
      else {
        const where = talk.scopes.get(id) || 'all';
        const row = (v, b, small) => `<label><input type="radio" name="agScope${id}" value="${v}"${where === v ? ' checked' : ''}${busy ? ' disabled' : ''}>`
          + `<span><b>${T(b)}</b><small>${T(small)}</small></span></label>`;
        foot = `<fieldset class="trolyc-scope"><legend>${T('ib.ag_scope')}</legend>${row('all', 'ib.ag_all', 'ib.ag_all_d')}${row('one', 'ib.ag_one', 'ib.ag_one_d')}</fieldset>`
          + '<div class="trolyc-lam">' + btn('s-btn trolyc-luu', { icon: 'check', busy, text: t('ib.ag_save'), off: busy || !p.key })
          + btn('s-btn-ghost ag-drop', { text: t('ib.ag_drop'), off: busy || !p.key }) + '</div>';
      }
      return `<div class="trolyc-the3 trolyc-rule" data-key="c${id}" data-card="${id}"><div class="trolyc-the3-dauh">${ic('lightbulb')} ${T('ib.ag_rule_h')}</div>`
        + `<p class="trolyc-q">${lines(p.text)}</p>${foot}</div>`;
    }

    const byline = (talk, place, time) => `<div class="trolyc-ai">${face(place, talk.agent, 24)}<b>${esc(talk.agent ? talk.agent.name : t('ib.ag_tab'))}</b>${time}</div>`;

    function theirs(talk, m, open) {
      return `<div class="trolyc-m ag" data-key="m${m.uid}">${byline(talk, 'm' + m.uid, clock(m.ts))}<div class="trolyc-than">`
        + m.parts.map((p, i) => (p.type === 'reply' ? replyCard(talk, m, p, i, open)
          : p.type === 'rule' ? ruleCard(talk, m, p, i) : `<div class="ag-text">${rich(p)}</div>`)).join('') + '</div></div>';
    }

    function working(talk) {
      const { run } = talk;
      return `<div class="trolyc-m ag ag-work" data-key="work">${byline(talk, 'work', '')}<div class="trolyc-than trolyc-working">`
        + `<span class="trolyc-chams" aria-hidden="true"><i></i><i></i><i></i></span><span class="ag-stage">${T(STAGES[run.stage] || STAGES.read)}</span>`
        + `<small aria-hidden="true">${T('ib.aiw_secs', { n: secondsOf(run) })}</small></div></div>`;
    }

    const botName = (talk) => { const c = convOf(talk); return (c && c.bot_name) || t('ht.bot'); };

    function messages(talk) {
      const error = (err) => `<div class="trolyc-loi" data-key="err" role="alert">${ic('triangle-alert')} ${T('ib.ag_err', { err })}</div>`;
      if (!talk.loaded) return talk.loadErr ? error(talk.loadErr) : '';
      if (!talk.agent) {
        return `<div class="trolyc-trong">${talk.reason === 'no_bot' ? T('ib.ag_no_bot') : T('ib.ag_no_agent', { bot: botName(talk) })}</div>`;
      }
      const open = k.isPublic(convOf(talk));
      const out = talk.messages.map((m) => (m.role === 'user' ? mine(m) : theirs(talk, m, open))).join('')
        + (talk.stopped ? `<div class="trolyc-stopped" data-key="stopped">${ic('square')} ${T('ib.ag_stopped')}</div>` : '')
        + (talk.run ? working(talk) : '') + (talk.err ? error(talk.err) : '');
      return out || `<div class="trolyc-trong">${ic('messages-square')} ${T('ib.ag_empty')}</div>`;
    }

    // ---- composer ----
    const chips = (off) => [1, 2, 3, 4].map((n) => btn('ag-qc', { text: t('ib.ag_q' + n), attrs: `data-q="${n}"`, off })).join('');

    function waiting(f, i) {
      const err = f.state === 'err';
      const src = f.preview || safeUrl(f.url);
      const pic = !err && f.kind === 'image' && src ? `<img src="${esc(src)}" alt="">`
        : `<span class="ib-file-ico">${ic(err ? 'triangle-alert' : 'paperclip')}</span><span class="ib-file-n">${esc(f.name)}</span>`;
      return `<span class="hthu-tep${err ? ' is-err' : ''}" data-key="f${f.uid}" title="${esc(err ? f.err : f.name)}">${pic}`
        + (f.state === 'up' ? `<span class="trolyc-tep-ban">${k.spin()}</span>` : '')
        + btn('ib-file-x', { icon: 'x', label: t('ht.file_remove'), attrs: `data-i="${i}"` }) + '</span>';
    }

    // One button, two jobs: while the assistant works it stops, unless there is something to add.
    function mainButton(talk, off) {
      const { run } = talk;
      const full = !!(talk.draft.trim() || talk.files.length);
      if (run && run.stopping) return { icon: 'square', cls: ' is-stop', label: t('ib.ag_stopping'), off: true, stop: true };
      if (run && !full) return { icon: 'square', cls: ' is-stop', label: t('ib.ag_stop'), off, stop: true };
      return { icon: 'send', cls: '', label: t(run ? 'ib.ag_steer_send' : 'ht.gui'), off };
    }

    function composer(talk, off, dictating, modes) {
      const b = mainButton(talk, off);
      const lock = off ? ' disabled' : '';
      return `<div class="hthu-cbox"><div class="ib-files trolyc-files"${talk.files.length ? '' : ' hidden'}>${talk.files.map(waiting).join('')}</div>`
        + `<div class="hthu-cin"><textarea rows="1" data-key="box-${esc(talk.id)}" placeholder="${T('ib.ag_ph')}" aria-label="${T('ib.ag_ph')}"${lock}>\n${esc(talk.draft)}</textarea>`
        + btn('s-btn-ghost hthu-mic ag-mic' + (dictating ? ' is-rec' : ''), { icon: dictating ? 'square' : 'mic', label: t('ib.mic'), off, attrs: `aria-pressed="${!!dictating}"` })
        + btn('s-btn-ghost hthu-cong2 ag-plus', { icon: 'plus', label: t('ht.file_add'), off })
        + `<input type="file" multiple class="ag-plus-in" hidden tabindex="-1"${lock}>`
        + btn('s-btn hthoai-gui hthu-hinh-nut trolyc-gui' + b.cls, { icon: b.icon, label: b.label, off: b.off }) + '</div></div>' + modes;
    }

    return { header, chooser, pickItems, messages, chips, composer, mainButton, cardText, secondsOf };
  }

  const api = { createView, filterList };
  root.InboxAgentView = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
