/* Naota's service worker - here ONLY to receive push notifications.

   It deliberately caches NOTHING. Naota is self-hosted: owners update by pulling a new version and reloading the
   page, and a caching service worker would keep serving the old one, turning every upgrade into a hunt for "I fixed
   it, so why has nothing changed". So this file does just two things: it shows notifications, and it takes the owner
   to the right place when one is tapped.

   It is served from the site ROOT through the /sw.js route (see main.service_worker), so it controls "/" rather than
   "/static/".

   ONE NARROW EXCEPTION: a fallback for when the server CANNOT be reached. The bug it fixes: after pressing update, the
   page reloaded while the server (or the Cloudflare tunnel in front of it) was still starting, and broke completely.
   Opening "/" and loading the dictionaries (/static/i18n/*.json) still ALWAYS asks the server first and uses the fresh
   copy. Only when the server cannot answer (offline, 502, 503, 504, 520-530) is the last good copy served, so the
   owner sees Naota with its "Reconnecting" strip instead of an error page. That copy may be older than the server:
   freshness.js asks for the version as soon as the server is back and reloads the page on a mismatch. Every other
   request is left alone, so the "no cache" reason above still holds. */
const SHELL_CACHE = 'naota-khung-v1';
const SHELL_PREFIX = 'naota-khung-';
const DICTIONARY = /^\/static\/i18n\/[a-z]{2,3}\.json$/;
const ICON = '/static/icon-192.png';
const ASK_TIMEOUT_MS = 600;
// Answers that only say "nothing is serving yet": the gateway codes, and Cloudflare's 520 to 530.
const GATEWAY_DOWN = [502, 503, 504];

const serverDown = (status) => GATEWAY_DOWN.includes(status) || (status >= 520 && status <= 530);

// Cache key for a request the fallback looks after. Anything else gets "" and is not touched.
function shellKey(req) {
	const u = req.method === 'GET' ? new URL(req.url) : null;
	if (!u || u.origin !== self.location.origin) return '';
	if (req.mode === 'navigate' && u.pathname === '/') return u.origin + '/';
	if (DICTIONARY.test(u.pathname)) return u.origin + u.pathname;
	return '';
}

// A rename of SHELL_CACHE leaves the previous version's cache behind; clear those out.
async function dropOldShells() {
	const stale = (await caches.keys()).filter(
		(name) => name.startsWith(SHELL_PREFIX) && name !== SHELL_CACHE,
	);
	for (const name of stale) await caches.delete(name);
}

async function networkFirst(request, key) {
	let fresh;
	let failure;
	try {
		fresh = await fetch(request);
	} catch (offline) {
		failure = offline;
	}
	if (fresh && fresh.ok && !fresh.redirected) {
		const shell = await caches.open(SHELL_CACHE);
		await shell.put(key, fresh.clone()).catch(() => {});
		return fresh;
	}
	// From here the server either did not answer or answered with something not worth keeping.
	const unreachable = !fresh || serverDown(fresh.status);
	const kept = unreachable ? await caches.match(key) : undefined;
	if (kept) return kept;
	if (!fresh) throw failure;
	return fresh;
}

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (event) =>
	event.waitUntil(dropOldShells().then(() => self.clients.claim())),
);

self.addEventListener('fetch', (event) => {
	const key = shellKey(event.request);
	// Without respondWith the browser behaves exactly as if no service worker existed.
	if (key) event.respondWith(networkFirst(event.request, key));
});

// Which chat a tab has on screen (push.js answers). null if nothing comes back within ASK_TIMEOUT_MS.
const askSession = (client) => {
	const channel = new MessageChannel();
	const answered = new Promise((resolve) => {
		channel.port1.onmessage = (msg) => resolve(String((msg.data && msg.data.session_id) || ''));
	});
	const gaveUp = new Promise((resolve) => setTimeout(resolve, ASK_TIMEOUT_MS, null));
	try {
		client.postMessage({ type: 'naota-which-session' }, [channel.port2]);
	} catch (unreachable) {
		return Promise.resolve(null);
	}
	return Promise.race([answered, gaveUp]);
};

const windows = () => self.clients.matchAll({ type: 'window', includeUncontrolled: true });

// A push that is not JSON is shown as plain text.
const readPush = (data) => {
	if (!data) return {};
	try {
		return data.json();
	} catch (notJson) {
		return { body: data.text() || '' };
	}
};

// quiet_if_visible comes from the server for things the owner is probably looking at already, such as a long chat
// turn that just finished. With Naota open and in front on this device the answer is on screen, so stay silent.
async function ownerIsWatching(d) {
	if (!d.quiet_if_visible) return false;
	const front = (await windows()).filter((c) => c.visibilityState === 'visible' && c.focused);
	// session_id (2026-11-17): watching means a tab showing THAT chat; with a different chat on screen the notice
	// still goes out. A tab that never replies (an older page) falls back to the old rule, in front = watching.
	if (!front.length || !d.session_id) return front.length > 0;
	const replies = await Promise.all(front.map((tab) => askSession(tab)));
	return replies.some((sid) => sid === null || sid === d.session_id);
}

self.addEventListener('push', (event) => {
	const d = readPush(event.data);
	const show = () =>
		self.registration.showNotification(d.title || 'Naota', {
			body: d.body || '',
			icon: ICON,
			badge: ICON,
			renotify: true,
			// Same tag = the new notification REPLACES the old one, no stacking. The server tags per inbox item, so
			// each result stays one line and sending it again never doubles it.
			tag: d.tag || 'naota',
			data: { url: d.url || '/', nid: d.nid || '' },
		});
	event.waitUntil(ownerIsWatching(d).then((watching) => (watching ? undefined : show())));
});

// Reports what the owner did with a push. Taps and swipes are how Naota learns which kinds are worth a buzz
// (server/notice_desk/phone.py). Nobody waits on the result: one lost report is one data point less.
const engage = (notification, ev) => {
	const nid = ((notification && notification.data) || {}).nid;
	return nid
		? fetch('/push/engage', {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ nid, ev }),
			}).catch(() => {})
		: Promise.resolve();
};

self.addEventListener('notificationclose', (event) =>
	event.waitUntil(engage(event.notification, 'close')),
);

async function openFrom(notification, url) {
	await engage(notification, 'open');
	// Naota already open somewhere: FOCUS that tab and have it open the inbox item. Opening a second tab would give
	// the owner two Naotas next to each other, each in a different chat, with no clue how that happened.
	const c = (await windows()).find((w) => w.url && new URL(w.url).origin === self.location.origin);
	if (!c) return self.clients.openWindow(url);
	try {
		c.postMessage({ type: 'naota-open-inbox', url });
	} catch (closing) {
		// the tab is going away; focusing it below is still worth a try
	}
	return c.focus();
}

self.addEventListener('notificationclick', (event) => {
	const { notification } = event;
	notification.close();
	event.waitUntil(openFrom(notification, (notification.data && notification.data.url) || '/'));
});
