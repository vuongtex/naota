// The goal card in the chat: window.NaotaResonance = {tach, ve, viewHtml, stateKey, configure, tools}.
//
// A chat message only carries a hidden mark with a goal id. The card always shows the live goal, and a
// click sends exactly what that card shows (its revision, its artifact, its question), read from the
// card's own HTML. In Node, require() gives create(env) so the same code runs without a browser.
(function (root) {
  'use strict';

  const P = 'resonance.';
  const words = (text) => new Set(text.split(' '));
  const CLOSED = words('succeeded cancelled failed');
  const STATES = words('human_confirmation fit_rejected guard guard_unknown budget discovery_done healthy '
    + 'scheduled feature_off engine_blocked unassigned agent_off agent_missing agent_retired agent_changed '
    + 'agent_unknown stalled source_drift handoff scope_pending scope_denied grant_revoked grant_missing '
    + 'path_rejected publish_settling prepare_error review_pending review_changes review_retry '
    + 'review_rounds review_unknown review_input review_engine budget_maker budget_reviewer reviewer_off '
    + 'reviewer_missing reviewer_retired');
  const WAKES = words('created revised assigned feedback user_schedule user_retry retry_not_met error_retry '
    + 'recovery handoff_wait handoff_done resumed agent_enabled agent_recheck agent_changed guard_recheck '
    + 'guard_observe review deadline drift_recheck method_trial method_followup scope_granted review_due '
    + 'review_retry review_changes review_done review_recheck team_detached prepare_recheck');
  const LEARN = {
    trial_pending: 'a3_learn_pending', trialing: 'a3_learn_trialing', active: 'a3_learn_active',
    rejected: 'a3_learn_kept', unknown: 'a3_learn_kept', skipped: 'a3_learn_skipped',
    dismissed: 'a3_learn_dismissed', revoked: 'a3_learn_revoked',
  };
  const SKIPS = words('budget no_holdout untestable new_feedback');
  const CONFIRM = {
    cancel: 'cancel_confirm', drop: 'drop_confirm', revoke_grant: 'revoke_confirm',
    team_detach: 'a5_detach_confirm',
  };
  const FEEDBACK = {
    fit_ok: 'goal_fit_confirmed', fit_no: 'goal_fit_rejected',
    out_ok: 'outcome_accepted', out_no: 'outcome_rejected',
  };
  const COMMAND = {
    pause: 'pause', resume: 'resume', reopen: 'resume', cancel: 'cancel', drop: 'drop_directive',
    approve_scope: 'approve_scope', deny_scope: 'deny_scope', revoke_grant: 'revoke_grant',
    revert_method: 'revert_method', team_detach: 'team_detach',
  };
  const HINT = {
    fit_no: 'fit_no_hint', out_no: 'out_no_hint', out_ok: 'out_ok_hint', revoke_grant: 'a4_revoked',
    team_detach: 'a5_detached',
  };
  const PUBLISHED = {
    '': 'a4_approved', none: 'a4_approved', succeeded: 'a4_approved_draft', same: 'a4_approved_draft',
    conflict: 'a4_approved_draft_conflict',
  };

  function create(env) {
    const win = env.window || env;
    const doc = env.document || win.document;
    const settings = { brain: env.brain || (() => ''), openAgents: env.openAgents || null };

    // ---------------------------------------------------------------- small tools

    const esc = (value) => String(value == null ? '' : value).replace(/[&<>"']/g,
      (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));
    const word = (key, vars) => (env.t || win.t)(key, vars);
    const t = (key, vars) => word(P + key, vars);
    const te = (key, vars) => esc(t(key, vars));
    const list = (value) => (Array.isArray(value) ? value : []);

    function time(at) {
      if (at == null || at === '') return '';
      if (env.time) return env.time(at);
      const when = new Date(typeof at === 'number' ? at * 1000 : at);
      return isNaN(when) ? '' : when.toLocaleString();       // the viewer's own format and zone
    }

    function clickKey() {
      if (win.crypto && win.crypto.randomUUID) return win.crypto.randomUUID();
      return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2);
    }

    // {status, body}; status 0 when there is no connection. Never throws, never shows a raw error.
    async function api(path, body) {
      const url = path + (path.includes('?') ? '&' : '?') + 'brain=' + encodeURIComponent(settings.brain());
      const options = body === undefined ? undefined : {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
      };
      let answer;
      try {
        answer = await (env.fetch || win.fetch.bind(win))(url, options);
      } catch (_) {
        return { status: 0, body: {} };
      }
      const data = await Promise.resolve().then(() => answer.json()).catch(() => null);
      return { status: answer.status, body: data && typeof data === 'object' ? data : {} };
    }

    const works = (answer) => answer.status >= 200 && answer.status < 300;

    // What went wrong, in words for the owner, or '' when it went well.
    function trouble(answer) {
      if (works(answer)) return answer.body.ok === false ? answer.body.reason || answer.body.error || t('failed') : '';
      return answer.body.error || t('failed');
    }

    // ---------------------------------------------------------------- marks in a message

    const WHOLE = /<!--\s*NAOTA_RESONANCE:((?:(?!<!--|-->)[\s\S])*)-->/g;
    const BROKEN = /<!--\s*NAOTA_RESONANCE:(?:(?!<!--)[^\n])*/g;

    function tach(text) {
      const source = String(text == null ? '' : text);
      const cards = [];
      let clean = source.replace(WHOLE, (_, raw) => {
        try {
          const mark = JSON.parse(raw);
          if (typeof mark.goal_id === 'string' && mark.goal_id) {
            cards.push({ goal_id: mark.goal_id, revision: mark.revision || 0, report: mark.report || '' });
          }
        } catch (_) { /* a broken mark is only taken out of the text */ }
        return '';
      }).replace(BROKEN, '');
      if (clean !== source) clean = clean.trimEnd();
      return { clean, cards };
    }

    // ---------------------------------------------------------------- what the state means

    const reasonOf = (goal) => (goal.block_reason === 'engine_build' ? 'engine_blocked' : goal.block_reason || '');
    const active = (goal) => !CLOSED.has(goal.status);

    function stateKey(goal) {
      if (!active(goal)) return P + 'st_' + goal.status;
      if (goal.paused) return P + 'st_paused';
      if (STATES.has(reasonOf(goal))) return P + 'st_' + reasonOf(goal);
      return P + ({ running: 'st_running', blocked: 'st_blocked' }[goal.run_state] || 'st_working');
    }

    const lost = (goal) => (goal.observe || {}).state === 'lost';

    function inTrouble(goal) {
      const reason = reasonOf(goal);
      return active(goal) && Boolean(goal.paused || goal.run_state === 'blocked' || lost(goal)
        || (reason && !['healthy', 'scheduled', 'discovery_done'].includes(reason)));
    }

    const toApprove = (goal, item) => active(goal) && item.evaluator === 'human_confirmation'
      && item.verdict === 'unknown' && Boolean(goal.artifact_ref);
    const question = (goal) => {
      const scope = goal.scope || {};
      return scope.status === 'pending' && scope.request ? scope.request : null;
    };

    // Something only the owner can answer keeps the card open.
    const mustOpen = (goal) => active(goal) && Boolean(goal.fit !== 'confirmed' || goal.source_drift
      || question(goal) || list(goal.criteria).some((item) => toApprove(goal, item)));

    function wakeText(code) {
      const known = /^(action|trial)_recovery$/.test(code) ? 'recovery' : code;
      return t('wake.' + (WAKES.has(known) ? known : 'review'));
    }

    // ---------------------------------------------------------------- HTML of the card

    function button(act, key, data, cls) {
      const more = Object.entries(data || {}).filter(([, value]) => value != null && value !== '')
        .map(([name, value]) => ` data-${name}="${esc(value)}"`).join('');
      return `<button type="button" class="rs-act${cls ? ' ' + cls : ''}" data-act="${act}"${more}>`
        + `${te(key)}</button>`;
    }

    const toggle = (open) => `<button type="button" class="rs-tog" aria-expanded="${open}">`
      + `${te(open ? 'btn_collapse' : 'btn_expand')}</button>`;
    const label = (key) => `<div class="rs-label">${te(key)}</div>`;
    const line = (cls, html) => `<div class="${cls}">${html}</div>`;
    const pathHtml = (path) => `<code class="rs-path">${esc(path)}</code>`;
    const HOLE = '\u0001';                       // stands for the path until the sentence is cleaned
    const withPath = (key, path, vars) => te(key, { path: HOLE, ...vars }).split(HOLE).join(pathHtml(path));

    function headHtml(goal, folded) {
      const cls = `rs-state rs-${esc(goal.status)}${folded && inTrouble(goal) ? ' rs-state-warn' : ''}`;
      const fit = folded && active(goal) && goal.fit === 'confirmed'
        ? ` <span class="rs-fit-ok">${te('fit_confirmed')}</span>` : '';
      return `<div class="rs-head"><span class="rs-title">${te('card_title')}</span>`
        + `<span class="${cls}">${esc(word(stateKey(goal)))}</span>${fit}</div>`;
    }

    const understood = (goal, cls) => line('rs-understanding' + (cls || ''),
      goal.understanding ? esc(goal.understanding) : te('no_understanding'));

    function criterionHtml(goal, item) {
      const verdict = ['met', 'not_met'].includes(item.verdict) ? item.verdict : 'unknown';
      const why = verdict !== 'met' && item.reason ? ` <span class="rs-reason">(${esc(item.reason)})</span>` : '';
      const data = { crit: item.id };
      const buttons = toApprove(goal, item) ? ` <span class="rs-btns">${button('out_ok', 'btn_out_ok', data)}`
        + `${button('out_no', 'btn_out_no', data)}</span>` : '';
      return `<li class="rs-crit rs-v-${verdict}"><span class="rs-v">${te('v_' + verdict)}</span> `
        + `${esc(item.description)}${why}${buttons}</li>`;
    }

    function directiveHtml(item) {
      const key = ['deadline', 'target', 'constraint', 'guard'].includes(item.field) ? item.field : 'constraint';
      return `<li class="rs-dir">${te('dir_' + key, { text: item.text || '' })} `
        + `${button('drop', 'btn_drop', { field: item.field, key: item.key }, 'rs-drop')}</li>`;
    }

    const wakesNext = (goal) => active(goal) && !goal.paused && goal.next_wake && goal.next_wake.at != null;
    const nextText = (goal) => te('next_wake', { at: time(goal.next_wake.at) });
    const nextHtml = (goal) => (wakesNext(goal)
      ? line('rs-line rs-muted', `${nextText(goal)} (${esc(wakeText(goal.next_wake.code))})`) : '');

    function observeHtml(goal) {
      if (!active(goal)) return '';              // nothing is watched any more, whatever was last sent
      const watch = goal.observe || {};
      if (watch.state === 'lost') return line('rs-warn', te('observe_lost'));
      return watch.state === 'on'
        ? line('rs-line rs-muted', te('observe_on', { at: time(watch.next_at) })) : '';
    }

    function scopeHtml(goal, preview) {
      const scope = goal.scope || {};
      if (!active(goal) || !scope.status || ['none', 'unknown'].includes(scope.status)) return '';
      const ask = question(goal);
      const path = (ask && ask.path) || scope.path || goal.deliverable || '';
      let html = '';
      let warn = true;
      if (scope.status === 'granted') {
        warn = false;
        html = withPath('a4_scope_granted', path, { budget: goal.budget_calls || 0 }) + ' ' + button('revoke_grant', 'btn_revoke_grant');
      } else if (ask) {
        const data = { path: ask.path, request: ask.request_id, draft: ask.submission_id, sha: ask.sha256 };
        html = withPath('a4_scope_ask', path);
        if (ask.submission_id) {
          const kb = ((ask.bytes || 0) / 1024).toLocaleString(undefined, { maximumFractionDigits: 1 });
          html += ' ' + te('a4_scope_draft', { kb });
        }
        html += ` <span class="rs-btns">${button('approve_scope', 'btn_approve_scope', data)}`
          + button('deny_scope', 'btn_deny_scope', data)
          + `${ask.submission_id ? button('preview', 'btn_preview', { draft: ask.submission_id }) : ''}</span>`;
        if (ask.submission_id && preview && preview.id === ask.submission_id) {
          html += `<pre class="rs-preview">${esc(preview.text)}</pre>`;
        }
      } else {
        html = withPath({ revoked: 'a4_scope_revoked', denied: 'a4_scope_denied' }[scope.status]
          || 'a4_scope_missing', path);
      }
      return line('rs-scope' + (warn ? ' rs-warn' : ''), html)
        + (scope.drafts_waiting ? line('rs-line rs-muted', te('a4_drafts_waiting', { n: scope.drafts_waiting })) : '')
        + (scope.draft_conflict ? line('rs-warn', te('a4_draft_conflict')) : '');
    }

    function teamHtml(goal) {
      const team = goal.team;
      if (!team) return '';
      if (team.legacy) return line('rs-line rs-team rs-muted', te('a5_legacy'));
      if (team.detached) {
        const machine = team.detached.by === 'host:review_removed';
        return line('rs-line rs-team' + (machine ? ' rs-review-removed' : ' rs-muted'),
          te(machine ? 'a5_removed_line' : 'a5_detached_line'));
      }
      const who = (agent) => (agent && agent.slug) || '';
      return line('rs-line rs-team', te('a5_team', { maker: who(team.maker), reviewer: who(team.reviewer) })
        + (active(goal) ? ' ' + button('team_detach', 'btn_team_detach') : ''));
    }

    function learnHtml(goal) {
      const learning = goal.learning || {};
      const key = Object.prototype.hasOwnProperty.call(LEARN, learning.status) && LEARN[learning.status];
      if (!key) return '';
      let html = te(key, { to: learning.to_label || learning.to || '' });
      if (learning.status === 'skipped') {
        html += ' ' + te('a3_skip_' + (SKIPS.has(learning.reason) ? learning.reason : 'other'));
      }
      if (active(goal) && learning.status === 'active') html += ' ' + button('revert_method', 'btn_revert_method');
      if (active(goal) && ['trial_pending', 'trialing'].includes(learning.status) && learning.lesson_id) {
        html += ' ' + button('lesson', 'btn_lesson_dismiss', { lesson: learning.lesson_id });
      }
      return line('rs-line rs-learn', html);
    }

    const budgetText = (goal) => te('budget', { used: goal.calls_used || 0, total: goal.budget_calls || 0 });

    // The one button that fixes what stands in the way, or ''.
    function fixButton(goal, cls) {
      if (!active(goal)) return '';
      if (goal.paused) return button('resume', 'btn_resume', null, cls);
      return goal.block_reason === 'guard' ? button('reopen', 'btn_reopen', null, cls) : '';
    }

    function actionsHtml(goal, byHand) {
      if (!active(goal)) return byHand ? line('rs-actions', toggle(true)) : '';
      const said = ['confirmed', 'rejected'].includes(goal.fit) ? `<span class="rs-fit">${te('fit_' + goal.fit)}</span>` : '';
      return line('rs-actions', said
        + (goal.fit === 'confirmed' ? '' : button('fit_ok', 'btn_fit_ok', null, 'rs-primary'))
        + button('fit_no', 'btn_fit_no')
        + (goal.paused ? '' : button('pause', 'btn_pause')) + fixButton(goal)
        + button('cancel', 'btn_cancel', null, 'rs-danger') + (byHand ? toggle(true) : ''));
    }

    function historyHtml(goal) {
      const actions = list(goal.timeline).map((item) => `<li>${esc(time(item.at))} `
        + `${te(item.kind === 'publish' ? 'kind_publish' : 'kind_work')}: ${esc(item.status)}`
        + `${item.error_code ? ` (${esc(item.error_code)})` : ''}</li>`).join('');
      const why = (item) => list(item.codes)[0] || (item.kind === 'observe' ? 'guard_observe' : 'review');
      const wakes = list(goal.wakes_recent).slice().reverse().map((item) => '<li>'
        + [esc(time(item.at)), esc(wakeText(why(item))), te(item.model_calls ? 'wake_model' : 'wake_no_model')]
          .join(' · ') + '</li>').join('');
      return `<details class="rs-details"><summary>${te('details', { rev: goal.revision })}</summary>`
        + (actions ? `<ul class="rs-timeline rs-list">${actions}</ul>` : '')
        + (wakes ? `${label('wakes_recent')}<ul class="rs-wakes rs-list">${wakes}</ul>` : '') + '</details>';
    }

    const noteHtml = (note) => (note ? `<div class="rs-note" role="status">${esc(note)}</div>` : '');

    function fullHtml(goal, view) {
      const drift = goal.source_drift;
      return headHtml(goal) + understood(goal) + label('criteria')
        + `<ul class="rs-list">${list(goal.criteria).map((item) => criterionHtml(goal, item)).join('')}</ul>`
        + (goal.deliverable ? line('rs-line', `<span class="rs-label">${te('deliverable')}</span> ${pathHtml(goal.deliverable)}`) : '')
        + (list(goal.assumptions).length ? label('assumptions')
          + `<ul class="rs-list">${goal.assumptions.map((text) => `<li>${esc(text)}</li>`).join('')}</ul>` : '')
        + (active(goal) && list(goal.directives).length ? label('directives')
          + `<ul class="rs-list">${goal.directives.map(directiveHtml).join('')}</ul>` : '')
        + nextHtml(goal)
        + (drift ? line('rs-warn', te('drift', { path: drift.path, at: time((goal.next_wake || {}).at) })) : '')
        + observeHtml(goal) + scopeHtml(goal, view.preview) + teamHtml(goal) + learnHtml(goal)
        + line('rs-line rs-muted', budgetText(goal)) + actionsHtml(goal, view.byHand) + historyHtml(goal) + noteHtml(view.note);
    }

    function smallHtml(goal, view) {
      const facts = [wakesNext(goal) ? nextText(goal) : '', goal.budget_calls ? budgetText(goal) : ''];
      return headHtml(goal, true) + understood(goal, ' rs-clamp')
        + (active(goal) && lost(goal) ? line('rs-warn', te('observe_lost')) : '')
        + line('rs-gon-foot', `<span class="rs-muted">${facts.filter(Boolean).join(' · ')}</span>`
          + fixButton(goal, 'rs-primary') + toggle(false))
        + noteHtml(view.note);
    }

    const oldHtml = (goal) => headHtml(goal) + line('rs-muted',
      `${goal.understanding ? esc(goal.understanding) : te('no_understanding')} · ${te('see_latest')}`);

    // view: open, old, panel, note, preview
    function innerHtml(goal, view) {
      if (view.old) return oldHtml(goal);
      const forced = mustOpen(goal);
      return forced || view.open ? fullHtml(goal, { ...view, byHand: !forced }) : smallHtml(goal, view);
    }

    const cardClass = (goal, view) => 'rs-card' + (view.panel ? ' rsa-card' : '')
      + (active(goal) ? '' : ' rs-done') + (view.old ? ' rs-old' : '');

    // The whole card. opts: open; panel (in the assistant's side panel).
    function viewHtml(goal, note, opts) {
      const view = { ...(opts || {}), note };
      goals.set(goal.goal_id, goal);
      return `<div class="${cardClass(goal, view)}" data-goal="${esc(goal.goal_id)}" `
        + `data-rev="${esc(goal.revision)}" data-art="${esc(goal.artifact_ref || '')}"`
        + `${view.open ? ' data-open="1"' : ''}>${innerHtml(goal, view)}</div>`;
    }

    // ---------------------------------------------------------------- live cards on the page

    const goals = new Map();        // goal id -> newest goal seen
    const loading = new Map();      // brain + goal id -> the request under way
    const newest = new Map();       // goal id -> number of the newest request; older answers are dropped
    const unsent = new Map();       // a click that never reached the server -> its key, for sending it again
    const views = new WeakMap();    // card element -> {chat, open, note, preview, busy}

    function viewOf(el) {
      if (!views.has(el)) {
        views.set(el, { chat: false, open: el.getAttribute('data-open') === '1',
          panel: el.classList.contains('rsa-card') });
      }
      return views.get(el);
    }

    const cardsOf = (id) => Array.from(doc.querySelectorAll('.rs-card'))
      .filter((el) => el.getAttribute('data-goal') === id);

    // The same button after the card was drawn again, so that the keyboard stays where it was.
    const nameOf = (el) => (el.classList.contains('rs-tog') ? 'toggle' : ['act', 'crit', 'field', 'key']
      .map((name) => el.getAttribute('data-' + name) || '').join('|'));

    function draw(el, goal, old) {
      const view = viewOf(el);
      const held = doc.activeElement && doc.activeElement !== el && el.contains(doc.activeElement)
        ? nameOf(doc.activeElement) : view.focus;
      view.focus = null;
      el.className = cardClass(goal, { ...view, old });
      el.setAttribute('data-rev', goal.revision);
      el.setAttribute('data-art', goal.artifact_ref || '');
      const wasOpen = el.querySelector('details') && el.querySelector('details').open;
      // A status region is read out when its text changes, not when it arrives filled.
      const note = view.note;
      el.innerHTML = innerHtml(goal, { ...view, old, note: note ? ' ' : '' });
      const region = note && el.querySelector('.rs-note');
      if (region) win.setTimeout(() => { region.textContent = note; }, 0);
      if (wasOpen && el.querySelector('details')) el.querySelector('details').open = true;
      if (view.busy) lock(el, true);
      if (held != null) {
        const buttons = Array.from(el.querySelectorAll('button'));
        const next = buttons.find((item) => nameOf(item) === held) || buttons[0];
        if (next) next.focus();
        else { el.setAttribute('tabindex', '-1'); el.focus(); }
      }
    }

    function drawAll(id) {
      const goal = goals.get(id);
      if (!goal || !doc) return;
      const all = cardsOf(id);
      const last = all.filter((el) => viewOf(el).chat).pop();
      all.forEach((el) => draw(el, goal, viewOf(el).chat && el !== last));
    }

    const lock = (el, on) => el.querySelectorAll('button').forEach((item) => { item.disabled = on; });

    function load(id, fresh) {
      const brain = settings.brain();
      const key = brain + '\n' + id;
      if (!fresh && loading.has(key)) return loading.get(key);
      const turn = (newest.get(id) || 0) + 1;
      newest.set(id, turn);
      const work = api('/goals/' + encodeURIComponent(id)).then((answer) => {
        if (loading.get(key) === work) loading.delete(key);
        if (settings.brain() !== brain || newest.get(id) !== turn) return;
        if (works(answer) && answer.body.goal) {
          goals.set(id, answer.body.goal);
          drawAll(id);
          return;
        }
        cardsOf(id).filter((el) => el.querySelector('.pg-loading')).forEach((el) => {
          el.innerHTML = `<div class="rs-note">${te('unavailable')}</div>`;
        });
      });
      loading.set(key, work);
      return work;
    }

    // Put the live card of one mark into a chat message. Again on the same message: nothing more.
    function ve(message, mark) {
      const host = message.querySelector('.bubble') || message;
      const there = Array.from(host.querySelectorAll('.rs-card'))
        .find((el) => el.getAttribute('data-goal') === mark.goal_id);
      if (there) return there;
      const el = doc.createElement('div');
      el.className = 'rs-card';
      el.setAttribute('data-goal', mark.goal_id);
      el.innerHTML = `<div class="rs-note pg-loading">${te('loading')}</div>`;
      views.set(el, { chat: true, open: false, panel: false });
      host.appendChild(el);
      load(mark.goal_id);
      return el;
    }

    // ---------------------------------------------------------------- clicks

    function requestOf(act, el, pressed) {
      const at = (name) => pressed.getAttribute('data-' + name) || undefined;
      const revision = Number(el.getAttribute('data-rev'));
      const path = '/goals/' + encodeURIComponent(el.getAttribute('data-goal'));
      if (FEEDBACK[act]) {
        const body = { kind: FEEDBACK[act], expected_revision: revision };
        if (at('crit')) Object.assign(body, { criterion_id: at('crit'), artifact_ref: el.getAttribute('data-art') });
        return { path: path + '/feedback', body };
      }
      if (act === 'lesson') {
        return { path: '/resonance/lessons/' + encodeURIComponent(at('lesson')) + '/decision',
          body: { action: 'dismiss' } };
      }
      const body = { command: COMMAND[act], expected_revision: revision };
      if (act === 'drop') Object.assign(body, { field: at('field'), key: at('key') || '' });
      if (act === 'approve_scope' || act === 'deny_scope') {
        Object.assign(body, { request_id: at('request'), path: at('path'), submission_id: at('draft'), sha256: at('sha') });
      }
      return { path: path + '/commands', body };
    }

    function noteFor(act, answer) {
      if (answer.status === 409) return t('changed');
      const wrong = trouble(answer);
      if (wrong) return wrong;
      if (act === 'approve_scope') return t(PUBLISHED[answer.body.publish || ''] || 'a4_approved_draft_pending');
      return HINT[act] ? t(HINT[act]) : '';
    }

    async function press(el, pressed) {
      const act = pressed.getAttribute('data-act');
      const id = el.getAttribute('data-goal');
      const view = viewOf(el);
      if (view.busy) return;
      if (act === 'preview') { await preview(el, pressed, view); return; }
      if (CONFIRM[act] && !(env.confirm || win.confirm.bind(win))(t(CONFIRM[act]))) return;
      const { path, body } = requestOf(act, el, pressed);
      const click = path + JSON.stringify(body);
      if (act !== 'lesson') body.idempotency_key = unsent.get(click) || clickKey();
      view.busy = true;
      view.focus = nameOf(pressed);
      lock(el, true);
      const brain = settings.brain();
      newest.set(id, (newest.get(id) || 0) + 1);         // an answer asked for before this click is old
      loading.delete(brain + '\n' + id);
      const answer = await api(path, body);
      if (answer.status === 0) unsent.set(click, body.idempotency_key);
      else unsent.delete(click);
      view.busy = false;
      if (settings.brain() !== brain) return;
      view.note = noteFor(act, answer);
      if (answer.body.goal) {
        goals.set(id, answer.body.goal);
        drawAll(id);
        return;
      }
      if (answer.status !== 0) await load(id, true);
      if (goals.has(id)) drawAll(id);
      else lock(el, false);
    }

    async function preview(el, pressed, view) {
      const id = el.getAttribute('data-goal');
      const draft = pressed.getAttribute('data-draft');
      if (view.preview && view.preview.id === draft) {
        view.preview = null;
      } else {
        const answer = await api('/goals/' + encodeURIComponent(id) + '/drafts/' + encodeURIComponent(draft));
        if (works(answer) && typeof answer.body.content === 'string') {
          view.preview = { id: draft, text: answer.body.content };
        } else view.note = trouble(answer) || t('failed');
      }
      drawAll(id);
    }

    function onClick(event) {
      const pressed = event.target && event.target.closest && event.target.closest('button');
      const el = pressed && pressed.closest('.rs-card');
      if (!el || pressed.disabled) return undefined;
      if (pressed.classList.contains('rs-tog')) {
        const view = viewOf(el);
        view.open = pressed.getAttribute('aria-expanded') !== 'true';
        view.focus = 'toggle';
        if (goals.has(el.getAttribute('data-goal'))) drawAll(el.getAttribute('data-goal'));
        return undefined;
      }
      return pressed.classList.contains('rs-act') ? press(el, pressed) : undefined;
    }

    if (doc && doc.addEventListener) doc.addEventListener('click', onClick);

    return {
      tach, ve, viewHtml, stateKey,
      // configure({brain: () => current brain, session: () => the open session's id,
      //   openAgents: () => show the assistants tab})
      configure: (given) => { Object.assign(settings, given); },
      tools: { esc, word, t, te, api, works, trouble, list, settings },
      onClick,
    };
  }

  if (typeof module === 'object' && module.exports) module.exports = create;
  else root.NaotaResonance = create(root);
})(typeof window === 'undefined' ? globalThis : window);
