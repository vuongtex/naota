// Model and thinking level of one side talk: two buttons under the box, each with its own pop-up.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc, same, convPath } = kit;

  const SEARCH_ID = 'agModelQ';
  const SETTLE_MS = 400;
  const LEVEL = 'high'; // what an unknown or empty level means

  // hooks: {paint(), root(), talk(), reload(talk)}
  function createModes(k, ports, hooks) {
    const { t, T, ic, btn } = k;
    const effort = ports.effort || null;
    let pop = ''; // '', 'model' or 'effort'
    let q = '';
    let open = new Set();
    let waited = new Set();
    let slider = null; // {box, made, sig}
    let providers = null;
    let asking = false;
    let late = null; // {talk, level, timer}

    async function loadProviders() {
      if (providers || asking) return;
      asking = true;
      try { providers = (await ports.api('/providers')).providers || []; hooks.paint(); } catch (_) { /* the id is shown, asked again next time */ }
      asking = false;
    }

    const providerName = (id) => {
      const p = (providers || []).find((x) => same(x.id, id));
      return String((p && p.label) || id).replace(/\s*\([^()]*\)\s*$/, '');
    };
    const fixed = (m) => (effort && effort.builtin && effort.builtin(m.model, m.provider)) || '';
    const levelOf = (m) => fixed(m) || (m.reasoning && effort && effort.name(m.reasoning) ? m.reasoning : LEVEL);

    // ---- saving: one request at a time, changes made meanwhile are merged, so the last one wins ----
    function overlay(m, c) {
      const out = { ...m };
      if (c.provider !== undefined) Object.assign(out, { provider: c.provider, model: c.model, own_model: true });
      if (c.reasoning !== undefined) Object.assign(out, { reasoning: c.reasoning, own_effort: true });
      if (c.follow === 'model') out.own_model = false;
      if (c.follow === 'effort') out.own_effort = false;
      return out;
    }

    function merge(want, c) {
      const w = want || { follow: new Set() };
      if (c.provider !== undefined) { w.provider = c.provider; w.model = c.model; w.follow.delete('model'); }
      if (c.reasoning !== undefined) { w.reasoning = c.reasoning; w.follow.delete('effort'); }
      if (c.follow) {
        w.follow.add(c.follow);
        for (const f of c.follow === 'model' ? ['provider', 'model'] : ['reasoning']) delete w[f];
      }
      return w;
    }

    function preview(talk, c) {
      if (!talk.modeBusy) talk.modeTruth = talk.mode;
      talk.modeBusy = true;
      talk.mode = overlay(talk.mode, c);
      hooks.paint();
    }

    function change(talk, c) {
      preview(talk, c);
      talk.modeWant = merge(talk.modeWant, c);
      if (!talk.modeSending) send(talk);
    }

    async function send(talk) {
      const who = talk.agent && talk.agent.slug;
      talk.modeSending = true;
      while (talk.modeWant) {
        const { follow, ...form } = talk.modeWant;
        talk.modeWant = null;
        if (follow.size) form.follow = [...follow].join(',');
        try { talk.modeTruth = (await k.post(convPath(talk.id, '/agent-chat/mode'), form)).mode || talk.modeTruth; } catch (e) {
          k.toast(t('ib.ag_mode_failed', { err: k.why(e) }));
        }
      }
      talk.modeSending = false;
      if (late && late.talk === talk) return; // a level is still being chosen, it will be sent next
      talk.modeBusy = false;
      talk.mode = talk.modeTruth;
      if (talk.agent && talk.agent.slug !== who) hooks.reload(talk);
      hooks.paint();
    }

    function flushLevel() {
      if (!late) return;
      const { talk, level, timer } = late;
      clearTimeout(timer);
      late = null;
      change(talk, { reasoning: level });
    }

    function slide(talk, level) {
      if (late) clearTimeout(late.timer);
      late = { talk, level, timer: setTimeout(flushLevel, SETTLE_MS) };
      preview(talk, { reasoning: level });
    }

    // ---- drawing ----
    function button(cls, icon, words, title, label, own, on) {
      return `<button type="button" class="trolyc-chedo ${cls}${own ? ' is-own' : ''}" title="${esc(title)}" aria-label="${esc(label + ': ' + words)}"`
        + ` aria-haspopup="${cls === 'ag-mmodel' ? 'listbox' : 'dialog'}" aria-expanded="${on}">${ic(icon)}<span class="trolyc-chedo-chu">${esc(words)}</span>${ic('chevron-down', 'trolyc-chedo-c')}</button>`;
    }

    function modelPop(talk, m) {
      const r = ports.modelList({ provider: m.provider, model: m.model, open: [...open], query: q, searchId: SEARCH_ID, connectedOnly: true });
      for (const p of r.pending || []) {
        if (waited.has(p)) continue;
        waited.add(p);
        p.then(hooks.paint, hooks.paint);
      }
      return (m.own_model ? btn('mauchon-follow', { icon: 'rotate-cw', text: t('ib.ag_mode_follow', { name: talk.agent.name }), attrs: 'data-follow="model"' }) : '') + r.html;
    }

    function html(talk, inCall) {
      const m = talk.mode;
      const show = !!(m && m.provider);
      let out = '';
      if (show && ports.modelList) {
        const full = providerName(m.provider) + (m.model ? ' · ' + m.model : '');
        const words = (m.model && (ports.shortModel ? ports.shortModel(m.model) : m.model)) || providerName(m.provider);
        out += button('ag-mmodel', 'cpu', words, t(m.own_model ? 'ib.ag_mode_model_own' : 'ib.ag_mode_model_agent', { name: full }), t('ib.ag_mode_model'), m.own_model, pop === 'model');
      }
      if (show && effort) {
        const words = effort.name(levelOf(m)) || levelOf(m);
        out += button('ag-meff', 'brain', words, t(m.own_effort ? 'ib.ag_mode_eff_own' : 'ib.ag_mode_eff_agent'), t('ib.ag_mode_eff'), m.own_effort, pop === 'effort');
      }
      if (ports.voice) {
        out += `<button type="button" class="trolyc-chedo trolyc-goi" title="${T('ib.ag_call_title')}"${inCall ? ' hidden' : ''}>${ic('phone')}<span class="trolyc-chedo-chu">${T('ib.ag_call')}</span></button>`;
      }
      out += `<div class="mauchon-noi ag-mpop" role="listbox" aria-label="${T('ib.ag_mode_model')}"${pop === 'model' && show ? '' : ' hidden'}>${pop === 'model' && show ? modelPop(talk, m) : ''}</div>`
        + `<div class="suc-noi ag-epop" role="dialog" aria-label="${T('ib.ag_mode_eff')}"${pop === 'effort' && show ? '' : ' hidden'}>`;
      if (pop === 'effort' && show) {
        out += '<div data-key="slider" data-own="1"></div>' + (m.own_effort && !fixed(m)
          ? btn('mauchon-follow trolyc-eff-lui', { icon: 'rotate-cw', text: t('ib.ag_mode_follow_eff'), attrs: 'data-follow="effort"' }) : '');
      }
      return out + '</div>';
    }

    const find = (sel) => { const el = hooks.root(); return el && el.querySelector(sel); };

    const sigOf = (m) => `${m.provider}|${m.model}|${levelOf(m)}`;

    function dropSlider() {
      if (slider && slider.made && slider.made.destroy) slider.made.destroy();
      slider = null;
    }

    // The slider belongs to the app: put in after drawing, again when the model changed under it.
    function mounted(talk) {
      const box = pop === 'effort' ? find('.ag-epop [data-key="slider"]') : null;
      const m = talk.mode;
      const sig = m ? sigOf(m) : '';
      if (slider && slider.box === box && slider.sig === sig) return;
      dropSlider();
      if (!box || !m) return;
      box.textContent = '';
      slider = { box, sig, made: effort.mount(box, { level: levelOf(m), provider: m.provider, model: m.model, onChange: (v) => { slider.sig = sigOf({ ...talk.mode, reasoning: v }); slide(talk, v); } }) };
    }

    function show(name, talk) {
      if (pop && pop !== name) close(false);
      pop = name;
      q = '';
      waited = new Set();
      open = new Set([talk.mode.provider]);
      hooks.paint();
      if (name === 'model') { const box = find('#' + SEARCH_ID); if (box && !(ports.touch && ports.touch())) box.focus(); } else if (slider && slider.made && slider.made.focus) slider.made.focus();
    }

    function close(back) {
      if (!pop) return;
      const was = pop;
      flushLevel();
      dropSlider();
      pop = '';
      hooks.paint();
      const b = back && find(was === 'model' ? '.ag-mmodel' : '.ag-meff');
      if (b) b.focus();
    }

    function escape() {
      if (!pop) return false;
      close(true);
      return true;
    }

    return {
      html, mounted, loadProviders, close, escape,
      click(e, talk) {
        const hit = (sel) => e.target.closest(sel);
        const b = hit('.ag-mmodel') || hit('.ag-meff');
        if (b) {
          const name = b.classList.contains('ag-mmodel') ? 'model' : 'effort';
          if (pop === name) close(true); else show(name, talk);
          return true;
        }
        const follow = hit('.mauchon-follow');
        if (follow) {
          const what = follow.getAttribute('data-follow');
          if (what === 'effort' && late) { clearTimeout(late.timer); late = null; }
          change(talk, { follow: what });
          close(true);
          return true;
        }
        if (!hit('.ag-mpop')) return !!hit('.ag-epop');
        const item = hit('.mauchon-muc');
        const group = hit('.mauchon-prov');
        if (hit('[data-goto]')) { close(false); ports.openModels(); } else if (item) {
          change(talk, { provider: item.getAttribute('data-prov'), model: item.getAttribute('data-model') });
          close(true);
        } else if (group) {
          const id = group.getAttribute('data-prov');
          if (!open.delete(id)) open.add(id);
          hooks.paint();
        }
        return true;
      },
      input(el) {
        if (el.id !== SEARCH_ID) return false;
        q = el.value;
        hooks.paint();
        return true;
      },
      key(e) {
        if (!pop || e.key !== 'Escape' || kit.isComposing(e)) return false;
        e.preventDefault();
        e.stopPropagation();
        return escape();
      },
      pressed(target) {
        if (pop && !(target.closest && target.closest('.ag-mpop, .ag-epop, .ag-mmodel, .ag-meff'))) close(false);
      },
    };
  }

  const api = { createModes };
  root.InboxAgentModes = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
