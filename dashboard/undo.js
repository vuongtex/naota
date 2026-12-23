/* Undo: the list of saved points in the plus menu, and the panel of one point.
   window.NaotaUndo.init({api, session}): api(url, options) works like fetch, session() gives the open chat. */
(function () {
  "use strict";
  var api = null, session = function () { return ""; };
  var panel = null;       // the open panel: {root, back, sid, id, busy}

  function t(key, vars) { return window.t(key, vars); }

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;      // never HTML: names and reasons are foreign text
    return node;
  }

  function button(cls, text, run) {
    var b = el("button", cls, text);
    b.type = "button";
    b.addEventListener("click", run);
    return b;
  }

  function when(seconds) {
    return new Date(seconds * 1000).toLocaleString();
  }

  /* The server's own sentence, or the given word when the network or anything else failed. */
  function ask(url, options, fallback) {
    return Promise.resolve().then(function () { return api(url, options); }).then(function (res) {
      return res.json().then(function (data) {
        if (res.ok && data && data.ok !== false) return data;
        throw { said: data && typeof data.error === "string" ? data.error : "" };
      });
    }).catch(function (e) {
      throw { said: (e && e.said) || t(fallback) };
    });
  }

  function base(sid) { return "/coding/session/" + encodeURIComponent(sid) + "/undo"; }

  /* Rows for the menu, and for a page that draws its own: [{label, hint, run}]. No chat or no answer looks like an empty list. */
  function list() {
    var sid = session();
    if (!sid) return Promise.resolve([]);
    return ask(base(sid), undefined, "undo.err_open").then(function (data) {
      return (data.moc || []).map(function (m) {
        return { label: t("coding.undo_item", { gio: when(m.luc) }), hint: m.ly_do || "", run: function () { open(m, sid); } };
      });
    }).catch(function () { return []; });
  }

  function close() {
    if (!panel) return;
    var old = panel;
    panel = null;         // answers that arrive later find another panel, or none, and are dropped
    document.removeEventListener("keydown", keys, true);
    old.root.remove();
    if (old.back && old.back.focus) old.back.focus();
  }

  function keys(e) {
    if (!panel) return;
    if (e.key === "Escape") {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === "Tab") {
      var all = Array.prototype.filter.call(panel.box.querySelectorAll("button, pre"), function (b) { return !b.disabled; });
      var at = all.indexOf(document.activeElement);
      if (at < 0 || (e.shiftKey ? at === 0 : at === all.length - 1)) {
        e.preventDefault();
        (e.shiftKey ? all[all.length - 1] : all[0]).focus();
      }
    }
  }

  /* Open the panel of one point ({id, luc}); it replaces the one that is open. */
  function open(mark, sid) {
    var back = panel ? panel.back : document.activeElement;
    if (panel) { panel.back = null; close(); }
    var me = panel = { id: mark.id, sid: sid || session(), back: back, busy: false };
    var root = me.root = el("div", "undo-veil"), box = me.box = el("div", "undo-box");
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-labelledby", "undo-title");
    box.tabIndex = -1;
    var title = el("strong", "undo-title", t("coding.undo_title", { gio: when(mark.luc) }));
    title.id = "undo-title";
    var x = button("undo-x", "", close), head = el("div", "undo-head");
    x.innerHTML = window.ic("x");
    x.setAttribute("aria-label", t("coding.undo_close"));
    head.append(title, x);
    me.body = el("div", "undo-body");
    me.body.setAttribute("aria-live", "polite");
    box.append(head, me.body);
    root.append(box);
    root.addEventListener("mousedown", function (e) { if (e.target === root) close(); });
    document.addEventListener("keydown", keys, true);
    document.body.append(root);
    box.focus();
    return load(me);
  }

  function address(me) { return base(me.sid) + "/" + encodeURIComponent(me.id); }

  /* While loading, when nothing differs and after a failure the panel holds one sentence, no more. */
  function load(me) {
    me.body.replaceChildren(el("div", "", t("coding.undo_loading")));
    return ask(address(me), undefined, "undo.err_open").then(function (data) {
      if (panel !== me) return;
      var files = data.file || [];
      if (!files.length) { me.body.replaceChildren(el("div", "", t("coding.undo_nothing"))); return; }
      var ul = el("ul", "undo-files");
      files.forEach(function (f) { ul.append(row(me, f)); });
      me.go = button("undo-btn undo-go", t("coding.undo_restore"), function () { goBack(me); });
      me.result = el("div", "undo-result");
      me.result.setAttribute("role", "status");
      me.body.replaceChildren(el("div", "undo-note", t("coding.undo_note")), ul, me.go, me.result);
    }).catch(function (e) {
      if (panel !== me) return;
      me.body.replaceChildren(el("div", "undo-error", e.said), button("undo-btn", t("undo.retry"), function () {
        me.box.focus();
        load(me);
      }));
    });
  }

  var KIND = { A: ["undo-add", "coding.undo_st_added"], M: ["", "coding.undo_st_modified"], D: ["undo-del", "coding.undo_st_deleted"] };

  function row(me, f) {
    var kind = KIND[f.trang_thai] || KIND.M, li = el("li"), line = el("div", "undo-line"), diff = null, failed = false;
    var see = button("undo-btn", t("coding.undo_diff"), function () {
      if (diff && !failed) {
        diff.remove();
        diff = null;
        see.setAttribute("aria-expanded", "false");
        return;
      }
      if (diff) diff.remove();        // it failed: this press tries again
      failed = false;
      var box = diff = el("pre", "undo-diff", t("coding.undo_loading"));
      box.tabIndex = 0;
      li.append(box);
      see.setAttribute("aria-expanded", "true");
      ask(address(me) + "?file=" + encodeURIComponent(f.file), undefined, "undo.err_diff").then(function (data) {
        box.textContent = data.diff || t("coding.undo_no_diff");
      }, function (e) {
        box.textContent = e.said;
        if (diff === box) failed = true;
      });
    });
    see.setAttribute("aria-expanded", "false");
    see.setAttribute("aria-label", t("coding.undo_diff") + ": " + f.file);
    line.append(el("span", "undo-kind " + kind[0], t(kind[1])), el("code", "undo-name", f.file), see);
    li.append(line);
    return li;
  }

  function goBack(me) {
    if (me.busy || panel !== me || me.go.disabled || !window.confirm(t("coding.undo_confirm"))) return;
    me.busy = me.go.disabled = true;
    me.result.replaceChildren(t("coding.undo_loading"));
    ask(address(me), { method: "POST", body: new FormData() }, "undo.err_back").then(function (data) {
      if (panel !== me) return;
      me.result.replaceChildren(el("div", "", t("coding.undo_done", { n: (data.da_tra || []).length })));
      var kept = data.giu_nguyen || [], ul = el("ul");
      if (kept.length) me.result.append(el("div", "", t("coding.undo_kept")), ul);
      kept.forEach(function (s) {
        var li = el("li"), code = el("code"), cut = s.lastIndexOf(" (");     // "name (reason)"
        if (cut > 0) code.append(el("span", "undo-path", s.slice(0, cut)));
        code.append(s.slice(Math.max(cut, 0)));
        li.append(code);
        ul.append(li);
      });
      me.box.focus({ preventScroll: true });
    }).catch(function (e) {
      me.busy = me.go.disabled = false;
      if (panel !== me) return;
      me.result.replaceChildren(el("div", "undo-error", e.said));
      me.go.focus();
    });
  }

  window.NaotaUndo = {
    init: function (options) {
      api = options.api;
      session = options.session;
      if (window.NaotaComposerMenu) {
        window.NaotaComposerMenu.register({ id: "undo", order: 25, icon: window.ic("undo-2"), label: "cp.undo", emptyKey: "coding.undo_empty", submenu: list });
      }
    },
    list: list, open: open, close: close
  };
})();
