/* What a stored message really holds: a picture, a file, or words the customer typed.
   Loads on its own, before the rest of the inbox: the main chat uses it too. */
(function (root) {
  "use strict";

  const IMAGE_EXT = /\.(png|jpe?g|gif|webp|bmp|heic)$/i;
  const SAVED = /(?:đã tải về|downloaded to)\s*:\s*/iu;
  const IMAGE_LABEL = /^\[\s*(ảnh|hình|image|photo|picture)/iu;
  const isHttps = (link) => typeof link === "string" && /^https:\/\/[^\s]+$/i.test(link.trim());

  const baseName = (path) => String(path || "").split(/[\\/]/).pop().trim();
  const isImageName = (name) => IMAGE_EXT.test(String(name || "").trim());

  function imageNameOf(link) {
    const [path, query = ""] = String(link || "").split("#")[0].split("?");
    const p = /(?:^|&)p=([^&]*)/.exec(query);
    const name = baseName(p ? decode(p[1].replace(/\+/g, " ")) : path);
    return p ? name : decode(name);
  }

  function decode(s) {
    try { return decodeURIComponent(s); } catch (_) { return s; }
  }

  // Cuts every "[... saved to: path]" out of a text. File names may hold brackets of
  // their own, so the end is found by depth; an unclosed one (cut preview) runs to the end.
  function split(text) {
    const src = String(text || "");
    const saved = [];
    let rest = "";
    for (let i = 0; i < src.length;) {
      if (src[i] !== "[") { rest += src[i++]; continue; }
      let depth = 0, end = i;
      for (; end < src.length; end++) {
        if (src[end] === "[") depth++;
        else if (src[end] === "]" && !--depth) break;
      }
      const inside = src.slice(i + 1, end);
      const hit = SAVED.exec(inside);
      // Another "[" before the words means the marker starts further in.
      if (!hit || inside.slice(0, hit.index).includes("[")) { rest += src[i++]; continue; }
      saved.push({ path: inside.slice(hit.index + hit[0].length).trim(), image: IMAGE_LABEL.test(src.slice(i)) });
      i = end + 1;
    }
    return { saved, rest: rest.trim() };
  }

  function isBareImageLink(text) {
    const m = /^https?:\/\/([^\s/?#]+)([^\s?#]*)\S*$/i.exec(text);
    return !!m && (isImageName(m[2]) || /(^|\.)zdn\.vn$/i.test(m[1]));
  }

  const isLabel = (text) => /^\[[^\[\]]*\]$/.test(text);

  function captionOf(text) {
    const { rest } = split(text);
    return isBareImageLink(rest) || isLabel(rest) ? "" : rest;
  }

  function size(bytes) {
    const n = Number(bytes);
    if (bytes == null || bytes === "" || !(n >= 0)) return "";
    if (n < 1024) return n + " B";
    if (n < 1024 * 1024) return Math.round(n / 1024) + " KB";
    return (n / 1024 / 1024).toFixed(1) + " MB";
  }

  const fileOf = (href, name, size) => ({ href, ten: name, coDung: size });

  function analyse(msg, chatId) {
    const m = msg || {};
    const meta = m.metadata || {};
    const text = String(m.text || "");
    const { saved, rest } = split(text);
    const wantsImage = m.message_type === "image";
    const served = (p) => `/conversations/${encodeURIComponent(chatId ?? m.conversation_id ?? "")}/media?p=${encodeURIComponent(p)}`;
    const onServer = (p, name, bytes, image) => image
      ? { image: served(p), name }
      : { name, file: fileOf(served(p) + "&dl=1", name, size(bytes)) };

    let found = null;
    const sent = meta.sent_file, att = meta.attachment;
    if (sent && sent.p) {
      const name = sent.name || baseName(sent.p);
      found = onServer(sent.p, name, sent.size, isImageName(name) || isImageName(sent.p));
    } else if (wantsImage && isHttps(meta.image_url)) {
      found = { image: meta.image_url.trim() };
    } else if (wantsImage && isHttps(rest)) {
      found = { image: rest };
    } else if (att && isHttps(att.url)) {
      const name = att.name || imageNameOf(att.url);
      found = wantsImage || isImageName(name)
        ? { image: att.url.trim(), name }
        : { name, file: fileOf(att.url.trim(), name, size(att.size)) };
    } else if (saved.length && saved[0].path && !/^[a-z][a-z0-9+.-]+:\/\//i.test(saved[0].path)) {
      const p = saved[0].path;
      found = onServer(p, baseName(p), null, wantsImage || isImageName(p));
    } else if (saved.length && isHttps(saved[0].path)) {
      const link = saved[0].path, name = imageNameOf(link);
      found = wantsImage || isImageName(name) ? { image: link } : { name, file: fileOf(link, name, "") };
    }

    // Words with nothing attached stay as typed, even "[ok]"; only a caption is cleaned.
    let words = !found && (m.message_type || "text") === "text" ? rest : captionOf(text);
    if (found && (words === found.name || words === found.image)) words = "";
    return { anh: (found && found.image) || "", file: (found && found.file) || null, chu: words };
  }

  function summary(text, t) {
    const word = t("ht.anh");
    const { saved, rest } = split(text);
    if (saved.length) {
      const { path, image } = saved[0];
      const name = image || isImageName(path) ? word : baseName(path);
      const typed = captionOf(rest);
      return typed && typed !== name ? `${name}: ${typed}` : name;
    }
    if (isBareImageLink(rest) || (isLabel(rest) && IMAGE_LABEL.test(rest))) return word;
    return String(text || "");
  }

  root.NaotaHtMedia = { tenAnh: imageNameOf, tomTat: summary, phanTich: analyse, chuThich: captionOf };
})(typeof window === "undefined" ? globalThis : window);
