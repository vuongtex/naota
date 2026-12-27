/* Connects the parts beside a customer chat with the inbox and the app: the info panel (inbox_info.js), the talk with
 * the assistant (inbox_agent_chat.js) and the channel accounts (channel_accounts.js). No screen code lives here. */
(function (root) {
  'use strict';
  const I = root.NaotaInbox, panel = I.panel, page = I.page, wiring = I.wiring;
  const DOCS = 'https://github.com/vuongtex/naota/blob/main/docs/';

  // ---- shared by the three parts
  /* One call to the server. `form` and `multipart` are plain objects, `json` goes out as JSON. */
  async function call(path, o = {}) {
    const init = {};
    if (o.method) init.method = o.method;
    if (o.form || o.multipart) init.form = o.form || o.multipart;
    if (o.json) Object.assign(init, { method: 'POST', body: JSON.stringify(o.json), headers: { 'Content-Type': 'application/json' } });
    try { return await I.api(path, init); } catch (err) {
      if (err.body && err.body.code && !err.code) err.code = err.body.code;
      throw err;
    }
  }
  const common = {
    t: I.t, api: call,
    icon: (name, cls) => I.ports.icon(name, cls ? { cls } : undefined),
    hasIcon: (name) => I.ports.hasIcon(name),
    toast: (words, o) => { I.toast(words, o && o.undo ? { label: o.undoLabel, run: o.undo } : undefined); },
    copy: I.copy,
    info: (words) => { const tip = wiring.hint(words); return { button: tip.button, panel: tip.block }; },
    timeShort: I.time,
    confirm: (words) => root.confirm(words),
    alert: (words) => root.alert(words),
    isPublic: (conv) => !!I.kind(conv).comment,
  };
  const openBotTab = () => page.selectTab('bot');

  // ---- info panel
  /* Reads the chat again and says whether that worked. */
  async function reload(id) {
    const since = I.stamp();
    let body;
    try { body = await I.convApi(id, '/messages?limit=1'); } catch (_) { return false; }
    if (body.conversation) { I.put(body.conversation, since); I.touched(id); }
    page.changed([id]);
    return true;
  }
  const info = root.InboxInfo.createInfoPanel({
    ...common,
    reload,
    gotConv: (conv) => { I.mutate(conv.id, conv); page.acted(conv.id); },
    customerHtml: (conv) => String(I.avatar(conv)),
    channelLogo: (conv) => String(I.kindLogo(conv, 13)),
    channelName: (conv) => conv.channel_label || I.channelName(conv.channel),
    accountName: I.accountName,
    openBotTab,
    accounts: () => I.shop.accounts,
    changeWho: (conv, value) => I.act.setReplier(conv.id, value === 'off' ? { on: false } : { mode: value }),
    renameBox: (conv) => I.act.rename(conv.id),
    actionRowsHtml: (conv) => String(I.act.footHtml(conv)),
    doAction: (conv, act) => I.act.run(act, conv.id),
    headTagsOwned: true,
    notice: (words, bad) => panel.note(words, bad),
    tags: panel.tags,
    tagHtml: (tag) => String(I.tagHtml(tag)),
    tagsHtml: (tags, max) => String(I.h`${I.tagsHtml(tags, max)}`),
    onTags: panel.tagsOfChatChanged,
    onTagList: panel.ownerTagsChanged,
  });

  // ---- talk with the assistant
  const wide = () => !I.narrow(1200);

  let providers = null;
  const providerList = () => {
    if (!providers) providers = call('/providers').then((body) => body.providers || [], () => { providers = null; return []; });
    return providers;
  };

  /* The app's model list is drawn later than asked for. The last picture stands in until the new one is ready. */
  function modelLists() {
    let key = '', html = '', waiting = [], open = '', last = [];
    const LIST = '.ag-mpop:not([hidden])';
    return (o) => {
      // Opened again, or one group pressed: at most one group is open.
      if (!document.querySelector(LIST)) { open = o.open[0] || ''; html = ''; key = ''; } else {
        const pressed = o.open.find((id) => !last.includes(id)) || last.find((id) => !o.open.includes(id));
        if (pressed) open = open === pressed ? '' : pressed;
      }
      last = o.open;
      const search = '<input class="mauchon-tim" id="' + I.esc(o.searchId) + '" placeholder="' + I.esc(I.t('mpick.search_ph')) + '" value="' + I.esc(o.query) + '">';
      const now = JSON.stringify([o.provider, o.model, open, o.query]);
      if (now !== key) {
        key = now;
        const draw = async () => {
          const ask = {
            providers: await providerList(), connectedOnly: true, expanded: open, filter: o.query, noWait: true,
            selected: { provider: o.provider, model: o.model }, searchId: o.searchId, short: shortModel,
          };
          const made = await root.NaotaModelList.render(ask);
          if (key !== now) return;
          html = made;
          waiting = ask.cho.length ? [Promise.all(ask.cho).then(draw, draw)] : [];
        };
        waiting = [draw()];
      }
      const rest = html ? html.replace(/^<input[^>]*>/, '') : '<div class="mauchon-trong pg-loading">' + I.esc(I.t('mpick.loading')) + '</div>';
      return { html: search + rest, pending: waiting };
    };
  }
  const shortModel = (id) => { const bar = root.NaotaModelBar; return bar && bar.prettyModel ? bar.prettyModel(id) : String(id || ''); };

  function openModels() {
    if (root.NaotaNav && root.NaotaNav.go) root.NaotaNav.go('models');
    else if (root.Alpine) root.Alpine.store('nav').go('models');
  }
  function openWorkspace(slug, session) {
    const go = () => { const w = root.NaotaWorkspace; if (w && w.openCommand) w.openCommand('agent', slug, session); return !!w; };
    if (!go() && root.NaotaNapCham) root.NaotaNapCham.goi('congviec', go);
  }

  const bar = root.NaotaThinkBar;
  const effort = bar ? {
    name: (level) => (bar.LEVELS.includes(level) ? bar.nameOf(level) : ''),
    builtin: (model, provider) => bar.builtInLevel(provider, model) || '',
    mount: (el, o) => bar.mount(el, o),
  } : undefined;

  // ---- voice of the call: the owner's own settings, the app's own engine
  function engine(o) {
    const v = new root.NaotaVoice({
      lang: o.lang || 'vi-VN', onInterim: o.onInterim, onTranscript: o.onFinal, onEnd: o.onListenEnd, onError: o.onError,
      onSpeakStart: o.onSpeakStart, onSpeakEnd: o.onSpeakEnd,
    });
    let first = true;
    v.ttsEnabled = true;
    return {
      supported: () => v.isSupported() && !!v.recognition,
      micDead: () => !!(v.micHong && v.micHong()),
      listening: () => !!v.isListening,
      speaking: () => !!v.isSpeaking(),
      // The first time is the owner's own press; after that the machine reopens the microphone.
      listen() { const again = !first; first = false; v.startListening(again, again); },
      stopListen() { v.cancelListening(); },
      speak: (words, how) => v.enqueueSpeak(words, how),
      stopSpeak() { v.stopSpeaking(); },
      setVoice: (name) => v.setVoice(name),
      setRate: (rate) => v.setRate(rate),
      setLang: (lang) => v.setRecognitionLang(lang || 'vi-VN'),
      setServerListen(on, session) { v.sttUpload = on; v.sttSession = () => session || ''; },
      setMuted(on) { v.muted = on; },
    };
  }
  function voiceSettings() {
    const s = (root.NaotaVoiceMode && root.NaotaVoiceMode.voice) || {};
    return { voice: s.ttsVoice, rate: s.ttsRate, lang: s.lang, autoLang: !!s.langAuto, serverListen: !!s.sttUpload };
  }
  /* One microphone at a time. The main call shows on its own button, and a press on it hangs up. */
  function stopMainCall() {
    I.mic.cancel();
    const button = document.getElementById('voiceBtn');
    if (button && (button.classList.contains('na-handsfree') || button.classList.contains('trong-goi'))) button.click();
  }

  const agent = root.InboxAgentChat.createAgentChat({
    ...common,
    openStream: (path, o) => I.request(path, { form: o.form }),
    async readStream(response, onEvent) { const got = await I.ai.readStream(response, onEvent); return { status: got.status, body: got.body, lost: got.cut }; },
    conv: (id) => I.chat(id),
    sentToCustomer: page.acted,
    profileChanged: page.acted,
    openWorkspace, openModels,
    face: (o) => (root.NaotaAvatar ? root.NaotaAvatar.html({ slug: o.slug, avatar: o.avatar || undefined }, o.size, o.pose) : ''),
    filterList: (items, q) => (root.NaotaAgentPicker ? root.NaotaAgentPicker.filterItems(items, q) : items),
    markdown: (text) => I.ports.markdown(text),
    enterSends: (e) => I.ports.enter.sends(e),
    shortModel, effort,
    modelList: root.NaotaModelList ? modelLists() : undefined,
    touch: () => Boolean(root.NaotaModelList && root.NaotaModelList.mayFocusSearch && !root.NaotaModelList.mayFocusSearch()),
    dictation: wiring.dictation || undefined,
    voice: root.NaotaVoice ? { create: engine } : undefined,
    voiceSettings, stopMainCall,
    wakeLock: { acquire() { if (root.NaotaScreenAwake) root.NaotaScreenAwake.hold(); }, release() { if (root.NaotaScreenAwake) root.NaotaScreenAwake.release(); } },
  });
  // The main call is started by its button, also when a card presses it: free the microphone first.
  document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('#voiceBtn')) agent.endCall(); }, true);

  // ---- channel accounts
  const openConnections = () => { if (root.NaotaNav) root.NaotaNav.go('mcp'); };
  const OPEN_FORM_MS = 400; // the Connections page draws first
  function openConnectionForm(channelId) {
    openConnections();
    const show = () => {
      const forms = root.NaotaMessenger;
      if (!forms) return;
      if (channelId === 'threads') forms.openThreadsForm(); else forms.openForm(null);
    };
    setTimeout(() => (root.NaotaNapCham ? root.NaotaNapCham.goi('packs', show) : show()), OPEN_FORM_MS);
  }
  /* A guide is written in Vietnamese, in English, or both; every other language reads the English one. */
  function guideUrl(channel) {
    const guide = channel.huong_dan || {};
    const own = root.NaotaI18n && root.NaotaI18n.lang() === 'vi' && guide.vi;
    const file = own || (guide.en || guide.vi ? 'en/' + (guide.en || guide.vi) : '');
    return file ? DOCS + file : '';
  }
  function changed() {
    const bots = document.querySelector('.ht-tab-bot .ht-bot-ds');
    if (bots && root.NaotaChatbots) root.NaotaChatbots.render(bots);
  }
  const accounts = root.ChannelAccounts.createChannelAccounts({
    ...common,
    channels: () => I.shop.channels,
    accounts: () => I.shop.accounts,
    reload: () => I.reloadAccounts(),
    changed,
    brain: wiring.currentBrain,
    allBrains: () => I.shop.allBrains,
    brainName: page.brainName,
    brains: () => wiring.brains().map((b) => ({ key: b.id, name: b.name })),
    channelLogo: (channel, size) => I.ports.logo(channel.logo || channel.id, size),
    guideUrl, openBotTab, openConnections, openConnectionForm,
    openInbox(id) { const acc = I.shop.accounts.find((a) => a.id === id); if (acc) page.go({ account_key: acc.account_key }); },
    randomBytes: (n) => root.crypto.getRandomValues(new Uint8Array(n)),
    openTab: () => { try { return root.open('about:blank', '_blank'); } catch (_) { return null; } },
  });

  // ---- what the inbox calls
  let shown = '';
  I.use({
    side: {
      renderInfo(host, conv) { shown = 'info'; info.attach(host, conv); },
      renderAgent(box, conv, o) {
        shown = 'agent';
        agent.attach(box, conv.id);
        const words = o.focus && wide() && box.querySelector('.hthu-cin textarea');
        if (words) words.focus();
      },
      update(conv) { if (shown === 'info') info.update(conv); else agent.convChanged(); },
      release() { if (shown === 'info') info.detach(); else if (shown) agent.detach(); shown = ''; },
      openTags: (o) => info.openTags(o || {}),
      escape: () => (shown === 'info' ? info.escape() : shown === 'agent' && agent.escape()),
      accountCard: accounts.card,
      /* `onXong` of the bot form hears of the new account only when there is one. */
      addAccount(o) { return accounts.add((account) => { if (account && o && o.onXong) o.onXong(account); }); },
      editAccount: accounts.edit,
      importOld: accounts.importHistory,
    },
  });
})(typeof window === 'undefined' ? globalThis : window);
