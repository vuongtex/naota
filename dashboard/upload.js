// Sends one file to POST /upload and follows it until the outcome is known.
// Usage: naotaUpload.send({ file, name, brain, onUpdate }) -> Promise of one outcome (never rejects).
(function (root) {
  'use strict';

  const STALL_MS = 30000; // no byte moved while sending
  const SILENCE_MS = 90000; // everything sent, server says nothing
  const GRACE_MS = 1000; // after a phone wakes, let queued network events beat an overdue timer
  const PAUSES_MS = [2000, 4000]; // one pause per resend

  // "silent" is absent on purpose: the server may already hold the file.
  const RESENDABLE = ['stalled', 'offline'];

  function sendOnce(item, tell, done) {
    let xhr = null;
    let timer = null;
    let over = false;
    let allSent = false;
    let lastSent = 0;
    let answer = null;

    function finish(outcome) {
      if (over) return;
      over = true; // before abort(), which fires events synchronously
      clearTimeout(timer);
      if (xhr) xhr.abort();
      done(outcome);
    }

    function fail(failure, reason) {
      finish({ answered: false, failure, reason: reason || '' });
    }

    function watch(ms, onExpire) {
      clearTimeout(timer);
      timer = setTimeout(() => {
        timer = setTimeout(onExpire, GRACE_MS);
      }, ms);
    }

    function markAllSent() {
      if (over || answer || allSent) return;
      allSent = true;
      watch(SILENCE_MS, () => fail('silent'));
      tell({ phase: 'saving' });
    }

    function onProgress(event) {
      if (over || answer || allSent) return;
      const known = event.lengthComputable && event.total > 0;
      // "different", not "greater": a redirected request starts counting again.
      if (known && event.loaded === lastSent) return;
      watch(STALL_MS, () => fail('stalled'));
      if (!known) return;
      lastSent = event.loaded;
      tell({ phase: 'sending', sent: event.loaded, total: event.total });
      // Some browsers hold back the upload "load" event until the server answers.
      if (event.loaded >= event.total) markAllSent();
    }

    // Once a status exists the server has answered, even if the connection dies during the body.
    function capture() {
      if (over || xhr.readyState < 2 || !xhr.status) return;
      answer = { answered: true, status: xhr.status, body: xhr.responseText };
      watch(SILENCE_MS, close);
    }

    function close() {
      capture();
      if (answer) finish(answer);
      else fail('offline');
    }

    try {
      const form = new FormData();
      form.append('file', item.file, item.name || item.file.name);
      form.append('brain', item.brain == null ? '' : item.brain);
      xhr = new XMLHttpRequest();
      xhr.upload.onprogress = onProgress;
      xhr.upload.onload = markAllSent;
      xhr.onreadystatechange = capture;
      xhr.onload = close;
      xhr.onerror = close;
      xhr.onabort = close;
      xhr.open('POST', '/upload');
      watch(STALL_MS, () => fail('stalled'));
      xhr.send(form);
    } catch (error) {
      fail('browser', String((error && error.message) || error));
    }
  }

  function send({ file, name, brain, onUpdate }) {
    const item = { file, name, brain };

    function tell(update) {
      try {
        if (onUpdate) onUpdate(update);
      } catch (error) {
        console.error('upload: onUpdate failed', error); // a drawing bug must not stop the upload
      }
    }

    return new Promise((resolve) => {
      function run(attempt) {
        sendOnce(item, (update) => tell({ ...update, attempt }), (outcome) => {
          const canResend = !outcome.answered && RESENDABLE.includes(outcome.failure);
          if (!canResend || attempt > PAUSES_MS.length) {
            resolve(outcome);
            return;
          }
          setTimeout(() => run(attempt + 1), PAUSES_MS[attempt - 1]);
          tell({ phase: 'retrying', attempt: attempt + 1, failure: outcome.failure });
        });
      }
      run(1);
    });
  }

  root.naotaUpload = { send };
})(window);
