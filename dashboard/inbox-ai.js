/* The A.I. writing for the owner: one job at a time, its progress, and the draft it leaves. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, T = I.thread;
  const X = I.ai = {};
  const SLOW_S = 30, TICK_MS = 1000;
  const STAGES = ["read", "docs", "image", "think", "tool", "write", "send"];

  /* {id, key, mode: "draft"|"send", priv, order, stage, start} while the A.I. works */
  let job = null, ticker = 0;
  const edits = new Map();      // chat id -> {ts, text, learn}: the draft as the owner is changing it
  const acting = new Map();     // chat id -> "send"|"drop"
  X.job = () => job;

  /* Reads the answer of an A.I. call, streamed or not: {status, body, cut}. */
  X.readStream = async (res, onEvent) => {
    let done = null;
    const line = (s) => {
      if (!s.startsWith("data:")) return;
      let ev;
      try { ev = JSON.parse(s.slice(5)); } catch (_) { return; }
      if (!ev || typeof ev !== "object") return;
      if (ev.type === "done") done = { status: ev.status || res.status, body: ev.body || {}, cut: false };
      try { if (onEvent) onEvent(ev); } catch (_) { /* a listener's fault must not lose the answer */ }
    };
    let rest = "";
    const feed = (text) => {
      const lines = (rest + text).split(/\r?\n/);
      rest = lines.pop();
      lines.forEach(line);
    };
    try {
      if (!String(res.headers.get("content-type") || "").includes("text/event-stream")) {
        const text = await res.text();
        let body;
        try { body = JSON.parse(text); } catch (_) { /* told as a failure below */ }
        return { status: res.status, body: body || { ok: false }, cut: false };
      }
      if (res.body && res.body.getReader) {
        const reader = res.body.getReader(), decode = new TextDecoder();
        for (;;) {
          const { value, done: end } = await reader.read();
          if (end) break;
          feed(decode.decode(value, { stream: true }));
        }
        feed(decode.decode());
      } else feed(await res.text());
      line(rest.trim());
    } catch (err) {
      if (err && err.name === "AbortError") throw err;
    }
    return done || { status: res.status, body: {}, cut: true };
  };

  // ---- Running a job
  function tick() {
    if (!job || !T.column()) { clearInterval(ticker); ticker = 0; return; }
    if (T.current() === job.id) T.draw();
  }
  /* The page came back while a job was running: count its seconds again. */
  X.resume = () => { if (job && !ticker) ticker = setInterval(tick, TICK_MS); };

  /* what: {mode, order, fromBox}. Everything is tied to the box it started from. */
  async function run({ mode, order, fromBox }) {
    const R = I.reply, c = T.chat();
    if (job || !c) return;
    const priv = mode === "draft" && fromBox ? R.priv() : null;
    const mine = job = { id: String(c.id), key: R.boxKey(), mode, priv, order, stage: "read", start: Date.now() };
    R.note(mine.id, "");
    X.resume();
    T.draw();
    let out = null, err = null;
    try {
      const res = await I.request(`/conversations/${encodeURIComponent(mine.id)}/ai-reply`, {
        form: { mode, instruction: order || "", stream: 1, private_to: priv ? priv.ext : null },
      });
      out = await X.readStream(res, (ev) => {
        if (ev.type !== "stage") return;
        mine.stage = STAGES.includes(ev.stage) ? ev.stage : "think";
        if (T.current() === mine.id) T.draw();
      });
      if (out.cut) err = new Error(t("ib.aiw_lost"));
      else if (out.status >= 400 || I.refused(out.body)) err = I.fault(out.status, out.body);
    } catch (e) { err = e; }
    if (!I.isGone(mine.id)) {
      const body = (out && out.body) || {};
      if (err) finishBad(mine, err, body);
      else if (body.silent) R.note(mine.id, t("ib.ai_silent"));
      else await finishWell(mine, body, fromBox);
      I.page.acted(mine.id);
    }
    job = null;
    T.draw();
  }

  function finishBad(mine, err, body) {
    if (mine.mode === "send" && body.text) {       // written but not delivered: keep it for the owner
      I.reply.addText(mine.id, body.text);
      I.reply.note(mine.id, t("ht.act_send_failed", { err: err.message }), true);
    } else I.reply.note(mine.id, t("ht.act_fail", { err: err.message }), true);
  }
  async function finishWell(mine, body, fromBox) {
    const R = I.reply;
    if (mine.mode === "send") { I.toast(t(body.taught ? "ib.t_sent_taught" : "ib.t_sent")); return; }
    if (fromBox) R.takeSent(mine.key, mine.order || "");
    if (mine.priv) { R.addText(mine.key, body.text || "", true); return; }
    edits.delete(mine.id);
    if (T.current() !== mine.id) return;
    const had = (I.chat(mine.id) || {}).draft;
    await T.refresh();
    const c = I.chat(mine.id);
    // The answer carries the words too, in case reading the chat again did not work.
    if (c && body.text && c.draft === had) {
      I.mutate(mine.id, { draft: { text: body.text, instruction: mine.order || "", ts: "here" + Date.now() } });
    }
  }

  X.write = () => run({ mode: "draft", order: I.reply.text().trim() ? I.reply.text() : "", fromBox: true });
  X.answerNow = () => run({ mode: "send" });

  // ---- The draft
  X.draftOf = (c) => (c.draft && String(c.draft.text || "").trim() ? c.draft : null);
  const editOf = (c, d) => {
    const e = edits.get(String(c.id));
    return e && e.ts === d.ts ? e : { ts: d.ts, text: d.text, learn: true };
  };
  X.forget = (id) => edits.delete(id);
  const canLearn = (d, e) => !!d.instruction || e.text !== d.text;

  X.boxHtml = (c, key) => {
    if (job && job.mode === "draft" && job.key === key) return workingHtml();
    const d = !I.reply.priv() && X.draftOf(c);
    if (!d) return "";
    const e = editOf(c, d), doing = acting.get(String(c.id)), off = at("disabled", !!job || !!doing);
    const here = job && job.id === String(c.id);
    return h`<div class="hthu-nhap" data-key="draft-${d.ts}"><div class="hthu-nhap-dauh">${ic("sparkles")}<span${at("title", d.instruction || null)}>${t(d.instruction ? "ib.dr_cmd" : "ib.dr_ready")}</span></div><textarea class="hthu-nhap-chu" rows="3" aria-label="${t("ib.dr_ready")}"></textarea><div class="hthu-nhap-a"><label class="hthu-dr-learn" title="${t("ib.dr_learn_t")}"${at("hidden", !canLearn(d, e))}><input type="checkbox" class="ib-dr-learn-c"${at("checked", e.learn)}><span>${t("ib.dr_learn")}</span></label><button type="button" class="s-btn-ghost ib-dr-drop"${off}>${ic("x")}${t("ib.dr_drop")}</button><button type="button" class="s-btn-ghost ib-dr-redo"${off}>${here ? h`${I.spin()}${t("ib.ai_busy")}` : h`${ic("rotate-cw")}${t("ib.dr_redo")}`}</button><button type="button" class="s-btn ib-dr-send"${off}>${doing === "send" ? I.spin() : ic("send")}${t("ib.dr_send")}</button></div></div>`;
  };
  function workingHtml() {
    const n = Math.floor((Date.now() - job.start) / 1000);
    return h`<div class="hthu-nhap hthu-aiw" data-key="working"><div class="hthu-nhap-dauh"><span class="hthu-aiw-hinh">${ic("sparkles")}</span><span class="hthu-aiw-st" role="status" aria-live="polite">${t("ib.aiw_" + job.stage)}</span><span class="hthu-aiw-s">${t("ib.aiw_secs", { n })}</span></div>${
      job.order && h`<div class="hthu-aiw-o5">${t("ib.aiw_order", { lenh: job.order })}</div>`}<div class="hthu-aiw-lines" aria-hidden="true"><span></span><span></span><span></span></div><div class="hthu-aiw-cham2"${at("hidden", n < SLOW_S)}>${t("ib.aiw_slow")}</div></div>`;
  }

  X.fillBoxes = (col, c) => {
    const ta = col.querySelector(".hthu-nhap-chu"), d = ta && X.draftOf(c);
    if (!d || ta.__ready) return;
    ta.__ready = true;
    ta.value = editOf(c, d).text;
  };

  /* action: send or drop, on the draft of the open chat. */
  async function settle(action) {
    const c = T.chat(), d = c && X.draftOf(c), id = c && String(c.id);
    if (!d || job || acting.has(id)) return;
    const e = editOf(c, d);
    if (action === "send" && !e.text.trim()) return;
    acting.set(id, action);
    T.draw();
    let res = null, err = null;
    try {
      res = await I.convApi(id, "/draft", { form: action === "send"
        ? { action: "send", text: e.text, learn: canLearn(d, e) && e.learn ? 1 : 0 } : { action: "discard" } });
    } catch (x) { err = x; }
    acting.delete(id);
    if (I.isGone(id)) return;
    if (err) {
      I.reply.note(id, t("ht.act_fail", { err: err.message }), true);
      return;
    }
    edits.delete(id);
    const now = res.conversation || {};
    I.mutate(id, { ...now, draft: now.draft && now.draft.ts !== d.ts ? now.draft : null });
    I.reply.note(id, "");
    if (action === "drop") {
      I.toast(t("ib.t_dropped"));
      if (d.instruction) I.reply.giveBack(id, d.instruction);
    } else if (res.learned) I.toast(t("ib.t_learned"));
    I.page.acted(id);
  }

  X.onInput = (e) => {
    const c = T.chat(), d = c && X.draftOf(c);
    if (!d) return;
    const was = editOf(c, d), box = e.target;
    const now = box.classList.contains("hthu-nhap-chu") ? { ...was, text: box.value } : { ...was, learn: box.checked };
    edits.set(String(c.id), now);
    if (canLearn(d, was) !== canLearn(d, now)) T.draw();
  };
  X.onClick = (e) => {
    const hit = (cls) => e.target.closest(cls);
    if (hit(".ib-dr-send")) settle("send");
    else if (hit(".ib-dr-drop")) settle("drop");
    else if (hit(".ib-dr-redo")) run({ mode: "draft", order: X.draftOf(T.chat()).instruction || "" });
    else if (hit(".hthu-hoi")) X.write();
  };
})(typeof window === "undefined" ? globalThis : window);
