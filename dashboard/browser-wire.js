/* The line to the browser on the server: opens, and opens again by itself. */
(function () {
  'use strict';

  const FIRST_WAIT = 500, LONGEST_WAIT = 8000; // the longest is imposed
  const OPEN_LIMIT = 20000; // a phone that changed network can hang in "connecting" for minutes

  /** on: { address(), opened(), message(data), picture(buffer), status(name) }
      status is connecting, open, lost, denied or taken. */
  function open(on) {
    let socket = null, timer = 0, limit = 0, tries = 0, over = false, taken = false;

    function connect() {
      clearTimeout(timer);
      timer = 0;
      let mine;
      try { mine = new WebSocket(on.address()); } catch (_) { again(); return; }
      socket = mine;
      mine.binaryType = 'arraybuffer';
      limit = setTimeout(() => { if (socket === mine) mine.close(); }, OPEN_LIMIT);
      mine.onopen = () => {
        if (socket !== mine) return;
        clearTimeout(limit);
        on.status('open');
        on.opened();
      };
      mine.onmessage = ({ data }) => {
        if (socket !== mine) return;
        tries = 0;
        if (typeof data !== 'string') { on.picture(data); return; }
        let message = null;
        try { message = JSON.parse(data); } catch (_) { return; }
        if (!message || typeof message !== 'object') return;
        if (message.type === 'taken') taken = true; else on.message(message);
      };
      mine.onclose = ({ code }) => {
        if (socket !== mine) return;
        clearTimeout(limit);
        socket = null;
        if (code === 1008) on.status('denied');
        else if (taken) on.status('taken');
        else again();
      };
    }

    function again() {
      if (over) return;
      on.status('lost');
      timer = setTimeout(connect, Math.min(LONGEST_WAIT, FIRST_WAIT * 2 ** tries));
      tries += 1;
    }

    connect();
    return {
      send(message) {
        if (!socket || socket.readyState !== 1) return false;
        socket.send(JSON.stringify(message));
        return true;
      },
      /** The owner is back, or the network is: do not wait for the timer. */
      hurry() { if (timer) { tries = 0; connect(); } },
      retry() { if (!socket && !timer && !over) { taken = false; tries = 0; on.status('connecting'); connect(); } },
      close() {
        over = true;
        clearTimeout(timer);
        clearTimeout(limit);
        const last = socket;
        socket = null;
        if (last) { last.onopen = last.onmessage = last.onclose = null; last.close(); }
      },
    };
  }

  window.NaotaBrowserWire = { open };
})();
