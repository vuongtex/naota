// Chatbot page: the owner's dedicated bots. Every bot answers with one agent of the open brain,
// on one or more channel accounts (Telegram, Zalo, Messenger...). console.js and conversations.js
// draw it through window.NaotaChatbots.render(host).
//
// Built for many bots from day one: a searchable card grid, create/edit/delete, and an on/off
// switch on each card, so a second bot needs no new screen. Design notes: bot-chuyen-trach-spec.
(() => {
	'use strict';

	// Dates follow the interface language, not a fixed Vietnamese format.
	const uiLocale = () => (window.NaotaI18n && NaotaI18n.locale()) || 'vi-VN';

	const HTML_ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
	function escHtml(value) {
		return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => HTML_ENTITIES[ch]);
	}

	// Long explanations fold behind an (i) toggle from info-tip.js. Without that helper (unit tests)
	// the toggle is empty and the panel is drawn open.
	function infoHelper() {
		return typeof window !== 'undefined' ? window.NaotaInfo : null;
	}
	function infoToggle() {
		const helper = infoHelper();
		return helper ? helper.btn(window.t('info.more')) : '';
	}
	function infoPanel(html) {
		const helper = infoHelper();
		return helper ? helper.body(html) : `<div class="chuthich-than">${html}</div>`;
	}

	function htmlToNode(markup) {
		const holder = document.createElement('div');
		holder.innerHTML = markup.trim();
		return holder.firstChild;
	}

	// Path of the open brain: "brain" for the default one, a server path for the others.
	function activeBrain() {
		try {
			return (window.currentBrainPath && window.currentBrainPath()) || 'brain';
		} catch (err) {
			return 'brain';
		}
	}
	// The name the brain picker shows for the open brain (brains-ui.js puts it in data-brain-label).
	function brainDisplayName() {
		try {
			const picker = document.getElementById('graphSource');
			const option = picker && picker.options[picker.selectedIndex];
			if (option && option.dataset.brainLabel) return option.dataset.brainLabel;
		} catch (err) {}
		const path = activeBrain();
		if (path === 'brain') return 'Brain Default';
		return path.split(/[\\/]/).filter(Boolean).pop();
	}

	async function requestJson(url, options) {
		const response = await fetch(url, options || {});
		let body;
		try {
			body = await response.json();
		} catch (err) {
			body = {};
		}
		if (!response.ok || body.ok === false) {
			throw new Error((body && body.error) || window.t('cb.loi_ma', { ma: response.status }));
		}
		return body;
	}
	function toFormData(fields) {
		const form = new FormData();
		for (const [key, value] of Object.entries(fields || {})) {
			if (value != null) form.append(key, value);
		}
		return form;
	}
	const botUrl = (bot, tail) => '/chatbots/' + encodeURIComponent(bot.id) + (tail || '');
	const postForm = (url, fields) => requestJson(url, { method: 'POST', body: toFormData(fields) });

	// A bot can be in four states. A broken bot must show a coloured dot, not an absence:
	// otherwise the owner only learns about it when a customer complains.
	const STATE_STYLES = {
		running: { label: 'cb.tt_dang_chay', tone: 'ok' },
		starting: { label: 'cb.tt_khoi_dong', tone: 'wait' },
		error: { label: 'cb.tt_loi', tone: 'err' },
		off: { label: 'cb.tt_tat', tone: 'off' },
	};

	// Everything the page knows, refreshed from GET /chatbots. Permission levels (labels and
	// warnings) and channels (labels, logos, abilities) come from the server, never from here, so a
	// rule tightened on the server cannot leave an old promise on screen.
	const page = {
		host: null,
		bots: [],
		search: '',
		levels: [],
		channels: [],
		channelFilter: '',
		// Channel accounts no bot serves yet: the form offers them as tick boxes.
		freeAccounts: [],
		// Accounts already served by some bot: listed greyed out with that bot's name.
		takenAccounts: [],
		// The system timezone from Settings: what "Follow the system" means for active hours.
		systemTz: '',
		refreshTimer: null,
		snapshot: '',
	};

	// Channels are never guessed from their id. An unknown channel (newer server, older page) shows
	// its bare id with no logo rather than another channel's logo.
	function channelInfo(id) {
		const known = page.channels.find((ch) => ch.id === id);
		if (known) return known;
		return {
			id: id || '',
			nhan: id || '',
			logo: '',
			lay_token: '',
			co_nhom: false,
			gui_tai_lieu: false,
			tien_to_ten: '',
			tom_tat: '',
			nang_luc: {},
		};
	}
	function channelLogo(id, size) {
		const channel = channelInfo(id);
		if (!channel.logo) return '';
		return Icons.kenh(channel.logo, { size: size || '13px' });
	}
	const canImportHistory = (channel) => !!(channel.nang_luc || {}).nhap_lich_su;

	// The name shown for one channel account. When the channel has a name prefix (Telegram "@"), the
	// id already reads as a name. Elsewhere the id is a number (a Page ID), so prefer, in order: a
	// label the owner typed, the real name the channel reported, then the id. A label that merely
	// repeats the id, the channel name or the bot name was generated, not typed.
	function accountDisplayName(account, channel, bot) {
		const id = account.external_id || '';
		if (id && channel.tien_to_ten) return channel.tien_to_ten + id;
		const label = account.label || '';
		const generated =
			!label || label === id || label === channel.nhan || (bot && label === bot.name);
		if (!generated && label) return label;
		const reported = (account.meta || {}).bot_name;
		if (reported) return reported;
		if (label !== id && label) return label;
		return id || channel.nhan;
	}

	// One account on a bot card. Bot-type channels open their settings panel on click; a channel
	// that can import old messages (personal Zalo) turns the chip into the import button; anything
	// else is a plain read-only chip.
	function accountChip(account, bot) {
		const channel = channelInfo(account.channel);
		const shown = accountDisplayName(account, channel, bot);
		const inner = channelLogo(account.channel) + ' ' + escHtml(shown);
		const idHint =
			account.external_id && shown.indexOf(account.external_id) < 0
				? ` (ID ${account.external_id})`
				: '';
		if (channel.kind === 'bot') {
			const title = window.t('cb.sua_kenh_title', { kenh: channel.nhan }) + idHint;
			return `<button type="button" class="bot-kenh-the cb-kenh-sua" data-tk="${escHtml(account.id)}" title="${escHtml(title)}">${inner}</button>`;
		}
		if (canImportHistory(channel)) {
			const title = window.t('cb.nhap_cu_title', { kenh: channel.nhan });
			return `<button type="button" class="bot-kenh-the cb-kenh-nhap-cu" data-tk="${escHtml(account.id)}" title="${escHtml(title)}">${inner} ${ic('history')}</button>`;
		}
		return `<span class="bot-kenh-the" title="${escHtml(channel.nhan)}">${inner}</span>`;
	}

	// True when one of the bot's accounts can sit in a group chat.
	function botHasGroupChannel(bot) {
		return (bot.accounts || []).some((account) => channelInfo(account.channel).co_nhom);
	}

	function levelInfo(id) {
		const known = page.levels.find((level) => level.id === id);
		if (known) return known;
		return {
			id: id || 'suggest',
			nhan: window.t('cb.muc_chi_doc'),
			canh_bao: [],
			can_xac_nhan: false,
		};
	}
	function levelChoices() {
		return page.levels.length ? page.levels : [{ id: 'suggest', nhan: window.t('cb.muc_chi_doc') }];
	}

	// Bot state changes without anyone pressing a thing (starting -> running a few seconds after
	// Enable, or a bot dying), so the page polls. The poll stops once the page node left the DOM,
	// skips while the tab is hidden, and never redraws under an open dialog.
	const REFRESH_MS = 5000;

	function stopAutoRefresh() {
		if (page.refreshTimer) clearInterval(page.refreshTimer);
		page.refreshTimer = null;
	}
	function startAutoRefresh() {
		stopAutoRefresh();
		page.refreshTimer = setInterval(() => {
			if (!page.host || !document.body.contains(page.host)) {
				stopAutoRefresh();
				return;
			}
			if (document.hidden || document.querySelector('.bot-hop2')) return;
			loadBots(true);
		}, REFRESH_MS);
	}

	function introHtml() {
		const line =
			escHtml(window.t('cb.intro_1')) + ` <b>${escHtml(brainDisplayName())}</b>` + infoToggle();
		const details =
			escHtml(window.t('cb.intro_2').replace(/^[.\s]+/, '')) +
			' <b>Agent</b> ' +
			escHtml(window.t('cb.intro_3')) +
			escHtml(window.t('cb.intro_4')) +
			` <b>${escHtml(window.t('cb.intro_chi_doc'))}</b>` +
			escHtml(window.t('cb.intro_5')) +
			` <b>${escHtml(window.t('cb.intro_lam_that'))}</b> ` +
			escHtml(window.t('cb.intro_6')) +
			'<br>' +
			escHtml(window.t('cb.intro_7')) +
			'<br>' +
			escHtml(window.t('cb.intro_8'));
		return `<div class="bot-gioithieu">${line}</div>` + infoPanel(details);
	}

	function render(host) {
		page.host = host;
		host.innerHTML = [
			'<div class="khungtrang-phan cb-wrap">',
			'<div class="bot-thanh">',
			`<input class="bot-tim" placeholder="${escHtml(window.t('cb.tim_ph'))}">`,
			`<button class="s-btn cb-new" type="button">${ic('plus')} ${escHtml(window.t('cb.bot_moi'))}</button>`,
			'</div>',
			'<div class="bot-loc"></div>',
			introHtml(),
			'<div class="bot-luoi"></div>',
			'</div>',
		].join('');
		host.querySelector('.cb-new').onclick = () => openBotForm(null);
		const searchBox = host.querySelector('.bot-tim');
		searchBox.oninput = () => {
			page.search = searchBox.value.trim().toLowerCase();
			drawGrid();
		};
		loadBots();
		startAutoRefresh();
	}

	// Copies one GET /chatbots answer into the page state.
	function absorbListing(data) {
		page.bots = data.bots || [];
		page.levels = data.muc_quyen || [];
		page.channels = data.kenh || [];
		if (window.Icons && Icons.learnChannels) Icons.learnChannels(page.channels);
		page.freeAccounts = data.tai_khoan || [];
		page.takenAccounts = data.tai_khoan_ban || [];
		page.systemTz = data.system_tz || page.systemTz;
	}

	// `quiet` is the background poll: it never swaps the grid for a loading line, keeps the old
	// screen when one request fails, and skips the redraw when nothing changed (a rebuilt button
	// under the pointer would swallow the click).
	async function loadBots(quiet) {
		const grid = page.host && page.host.querySelector('.bot-luoi');
		if (!grid) return;
		if (!quiet) {
			grid.innerHTML = `<div class="bot-trong pg-loading">${escHtml(window.t('common.loading'))}</div>`;
		}
		try {
			// The page belongs to the open brain; console.js redraws it when the brain changes.
			absorbListing(await requestJson('/chatbots?brain=' + encodeURIComponent(activeBrain())));
			const snapshot = JSON.stringify(page.bots);
			if (quiet && snapshot === page.snapshot) return;
			page.snapshot = snapshot;
		} catch (err) {
			if (!quiet) {
				grid.innerHTML = `<div class="bot-trong">${escHtml(window.t('cb.loi_tai_ds'))} ${escHtml(err.message)}</div>`;
			}
			return;
		}
		drawGrid();
	}

	const botChannel = (bot) => bot.channel || 'telegram';

	// Channel filter buttons, only once the bots span two channels or more.
	function drawChannelFilter() {
		const holder = page.host && page.host.querySelector('.bot-loc');
		if (!holder) return;
		const perChannel = new Map();
		for (const bot of page.bots) {
			const key = botChannel(bot);
			perChannel.set(key, (perChannel.get(key) || 0) + 1);
		}
		if (perChannel.size < 2) {
			holder.innerHTML = '';
			page.channelFilter = '';
			return;
		}
		const button = (key, active, label, count) =>
			`<button class="bot-loc-o5${active ? ' on' : ''}" data-k="${escHtml(key)}" type="button">${label} <span class="bot-loc-so">${count}</span></button>`;
		let markup = button('', !page.channelFilter, escHtml(window.t('studio.all')), page.bots.length);
		perChannel.forEach((count, key) => {
			const label = channelLogo(key, '14px') + ' ' + escHtml(channelInfo(key).nhan);
			markup += button(key, page.channelFilter === key, label, count);
		});
		holder.innerHTML = markup;
		holder.querySelectorAll('.bot-loc-o5').forEach((node) => {
			node.onclick = () => {
				page.channelFilter = node.dataset.k || '';
				drawGrid();
			};
		});
	}

	function emptyPageHtml() {
		return (
			`<div class="bot-trong"><div class="bot-trong-hinh">${ic('headset', { cls: 'hinh-lon3' })}</div>` +
			`<b>${escHtml(window.t('cb.rong_tieu_de'))}${infoToggle()}</b>` +
			infoPanel(
				escHtml(window.t('cb.rong_1')) +
					` <b>${escHtml(window.t('cb.rong_tat'))}</b>` +
					escHtml(window.t('cb.rong_2')),
			) +
			'</div>'
		);
	}

	function visibleBots() {
		return page.bots.filter((bot) => {
			if (page.channelFilter && botChannel(bot) !== page.channelFilter) return false;
			if (!page.search) return true;
			return String(bot.name || '')
				.toLowerCase()
				.includes(page.search);
		});
	}

	function drawGrid() {
		const grid = page.host && page.host.querySelector('.bot-luoi');
		if (!grid) return;
		drawChannelFilter();
		if (!page.bots.length) {
			grid.innerHTML = emptyPageHtml();
			return;
		}
		const shown = visibleBots();
		if (!shown.length) {
			grid.innerHTML = `<div class="bot-trong">${escHtml(window.t('cb.khong_khop'))}</div>`;
			return;
		}
		grid.innerHTML = '';
		for (const bot of shown) grid.appendChild(buildCard(bot));
	}

	// ------------------------------------------------------------------ bot card

	const alertLine = (text) => `<div class="bot-loi">${ic('triangle-alert')} ${escHtml(text)}</div>`;
	const cautionBlock = (innerHtml) =>
		`<div class="bot-quyen ghi">${ic('triangle-alert')}<span class="bot-quyen-chu">${innerHtml}</span></div>`;
	const clip = (text) => String(text).slice(0, 2000);

	// Telegram privacy mode drops group messages before Naota ever sees them: the bot answers in a
	// private chat yet stays silent when tagged in a group, while every light on the card is green.
	// Only Telegram has that setting, so the hint never shows on a Zalo card.
	function telegramPrivacyHint(bot, status) {
		const usesTelegram = (bot.accounts || []).some((account) => account.channel === 'telegram');
		const hasGroups = (bot.groups || []).length || (bot.nhom_cho || []).length;
		if (!(usesTelegram && hasGroups && status.da_hoi_telegram && !status.doc_moi_tin_nhom))
			return '';
		const repliesToAll = bot.reply_when === 'always' || bot.reply_when === 'auto';
		const problem =
			escHtml(window.t('cb.rt_1')) +
			` <b>${escHtml(window.t('cb.rt_che_do'))}</b> ` +
			escHtml(window.t('cb.rt_2')) +
			` <b>${escHtml(window.t('cb.rt_lenh'))}</b> ` +
			escHtml(window.t('cb.rt_va')) +
			` <b>${escHtml(window.t('cb.rt_tra_thang'))}</b>` +
			escHtml(window.t(repliesToAll ? 'cb.rt_always' : 'cb.rt_mention')) +
			'.' +
			infoToggle();
		const fix =
			escHtml(window.t('cb.rt_fix_1')) +
			' <b>@BotFather</b> ' +
			escHtml(window.t('cb.rt_go')) +
			' <b>/setprivacy</b>' +
			escHtml(window.t('cb.rt_fix_2')) +
			' <b>Disable</b>' +
			escHtml(window.t('cb.rt_fix_3')) +
			` <b>${escHtml(window.t('cb.rt_quan_tri'))}</b>. ` +
			escHtml(window.t('cb.rt_fix_4'));
		// The problem stays on screen; how to fix it opens from (i).
		return `<div class="bot-quyen ghi">${ic('triangle-alert')}<span class="bot-quyen-chu">${problem}</span>${infoPanel(fix)}</div>`;
	}

	// Everything that can be wrong with a bot, each as ready HTML ('' when fine). These are the
	// quiet failures: a live poller that cannot answer, an agent that vanished, a missing @username
	// that makes the bot deaf in groups, a "/" menu that failed to register.
	function cardAlerts(bot) {
		const status = bot.status || {};
		let identity = status.loi_danh_tinh ? alertLine(status.loi_danh_tinh) : '';
		if (status.loi_menu_lenh) identity += alertLine(status.loi_menu_lenh);
		// The agent slug may be missing entirely; t() leaves "{slug}" in place for an undefined value.
		const agentSlug = (bot.agent || {}).slug || window.t('cb.agent_khong_ro');
		return {
			identity,
			agentMissing: bot.agent_missing
				? alertLine(window.t('cb.agent_mat', { slug: agentSlug }))
				: '',
			turnError: bot.loi_luot ? alertLine(window.t('cb.luot_loi') + ' ' + clip(bot.loi_luot)) : '',
			lastError: status.last_error
				? `<div class="bot-loi">${escHtml(clip(status.last_error))}</div>`
				: '',
			privacy: telegramPrivacyHint(bot, status),
			// A turn that ran below the chosen level (tool calls failed, no source wired): yellow.
			turnWarning: bot.canh_bao_luot ? cautionBlock(escHtml(clip(bot.canh_bao_luot))) : '',
			pending: pendingChatRows(bot.nhom_cho || []),
		};
	}

	// Every level gets a badge, read-only included: a card with no badge could mean either
	// "read-only" or "the page does not say", and guessing wrong is worse than a grey label.
	const LEVEL_BADGES = {
		suggest: { tip: 'cb.mq_suggest', icon: 'eye', tone: 'doc' },
		read_docs: { tip: 'cb.mq_read_docs', icon: 'book-open', tone: 'doc' },
		auto: { tip: 'cb.mq_auto', icon: 'pencil', tone: 'ghi' },
		full: { tip: 'cb.mq_full', icon: 'shield', tone: 'full' },
	};
	function levelBadge(bot) {
		const level = bot.muc_quyen || 'suggest';
		const badge = LEVEL_BADGES[level];
		const tone = badge ? badge.tone : 'doc';
		const tip = badge ? window.t(badge.tip) : '';
		const icon = badge ? badge.icon : 'eye';
		return `<span class="bot-quyen ${tone}" title="${escHtml(tip)}">${ic(icon)} <b>${escHtml(levelInfo(level).nhan)}</b></span>`;
	}

	function cardHeader(bot) {
		const status = bot.status || {};
		const look = STATE_STYLES[status.state] || STATE_STYLES.off;
		const channel = bot.channel || '';
		const singleLogo =
			(bot.accounts || []).length === 1
				? `<span class="bot-hinh-kenh" title="${escHtml(channelInfo(channel).nhan)}">${channelLogo(channel, '14px')}</span>`
				: '';
		return (
			'<div class="bot-dau">' +
			`<span class="bot-hinh">${ic(bot.icon || 'headset')}${singleLogo}</span>` +
			`<span class="bot-ten">${escHtml(bot.name)}</span>` +
			`<span class="bot-cham ${look.tone}" title="${escHtml(status.last_error || window.t(look.label))}"></span>` +
			`<span class="bot-trthai">${escHtml(window.t(look.label))}</span>` +
			'</div>'
		);
	}

	// Accounts, the add-channel chip, agent, model and level. The brain is not repeated per card:
	// the page header names it once.
	function cardIdentityRow(bot) {
		const accounts = bot.accounts || [];
		const chips = accounts.length
			? accounts.map((account) => accountChip(account, bot)).join('')
			: `<span class="bot-canh">${ic('triangle-alert')} ${escHtml(window.t('cb.chua_token'))}</span>`;
		const agentName = bot.agent_name || (bot.agent || {}).slug || '?';
		return (
			'<div class="bot-phu">' +
			chips +
			`<button type="button" class="bot-kenh-the bot-kenh-them">${ic('plus')} ${escHtml(window.t('ht.them_tk'))}</button>` +
			`<span>${ic('user-round')} ${escHtml(agentName)}</span>` +
			// The model the bot answers with is the agent's model: shown so a change there is visible here.
			`<span title="${escHtml(window.t('cb.model_title'))}">${ic('cpu')} ${escHtml(bot.agent_model || window.t('cb.model_chinh'))}</span>` +
			levelBadge(bot) +
			'</div>'
		);
	}

	// One line that says who the bot answers, plus the reply-policy summary when it adds something.
	function cardAudienceRow(bot) {
		const policy = window.NaotaReplyPolicy;
		const fullyAutomatic = bot.audience === 'all' && bot.reply_when === 'auto';
		const policyNote =
			policy && policy.summary(bot) && !fullyAutomatic ? ' · ' + escHtml(policy.summary(bot)) : '';
		return (
			'<div class="bot-phu cb-tt">' +
			`<span class="bot-tt-chu">${ic('users')} <b>${escHtml(window.t('cb2.tra_loi'))}</b> ${escHtml(audienceLine(bot))}${policyNote}</span>` +
			rulesOffChip(bot) +
			'</div>'
		);
	}

	function cardActivityRows(bot) {
		const status = bot.status || {};
		const source =
			bot.nguon_tra_loi === 'tai_lieu'
				? window.t('cb.nguon_tl_ngan')
				: window.t('cb.nguon_ag_ngan');
		let rows =
			'<div class="bot-phu">' +
			`<span>${escHtml(source)}</span>` +
			`<span>${escHtml(window.t('cb.n_luot_tra_loi', { count: status.answered || 0 }))}</span>` +
			'</div>';
		// Today's customer chats and unread ones; the Conversations item opens them filtered to this bot.
		const chats = bot.hoi_thoai;
		if (chats && (chats.tong || 0) > 0) {
			const summary = window.t('cb.hoi_thoai_tom', {
				hom_nay: chats.hom_nay || 0,
				chua_doc: chats.chua_doc || 0,
			});
			rows += `<div class="bot-phu"><span>${ic('messages-square')} ${escHtml(summary)}</span></div>`;
		}
		return rows;
	}

	// On/off, Edit and Try stay visible; the rarer actions sit in the "..." menu so Delete is never
	// next to Edit.
	function cardActions(bot) {
		const toggle = bot.enabled
			? ic('circle-stop') + ' ' + escHtml(window.t('cb.tat'))
			: ic('play') + ' ' + escHtml(window.t('cb.bat'));
		const importers = (bot.accounts || []).filter((account) =>
			canImportHistory(channelInfo(account.channel)),
		);
		const importItems = importers
			.map((account) => {
				const which =
					importers.length > 1
						? ` (${escHtml(account.label || account.external_id || account.id)})`
						: '';
				return `<button class="cb-nhap-cu" type="button" data-tk="${escHtml(account.id)}">${ic('download')} ${escHtml(window.t('ht.nhap_cu'))}${which}</button>`;
			})
			.join('');
		// The reply-policy panel is always in the menu; for a bot outside "auto" it explains how to turn it on.
		const policyItem = window.NaotaReplyPolicy
			? `<button class="cb-rp" type="button">${ic('brain')} ${escHtml(window.t('rp.menu'))}</button>`
			: '';
		const menuLabel = escHtml(window.t('cb2.mn'));
		return (
			'<div class="bot-lam">' +
			`<button class="s-btn-ghost cb-toggle" type="button">${toggle}</button>` +
			`<button class="s-btn-ghost cb-edit" type="button">${ic('pencil')} ${escHtml(window.t('common.edit'))}</button>` +
			`<button class="s-btn-ghost cb-try" type="button">${ic('play')} ${escHtml(window.t('try.btn'))}</button>` +
			'<span class="bot-mn">' +
			`<button class="s-btn-ghost bot-mn-b" type="button" aria-label="${menuLabel}" title="${menuLabel}">&#8943;</button>` +
			'<div class="bot-mn-l" hidden>' +
			`<button class="cb-log" type="button">${ic('history')} ${escHtml(window.t('cb.nhat_ky'))}</button>` +
			importItems +
			policyItem +
			`<button class="cb-hoi-thoai" type="button">${ic('messages-square')} ${escHtml(window.t('cb.xem_hoi_thoai'))}</button>` +
			`<button class="bot-xoa2" type="button">${ic('trash-2')} ${escHtml(window.t('common.delete'))}</button>` +
			'</div>' +
			'</span>' +
			'</div>'
		);
	}

	// The "..." menu opens on its button and closes on any pick or on a click elsewhere. The
	// document listener removes itself once the card is gone.
	function wireCardMenu(card) {
		const opener = card.querySelector('.bot-mn-b');
		const list = card.querySelector('.bot-mn-l');
		opener.onclick = (ev) => {
			ev.stopPropagation();
			list.hidden = !list.hidden;
		};
		list.onclick = () => {
			list.hidden = true;
		};
		const closeOutside = (ev) => {
			if (!document.body.contains(card)) {
				document.removeEventListener('click', closeOutside);
				return;
			}
			if (!card.querySelector('.bot-mn').contains(ev.target)) list.hidden = true;
		};
		document.addEventListener('click', closeOutside);
	}

	function wireCard(card, bot, alerts) {
		const conversations = () => window.NaotaConversations;
		const on = (selector, handler) => {
			card.querySelector(selector).onclick = handler;
		};
		wireCardMenu(card);
		on('.cb-toggle', () => setEnabled(bot, !bot.enabled));
		on('.cb-log', () => openLog(bot));
		on('.cb-edit', () => openBotForm(bot));
		on('.bot-xoa2', () => deleteBot(bot));
		on('.bot-kenh-them', () => openBotForm(bot, { buoc: 1 }));
		on('.cb-hoi-thoai', () => {
			if (conversations()) conversations().mo({ bot_id: bot.id });
		});
		// Try the bot with a fake message, nothing is sent out (chatbots-try.js). A bot with no channel
		// yet may still be tried "in a group".
		on('.cb-try', () => {
			if (!window.NaotaTryBot) return;
			window.NaotaTryBot.open(bot, {
				groups: botHasGroupChannel(bot) || !(bot.accounts || []).length,
			});
		});
		const policyButton = card.querySelector('.cb-rp');
		if (policyButton) {
			policyButton.onclick = () => {
				window.NaotaReplyPolicy.openPanel(bot, {
					idle: bot.reply_when !== 'auto',
					onEdit: () => openBotForm(bot),
				});
			};
		}
		card.querySelectorAll('.cb-kenh-nhap-cu, .cb-nhap-cu').forEach((node) => {
			node.onclick = () => {
				const importOld = conversations() && conversations().nhapTinCu;
				const account = (bot.accounts || []).find((item) => item.id === node.dataset.tk);
				if (importOld && account) importOld(account, node);
			};
		});
		card.querySelectorAll('.cb-kenh-sua').forEach((node) => {
			node.onclick = () => {
				const editChannel = conversations() && conversations().suaKenh;
				if (editChannel) editChannel(node.dataset.tk);
			};
		});
		const statusButton = card.querySelector('.bot-st');
		if (statusButton) {
			const details =
				alerts.identity +
				alerts.privacy +
				alerts.agentMissing +
				alerts.turnError +
				alerts.turnWarning +
				alerts.lastError;
			statusButton.onclick = () => openStatusDialog(bot, alerts.pending, details);
		}
	}

	function buildCard(bot) {
		const alerts = cardAlerts(bot);
		const summary = statusSummary({
			err: [alerts.identity, alerts.agentMissing, alerts.turnError, alerts.lastError],
			warn: [alerts.privacy, alerts.turnWarning],
			wait: [alerts.pending],
		});
		const card = htmlToNode(
			'<div class="bot-the3">' +
				cardHeader(bot) +
				cardIdentityRow(bot) +
				cardAudienceRow(bot) +
				cardActivityRows(bot) +
				summary +
				cardActions(bot) +
				'</div>',
		);
		wireCard(card, bot, alerts);
		return card;
	}

	// The card shows one compact status button with counts; the long text and the allow/ignore
	// choices open in a dialog, so nothing overflows the card.
	const countPendingRows = (html) => (html || '').split('class="cb-nhomcho"').length - 1;
	function statusSummary(parts) {
		const filled = (list) => list.filter(Boolean).length;
		const errors = filled(parts.err);
		const warnings = filled(parts.warn);
		const waiting = countPendingRows(parts.wait[0]);
		if (!errors && !warnings && !waiting) return '';
		const tone = errors ? 'err' : waiting ? 'wait' : 'warn';
		const chip = (kind, icon, key, count) =>
			count
				? `<span class="bot-st-the ${kind}">${ic(icon)} ${escHtml(window.t(key, { count }))}</span>`
				: '';
		const chips =
			chip('err', 'triangle-alert', 'cb.st_err', errors) +
			chip('wait', 'users', 'cb.st_wait', waiting) +
			chip('warn', 'triangle-alert', 'cb.st_warn', warnings);
		return (
			`<button type="button" class="bot-st ${tone}" aria-haspopup="dialog">` +
			`<span class="bot-st-cacthe2">${chips}</span>` +
			`<span class="bot-st-them">${escHtml(window.t('cb.st_open'))} ${ic('chevron-right')}</span>` +
			'</button>'
		);
	}

	// One tick-box row per chat waiting for the owner: a group the bot sits in, or a person the bot
	// was not chosen for. The class "cb-nhomcho" is how the rows are counted, keep its spelling.
	function pendingChatRows(list) {
		return list
			.map((chat) => {
				const isPerson = chat.loai === 'private';
				let note = '';
				if (chat.lan)
					note = window.t(isPerson ? 'cb.pd_wrote' : 'cb.pd_called', { count: chat.lan });
				else if (isPerson) note = window.t('cb.pd_new');
				const fallbackName =
					(isPerson ? window.t('cb2.pk_nguoi') : window.t('cb.nhom')) + ' ' + chat.chat_id;
				return (
					`<label class="cb-nhomcho" data-cid="${escHtml(chat.chat_id)}" data-loai="${isPerson ? 'private' : 'group'}">` +
					'<input type="checkbox" class="cb-pd-c">' +
					'<span class="bot-pd-m">' +
					`<span class="bot-nhomcho-chu">${ic(isPerson ? 'user' : 'message-circle')} <b>${escHtml(chat.ten || fallbackName)}</b></span>` +
					(note ? `<span class="bot-nhomcho-d">${escHtml(note)}</span>` : '') +
					`<span class="bot-nhomcho-id">${escHtml(chat.chat_id)}</span>` +
					'</span></label>'
				);
			})
			.join('');
	}

	// A modal shell shared by the dialogs of this page: closes on a press outside the panel.
	function mountModal(markup) {
		const overlay = htmlToNode(markup);
		document.body.appendChild(overlay);
		const close = () => {
			if (overlay.parentNode) overlay.parentNode.removeChild(overlay);
		};
		overlay.onmousedown = (ev) => {
			if (ev.target === overlay) close();
		};
		return { overlay, close };
	}

	function pendingSectionHtml(rowsHtml) {
		return (
			'<div class="bot-pd">' +
			`<div class="bot-pd-dauh"><b class="cb-pd-title"></b>${infoToggle()}</div>` +
			infoPanel(escHtml(window.t('cb.pd_info'))) +
			`<div class="bot-pd-chon"><label class="cb-pd-all"><input type="checkbox"> ${escHtml(window.t('cb.pd_all'))}</label><span class="bot-pd-so"></span></div>` +
			`<div class="bot-pd-ds">${rowsHtml}</div>` +
			'<div class="bot-pd-thanh">' +
			'<button class="s-btn cb-pd-ok" type="button"></button>' +
			'<button class="s-btn-ghost cb-pd-skip" type="button"></button>' +
			'<span class="bot-pd-tin" role="status"></span>' +
			'</div>' +
			'</div>'
		);
	}

	// The status dialog: waiting chats first (tick boxes, select all, one Allow / Ignore bar), then
	// every error and warning in full. Settled rows disappear; the dialog closes by itself only when
	// nothing at all is left in it.
	function openStatusDialog(bot, pendingHtml, detailsHtml) {
		const pendingCount = countPendingRows(pendingHtml);
		const { overlay, close } = mountModal(
			'<div class="bot-hop2"><div class="bot-phieu cb-st-form" role="dialog" aria-modal="true">' +
				`<h3>${escHtml(window.t('cb.st_title'))} - ${escHtml(bot.name)}</h3>` +
				'<div class="bot-st-than">' +
				(pendingCount ? pendingSectionHtml(pendingHtml) : '') +
				detailsHtml +
				'</div>' +
				`<div class="bot-phieu-lam"><button class="s-btn-ghost" type="button" data-close>${escHtml(window.t('common.close'))}</button></div>` +
				'</div></div>',
		);
		overlay.querySelector('[data-close]').onclick = close;
		const section = overlay.querySelector('.bot-pd');
		if (section) wirePendingSection(bot, overlay, section, pendingCount, close);
	}

	function wirePendingSection(bot, overlay, section, initialCount, close) {
		const selectAll = section.querySelector('.cb-pd-all input');
		const allowButton = section.querySelector('.cb-pd-ok');
		const ignoreButton = section.querySelector('.cb-pd-skip');
		const message = section.querySelector('.bot-pd-tin');
		let working = false;
		const allRows = () => Array.from(section.querySelectorAll('.cb-nhomcho'));
		const tickOf = (row) => row.querySelector('.cb-pd-c');
		const tickedRows = () => allRows().filter((row) => tickOf(row).checked);

		function refresh() {
			const rows = allRows();
			const ticked = tickedRows().length;
			rows.forEach((row) => row.classList.toggle('on', tickOf(row).checked));
			section.querySelector('.cb-pd-title').textContent = window.t('cb.st_wait', {
				count: rows.length,
			});
			// A single row has nothing to choose between, so no select-all line.
			section.querySelector('.bot-pd-chon').hidden = rows.length < 2;
			selectAll.checked = ticked > 0 && ticked === rows.length;
			selectAll.indeterminate = ticked > 0 && ticked < rows.length;
			section.querySelector('.bot-pd-so').textContent = window.t('cb.pd_count', {
				n: ticked,
				total: rows.length,
			});
			// The count on the button says how many chats one press opens the bot to.
			const suffix = ticked ? ` (${ticked})` : '';
			allowButton.innerHTML = ic('check') + ' ' + escHtml(window.t('cb.pd_allow')) + suffix;
			ignoreButton.textContent = window.t('cb.bo_qua') + suffix;
			allowButton.disabled = ignoreButton.disabled = working || !ticked;
		}

		allRows().forEach((row) => {
			tickOf(row).onchange = () => {
				message.textContent = '';
				refresh();
			};
		});
		selectAll.onchange = () => {
			allRows().forEach((row) => {
				tickOf(row).checked = selectAll.checked;
			});
			message.textContent = '';
			refresh();
		};
		// Nothing starts ticked: allowing lets the bot speak there, possibly as the owner's own
		// personal Zalo. A lone row is the exception, it is the only possible choice.
		if (initialCount === 1) tickOf(allRows()[0]).checked = true;

		async function decide(allow) {
			const chosen = tickedRows();
			if (working || !chosen.length) return;
			working = true;
			message.className = 'bot-pd-tin';
			message.textContent = '';
			refresh();
			let settled = 0;
			let failure = '';
			// Groups and people are two lists on the server: at most two requests, in turn.
			for (const kind of ['group', 'private']) {
				const batch = chosen.filter(
					(row) => (row.dataset.loai === 'private') === (kind === 'private'),
				);
				if (!batch.length) continue;
				try {
					await settlePending(
						bot,
						kind,
						batch.map((row) => row.dataset.cid),
						allow,
					);
					batch.forEach((row) => row.parentNode.removeChild(row));
					settled += batch.length;
				} catch (err) {
					failure = err.message;
				}
			}
			working = false;
			loadBots(true);
			if (allRows().length) {
				refresh();
			} else {
				section.parentNode.removeChild(section);
				if (!overlay.querySelector('.bot-st-than').children.length) {
					close();
					return;
				}
			}
			if (!document.body.contains(message)) return;
			message.className = 'bot-pd-tin' + (failure ? ' err' : '');
			message.textContent = failure
				? window.t('cb.loi_cap_nhat_nhom') + ' ' + failure
				: window.t(allow ? 'cb.pd_done_allow' : 'cb.pd_done_skip', { count: settled });
		}
		allowButton.onclick = () => decide(true);
		ignoreButton.onclick = () => decide(false);
		refresh();
	}

	// One request per kind for the whole batch: people go to /people, groups to /groups.
	function settlePending(bot, kind, chatIds, allow) {
		const tail = kind === 'private' ? '/people' : '/groups';
		return postForm(botUrl(bot, tail), {
			chat_ids: JSON.stringify(chatIds),
			on: allow ? '1' : '0',
		});
	}

	// ------------------------------------------------------------------ log and gaps

	// The log opens on "questions the bot could not answer": each row there is a gap in the brain's
	// documents to fill. The turn list is for checking afterwards.
	async function openLog(bot) {
		const { overlay, close } = mountModal(
			'<div class="bot-hop2"><div class="bot-phieu bot-nhatky-phieu">' +
				`<h3>${escHtml(window.t('cb.nhat_ky'))} - ${escHtml(bot.name)}</h3>` +
				'<div class="bot-cacthe">' +
				`<button class="bot-the2 on" data-t="gaps" type="button">${escHtml(window.t('cb.tab_bi'))}</button>` +
				`<button class="bot-the2" data-t="turns" type="button">${escHtml(window.t('cb.tab_hoi_thoai'))}</button>` +
				'</div>' +
				`<div class="bot-nhatky-than"><div class="pg-loading">${escHtml(window.t('common.loading'))}</div></div>` +
				`<div class="bot-phieu-lam"><button class="s-btn" id="cbLogClose" type="button">${escHtml(window.t('common.close'))}</button></div>` +
				'</div></div>',
		);
		overlay.querySelector('#cbLogClose').onclick = close;
		const body = overlay.querySelector('.bot-nhatky-than');
		let log;
		try {
			log = await requestJson(botUrl(bot, '/log?limit=60'));
		} catch (err) {
			body.textContent = window.t('cb.loi_tai_nhat_ky') + ' ' + err.message;
			return;
		}
		const showTab = (name) => {
			body.innerHTML =
				name === 'turns'
					? renderTurns(log.turns || [])
					: renderGaps(log.gaps || [], log.tom_tat || {});
		};
		const tabs = overlay.querySelectorAll('.bot-the2');
		tabs.forEach((tab) => {
			tab.onclick = () => {
				tabs.forEach((other) => other.classList.remove('on'));
				tab.classList.add('on');
				showTab(tab.dataset.t);
			};
		});
		showTab('gaps');
	}

	function formatDateTime(seconds) {
		if (!seconds) return '';
		try {
			return new Date(seconds * 1000).toLocaleString(uiLocale());
		} catch (err) {
			return '';
		}
	}

	function renderGaps(gaps, totals) {
		if (!gaps.length) {
			const title = totals.luot ? window.t('cb.bi_rong') : window.t('cb.chua_luot');
			const hint = totals.luot
				? window.t('cb.bi_rong_luot', { count: totals.luot })
				: window.t('cb.chua_luot_goi_y');
			return `<div class="bot-trong"><b>${escHtml(title)}</b><div>${escHtml(hint)}</div></div>`;
		}
		const head = ['cb.th_hoi', 'cb.th_so_lan', 'cb.th_gan_nhat']
			.map((key) => `<th>${escHtml(window.t(key))}</th>`)
			.join('');
		const rows = gaps
			.map(
				(gap) =>
					`<tr><td>${escHtml(gap.hoi)}</td><td class="bot-so2">${gap.lan}</td><td>${escHtml(formatDateTime(gap.lan_cuoi))}</td></tr>`,
			)
			.join('');
		const summary = window.t('cb.tom_tat', {
			luot: totals.luot,
			bi: totals.bi,
			ty_le: totals.ty_le_bi,
		});
		return `<div class="bot-tong">${escHtml(summary)}</div><table class="bot-tbl"><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table>`;
	}

	function renderTurns(turns) {
		if (!turns.length) return `<div class="bot-trong">${escHtml(window.t('cb.chua_luot'))}</div>`;
		return turns
			.map((turn) => {
				const who =
					escHtml(turn.user_name || turn.chat_id) + ' · ' + escHtml(formatDateTime(turn.ts));
				const question = `<div class="bot-q">${escHtml(turn.hoi)}</div>`;
				// A failed turn: the customer only got a generic apology, so the real reason is shown here.
				if (turn.loi) {
					return (
						'<div class="bot-turn loi">' +
						`<div class="cb-turn-h">${who}</div>` +
						question +
						alertLine(window.t('cb.luot_nay_loi') + ' ' + turn.loi) +
						'</div>'
					);
				}
				// The sources let the owner check where an answer came from instead of guessing.
				const sources = (turn.nguon || []).length
					? `<div class="bot-nguon">${ic('file-text')} ${escHtml(turn.nguon.join(', '))}</div>`
					: `<div class="bot-nguon bot-canh">${escHtml(window.t('cb.khong_tai_lieu'))}</div>`;
				const handedOver = turn.chuyen_nguoi
					? ` · <b>${escHtml(window.t('cb.da_bao_nguoi_truc'))}</b>`
					: '';
				return (
					`<div class="bot-turn${turn.bi ? ' bi' : ''}">` +
					`<div class="cb-turn-h">${who}${handedOver}</div>` +
					question +
					`<div class="bot-a">${escHtml(turn.dap)}</div>` +
					sources +
					'</div>'
				);
			})
			.join('');
	}

	// Enabling is when the bot starts talking to real people, so a bot allowed to act is confirmed
	// again here: it may have been set up days ago.
	async function setEnabled(bot, turnOn) {
		const level = bot.muc_quyen || 'suggest';
		const info = levelInfo(level);
		if (turnOn && info.can_xac_nhan) {
			const question =
				window.t('cb.xn_bat', { ten: bot.name, muc: info.nhan }) +
				'\n\n' +
				(level === 'full' ? window.t('cb.xn_bat_full') : window.t('cb.xn_bat_auto'));
			if (!confirm(question)) return;
		}
		try {
			await postForm(botUrl(bot, '/enable'), { on: turnOn ? '1' : '0' });
		} catch (err) {
			alert((turnOn ? window.t('cb.loi_bat') : window.t('cb.loi_tat')) + ' ' + err.message);
		}
		loadBots();
	}

	// The question says what is lost and what is kept.
	async function deleteBot(bot) {
		if (!confirm(window.t('cb.xn_xoa', { ten: bot.name }) + '\n\n' + window.t('cb.xn_xoa_giu')))
			return;
		try {
			await requestJson(botUrl(bot, '/delete'), { method: 'POST' });
		} catch (err) {
			alert(window.t('cb.loi_xoa') + ' ' + err.message);
		}
		loadBots();
	}

	// ------------------------------------------------------------------ shared form pieces

	// The bot has no brain picker: it belongs to the open brain, the same one as its agent and
	// documents, so the two can never drift apart. The list is the light one (no system prompts).
	async function fetchAgents(brainPath) {
		try {
			const data = await requestJson(
				'/agents?brain=' + encodeURIComponent(brainPath || 'brain') + '&prompt=0',
			);
			return data.agents || [];
		} catch (err) {
			return [];
		}
	}

	// Section title with an icon. withTrailing() appends something (by default the (i) toggle)
	// at the end of that title row.
	function sectionHeader(icon, key) {
		return `<div class="bot-sec-dauh">${ic(icon)} <span>${escHtml(window.t(key))}</span></div>`;
	}
	function withTrailing(headerHtml, extra) {
		return headerHtml.replace(/<\/div>$/, (extra || infoToggle()) + '</div>');
	}

	// Active-hours timezone: "Follow the system (<city>)" with value "" first, then every zone.
	function timezoneOptions(saved) {
		const city = page.systemTz ? ` (${page.systemTz.split('/').pop().replace(/_/g, ' ')})` : '';
		const systemOption = `<option value=""${saved ? '' : ' selected'}>${escHtml(window.t('cb.duty_tz_system') + city)}</option>`;
		let zones = '';
		if (window.NaotaTz) zones = NaotaTz.options(saved);
		else if (saved) zones = `<option value="${escHtml(saved)}" selected>${escHtml(saved)}</option>`;
		return systemOption + zones;
	}

	// A radio card for "who the bot answers": a title and one line, all shown side by side.
	function audienceCard(value, current, titleKey, descKey) {
		const picked = value === current;
		return (
			`<label class="bot-rc${picked ? ' on' : ''}" data-v="${value}">` +
			`<input type="radio" name="cbAud" value="${value}"${picked ? ' checked' : ''}>` +
			'<span class="cb-rc-dot"></span>' +
			`<span class="cb-rc-t"><b>${escHtml(window.t(titleKey))}</b><small>${escHtml(window.t(descKey))}</small></span></label>`
		);
	}

	// Segmented single choice for two or three short options; `options` is [{ v, t }].
	function segmented(id, name, options, current) {
		const items = options
			.map((opt) => {
				const picked = opt.v === current;
				return `<label class="bot-sg${picked ? ' on' : ''}"><input type="radio" name="${name}" value="${escHtml(opt.v)}"${picked ? ' checked' : ''}><span>${escHtml(opt.t)}</span></label>`;
			})
			.join('');
		return `<div class="bot-khuc" id="${id}" role="radiogroup">${items}</div>`;
	}

	// The permission levels, laid out as buttons: the heaviest choice of the form is never hidden.
	function levelPicker(current) {
		const options = levelChoices().map((level) => ({ v: level.id, t: level.nhan }));
		return segmented('cbMuc', 'cbMuc', options, current);
	}

	// What a level means. Read-only levels carry no warning, only an explanation behind (i). A
	// raised level shows its first two risks, folds the rest behind "see all", and holds the
	// consent tick inside the same block.
	function levelNotice(id) {
		const level = levelInfo(id);
		const risks = level.canh_bao || [];
		if (!risks.length) {
			return (
				`<div class="bot-nhac">${escHtml(level.nhan)}${infoToggle()}</div>` +
				infoPanel(escHtml(window.t(id === 'read_docs' ? 'cb2.mq_read_docs' : 'cb2.mq_doc')))
			);
		}
		const SHOWN_RISKS = 2;
		const items = risks
			.map(
				(risk, index) =>
					`<li${index >= SHOWN_RISKS ? ' class="cb-more" hidden' : ''}>${escHtml(risk)}</li>`,
			)
			.join('');
		const moreButton =
			risks.length > SHOWN_RISKS
				? `<button type="button" class="bot-xem3-du">${escHtml(window.t('cb2.xem_du'))}</button>`
				: '';
		return (
			`<div class="bot-canhbao ${id === 'full' ? 'full' : 'ghi'}">` +
			`<div class="bot-canhbao-dauh">${ic('triangle-alert')} ${escHtml(window.t('cb.canhbao_h1'))} <b>${escHtml(level.nhan)}</b> ${escHtml(window.t('cb.canhbao_h2'))}</div>` +
			`<ul>${items}</ul>` +
			moreButton +
			`<label class="bot-nhan4"><input type="checkbox" id="cbAck"> ${escHtml(window.t('cb.ack'))}</label></div>`
		);
	}

	// The card line "answers ...": audience, active hours and per-chat exceptions. An exception
	// running at another level must never be invisible.
	function audienceLine(bot) {
		let text = audienceSummary(bot);
		const hours = bot.gio_truc || {};
		if (hours.tu && hours.den) {
			text += ' · ' + window.t('cb.tt_gio_truc', { tu: hours.tu, den: hours.den });
			if (hours.tz) text += ` (${hours.tz.replace(/_/g, ' ')})`;
		}
		const exceptions = (bot.ngoai_le || []).length;
		return exceptions ? text + ' · ' + window.t('cb.tt_ngoai_le', { n: exceptions }) : text;
	}

	function replyModeLabel(mode) {
		if (mode === 'always') return window.t('cb.tl_moi_tin');
		if (mode === 'auto') return window.t('cb.tl_tu_danh_gia');
		return window.t('cb.tl_goi_ten');
	}
	function audienceSummary(bot) {
		const audience = bot.audience || 'nhom';
		const groupCount = (bot.groups || []).length;
		const peopleCount = (bot.people || []).length;
		const groupsPossible = botHasGroupChannel(bot);
		if (audience === 'all' && groupsPossible && bot.reply_when === 'auto')
			return window.t('cb2.tt_auto');
		let text;
		if (audience === 'all') {
			text = window.t('cb2.tt_all');
		} else if (audience === 'chon') {
			text = groupsPossible
				? window.t('cb2.tt_chon', { nguoi: peopleCount, nhom: groupCount })
				: window.t('cb2.tt_chon_ko_nhom', { nguoi: peopleCount });
		} else if (!groupsPossible) {
			text = window.t('cb2.tt_moi_nguoi');
		} else {
			text = groupCount ? window.t('cb2.tt_nhom', { nhom: groupCount }) : window.t('cb2.tt_rieng');
		}
		// The group speaking mode only means something when there are groups to speak in.
		if (groupsPossible && (audience === 'all' || groupCount)) {
			text += ' · ' + replyModeLabel(bot.reply_when);
		}
		return text;
	}

	// Time of day for today, day/month otherwise.
	function shortTime(seconds) {
		if (!seconds) return '';
		try {
			const when = new Date(seconds * 1000);
			if (when.toDateString() === new Date().toDateString()) {
				return when.toLocaleTimeString(uiLocale(), { hour: '2-digit', minute: '2-digit' });
			}
			return when.toLocaleDateString(uiLocale(), { day: '2-digit', month: '2-digit' });
		} catch (err) {
			return '';
		}
	}

	function accountSubline(account, channel) {
		const id = account.external_id
			? ' · ' + escHtml((channel.tien_to_ten || '') + account.external_id)
			: '';
		return `<small>${escHtml(channel.nhan)}${id}</small>`;
	}

	// An account another bot serves: greyed out, not tickable, naming that bot (and its brain when
	// it lives in another brain).
	function lockedAccountRow(account) {
		const channel = channelInfo(account.channel);
		const nameOfBrain = window.NaotaConversations && window.NaotaConversations.tenBrain;
		const otherBrain = account.bot_brain && account.bot_brain !== activeBrain();
		let note = escHtml(window.t('cb.tk_khoa', { bot: account.bot_name || '?' }));
		if (otherBrain) {
			const brainName = nameOfBrain ? nameOfBrain(account.bot_brain) : account.bot_brain;
			note += ' ' + escHtml(window.t('cb.tk_khoa_brain', { brain: brainName }));
		}
		return (
			'<div class="bot-tk bot-tk-khoa" aria-disabled="true">' +
			`<span class="bot-tk-logo">${channelLogo(account.channel, '18px')}</span>` +
			`<span class="bot-tk-chu"><b>${escHtml(account.label || channel.nhan)}</b>${accountSubline(account, channel)}` +
			`<small class="bot-tk-luu-y">${ic('lock')} ${note}</small>` +
			'</span></div>'
		);
	}

	function accountTickRow(account, ticked) {
		const channel = channelInfo(account.channel);
		const name = account.label || channel.nhan;
		// A personal account (personal Zalo) answers under the owner's own name: said at the moment of choosing.
		const personalNote =
			channel.kind === 'account'
				? `<small class="bot-tk-luu-y">${escHtml(window.t('cb.tk_ca_nhan_luu_y'))}</small>`
				: '';
		return (
			`<label class="bot-tk"><input type="checkbox" class="cb-tk-o" value="${escHtml(account.id)}"${ticked ? ' checked' : ''} data-k="${escHtml(account.channel)}" data-ten="${escHtml(name)}">` +
			`<span class="bot-tk-logo">${channelLogo(account.channel, '18px')}</span>` +
			`<span class="bot-tk-chu"><b>${escHtml(name)}</b>${accountSubline(account, channel)}${personalNote}</span></label>`
		);
	}

	// The accounts the bot may answer on: its own accounts (when editing) plus the free ones, then
	// the ones other bots hold, locked. `exact` is set on a redraw in the middle of the form: then
	// `preTicked` is the whole truth, otherwise an account the owner just unticked would come back.
	function accountChecklist(bot, preTicked, exact) {
		const own = (bot && bot.accounts) || [];
		const ownIds = new Set(own.map((account) => account.id));
		const offered = own.concat(page.freeAccounts.filter((account) => !ownIds.has(account.id)));
		const locked = page.takenAccounts
			.filter((account) => !ownIds.has(account.id))
			.map(lockedAccountRow)
			.join('');
		const lockedBox = locked ? `<div class="bot-tk-ds bot-tk-ds-khoa">${locked}</div>` : '';
		if (!offered.length)
			return `<div class="bot-trong-tk">${escHtml(window.t('cb.tk_chua_co'))}</div>` + lockedBox;
		const ticked = new Set(exact ? [] : own.map((account) => account.id));
		(preTicked || []).forEach((id) => ticked.add(id));
		const rows = offered.map((account) => accountTickRow(account, ticked.has(account.id))).join('');
		return `<div class="bot-tk-ds">${rows}</div>` + lockedBox;
	}

	// Opens the "add account" dialog of the Bot accounts tab (the token form lives only in
	// conversations.js), then reloads the free accounts and hands back the new account id so the
	// form can tick it straight away.
	function connectNewChannel(done) {
		const addAccount = window.NaotaConversations && window.NaotaConversations.themTaiKhoan;
		if (!addAccount) return alert(window.t('cb.chua_mo_duoc_kenh'));
		addAccount({
			onXong: async function (tk) {
				try {
					const data = await requestJson('/chatbots?brain=' + encodeURIComponent(activeBrain()));
					page.channels = data.kenh || page.channels;
					if (window.Icons && Icons.learnChannels) Icons.learnChannels(page.channels);
					page.freeAccounts = data.tai_khoan || [];
					page.takenAccounts = data.tai_khoan_ban || page.takenAccounts;
				} catch (err) {}
				// The reload may not see the new record yet (network, or the store lagging): add it by
				// hand, or the freshly connected account would appear nowhere.
				const newId = tk && tk.id;
				if (newId && !page.freeAccounts.some((account) => account.id === newId))
					page.freeAccounts.push(tk);
				done(newId ? newId : '');
			},
		});
	}

	// ------------------------------------------------------------------ bot form markup
	//
	// Creating a bot takes two steps. Step 1 asks one question, where the bot answers (which
	// accounts). Step 2 is the settings, one scrolling page of sections: who the bot is (name and
	// agent), who it answers, what it may do (permission level), active hours and timing, per-chat
	// exceptions, and the staff contact. Editing opens straight on step 2.

	// Starting values of the choices that are not plain fields.
	function initialChoices(bot) {
		const audience = (bot && bot.audience) || 'nhom';
		const replyWhen =
			bot && (bot.reply_when === 'auto' || bot.reply_when === 'always')
				? bot.reply_when
				: 'mention';
		// "Automate everything" is not stored as such: it is audience=all plus reply_when=auto picked
		// in one go, so a bot saved that way shows that card again.
		const card = audience === 'all' && replyWhen === 'auto' ? 'auto' : audience;
		// "Hard private question: stay quiet and tell me". Off until the owner ticks it.
		const escalate = !!(bot && bot.escalate_private);
		return { audience, level: (bot && bot.muc_quyen) || 'suggest', replyWhen, card, escalate };
	}

	function formStepOneHtml(bot, preTicked) {
		return (
			'<div class="cb-b" id="cbB1">' +
			// for= targets the list (not a control) so the (i) inside never becomes the label's control.
			`<label for="cbTkBox">${escHtml(window.t('cb.lb_tai_khoan'))}${infoToggle()}</label>` +
			`<div id="cbTkBox">${accountChecklist(bot, preTicked)}</div>` +
			infoPanel(escHtml(window.t('cb.hint_tai_khoan'))) +
			`<button class="s-btn-ghost bot-noi-kenh" type="button">${ic('plus')} ${escHtml(window.t('cb.noi_kenh_moi'))}</button>` +
			'</div>'
		);
	}

	// Who the bot is: its name, then its agent, picked from a search list (drawn by the agent picker).
	function formIdentitySection(bot, brainPath) {
		const slug = (bot && (bot.agent || {}).slug) || '';
		return (
			'<div class="bot-sec" id="cbAgSec">' +
			sectionHeader('bot', 'cb2.s_ai') +
			`<input id="cbName" value="${escHtml(bot ? bot.name : '')}" placeholder="${escHtml(window.t('cb.ph_ten'))}">` +
			`<input type="hidden" id="cbAgent" value="${escHtml(slug)}">` +
			'<div id="cbAgPick"></div>' +
			`<div class="bot-ag-need" id="cbAgNeed" hidden>${escHtml(window.t('cb2.ag_need'))}</div>` +
			`<div class="bot-nhac">${escHtml(window.t('cb2.s_ai_hint', { brain: brainPath }))}</div>` +
			'</div>'
		);
	}

	function chatPickerHtml() {
		return (
			'<div class="bot-pk" id="cbPk" style="display:none">' +
			'<div class="bot-pk-dauh">' +
			'<div class="bot-pk-cacthe">' +
			'<button type="button" class="bot-pk-the2" data-t="private"></button>' +
			'<button type="button" class="bot-pk-the2" data-t="group"></button>' +
			'</div>' +
			`<input id="cbPkQ" class="cb-pk-q" placeholder="${escHtml(window.t('cb2.pk_tim'))}">` +
			'</div>' +
			'<div class="bot-pk-than" id="cbPkBody"></div>' +
			'<div class="bot-pk-them2">' +
			`<input id="cbPkId" placeholder="${escHtml(window.t('cb2.pk_them_id'))}">` +
			`<button type="button" class="s-btn-ghost" id="cbPkAdd">${escHtml(window.t('cb2.pk_them'))}</button>` +
			'</div>' +
			'<div class="bot-nhac bot-pk-nhac" id="cbPkHint"></div>' +
			'</div>'
		);
	}

	// When the bot speaks up in groups, with the Telegram privacy fix, the reply-policy note and
	// the "typing..." switch for personal Zalo groups (unset counts as on).
	function replyModeHtml(bot, choices) {
		const modes = [
			{ v: 'mention', t: window.t('cb2.rw_mention') },
			{ v: 'auto', t: window.t('cb2.rw_auto') },
			{ v: 'always', t: window.t('cb2.rw_always') },
		];
		const policy = window.NaotaReplyPolicy;
		const typingOn = !bot || bot.group_typing !== false;
		return (
			'<div id="cbRwBox" style="display:none">' +
			'<div id="cbRwSeg">' +
			`<div class="bot-duoi">${escHtml(window.t('cb2.rw_lb'))}${infoToggle()}</div>` +
			segmented('cbRw', 'cbRw', modes, choices.replyWhen) +
			'<div class="chuthich-than" id="cbRwH" hidden></div>' +
			'</div>' +
			`<div class="bot-nhac cb-chi-tg" id="cbRwTg">${ic('triangle-alert')} <b>Telegram</b>: ${escHtml(window.t('cb2.rw_tg'))}</div>` +
			(policy ? policy.formHtml() : '') +
			'<div id="cbGtBox" style="display:none">' +
			`<label class="bot-gio-truc" for="cbGroupTyping"><input type="checkbox" id="cbGroupTyping"${typingOn ? ' checked' : ''}> ${escHtml(window.t('cb.group_typing'))}${infoToggle()}</label>` +
			infoPanel(escHtml(window.t('cb.hint_group_typing'))) +
			'</div>' +
			'</div>'
		);
	}

	// Who the bot answers: four radio cards, the consent tick for "everyone", the chat picker fed
	// by the inbox, and the group speaking mode.
	function formAudienceSection(bot, choices) {
		return (
			'<div class="bot-sec">' +
			sectionHeader('users', 'cb2.s_doituong') +
			// Why there are no group options; stays open, a missing option looked like a bug.
			'<div class="bot-nhac" id="cbKoNhom" hidden></div>' +
			'<div class="cb-rcs" id="cbRcs">' +
			audienceCard('auto', choices.card, 'cb2.aud_auto_t', 'cb2.aud_auto_d') +
			audienceCard('all', choices.card, 'cb2.aud_all_t', 'cb2.aud_all_d') +
			audienceCard('nhom', choices.card, 'cb2.aud_nhom_t', 'cb2.aud_nhom_d') +
			audienceCard('chon', choices.card, 'cb2.aud_chon_t', 'cb2.aud_chon_d') +
			'</div>' +
			'<label class="bot-nhan4 cb-ack-aud" id="cbAckAudBox" style="display:none"><input type="checkbox" id="cbAckAud"> ' +
			`<span id="cbAckAudT">${escHtml(window.t('cb2.aud_all_ack'))}</span></label>` +
			chatPickerHtml() +
			replyModeHtml(bot, choices) +
			'</div>'
		);
	}

	// The permission level is never folded away: it is read before the bot is created.
	function formLevelSection(choices) {
		return (
			'<div class="bot-sec">' +
			sectionHeader('shield', 'cb2.s_quyen') +
			levelPicker(choices.level) +
			`<div class="cb-muc-note">${levelNotice(choices.level)}</div>` +
			'</div>'
		);
	}

	const savedNumber = (value) => (value != null ? String(value) : '');

	// A number box on its own row: label, (i), the input, then the folded explanation.
	function numberRow(id, labelKey, max, placeholderKey, value, hintKey) {
		return (
			'<div class="bot-gio-truc">' +
			`<label for="${id}">${escHtml(window.t(labelKey))}${infoToggle()}` +
			` <input type="number" id="${id}" min="0" max="${max}" step="1" style="width:8em" placeholder="${escHtml(window.t(placeholderKey))}" value="${escHtml(value)}"></label>` +
			'</div>' +
			infoPanel(escHtml(window.t(hintKey)))
		);
	}

	function tickRow(id, ticked, labelKey, hintKey) {
		return (
			`<label class="bot-gio-truc" for="${id}"><input type="checkbox" id="${id}"${ticked ? ' checked' : ''}> ${escHtml(window.t(labelKey))}${infoToggle()}</label>` +
			infoPanel(escHtml(window.t(hintKey)))
		);
	}

	// Random reply delay: a range of seconds, so replies do not arrive with a machine rhythm.
	// Blank means the default 3 to 10.
	function replyDelayRow(bot) {
		const range = bot && bot.reply_delay_s;
		const box = (id, edge, placeholder, labelKey) =>
			`<input type="number" id="${id}" min="0" max="60" step="1" inputmode="numeric" placeholder="${placeholder}" ` +
			`aria-label="${escHtml(window.t(labelKey))}" value="${escHtml(range ? String(range[edge]) : '')}">`;
		return (
			'<div class="bot-gio-truc bot-delay-hang">' +
			`<label for="cbDelayMin">${escHtml(window.t('cb.reply_delay'))}${infoToggle()}</label>` +
			'<div class="bot-delay">' +
			box('cbDelayMin', 0, '3', 'cb.reply_delay_min') +
			`<span>${escHtml(window.t('cb.reply_delay_to'))}</span>` +
			box('cbDelayMax', 1, '10', 'cb.reply_delay_max') +
			`<span>${escHtml(window.t('cb.reply_delay_unit'))}</span>` +
			'</div>' +
			'</div>' +
			infoPanel(escHtml(window.t('cb.hint_reply_delay')))
		);
	}

	// Active hours and timing. Empty hours mean all day; outside them the bot is silent and the
	// message still reaches the inbox (an end before the start runs past midnight). Blank numbers
	// stay unset so saving never turns a channel default into an explicit value.
	function formTimingSection(bot, choices) {
		const hours = (bot && bot.gio_truc) || {};
		return (
			'<div class="bot-sec">' +
			withTrailing(sectionHeader('alarm-clock', 'cb.s_gio_truc')) +
			'<div class="bot-gio-truc">' +
			`<label>${escHtml(window.t('cb.gio_tu'))} <input type="time" id="cbGioTu" value="${escHtml(hours.tu || '')}"></label>` +
			`<label>${escHtml(window.t('cb.gio_den'))} <input type="time" id="cbGioDen" value="${escHtml(hours.den || '')}"></label>` +
			'</div>' +
			// Empty timezone = the system one from Settings, so the bot follows the owner's changes there.
			'<div class="bot-gio-truc">' +
			`<label>${escHtml(window.t('cb.duty_tz'))} <select id="cbGioTz">${timezoneOptions(hours.tz || '')}</select></label>` +
			'</div>' +
			infoPanel(escHtml(window.t('cb.hint_gio_truc'))) +
			// Minutes the bot stays out of a chat after a person typed into it by hand (0 = never).
			numberRow(
				'cbNhuongTay',
				'cb.nhuong_tay',
				240,
				'cb.ph_nhuong_tay',
				savedNumber(bot && bot.nhuong_tay_phut),
				'cb.hint_nhuong_tay',
			) +
			// Seconds of customer silence before answering, so a burst of messages gets one reply.
			numberRow(
				'cbQuietWait',
				'cb.quiet_wait',
				60,
				'cb.ph_quiet_wait',
				savedNumber(bot && bot.quiet_wait_s),
				'cb.hint_quiet_wait',
			) +
			replyDelayRow(bot) +
			tickRow('cbEscPrivate', choices.escalate, 'cb.esc_private', 'cb.hint_esc_private') +
			// What the customer reads while the shop checks; used only when the tick above is off.
			'<div id="cbHoldBox">' +
			`<label for="cbHoldText">${escHtml(window.t('cb.hold_text'))}${infoToggle()}</label>` +
			infoPanel(escHtml(window.t('cb.hint_hold_text'))) +
			`<textarea id="cbHoldText" rows="2" maxlength="300" placeholder="${escHtml(window.t('cb.ph_hold_text'))}">${escHtml((bot && bot.holding_text) || '')}</textarea>` +
			'</div>' +
			// Out of quota: answer with the next model in the Models order.
			tickRow(
				'cbQuotaFallback',
				bot && bot.quota_fallback,
				'cb.quota_fallback',
				'cb.hint_quota_fallback',
			) +
			// A customer who settles in a private chat gets a draft order filled in.
			tickRow(
				'cbAutoOrderDraft',
				bot && bot.auto_order_draft,
				'cb.auto_order_draft',
				'cb.hint_auto_order_draft',
			) +
			// A reply quoting a price the bot never saw waits for the owner as a draft.
			tickRow('cbPriceCheck', bot && bot.price_check, 'cb.price_check', 'cb.hint_price_check') +
			// "In stock" for an item the POS showed sold out waits for the owner as a draft.
			tickRow('cbStockCheck', bot && bot.stock_check, 'cb.stock_check', 'cb.hint_stock_check') +
			// Minutes between two owner bells of one chat; shown only when the bot may escalate.
			'<div class="bot-gio-truc" id="cbBellBox" style="display:none">' +
			`<label for="cbBellGap">${escHtml(window.t('cb.bell_gap'))}${infoToggle()}` +
			` <input type="number" id="cbBellGap" min="0" max="240" step="1" style="width:8em" placeholder="${escHtml(window.t('cb.ph_bell_gap'))}" value="${escHtml(savedNumber(bot && bot.bell_gap_min))}"></label>` +
			'</div>' +
			infoPanel(escHtml(window.t('cb.hint_bell_gap'))) +
			// Friend requests exist only on personal Zalo.
			'<div id="cbKbBox" style="display:none">' +
			tickRow('cbNhanKetBan', bot && bot.nhan_ket_ban, 'cb.nhan_ket_ban', 'cb.hint_nhan_ket_ban') +
			'</div>' +
			// Zalo labels (Family, Friends...) whose chats the bot never answers; personal Zalo only.
			'<div id="cbTagBox" style="display:none">' +
			`<label for="botNhanThem">${escHtml(window.t('cb.skip_tags'))}${infoToggle()}</label>` +
			infoPanel(escHtml(window.t('cb.hint_skip_tags'))) +
			'<div class="bot-nhan-ds" id="cbTagList"></div>' +
			`<input id="botNhanThem" placeholder="${escHtml(window.t('cb.ph_skip_tags'))}">` +
			'</div>' +
			'</div>'
		);
	}

	// One private chat (a relative on the owner's personal Zalo, say) at its own level and wait.
	// Chats are picked from the inbox, never typed, so each exception is tied to its account.
	function formExceptionsSection() {
		return (
			'<div class="bot-sec">' +
			withTrailing(sectionHeader('user', 'cb.s_ngoai_le')) +
			'<div class="bot-pk">' +
			'<div class="bot-pk-than" id="cbNlList"></div>' +
			'<div class="bot-pk-them2">' +
			`<input id="cbNlQ" class="cb-pk-q" placeholder="${escHtml(window.t('cb2.pk_tim'))}">` +
			'<select id="cbNlPick"></select>' +
			`<button type="button" class="s-btn-ghost" id="cbNlAdd">${escHtml(window.t('cb2.pk_them'))}</button>` +
			'</div>' +
			'</div>' +
			infoPanel(escHtml(window.t('cb.hint_ngoai_le'))) +
			'</div>'
		);
	}

	// The one chat the bot asks when only a person knows the answer (server/staff_requests.py).
	function formStaffSection() {
		return (
			'<div class="bot-sec">' +
			withTrailing(sectionHeader('headset', 'cb.s_staff')) +
			`<select id="cbStaff" class="cb-staff" aria-label="${escHtml(window.t('cb.s_staff'))}"></select>` +
			'<div class="bot-nhac" id="cbStaffNote" hidden></div>' +
			infoPanel(escHtml(window.t('cb.hint_staff'))) +
			'</div>'
		);
	}

	// ---- bot rules (start)
	// Telling customers they talk to an AI (Vietnam AI Law 134/2025) and the shop's data policy link.
	// The wording box is the sentence of the locked "ai_truth" rule: the shop may rewrite it, never
	// remove it. The server checks the wording and falls back to the sample when it is not valid.
	function formHonestySection(bot) {
		const own = (bot && bot.ai_disclosure_text) || '';
		const shop = (bot && bot.name) || window.t('cb.ai_shop_word');
		const sample = window.t('cb.ai_text_default', { shop: shop });
		const problem = (bot && bot.ai_disclosure_text_problem) || '';
		const problemLine = problem ? window.t('cb.ai_text_problem', { ly_do: problem }) : '';
		return (
			'<div class="bot-sec">' +
			withTrailing(sectionHeader('bot', 'cb.s_ai_honest')) +
			infoPanel(escHtml(window.t('cb.hint_ai_honest'))) +
			'<div class="bot-gio-truc cb-cot">' +
			`<label for="cbAiText">${escHtml(window.t('cb.ai_text'))}</label>` +
			'</div>' +
			`<textarea id="cbAiText" rows="2" maxlength="300" placeholder="${escHtml(sample)}">${escHtml(own)}</textarea>` +
			'<div class="cb-ai-lam">' +
			`<button type="button" class="s-btn-ghost" id="cbAiReset">${ic('undo-2')} ${escHtml(window.t('cb.ai_text_reset'))}</button>` +
			'</div>' +
			`<div class="bot-nhac bot-canh" id="cbAiCheck" role="status"${problemLine ? '' : ' hidden'}>${escHtml(problemLine)}</div>` +
			'<div class="bot-gio-truc cb-cot">' +
			`<label for="cbPrivacyLink">${escHtml(window.t('cb.privacy_link'))}${infoToggle()}</label>` +
			`<input type="url" id="cbPrivacyLink" maxlength="300" placeholder="${escHtml(window.t('cb.privacy_link_ph'))}" value="${escHtml((bot && bot.privacy_link) || '')}">` +
			'</div>' +
			infoPanel(escHtml(window.t('cb.hint_privacy_link'))) +
			'</div>'
		);
	}

	// Built-in rules every customer bot follows, in display order. Each can be switched off per bot
	// except "ai_truth": the AI law binds the maker of the software, so that one stays on and only
	// its wording (the box above) can change. Ids must match GET /chatbots/rules on the server.
	const BOT_RULES = [
		{ id: 'ai_truth', locked: true },
		{ id: 'ai_first_message' },
		{ id: 'reply_language' },
		{ id: 'zalo_personal_quiet' },
		{ id: 'group_quiet' },
		{ id: 'call_owner' },
		{ id: 'honest_delivery' },
		{ id: 'send_images' },
		{ id: 'split_messages' },
		{ id: 'reactions' },
	];
	const SWITCHABLE_RULES = BOT_RULES.filter((rule) => !rule.locked).map((rule) => rule.id);

	// The OFF ids of a bot, limited to rules the page knows. A locked rule is never off.
	function rulesOffOf(bot) {
		const list = (bot && Array.isArray(bot.rules_off) && bot.rules_off) || [];
		return SWITCHABLE_RULES.filter((id) => list.indexOf(id) >= 0);
	}

	function ruleRowHtml(rule, off) {
		const key = 'cb.rule_' + rule.id;
		const name = `<b class="cb-luat-ten">${escHtml(window.t(key))}</b>`;
		const control = rule.locked
			? `<span class="cb-luat-khoa">${ic('lock')} ${escHtml(window.t('cb.rule_locked'))}</span>`
			: `<input type="checkbox" id="cbRule_${rule.id}" data-rule="${rule.id}"${off ? '' : ' checked'}>`;
		const marker = rule.locked
			? ''
			: `<span class="cb-luat-tat" data-rule-off="${rule.id}"${off ? '' : ' hidden'}>${escHtml(window.t('cb.rule_off_mark'))}</span>`;
		const head = rule.locked
			? `<div class="cb-luat-dong">${name}${control}${infoToggle()}</div>`
			: `<label class="cb-luat-dong" for="cbRule_${rule.id}">${control} ${name}${marker}${infoToggle()}</label>`;
		return (
			`<div class="cb-luat${off ? ' is-off' : ''}${rule.locked ? ' is-locked' : ''}" data-rule-row="${rule.id}">` +
			head +
			`<div class="bot-nhac">${escHtml(window.t(key + '_sub'))}</div>` +
			infoPanel(escHtml(window.t(key + '_info'))) +
			'</div>'
		);
	}

	function formRulesSection(bot) {
		const off = rulesOffOf(bot);
		return (
			'<div class="bot-sec" id="cbRules">' +
			withTrailing(sectionHeader('list-checks', 'cb.s_rules')) +
			infoPanel(escHtml(window.t('cb.hint_rules'))) +
			BOT_RULES.map((rule) => ruleRowHtml(rule, off.indexOf(rule.id) >= 0)).join('') +
			'</div>'
		);
	}

	// Switching a rule off asks first, with that rule's own risk; Cancel puts the switch back on.
	// Switching back on needs no question.
	function wireRulesSection(box, ask) {
		const confirmOff = ask || ((text) => confirm(text));
		box.querySelectorAll('input[data-rule]').forEach((tick) => {
			tick.addEventListener('change', () => {
				const id = tick.getAttribute('data-rule');
				if (!tick.checked) {
					const text =
						window.t('cb.rule_' + id + '_off') + '\n\n' + window.t('cb.rule_off_ask');
					if (!confirmOff(text)) tick.checked = true;
				}
				const row = box.querySelector(`[data-rule-row="${id}"]`);
				const marker = box.querySelector(`[data-rule-off="${id}"]`);
				if (row) row.classList.toggle('is-off', !tick.checked);
				if (marker) marker.hidden = tick.checked;
			});
		});
	}

	// The full list of OFF ids, sent on every save ("[]" means all on).
	function readRulesOff(box) {
		const off = [];
		box.querySelectorAll('input[data-rule]').forEach((tick) => {
			const id = tick.getAttribute('data-rule');
			if (!tick.checked && SWITCHABLE_RULES.indexOf(id) >= 0) off.push(id);
		});
		return off;
	}

	// Card marker: "2 rules off", or '' when every rule is on.
	function rulesOffChip(bot) {
		const count = rulesOffOf(bot).length;
		if (!count) return '';
		return `<span class="bot-canh cb-luat-tat-the" title="${escHtml(window.t('cb.rules_off_tip'))}">${ic('list-checks')} ${escHtml(window.t('cb.rules_off_count', { count }))}</span>`;
	}

	// The wording box: "Use the sample" empties it, and each pause in typing asks the server whether
	// the sentence still says it is an AI. Only the latest answer is shown.
	function wireHonestySection(box, post) {
		const text = box.querySelector('#cbAiText');
		const note = box.querySelector('#cbAiCheck');
		const reset = box.querySelector('#cbAiReset');
		if (!text || !note) return;
		const send = post || ((fields) => postForm('/chatbots/ai-wording-check', fields));
		let timer = null;
		let asked = 0;
		const show = (line) => {
			note.textContent = line;
			note.hidden = !line;
		};
		const check = async () => {
			const value = text.value.trim();
			const mine = ++asked;
			if (!value) return show('');
			try {
				const answer = await send({ text: value });
				if (mine !== asked) return;
				const bad = answer && answer.valid === false;
				show(bad ? window.t('cb.ai_text_bad', { ly_do: answer.reason || '' }) : '');
			} catch (err) {
				// A failed check says nothing; the server checks again on save.
				if (mine === asked) show('');
			}
		};
		text.addEventListener('input', () => {
			clearTimeout(timer);
			timer = setTimeout(check, 400);
		});
		if (reset)
			reset.addEventListener('click', () => {
				clearTimeout(timer);
				text.value = '';
				asked++;
				show('');
			});
	}
	// ---- bot rules (end)

	// The whole dialog. The bot answers each customer in the language they write, so there is no
	// language picker (and no "Advanced" fold, which only held that picker).
	function botFormHtml(bot, choices, preTicked, brainPath) {
		const editing = !!bot;
		// New bots start switched off, and the note under the buttons says so.
		const offWord = `<b>${escHtml(window.t('cb.tao_xong_tat'))}</b>`;
		const createdNote = editing
			? ''
			: `<div class="bot-nhac" id="cbTaoXong">${escHtml(window.t('cb.tao_xong_1'))} ${offWord}${escHtml(window.t('cb.tao_xong_2'))}</div>`;
		return (
			'<div class="bot-hop2"><div class="bot-phieu bot-wizard">' +
			'<div class="bot-phieu-dauh">' +
			`<h3>${escHtml(editing ? window.t('cb.sua_bot') : window.t('cb.bot_moi'))}</h3>` +
			(editing ? '' : '<span class="bot-buoc2" id="cbBuoc"></span>') +
			'</div>' +
			formStepOneHtml(bot, preTicked) +
			'<div class="cb-b" id="cbB2">' +
			// Where the bot answers (step 1) with a Change button back to it, filled by the summary.
			'<div class="bot-sec bot-sec0 bot-tom" id="cbTom"></div>' +
			formIdentitySection(bot, brainPath) +
			formAudienceSection(bot, choices) +
			formLevelSection(choices) +
			formTimingSection(bot, choices) +
			formExceptionsSection() +
			formStaffSection() +
			formHonestySection(bot) +
			formRulesSection(bot) +
			'</div>' +
			'<div class="bot-phieu-lam">' +
			'<button class="s-btn-ghost" id="cbLui" type="button"></button>' +
			'<button class="s-btn" id="cbTien" type="button"></button>' +
			'</div>' +
			createdNote +
			'</div></div>'
		);
	}

	// ------------------------------------------------------------------ bot form behaviour
	//
	// Each part of the form is a small controller built on a shared `form` context: the dialog
	// node, the bot being edited (or null), the ticked accounts and a few readers.

	const sameChat = (accountId, chatId) => accountId + '\n' + chatId;
	const splitChatKey = (key) => key.split('\n');
	const findChat = (chats, accountId, chatId) =>
		chats.find((chat) => chat.tk === accountId && chat.id === chatId);

	function agentFace(agent, size) {
		const avatars = window.NaotaAvatar;
		if (agent && agent.slug && avatars && avatars.html) {
			try {
				return avatars.html({ slug: agent.slug, avatar: agent.avatar || undefined }, size, 'idle');
			} catch (err) {
				// fall back to the initial letter
			}
		}
		const initial = String((agent && (agent.name || agent.slug)) || '?').trim()[0] || '?';
		return `<span class="bot-nl-av">${escHtml(initial.toUpperCase())}</span>`;
	}

	// The agent of the bot. The hidden #cbAgent holds the chosen slug. Nothing is pre-chosen on a
	// new bot; "+ Choose an agent" opens a search (same matching as agent-picker.js) with one row
	// per agent, and the chosen one is a card with Edit and Change.
	function createAgentPicker(form, initialAgents) {
		const { box } = form;
		let agents = initialAgents;
		let searching = false;
		let query = '';
		const slugInput = () => box.querySelector('#cbAgent');
		const agentBySlug = (slug) => agents.find((agent) => agent.slug === slug) || null;

		function matching(text) {
			const picker = window.NaotaAgentPicker;
			if (!picker || !picker.filterItems) return agents.slice();
			const items = agents.map((agent) => ({
				value: agent.slug,
				name: agent.name || agent.slug,
				desc: agent.role || '',
				a: agent,
			}));
			return picker.filterItems(items, text).map((item) => item.a);
		}

		function resultRow(agent) {
			const name = agent.name || agent.slug;
			return (
				`<div role="listitem"><button type="button" class="bot-nl-hit bot-ag-hit" data-slug="${escHtml(agent.slug)}" aria-label="${escHtml(window.t('cb2.ag_pick_ten', { name }))}">` +
				`<span class="bot-ag-mat2">${agentFace(agent, 36)}</span>` +
				`<span class="bot-nl-ai"><span class="bot-nl-ten">${escHtml(name)}</span>` +
				(agent.role ? `<small>${escHtml(agent.role)}</small>` : '') +
				'</span></button></div>'
			);
		}

		function drawResults() {
			const out = box.querySelector('#cbAgRes');
			if (!out) return;
			const chosen = slugInput().value;
			const found = matching(query).filter((agent) => agent.slug !== chosen);
			let emptyText = '';
			if (!agents.length) emptyText = window.t('cb2.ag_none');
			else if (!found.length)
				emptyText = query ? window.t('cb2.ag_none_q', { q: query }) : window.t('cb2.ag_only_one');
			// Creating an agent is always the last row; it leaves for the Partners page, closing the form first.
			const createRow =
				'<div role="listitem"><button type="button" class="bot-nl-hit bot-ag-moi" id="cbNewAgent">' +
				`<span class="bot-nl-cong2">${ic('plus')}</span>` +
				`<span class="bot-nl-ai"><span class="bot-nl-ten">${escHtml(window.t('cb.tao_agent'))}</span>` +
				`<small>${escHtml(window.t('cb2.ag_new_sub'))}</small></span></button></div>`;
			out.innerHTML =
				(emptyText
					? `<div class="bot-nl-trong">${escHtml(emptyText)}</div>`
					: found.map(resultRow).join('')) + createRow;
			out.querySelectorAll('.bot-ag-hit').forEach((hit) => {
				hit.onclick = () => choose(hit.dataset.slug);
			});
			out.querySelector('#cbNewAgent').onclick = () => {
				form.close();
				try {
					window.NaotaNav.go('workspace');
				} catch (err) {}
			};
		}

		function chosenCard(slug) {
			if (!slug) return '';
			const agent = agentBySlug(slug);
			const subtitle = agent ? agent.role || '' : window.t('cb2.ag_missing');
			let buttons = '';
			if (!searching) {
				const editLabel = escHtml(window.t('cb.sua_agent'));
				if (agent) {
					buttons += `<button type="button" class="s-btn-ghost bot-ag-doi" id="cbEditAgent" title="${editLabel}" aria-label="${editLabel}">${ic('pencil')}</button>`;
				}
				buttons += `<button type="button" class="s-btn-ghost bot-ag-doi" id="cbAgDoi">${escHtml(window.t('cb.doi'))}</button>`;
			}
			return (
				'<div class="bot-ag-the3">' +
				`<span class="bot-ag-mat2">${agentFace(agent || { slug, name: slug }, 44)}</span>` +
				`<span class="bot-nl-ai"><span class="bot-nl-ten">${escHtml(agent ? agent.name || slug : slug)}</span>` +
				`<small${agent ? '' : ' class="bot-canh"'}>${escHtml(subtitle)}</small></span>` +
				buttons +
				'</div>'
			);
		}

		function searchHtml() {
			const placeholder = escHtml(window.t('cb2.ag_find_ph'));
			const closeLabel = escHtml(window.t('cb.nl_close'));
			return (
				'<div class="bot-nl-tim3 bot-ag-tim3">' +
				`<div class="bot-nl-thanh">${ic('search')}` +
				`<input type="text" id="cbAgQ" class="cb-nl-q" autocomplete="off" enterkeyhint="search" placeholder="${placeholder}" aria-label="${placeholder}">` +
				`<button type="button" class="bot-nl-dong" id="cbAgClose" title="${closeLabel}" aria-label="${closeLabel}">${ic('x')}</button>` +
				'</div>' +
				'<div class="bot-nl-kq" id="cbAgRes" role="list"></div>' +
				'</div>'
			);
		}

		function wireSearch(host) {
			const input = host.querySelector('#cbAgQ');
			if (!input) return;
			input.value = query;
			input.oninput = function () {
				query = this.value.trim();
				drawResults();
			};
			// Escape closes only the search, not the form; Enter picks the first hit and never submits.
			input.onkeydown = (ev) => {
				if (ev.key === 'Escape') {
					ev.preventDefault();
					ev.stopPropagation();
					closeSearch();
				} else if (ev.key === 'Enter') {
					ev.preventDefault();
					const first = box.querySelector('#cbAgRes .bot-ag-hit');
					if (first) choose(first.dataset.slug);
				}
			};
			host.querySelector('#cbAgClose').onclick = () => closeSearch();
			drawResults();
		}

		function draw() {
			const host = box.querySelector('#cbAgPick');
			const slug = slugInput().value;
			let tail = '';
			if (searching) tail = searchHtml();
			else if (!slug)
				tail = `<button type="button" class="s-btn-ghost cb-nl-open" id="cbAgOpen">${ic('plus')} ${escHtml(window.t('cb2.ag_choose'))}</button>`;
			host.innerHTML = chosenCard(slug) + tail;
			const opener = host.querySelector('#cbAgOpen') || host.querySelector('#cbAgDoi');
			if (opener) opener.onclick = () => openSearch();
			const editButton = host.querySelector('#cbEditAgent');
			if (editButton) editButton.onclick = () => editAgentInPlace(slug);
			wireSearch(host);
			form.refreshNextButton();
		}

		function openSearch() {
			searching = true;
			query = '';
			draw();
			const input = box.querySelector('#cbAgQ');
			if (input) input.focus();
		}
		function closeSearch() {
			searching = false;
			draw();
			const back = box.querySelector('#cbAgOpen') || box.querySelector('#cbAgDoi');
			if (back) back.focus();
		}
		function choose(slug) {
			slugInput().value = slug || '';
			box.querySelector('#cbAgNeed').hidden = true;
			searching = false;
			draw();
		}

		// Edit uses the Assistants page editor. It sits under this dialog, so the dialog hides while
		// the editor is open and comes back untouched; a renamed agent shows its new name.
		function editAgentInPlace(slug) {
			const studio = window.NaotaStudio;
			const editor = document.getElementById('xuong2Trinhsua');
			if (!slug || !studio || !studio.editAgent || !editor) return;
			let editorSeen = false;
			const watcher = new MutationObserver(() => {
				const open = editor.classList.contains('open');
				if (open && !editorSeen) {
					editorSeen = true;
					box.style.display = 'none';
				} else if (!open && editorSeen) {
					watcher.disconnect();
					box.style.display = '';
				}
			});
			watcher.observe(editor, { attributes: true, attributeFilter: ['class'] });
			const onSaved = () => {
				fetchAgents(form.brainPath).then((fresh) => {
					if (!box.parentNode) return;
					agents = fresh;
					draw();
				});
			};
			Promise.resolve(studio.editAgent({ slug }, { onSaved })).catch(() => {
				if (!editorSeen) watcher.disconnect();
			});
		}

		return { draw, openSearch, isSearching: () => searching, slug: () => slugInput().value };
	}

	// Raising the level redraws the warning at once, with the consent tick cleared: a tick given for
	// "Can write" must not carry over to "Full power" unread.
	function wireLevelPicker(form) {
		const { box } = form;
		const note = box.querySelector('.cb-muc-note');
		const wireMoreButton = () => {
			const more = note.querySelector('.bot-xem3-du');
			if (!more) return;
			more.onclick = () => {
				note.querySelectorAll('.cb-more').forEach((item) => {
					item.hidden = false;
				});
				more.style.display = 'none';
			};
		};
		box.querySelectorAll('input[name="cbMuc"]').forEach((radio) => {
			radio.onchange = () => {
				form.paintChoice('cbMuc');
				note.innerHTML = levelNotice(form.choice('cbMuc'));
				wireMoreButton();
			};
		});
		wireMoreButton();
	}

	// Zalo labels whose chats the bot skips. `ticked` (name -> bool) is the truth of the form; the
	// server only suggests names, and a saved name the account lost stays listed to be unticked.
	function createLabelFilter(form) {
		const { box, bot } = form;
		const ticked = {};
		((bot && bot.skip_labels) || []).forEach((name) => {
			ticked[name] = true;
		});
		let offered = [];
		let supported = true;
		let loadedFor = '';

		function draw() {
			const list = box.querySelector('#cbTagList');
			const names = offered.slice();
			Object.keys(ticked).forEach((name) => {
				if (!names.includes(name)) names.push(name);
			});
			if (!names.length) {
				const key = supported ? 'cb.skip_tags_none' : 'cb.skip_tags_old';
				list.innerHTML = `<div class="bot-pk-rong">${escHtml(window.t(key))}</div>`;
				return;
			}
			list.innerHTML = names
				.map(
					(name) =>
						`<label class="bot-pk-li"><input type="checkbox" data-tag="${escHtml(name)}"${ticked[name] ? ' checked' : ''}><span class="bot-pk-so">${escHtml(name)}</span></label>`,
				)
				.join('');
			list.querySelectorAll('input[type=checkbox]').forEach((tick) => {
				tick.onchange = () => {
					ticked[tick.dataset.tag] = tick.checked;
				};
			});
		}

		async function refresh() {
			const ids = form.accountIds().join(',');
			if (ids === loadedFor) return; // same accounts, the list is already there
			loadedFor = ids;
			try {
				const query =
					'/chatbots/zalo-labels?account_ids=' +
					encodeURIComponent(ids) +
					(form.editing ? '&bot_id=' + encodeURIComponent(bot.id) : '');
				const data = await requestJson(query);
				if (ids !== loadedFor) return;
				offered = data.labels || [];
				supported = data.supported !== false;
			} catch (err) {
				offered = [];
				supported = false;
			}
			draw();
		}

		function serialize() {
			const names = Object.keys(ticked).filter((name) => ticked[name]);
			const typed = (box.querySelector('#botNhanThem') || {}).value || '';
			for (const raw of typed.split(',')) {
				const name = raw.trim();
				if (name && !names.includes(name)) names.push(name);
			}
			return JSON.stringify(names);
		}

		return { refresh, serialize };
	}

	// The people and groups the bot answers, picked from the inbox. `picked` is the truth of the
	// form; the list the server sends is only something to pick from.
	function createChatPicker(form) {
		const { box, bot } = form;
		const picked = { group: {}, private: {} };
		((bot && bot.groups) || []).forEach((id) => {
			picked.group[id] = true;
		});
		((bot && bot.people) || []).forEach((id) => {
			picked.private[id] = true;
		});
		let tab = null;
		let chats = [];
		let query = '';
		let generation = 0;
		let debounce = null;
		// Names of every chat seen while the form is open, so a ticked row the current page of
		// results lacks still shows a name instead of a bare id.
		const knownNames = {};

		const pickedIds = (kind) => Object.keys(picked[kind]).filter((id) => picked[kind][id]);

		function drawTabs() {
			box.querySelectorAll('.bot-pk-the2').forEach((button) => {
				const kind = button.dataset.t;
				const count = pickedIds(kind).length;
				button.textContent =
					window.t(kind === 'group' ? 'cb2.pk_nhom' : 'cb2.pk_nguoi') + (count ? ' ' + count : '');
				button.classList.toggle('on', kind === tab);
			});
		}

		function draw() {
			const body = box.querySelector('#cbPkBody');
			const rows = chats.filter((chat) => chat.loai === tab);
			// An id added by hand that the inbox does not know must still show, to be unticked.
			for (const id of Object.keys(picked[tab])) {
				if (picked[tab][id] && !rows.some((chat) => chat.id === id)) {
					rows.push({ id, ten: knownNames[id] || id, loai: tab, luc: 0, cho: false });
				}
			}
			drawTabs();
			if (!rows.length) {
				body.innerHTML = `<div class="bot-pk-rong">${escHtml(window.t('cb2.pk_rong'))}</div>`;
				return;
			}
			body.innerHTML = rows
				.map((chat) => {
					const side = chat.cho
						? `<span class="bot-bd">${escHtml(window.t('cb2.pk_cho'))}</span>`
						: `<small>${escHtml(shortTime(chat.luc))}</small>`;
					return `<label class="bot-pk-li"><input type="checkbox" data-id="${escHtml(chat.id)}"${picked[tab][chat.id] ? ' checked' : ''}><span class="bot-pk-so">${escHtml(chat.ten || chat.id)}</span>${side}</label>`;
				})
				.join('');
			body.querySelectorAll('input[type=checkbox]').forEach((tick) => {
				tick.onchange = () => {
					picked[tab][tick.dataset.id] = tick.checked;
					drawTabs();
				};
			});
		}

		async function reload() {
			clearTimeout(debounce);
			const mine = ++generation;
			const ids = form.accountIds().join(',');
			chats = [];
			drawTabs();
			if (!ids) {
				draw();
				return;
			}
			box.querySelector('#cbPkBody').innerHTML =
				`<div class="bot-pk-rong">${escHtml(window.t('cb2.pk_dang_tai'))}</div>`;
			const tickedNow = pickedIds('group').concat(pickedIds('private')).slice(0, 300).join(',');
			const params = [
				'account_ids=' + encodeURIComponent(ids),
				form.editing ? 'bot_id=' + encodeURIComponent(bot.id) : '',
				'chat_type=' + encodeURIComponent(tab),
				'q=' + encodeURIComponent(query),
				'limit=' + (tab === 'group' ? 5000 : 80), // every group; people are found by name
				tickedNow ? 'chon=' + encodeURIComponent(tickedNow) : '',
			];
			try {
				const data = await requestJson('/chatbots/chats?' + params.filter(Boolean).join('&'));
				if (mine !== generation) return; // a newer load is under way
				chats = data.chats || [];
				for (const [id, name] of Object.entries(data.ten || {})) if (name) knownNames[id] = name;
				for (const chat of chats)
					if (chat.ten && chat.ten !== chat.id) knownNames[chat.id] = chat.ten;
			} catch (err) {
				if (mine !== generation) return;
				chats = [];
			}
			draw();
		}

		// Stops a pending or running load when the picker is hidden.
		function cancel() {
			clearTimeout(debounce);
			++generation;
		}

		function refreshHint() {
			const audience = form.choice('cbAud') || form.initial.card;
			const asksGroups = audience === 'nhom' || tab === 'group';
			box.querySelector('#cbPkHint').textContent = window.t(
				asksGroups ? 'cb2.pk_goi_nhom' : 'cb2.pk_goi_nguoi',
			);
		}

		box.querySelectorAll('.bot-pk-the2').forEach((button) => {
			button.onclick = () => {
				if (tab === button.dataset.t) return;
				tab = button.dataset.t;
				refreshHint();
				reload();
			};
		});
		box.querySelector('#cbPkQ').oninput = function () {
			query = this.value.trim();
			++generation;
			clearTimeout(debounce);
			debounce = setTimeout(reload, 250);
		};
		box.querySelector('#cbPkAdd').onclick = () => {
			const input = box.querySelector('#cbPkId');
			const id = input.value.trim();
			if (!id) return;
			picked[tab][id] = true;
			input.value = '';
			draw();
		};

		return {
			pickedIds,
			reload,
			cancel,
			refreshHint,
			getTab: () => tab,
			setTab: (kind) => {
				tab = kind;
			},
		};
	}

	// Per-chat exceptions: rows { account_id, chat_id, ten, muc_quyen, cho_giay }.
	function createExceptionEditor(form) {
		const { box, bot } = form;
		const rows = ((bot && bot.ngoai_le) || []).map((row) => Object.assign({}, row));
		let candidates = [];
		let query = '';
		let generation = 0;
		let debounce = null;
		const keyOf = (row) => sameChat(row.account_id, row.chat_id);

		function drawRows() {
			const list = box.querySelector('#cbNlList');
			if (!rows.length) {
				list.innerHTML = `<div class="bot-pk-rong">${escHtml(window.t('cb.nl_rong'))}</div>`;
				return;
			}
			const levels = levelChoices();
			list.innerHTML = rows
				.map((row, index) => {
					const options = levels
						.map(
							(level) =>
								`<option value="${escHtml(level.id)}"${level.id === row.muc_quyen ? ' selected' : ''}>${escHtml(level.nhan)}</option>`,
						)
						.join('');
					const wait = row.cho_giay == null ? '' : escHtml(String(row.cho_giay));
					return (
						`<div class="bot-pk-li" data-i="${index}"><span class="bot-pk-so">${escHtml(row.ten || row.chat_id)} <small>${escHtml(form.accountName(row.account_id))}</small></span>` +
						`<select class="cb-nl-muc">${options}</select>` +
						`<input class="cb-nl-cho" type="number" min="0" max="60" style="width:70px" placeholder="${escHtml(window.t('cb.ph_nl_cho'))}" value="${wait}">` +
						`<button type="button" class="s-btn-ghost cb-nl-xoa">${escHtml(window.t('cb.nl_bo'))}</button></div>`
					);
				})
				.join('');
			list.querySelectorAll('.bot-pk-li').forEach((line) => {
				const row = rows[+line.dataset.i];
				line.querySelector('.cb-nl-muc').onchange = function () {
					row.muc_quyen = this.value;
				};
				line.querySelector('.cb-nl-cho').oninput = function () {
					const text = this.value.trim();
					row.cho_giay = text === '' ? null : +text;
				};
				line.querySelector('.cb-nl-xoa').onclick = () => {
					rows.splice(+line.dataset.i, 1);
					drawRows();
					drawChoices();
				};
			});
		}

		function drawChoices() {
			const taken = new Set(rows.map(keyOf));
			const free = candidates.filter((chat) => !taken.has(sameChat(chat.tk, chat.id)));
			box.querySelector('#cbNlPick').innerHTML = free.length
				? free
						.map(
							(chat) =>
								`<option value="${escHtml(sameChat(chat.tk, chat.id))}">${escHtml((chat.ten || chat.id) + ' · ' + form.accountName(chat.tk))}</option>`,
						)
						.join('')
				: `<option value="">${escHtml(window.t('cb2.pk_rong'))}</option>`;
		}

		async function reload() {
			const ids = form.accountIds().join(',');
			const mine = ++generation;
			if (!ids) {
				candidates = [];
				drawChoices();
				return;
			}
			try {
				const data = await requestJson(
					'/chatbots/chats?account_ids=' +
						encodeURIComponent(ids) +
						'&chat_type=private&q=' +
						encodeURIComponent(query) +
						'&limit=80',
				);
				if (mine !== generation) return;
				// Private chats tied to an account only: an exception without one could never match.
				candidates = (data.chats || []).filter((chat) => chat.loai === 'private' && chat.tk);
			} catch (err) {
				if (mine !== generation) return;
				candidates = [];
			}
			drawChoices();
		}

		box.querySelector('#cbNlQ').oninput = function () {
			query = this.value.trim();
			clearTimeout(debounce);
			debounce = setTimeout(reload, 250);
		};
		box.querySelector('#cbNlAdd').onclick = () => {
			const value = box.querySelector('#cbNlPick').value;
			if (!value) return;
			const [accountId, chatId] = splitChatKey(value);
			const chat = findChat(candidates, accountId, chatId) || {};
			// A new exception starts at the bot's own level; the owner moves it on purpose.
			rows.push({
				account_id: accountId,
				chat_id: chatId,
				ten: chat.ten && chat.ten !== chatId ? chat.ten : '',
				muc_quyen: (bot && bot.muc_quyen) || 'suggest',
				cho_giay: null,
			});
			drawRows();
			drawChoices();
		};
		drawRows();

		return { rows, keyOf, reload };
	}

	// Staff contact: { account_id, chat_id, chat_type, name } or null, on personal Zalo or Telegram.
	// The saved chat stays listed even when the loaded page lacks it. The server only offers
	// `ask_staff` at Full power, so below that a note says why it will not work yet.
	const STAFF_CHANNELS = ['zalo_personal', 'telegram'];
	function createStaffPicker(form) {
		const { box, bot } = form;
		let current =
			bot && bot.staff_contact && bot.staff_contact.chat_id
				? Object.assign({}, bot.staff_contact)
				: null;
		let chats = [];
		let generation = 0;
		const select = () => box.querySelector('#cbStaff');
		const accounts = () =>
			form.accounts().filter((account) => STAFF_CHANNELS.includes(account.channel));

		function drawNote() {
			const note = box.querySelector('#cbStaffNote');
			let text = '';
			if (!accounts().length) text = window.t('cb.staff_no_channel');
			else if (select().value && (form.choice('cbMuc') || 'suggest') !== 'full')
				text = window.t('cb.staff_need_full');
			note.textContent = text;
			note.hidden = !text;
		}

		function draw() {
			const usable = accounts();
			const usableIds = new Set(usable.map((account) => account.id));
			const rows = chats.filter((chat) => usableIds.has(chat.tk));
			const currentKey =
				current && usableIds.has(current.account_id)
					? sameChat(current.account_id, current.chat_id)
					: '';
			if (currentKey && !rows.some((chat) => sameChat(chat.tk, chat.id) === currentKey)) {
				rows.unshift({
					tk: current.account_id,
					id: current.chat_id,
					ten: current.name,
					loai: current.chat_type,
				});
			}
			const options = rows
				.map((chat) => {
					const key = sameChat(chat.tk, chat.id);
					let label = chat.ten || chat.id;
					if (chat.loai === 'group') label += ' · ' + window.t('cb.staff_group');
					if (usable.length > 1) label += ' · ' + form.accountName(chat.tk);
					return `<option value="${escHtml(key)}"${key === currentKey ? ' selected' : ''}>${escHtml(label)}</option>`;
				})
				.join('');
			select().innerHTML =
				`<option value="">${escHtml(window.t('cb.staff_none'))}</option>` + options;
			select().disabled = !usable.length;
			drawNote();
		}

		async function reload() {
			const ids = accounts()
				.map((account) => account.id)
				.join(',');
			const mine = ++generation;
			if (!ids) {
				chats = [];
				draw();
				return;
			}
			try {
				const data = await requestJson(
					'/chatbots/chats?account_ids=' + encodeURIComponent(ids) + '&limit=200',
				);
				if (mine !== generation) return;
				// The contact lives on one account, so rows without one are useless here.
				chats = (data.chats || []).filter((chat) => chat.tk);
			} catch (err) {
				if (mine !== generation) return;
				chats = [];
			}
			draw();
		}

		select().onchange = function () {
			if (!this.value) {
				current = null;
			} else {
				const [accountId, chatId] = splitChatKey(this.value);
				let chat = findChat(chats, accountId, chatId);
				if (!chat) {
					const isSaved = current && current.account_id === accountId && current.chat_id === chatId;
					chat = isSaved ? { ten: current.name, loai: current.chat_type } : {};
				}
				current = {
					account_id: accountId,
					chat_id: chatId,
					chat_type: chat.loai === 'group' ? 'group' : 'private',
					name: chat.ten && chat.ten !== chatId ? chat.ten : '',
				};
			}
			drawNote();
		};
		box
			.querySelectorAll('input[name="cbMuc"]')
			.forEach((radio) => radio.addEventListener('change', drawNote));

		// The contact is saved only while its account is still ticked; "" clears it.
		function serialize() {
			if (!current || !accounts().some((account) => account.id === current.account_id)) return '';
			return JSON.stringify(current);
		}

		return { reload, serialize };
	}

	const REPLY_MODE_HINTS = {
		mention: 'cb2.rw_mention_h',
		auto: 'cb2.rw_auto_h',
		always: 'cb2.rw_always_h',
	};

	async function openBotForm(bot, preset) {
		const editing = !!bot;
		const brainPath = activeBrain(); // the open brain is the bot's brain, never asked
		const agents = await fetchAgents(brainPath);
		const preTicked = preset && preset.account_id ? [preset.account_id] : [];
		const initial = initialChoices(bot);
		const { overlay: box, close } = mountModal(botFormHtml(bot, initial, preTicked, brainPath));

		const form = {
			box,
			bot,
			editing,
			brainPath,
			close,
			initial,
			step: (preset && preset.buoc) || (editing ? 2 : 1),
			choice(name) {
				const checked = box.querySelector(`input[name="${name}"]:checked`);
				return checked ? checked.value : '';
			},
			// Highlights the picked option (no :has, for older browsers).
			paintChoice(name) {
				box.querySelectorAll(`input[name="${name}"]`).forEach((radio) => {
					radio.parentNode.classList.toggle('on', radio.checked);
				});
			},
			accounts() {
				return Array.from(box.querySelectorAll('.cb-tk-o:checked')).map((tick) => ({
					id: tick.value,
					channel: tick.dataset.k,
					ten: tick.dataset.ten || '',
				}));
			},
			accountIds() {
				return form.accounts().map((account) => account.id);
			},
			accountName(id) {
				const account = form.accounts().find((item) => item.id === id);
				return account ? account.ten || account.id : id;
			},
			// Group settings only make sense when a ticked account can sit in groups; showing them
			// otherwise would be an empty promise.
			groupsPossible() {
				return form.accounts().some((account) => channelInfo(account.channel).co_nhom);
			},
			hasPersonalZalo() {
				return form.accounts().some((account) => account.channel === 'zalo_personal');
			},
			// No agent yet: the create button stays readable but dimmed, and pressing it says why.
			refreshNextButton() {
				const next = box.querySelector('#cbTien');
				if (next)
					next.classList.toggle('is-wait', form.step === 2 && !box.querySelector('#cbAgent').value);
			},
		};

		const agentPicker = createAgentPicker(form, agents);
		agentPicker.draw();
		wireLevelPicker(form);
		wireHonestySection(form.box);
		wireRulesSection(form.box);
		const labels = createLabelFilter(form);
		const chatPicker = createChatPicker(form);
		const exceptions = createExceptionEditor(form);
		const staff = createStaffPicker(form);

		// The group speaking mode, its hint, and what depends on it.
		function drawReplyMode() {
			const card = form.choice('cbAud') || initial.card;
			const automateAll = card === 'auto';
			// The "everyone" card offers mention / every message only: "auto" for everyone IS the automate-all card.
			const autoRadio = box.querySelector('input[name="cbRw"][value="auto"]');
			if (autoRadio) autoRadio.parentNode.style.display = card === 'all' ? 'none' : '';
			if (card === 'all' && form.choice('cbRw') === 'auto') {
				box.querySelector('input[name="cbRw"][value="mention"]').checked = true;
			}
			form.paintChoice('cbRw');
			// Automate-all already decided the mode: hide the buttons so two places never disagree.
			box.querySelector('#cbRwSeg').style.display = automateAll ? 'none' : '';
			const mode = automateAll ? 'auto' : form.choice('cbRw') || 'mention';
			box.querySelector('#cbRwH').textContent = window.t(REPLY_MODE_HINTS[mode]);
			const onTelegram = form.accounts().some((account) => account.channel === 'telegram');
			box.querySelector('#cbRwTg').style.display = onTelegram && mode !== 'mention' ? '' : 'none';
			const policyNote = box.querySelector('#cbRpBox');
			if (policyNote) policyNote.style.display = mode === 'auto' ? '' : 'none';
			// The "we are checking" line is used only while the bot may not keep quiet.
			const escalate = box.querySelector('#cbEscPrivate');
			const holdBox = box.querySelector('#cbHoldBox');
			if (holdBox) holdBox.style.display = escalate && escalate.checked ? 'none' : '';
			// The bell gap matters only when the bot may hand a message to the owner.
			const bellBox = box.querySelector('#cbBellBox');
			const mayEscalate =
				(mode === 'auto' && form.groupsPossible()) || (escalate && escalate.checked);
			if (bellBox) bellBox.style.display = mayEscalate ? '' : 'none';
		}
		box.querySelectorAll('input[name="cbRw"]').forEach((radio) => {
			radio.onchange = drawReplyMode;
		});
		const escalateTick = box.querySelector('#cbEscPrivate');
		if (escalateTick) {
			escalateTick.addEventListener('change', drawReplyMode);
		}

		function setCardText(value, titleKey, descKey) {
			const card = box.querySelector(`.bot-rc[data-v="${value}"]`);
			card.querySelector('b').textContent = window.t(titleKey);
			card.querySelector('small').textContent = window.t(descKey);
		}

		// Explains a missing group section instead of hiding it silently.
		function drawNoGroupsNote(groupsPossible) {
			const note = box.querySelector('#cbKoNhom');
			const ticked = form.accounts();
			if (groupsPossible || !ticked.length) {
				note.hidden = true;
				return;
			}
			const names = [];
			for (const account of ticked) {
				const name = channelInfo(account.channel).nhan;
				if (!names.includes(name)) names.push(name);
			}
			note.textContent = window.t('cb2.ko_nhom', { kenh: names.join(', ') });
			note.hidden = false;
		}

		// Who the bot answers: the cards decide which picker shows and what it says. Without group
		// channels (Zalo Bot) "everyone" equals "anyone who writes", so only two cards stay and their
		// text changes; automate-all (the group judge) means nothing either.
		function applyAudience() {
			const groupsPossible = form.groupsPossible();
			let audience = form.choice('cbAud') || initial.card;
			const groupOnly = groupsPossible ? '' : 'none';
			box.querySelector('.bot-rc[data-v="all"]').style.display = groupOnly;
			box.querySelector('.bot-rc[data-v="auto"]').style.display = groupOnly;
			if (!groupsPossible && (audience === 'all' || audience === 'auto')) {
				box.querySelector('input[name="cbAud"][value="nhom"]').checked = true;
				audience = 'nhom';
			}
			if (groupsPossible) {
				setCardText('nhom', 'cb2.aud_nhom_t', 'cb2.aud_nhom_d');
				setCardText('chon', 'cb2.aud_chon_t', 'cb2.aud_chon_d');
			} else {
				setCardText('nhom', 'cb2.aud_moi_t', 'cb2.aud_moi_d');
				setCardText('chon', 'cb2.aud_chon_ko_t', 'cb2.aud_chon_ko_d');
			}
			form.paintChoice('cbAud');
			// "Everyone" opens the bot to anyone who writes, family included on personal Zalo: it
			// needs a tick (the server checks again, see chatbot_store).
			const opensToAll = audience === 'all' || audience === 'auto';
			const alreadyOpen = editing && bot.audience === 'all';
			box.querySelector('#cbAckAudBox').style.display = opensToAll && !alreadyOpen ? '' : 'none';
			box.querySelector('#cbAckAudT').textContent = window.t(
				audience === 'auto' ? 'cb2.aud_auto_ack' : 'cb2.aud_all_ack',
			);
			let tabs = [];
			if (audience === 'nhom') tabs = groupsPossible ? ['group'] : [];
			else if (audience === 'chon') tabs = groupsPossible ? ['private', 'group'] : ['private'];
			if (tabs.length && !tabs.includes(chatPicker.getTab())) chatPicker.setTab(tabs[0]);
			box.querySelector('#cbPk').style.display = tabs.length ? '' : 'none';
			box.querySelectorAll('.bot-pk-the2').forEach((button) => {
				button.style.display = tabs.includes(button.dataset.t) ? '' : 'none';
			});
			box.querySelector('#cbRwBox').style.display = groupsPossible ? '' : 'none';
			const personalZalo = form.hasPersonalZalo();
			box.querySelector('#cbKbBox').style.display = personalZalo ? '' : 'none';
			box.querySelector('#cbGtBox').style.display = groupsPossible && personalZalo ? '' : 'none';
			box.querySelector('#cbTagBox').style.display = personalZalo ? '' : 'none';
			if (personalZalo) labels.refresh();
			drawNoGroupsNote(groupsPossible);
			chatPicker.refreshHint();
			drawReplyMode();
			if (tabs.length) chatPicker.reload();
			else chatPicker.cancel();
		}
		box.querySelectorAll('input[name="cbAud"]').forEach((radio) => {
			radio.onchange = () => {
				chatPicker.setTab(null);
				applyAudience();
			};
		});

		// Top of step 2: where the bot answers (one chip per account, channel name included since
		// two Zalo channels share a logo) and the Change button back to step 1.
		function drawAccountSummary() {
			const holder = box.querySelector('#cbTom');
			if (!holder) return;
			const ticked = form.accounts();
			const trailing =
				(ticked.length > 1 ? `<span class="bot-tom-so">${ticked.length}</span>` : '') +
				`<button type="button" class="s-btn-ghost bot-doi-tk">${escHtml(window.t('cb.doi'))}</button>`;
			const chips = ticked.length
				? ticked
						.map(
							(account) =>
								`<span class="bot-kenh-the bot-tom-the">${channelLogo(account.channel)}` +
								`<span class="bot-tom-ten2">${escHtml(account.ten)}</span>` +
								`<span class="bot-tom-kenh">${escHtml(channelInfo(account.channel).nhan)}</span></span>`,
						)
						.join('')
				: `<span class="bot-canh">${escHtml(window.t('cb.chua_chon_tk'))}</span>`;
			holder.innerHTML =
				withTrailing(sectionHeader('message-circle', 'cb.tra_loi_o'), trailing) +
				`<div class="bot-tom-ds3">${chips}</div>`;
			const change = holder.querySelector('.bot-doi-tk');
			if (change) change.onclick = () => showStep(1);
		}

		// Everything that depends on the ticked accounts. The list is redrawn after a new channel
		// is connected, so its ticks are wired here.
		function onAccountsChanged() {
			applyAudience();
			drawAccountSummary();
			exceptions.reload();
			staff.reload();
		}
		function wireAccountTicks() {
			box.querySelectorAll('.cb-tk-o').forEach((tick) => {
				tick.onchange = onAccountsChanged;
			});
			onAccountsChanged();
		}
		wireAccountTicks();

		box.querySelector('.bot-noi-kenh').onclick = () => {
			connectNewChannel((aid) => {
				const keep = form.accountIds();
				if (aid) keep.push(aid);
				box.querySelector('#cbTkBox').innerHTML = accountChecklist(bot, keep, true);
				wireAccountTicks();
			});
		};

		// One fixed pair of footer buttons whose roles follow the step. The left one closes the form
		// on the step it opened on and goes back otherwise, so an edit that visited step 1 through
		// Change never loses what was typed on step 2.
		function showStep(number) {
			form.step = number;
			box.querySelector('#cbB1').style.display = number === 1 ? '' : 'none';
			box.querySelector('#cbB2').style.display = number === 2 ? '' : 'none';
			const counter = box.querySelector('#cbBuoc');
			if (counter) counter.textContent = window.t('cb.buoc_may', { n: number });
			const backCloses = editing ? number === 2 : number === 1;
			const back = box.querySelector('#cbLui');
			back.textContent = backCloses ? window.t('common.cancel') : window.t('cb.quay_lai');
			back.onclick = backCloses ? close : () => showStep(editing ? 2 : 1);
			let nextLabel = window.t('cb.tiep_tuc');
			if (number === 2) nextLabel = editing ? window.t('common.save') : window.t('cb.tao_bot');
			box.querySelector('#cbTien').textContent = nextLabel;
			const createdNote = box.querySelector('#cbTaoXong');
			if (createdNote) createdNote.style.display = number === 2 ? '' : 'none';
			if (number === 2) drawAccountSummary();
			form.refreshNextButton();
			box.querySelector('.bot-phieu').scrollTop = 0;
		}

		// Step 2 needs at least one account. The name is suggested from the first ticked account.
		function goToSettings() {
			const ticked = form.accounts();
			if (!ticked.length) return alert(window.t('cb.chon_tai_khoan'));
			const nameInput = box.querySelector('#cbName');
			if (!nameInput.value.trim()) nameInput.value = (ticked[0] || {}).ten || '';
			showStep(2);
		}

		box.querySelector('#cbTien').onclick = () => {
			if (form.step === 1) goToSettings();
			else saveBotForm(form, { agentPicker, chatPicker, exceptions, staff, labels, showStep });
		};
		showStep(form.step);
	}

	// ------------------------------------------------------------------ saving the form

	const WHOLE_NUMBER = /^\d+$/;
	// '' (unset) or a whole number up to `max`.
	const isOptionalWhole = (text, max) => text === '' || (WHOLE_NUMBER.test(text) && +text <= max);
	const LEVEL_RANK = { suggest: 0, read_docs: 1, auto: 2, full: 3 };

	// Exceptions that raise a chat to "Can write" or "Full power" compared with what was saved.
	// They need their own conscious yes, sent as `xac_nhan_ngoai_le`, apart from the bot's.
	function raisedExceptions(form, exceptions) {
		const before = {};
		if (form.editing) {
			for (const row of form.bot.ngoai_le || []) before[exceptions.keyOf(row)] = row.muc_quyen;
		}
		return exceptions.rows.filter((row) => {
			const rank = LEVEL_RANK[row.muc_quyen];
			const previous = before[exceptions.keyOf(row)];
			const previousRank = previous in LEVEL_RANK ? LEVEL_RANK[previous] : -1;
			return rank >= 2 && rank > previousRank;
		});
	}

	// Reads and checks the timing fields; returns { error } or the values to send.
	function readTiming(field) {
		const from = field('#cbGioTu');
		const until = field('#cbGioDen');
		if (!from !== !until) return { error: 'cb.gio_thieu' };
		const handOff = field('#cbNhuongTay');
		if (!isOptionalWhole(handOff, 240)) return { error: 'cb.nhuong_tay_sai' };
		const quiet = field('#cbQuietWait');
		if (!isOptionalWhole(quiet, 60)) return { error: 'cb.quiet_wait_sai' };
		// Both blank = the default range; otherwise two whole numbers up to 60, low before high.
		const low = field('#cbDelayMin');
		const high = field('#cbDelayMax');
		const seconds = (text) => WHOLE_NUMBER.test(text) && +text <= 60;
		if ((low || high) && !(seconds(low) && seconds(high) && +low <= +high))
			return { error: 'cb.reply_delay_sai' };
		const bell = field('#cbBellGap');
		if (!isOptionalWhole(bell, 240)) return { error: 'cb.bell_gap_sai' };
		return {
			hours: from ? JSON.stringify({ tu: from, den: until, tz: field('#cbGioTz') }) : '',
			handOff,
			quiet,
			delay: low || high ? low + '-' + high : '',
			bell,
		};
	}

	async function saveBotForm(form, parts) {
		const { box, bot, editing, brainPath } = form;
		const { agentPicker, chatPicker, exceptions, staff, labels, showStep } = parts;
		const field = (selector) => ((box.querySelector(selector) || {}).value || '').trim();
		const tickOf = (selector) => (box.querySelector(selector) || {}).checked;
		const flag = (on) => (on ? '1' : '0');

		const name = field('#cbName');
		const agentSlug = agentPicker.slug();
		const level = form.choice('cbMuc') || 'suggest';
		const accountIds = form.accountIds();
		if (!accountIds.length) {
			showStep(1);
			return alert(window.t('cb.chon_tai_khoan'));
		}
		if (!name) return alert(window.t('cb.nhap_ten'));
		if (!agentSlug) {
			// No agent, no bot: say so at the agent section and open its search.
			box.querySelector('#cbAgNeed').hidden = false;
			const section = box.querySelector('#cbAgSec');
			if (section && section.scrollIntoView) section.scrollIntoView({ block: 'center' });
			if (!agentPicker.isSearching()) agentPicker.openSearch();
			return;
		}
		// The tick is for the owner to read; the server refuses an unconfirmed raise anyway.
		const levelData = levelInfo(level);
		const consent = box.querySelector('#cbAck');
		if (levelData.can_xac_nhan && !(consent && consent.checked)) {
			return alert(window.t('cb.can_ack', { muc: levelData.nhan }));
		}
		if (level === 'full' && !confirm(window.t('cb.xn_full', { ten: name }))) return;

		const groupsPossible = form.groupsPossible();
		let card = form.choice('cbAud') || 'nhom';
		if (!groupsPossible && (card === 'all' || card === 'auto')) card = 'nhom';
		// Automate-all is stored as audience=all with reply_when=auto, no new server value.
		const audience = card === 'auto' ? 'all' : card;
		const alreadyOpen = editing && bot.audience === 'all';
		if (audience === 'all' && !alreadyOpen && !box.querySelector('#cbAckAud').checked) {
			return alert(window.t('cb2.can_ack_aud'));
		}
		const timing = readTiming(field);
		if (timing.error) return alert(window.t(timing.error));
		const badWait = exceptions.rows.some(
			(row) =>
				row.cho_giay != null &&
				!(row.cho_giay >= 0 && row.cho_giay <= 60 && row.cho_giay % 1 === 0),
		);
		if (badWait) return alert(window.t('cb.ngoai_le_sai'));
		const raised = raisedExceptions(form, exceptions);
		if (raised.length) {
			const list = raised
				.map((row) => (row.ten || row.chat_id) + ': ' + levelInfo(row.muc_quyen).nhan)
				.join(', ');
			if (!confirm(window.t('cb.xn_ngoai_le', { ds: list }))) return;
		}

		let replyWhen = 'mention';
		if (groupsPossible) replyWhen = card === 'auto' ? 'auto' : form.choice('cbRw') || 'mention';
		const personalZalo = form.hasPersonalZalo();
		// Without a group-capable account the group list is sent empty rather than kept as a dead promise.
		const payload = {
			name,
			agent_slug: agentSlug,
			agent_brain: brainPath,
			brain: brainPath,
			nguon_tra_loi: 'agent',
			muc_quyen: level,
			xac_nhan_rui_ro: '1',
			audience,
			people: chatPicker.pickedIds('private').join('\n'),
			groups: groupsPossible ? chatPicker.pickedIds('group').join('\n') : '',
			reply_when: replyWhen,
			account_ids: accountIds.join(','),
			gio_truc: timing.hours,
			nhuong_tay_phut: timing.handOff,
			bell_gap_min: timing.bell,
			ngoai_le: JSON.stringify(exceptions.rows),
			nhan_ket_ban: flag(personalZalo && tickOf('#cbNhanKetBan')),
			group_typing: tickOf('#cbGroupTyping') === false ? '0' : '1',
			escalate_private: flag(tickOf('#cbEscPrivate')),
			holding_text: field('#cbHoldText'),
			quota_fallback: flag(tickOf('#cbQuotaFallback')),
			auto_order_draft: flag(tickOf('#cbAutoOrderDraft')),
			price_check: flag(tickOf('#cbPriceCheck')),
			stock_check: flag(tickOf('#cbStockCheck')),
			quiet_wait_s: timing.quiet,
			reply_delay_s: timing.delay,
			skip_labels: personalZalo ? labels.serialize() : '[]',
			staff_contact: staff.serialize(),
		};
		if (raised.length) payload.xac_nhan_ngoai_le = '1';
		const link = field('#cbPrivacyLink');
		if (link && !/^https?:\/\/\S+$/i.test(link)) return alert(window.t('cb.privacy_link_sai'));
		const honesty = {
			ai_disclosure_text: field('#cbAiText'),
			rules_off: JSON.stringify(readRulesOff(box)),
			privacy_link: link,
		};
		try {
			if (editing) {
				await postForm(botUrl(bot, '/update'), Object.assign(payload, honesty));
			} else {
				// Creating takes the classic fields; the honesty settings follow on the new bot.
				const made = await postForm('/chatbots', payload);
				if (made && made.id) await postForm(botUrl({ id: made.id }, '/update'), honesty);
			}
		} catch (err) {
			return alert(window.t('cb.loi_luu') + ' ' + err.message);
		}
		form.close();
		loadBots();
	}

	// ------------------------------------------------------------------ outside entry points

	// Opening the form needs the channels and bots loaded. Gives up after about three seconds:
	// a form with less data beats nothing happening at all.
	function whenLoaded(then) {
		let tries = 0;
		const attempt = () => {
			if ((page.channels.length && page.bots) || tries++ > 20) return then();
			setTimeout(attempt, 150);
		};
		attempt();
	}

	// "Create a bot for this account" from the accounts tab: the form opens with that account ticked.
	document.addEventListener('naota:chatbot-new', (ev) => {
		const accountId = (ev.detail || {}).account_id;
		whenLoaded(() => openBotForm(null, { account_id: accountId }));
	});

	// "Open the settings of bot X" from a chat's Info panel. That bot may live in another brain
	// than the open one (this page loads only the open brain's bots): then say so.
	document.addEventListener('naota:chatbot-open', (ev) => {
		const botId = (ev.detail || {}).bot_id;
		if (!botId) return;
		let tries = 0;
		const attempt = () => {
			const bot = page.bots.find((item) => item.id === botId);
			if (bot && page.channels.length) return openBotForm(bot);
			if (tries++ > 20) return bot ? openBotForm(bot) : alert(window.t('ib.bot_other_brain'));
			setTimeout(attempt, 150);
		};
		attempt();
	});

	window.NaotaChatbots = { render: render };
})();
