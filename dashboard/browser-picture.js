/* Draws the newest picture of the page, and knows where on it a finger is. */
(function () {
  'use strict';

  const LARGEST = 4; // imposed: how far two fingers can enlarge
  const HEAD = 12; // imposed: bytes before the JPEG

  function decode(blob) {
    if (window.createImageBitmap) return window.createImageBitmap(blob);
    return new Promise((done, fail) => {
      const image = new Image(), url = URL.createObjectURL(blob);
      const end = (then) => () => { URL.revokeObjectURL(url); then(image); };
      image.onload = end(done);
      image.onerror = end(() => fail(new Error('bad picture')));
      image.src = url;
    });
  }

  /** on: { active(), seen(number), changed() }; holder is the frame, canvas lies in it. */
  function create(holder, canvas, on) {
    const pen = canvas.getContext('2d');
    let waiting = null, busy = false, over = false;
    let shown = null; // {tab, w, h} of what is on the canvas
    let zoom = 1, x = 0, y = 0;

    function receive(buffer) {
      if (!buffer || buffer.byteLength < HEAD) return;
      const head = new DataView(buffer);
      const item = { number: head.getUint32(0), tab: head.getUint32(4), w: head.getUint16(8), h: head.getUint16(10), jpeg: new Uint8Array(buffer, HEAD) };
      if (waiting) on.seen(waiting.number);
      waiting = item;
      if (!busy) next();
    }

    async function next() {
      while (waiting && !over) {
        const item = waiting;
        waiting = null;
        busy = true;
        const wanted = () => !over && item.tab === on.active() && item.w > 0 && item.h > 0;
        try {
          if (wanted()) {
            const image = await decode(new Blob([item.jpeg], { type: 'image/jpeg' }));
            if (wanted()) draw(image, item);
            if (image.close) image.close();
          }
        } catch (_) { /* a broken picture: the next one will do */ }
        busy = false;
        if (!over) on.seen(item.number);
      }
    }

    function draw(image, item) {
      if (canvas.width !== image.width) canvas.width = image.width;
      if (canvas.height !== image.height) canvas.height = image.height;
      pen.drawImage(image, 0, 0);
      const fresh = !shown || shown.tab !== item.tab;
      const moved = fresh || shown.w !== item.w || shown.h !== item.h;
      if (fresh) zoom = 1;
      shown = { tab: item.tab, w: item.w, h: item.h };
      if (moved) layout();
    }

    /** Never larger than life, inside the frame, centred across, at the top. */
    const fit = () => Math.min(1, holder.clientWidth / shown.w, holder.clientHeight / shown.h);

    function layout() {
      if (!shown) return;
      const scale = fit(), width = shown.w * scale, height = shown.h * scale;
      const spareX = holder.clientWidth - width * zoom, spareY = holder.clientHeight - height * zoom;
      x = spareX >= 0 ? spareX / 2 : Math.min(0, Math.max(spareX, x));
      y = spareY >= 0 ? 0 : Math.min(0, Math.max(spareY, y));
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      canvas.style.transform = `translate(${x}px, ${y}px) scale(${zoom})`;
      on.changed();
    }

    const inFrame = (clientX, clientY) => {
      const box = holder.getBoundingClientRect();
      return [clientX - box.left, clientY - box.top];
    };

    return {
      receive,
      layout,
      showing: () => (shown ? shown.tab : 0),
      zoom: () => zoom,
      size: () => shown,
      /** Screen points per point of the web page. */
      scale: () => (shown ? fit() * zoom : 1),
      /** The point of the web page under a point of the screen, pulled onto the page. */
      at(clientX, clientY) {
        if (!shown || shown.tab !== on.active()) return { x: 0, y: 0, inside: false };
        const [left, top] = inFrame(clientX, clientY), scale = fit() * zoom;
        const px = (left - x) / scale, py = (top - y) / scale;
        const hold = (value, most) => Math.round(Math.min(most, Math.max(0, value)) * 100) / 100;
        return { x: hold(px, shown.w), y: hold(py, shown.h), inside: px >= 0 && py >= 0 && px <= shown.w && py <= shown.h };
      },
      /** Two fingers: remember what is between them, then keep it there. */
      grip(clientX, clientY) {
        const [left, top] = inFrame(clientX, clientY);
        return { x: (left - x) / zoom, y: (top - y) / zoom, zoom };
      },
      pinch(grip, clientX, clientY, times) {
        const [left, top] = inFrame(clientX, clientY);
        zoom = Math.min(LARGEST, Math.max(1, grip.zoom * times));
        x = left - grip.x * zoom;
        y = top - grip.y * zoom;
        layout();
      },
      /** Moves the enlarged picture; answers how much movement was left over. */
      pan(dx, dy) {
        const before = [x, y];
        if (zoom > 1) { x += dx; y += dy; layout(); }
        return zoom > 1 ? [dx - (x - before[0]), dy - (y - before[1])] : [dx, dy];
      },
      reset() { zoom = 1; x = 0; y = 0; layout(); },
      close() { over = true; waiting = null; },
    };
  }

  window.NaotaBrowserPicture = { create };
})();
