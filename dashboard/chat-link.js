/* The one live line to the server: opens, notices silent death, opens again.
   Knows nothing about chats; frames go to `onFrame`. */
(function (root, make) {
  const api = make();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatLink = api;
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  /* on: {frame(frame), up(first), down(), loggedOut(expired), late()}
     late: the line has been down long enough to tell the owner. */
  function createLink(env, on) {
    const { N, win } = env;
    let sock = null;
    let conn = 0; // number of the current socket; a frame of an older one is dropped
    let ready = false; // hello has arrived on this socket
    let ups = 0;
    let fails = 0;
    let lastHeard = 0;
    let openedAt = 0;
    let downAt = env.now();
    let retry = null;
    let watch = null;
    let dueAt = 0; // when `watch` rings
    let asked = false; // a ping is out and nothing has come back
    let doubt = false; // wanted a new line while nobody was looking
    let notice = null;
    let authAt = -Infinity;
    let out = false; // at the sign-in screen
    let drops = [];

    const url = () => `${win.location.protocol === 'https:' ? 'wss' : 'ws'}://${win.location.host}/ws`;
    const isOpen = () => Boolean(sock && sock.readyState === 1);

    function note(code, clean) {
      drops.push({ code: String(code), clean: Boolean(clean), open_s: openedAt ? Math.round((env.now() - openedAt) / 1000) : 0, at: Math.round(env.now() / 1000) });
      drops = drops.slice(-N.DROPS);
    }

    function open() {
      env.cancel(retry);
      retry = null;
      if (sock) return;
      conn += 1;
      const mine = conn;
      asked = false;
      doubt = false;
      openedAt = 0;
      let s;
      try { s = new win.WebSocket(url()); } catch (e) { env.report('ws', e); schedule(); return; }
      sock = s;
      s.onopen = () => { if (mine === conn) { openedAt = env.now(); lastHeard = env.now(); } };
      s.onmessage = (e) => { if (mine === conn) hear(e.data); };
      s.onclose = (e) => { if (mine === conn && sock === s) lost((e && e.code) || 1006, e && e.wasClean); };
      s.onerror = () => { /* onclose follows */ };
      arm(N.ANSWER, 'connect_timeout');
    }

    function hear(data) {
      lastHeard = env.now();
      asked = false;
      let frame;
      try { frame = JSON.parse(data); } catch (e) { return; }
      if (!frame || typeof frame !== 'object' || typeof frame.type !== 'string') return;
      if (frame.type === 'hello' && !ready) becomeReady();
      if (ready) arm(N.IDLE);
      if (frame.type === 'pong') return;
      try { on.frame(frame); } catch (e) { env.report(`frame ${frame.type}`, e); }
    }

    function becomeReady() {
      ready = true;
      ups += 1;
      fails = 0;
      out = false;
      env.cancel(notice);
      notice = null;
      if (drops.length) {
        const sent = drops;
        drops = [];
        env.http('/diag/ws-drops', { json: { ua: (win.navigator && win.navigator.userAgent) || '', down_s: Math.round((env.now() - downAt) / 1000), drops: sent } });
      }
      on.up(ups === 1);
    }

    // One timer: either "say something after this long" or "it is dead after this long".
    function arm(ms, code) {
      env.cancel(watch);
      const mine = conn;
      dueAt = env.now() + ms;
      watch = env.later(() => {
        // A hidden page may be half frozen: its silence proves nothing. check() asks on return.
        if (mine !== conn || (hidden() && code !== 'connect_timeout')) return;
        if (code) { drop(code); open(); } else ping();
      }, ms);
    }
    const hidden = () => env.doc.visibilityState === 'hidden';
    function ping() {
      asked = true;
      arm(N.ANSWER, 'ping'); // first: the answer re-arms it
      send({ action: 'ping' });
    }
    // The page is looked at again. A question still in time is not asked twice.
    function check() {
      if (ready && isOpen() && !(asked && env.now() < dueAt)) ping();
    }
    // Give this line up and open a fresh one at once.
    function renew(code) { if (sock) drop(code || 'ping'); env.cancel(retry); retry = null; open(); }

    function lost(code, clean) {
      if (sock) note(code, clean);
      sock = null;
      env.cancel(watch);
      const was = ready;
      ready = false;
      if (was) downAt = env.now();
      else fails += 1;
      startNotice();
      if (was) on.down();
      schedule();
      if (fails >= 2) checkAuth();
    }
    function startNotice() {
      if (!notice) notice = env.later(() => { if (!ready && !out) on.late(); }, N.NOTICE);
    }
    function schedule() {
      if (!retry) retry = env.later(() => { retry = null; open(); }, fails ? N.RETRY : N.RETRY_FIRST);
    }

    function drop(code) {
      const old = sock;
      lost(code, false);
      conn += 1; // whatever the old socket still delivers is ignored
      if (old) try { old.close(); } catch (e) { /* already gone */ }
    }

    // Refused because signed out looks exactly like no network, so ask, but rarely.
    async function checkAuth(now) {
      if (!now && env.now() - authAt < N.AUTH_GAP) return;
      authAt = env.now();
      const r = await env.http('/auth/status');
      if (!r.ok || !r.body.auth_required || r.body.authed || out) return;
      out = true;
      env.cancel(notice);
      notice = null;
      on.loggedOut(ups > 0);
    }

    function send(frame) {
      if (!isOpen()) return false;
      try { sock.send(JSON.stringify(frame)); return true; } catch (e) { return false; }
    }

    return {
      start() { downAt = env.now(); startNotice(); open(); },
      send, check, checkAuth, renew,
      // Too quiet for what is going on: a new line, but not behind a hidden page.
      suspect() { if (hidden()) doubt = true; else renew('ping'); },
      doubted: () => doubt,
      isOpen,
      ready: () => ready && isOpen(),
      signedOut: () => out,
      conn: () => conn,
      silentFor: () => env.now() - lastHeard,
      downSince: () => downAt,
    };
  }

  return { createLink };
});
