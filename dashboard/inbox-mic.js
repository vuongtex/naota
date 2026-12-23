/* Speaking instead of typing. One session, tied to the box it was started in; never sends by itself. */
(function (root) {
  "use strict";
  const I = root.NaotaInbox = root.NaotaInbox || {};
  const { h, at, ic, t } = I, T = I.thread;
  const X = I.mic = {};
  const CONTEXT = 6;
  /* {key, ear, state: "listening"|"converting", heard, send} */
  let s = null;

  const box = () => T.column() && T.column().querySelector(".hthu-cin textarea");
  const shows = (key) => !!T.current() && I.reply.boxKey() === key && box();
  X.busy = (key) => !!s && s.key === key;

  X.buttonHtml = (key, locked) => {
    const state = X.busy(key) ? s.state : "idle";
    const [word, face] = state === "idle" ? ["ib.mic", ic("mic")]
      : state === "listening" ? ["ib.mic_stop", ic("square")] : ["ib.mic_busy", I.spin()];
    return h`<button type="button" class="s-btn-ghost hthu-mic${state !== "idle" && " is-rec"}" aria-pressed="${state === "listening" ? "true" : "false"}"${at("disabled", locked || state === "converting")}${I.tip(t(word))}>${face}</button>`;
  };

  const joined = (mine) => I.ports.dictation.join(I.reply.textOf(mine.key), mine.heard);

  function end(mine) {
    if (s !== mine) return;
    s = null;
    if (mine.heard) I.reply.setText(mine.key, joined(mine));
    T.draw();
    const ta = shows(mine.key);
    if (!ta) return;
    if (!I.ports.enter.touch()) I.reply.focusEnd();
    ta.scrollTop = ta.scrollHeight;
    if (mine.send) I.reply.send();
  }

  function start() {
    const key = I.reply.boxKey(), id = T.current(), ports = I.ports;
    I.reply.note(id, "");
    if (!ports.dictation) { I.reply.note(id, t("dict.unsupported"), true); return; }
    const mine = s = { key, ear: null, state: "listening", heard: "", send: false };
    const fail = (code, word) => {
      if (s !== mine) return;
      mine.send = false;
      end(mine);
      const ios = ports.isIos() ? "_ios" : "";
      const words = { denied: "dict.denied" + ios, service: "dict.service" + ios, unsupported: "dict.unsupported", nothing: word || "dict.nothing" };
      I.reply.note(id, t(words[code] || "dict.failed"), true);
    };
    const said = (T.record() ? T.record().msgs : []).filter((m) => m.text).slice(-CONTEXT);
    try {
      mine.ear = ports.dictation.create({
        context: said.map((m) => ({ from: m.sender_type, text: root.NaotaHtMedia.chuThich(m.text) })),
        onText(text, done) {
          if (s !== mine) return;
          mine.heard = text;
          const ta = shows(key);
          if (!ta || (ports.enter.touch() && !done)) return;
          ta.value = joined(mine);
          I.reply.grow(ta);
          ta.scrollTop = ta.scrollHeight;
        },
        onState(state) {
          if (s !== mine) return;
          if (state === "idle") { end(mine); return; }
          mine.state = state;
          T.draw();
        },
        onError: fail,
      });
      T.draw();
      if (ports.enter.touch() && box()) box().blur();         // puts the phone's keyboard away
      Promise.resolve(mine.ear.start()).catch(() => fail("failed"));
    } catch (_) { fail("failed"); }
  }

  X.toggle = () => {
    if (!s) start();
    else if (s.state === "listening") s.ear.stop();
  };
  /* While recording in this box, "send" means: stop, wait for the last words, then send. */
  X.finishThenSend = () => {
    if (!T.current() || !X.busy(I.reply.boxKey())) return false;
    const first = !s.send;
    s.send = true;
    if (first && s.state === "listening") s.ear.stop();
    return true;
  };
  X.cancel = () => {
    if (!s) return;
    const mine = s, ta = shows(mine.key);
    s = null;
    if (mine.ear) mine.ear.cancel();
    if (ta) { ta.value = I.reply.textOf(mine.key); I.reply.grow(ta); }
    T.draw();
  };
  /* Enter while recording, pressed on the page, in the box or on the mic button. */
  X.onKey = (e) => {
    if (!s || !I.ports.enter.sends(e)) return false;
    const on = e.target;
    if (on !== document.body && on !== box() && !(on.closest && on.closest(".hthu-mic"))) return false;
    e.preventDefault();
    return X.finishThenSend();
  };
})(typeof window === "undefined" ? globalThis : window);
