# Your own logo and your own domain

*[Tiếng Việt](../15-thuong-hieu-ten-mien.md) · **English***

Two topics on this page: swapping Naota's logo/avatar for an image of your own, and pointing a domain of your own (for example `naota.yourname.com`) at Naota so it is served over HTTPS. You will find both under **Preferences → Voice, brand look & access**.

## In short

- **Avatar (logo):** put your own picture in place of the default NAOTA image. It shows up at once in the top left corner, in the sidebar, on the sign-in screen and in the welcome window, and it also becomes the icon of the browser tab (the favicon).
- **Custom domain (HTTPS):** rather than reaching Naota by IP and port (something like `http://12.34.56.78:7777`), you open an easy-to-remember domain with the HTTPS padlock. Naota gets the certificate itself (On-Demand TLS through Caddy), and a **Turn on SSL** button lets you ask for the certificate straight away instead of waiting.

Know this first: the **Custom domain** section only applies when Naota runs with Docker on a VPS where ports 80/443 are open. On a personal computer (Windows, macOS), use the **USE FROM ANYWHERE** section just below it. Naota then sets up a Cloudflare Tunnel by itself, with HTTPS and even your own domain, and no VPS is needed. See [Remote access on a Windows or macOS computer](#remote-access-on-a-windows-or-macos-computer). For deployment details, read [.env configuration](16-env-configuration.md) and the `DEPLOY.md` file in the project folder.

## Where it is

Both live in **Preferences → Voice, brand look & access**, which holds two cards:

- **PROFILE PICTURE**: a preview of the image, a **Pick a picture** button and a **Back to default** button.
- **WEB ADDRESS & SSL**: a text box (placeholder "e.g. naota.yourname.com"), a **Save, then check** button, two status badges (DNS and SSL), the buttons **Turn on SSL** and **Look again**, and a three-step guide that adapts to your real setup (plain VPS or Hostinger).

Each time Preferences opens, Naota loads the current values, checks DNS and HTTPS, and shows the right next step.

## Changing the logo/avatar

1. Go to **Preferences → Voice, brand look & access** and find **PROFILE PICTURE**.
2. Press **Pick a picture**, and your computer's file picker opens.
3. Choose a PNG, JPG, WEBP or GIF file of 5MB or less.
4. Naota shows **Sending the image…**, then **New image in use ✓** once it is done. The new picture takes over everywhere at the same moment (top corner, sidebar, sign-in screen, preview box) without reloading the page.

The tab icon (favicon) is the only part that lags. Naota lets browsers cache it for 5 minutes, and browsers cling to icons. To see the new one immediately, open the tab again or reload while bypassing the cache.

### Going back to the default image

1. In **PROFILE PICTURE**, press **Back to default**.
2. Naota shows **Putting it back…**, then **Default image is back.** The original logo is back.

### Messages about the image

| Message | What it tells you |
|---|---|
| Using a custom image. | Naota is showing the picture you uploaded. |
| Using the default image. | You have not uploaded a picture, or you restored the default. |
| Uploading… | The picture is on its way to the server. |
| Image updated ✓ | The server took the new picture and is using it. |
| Restoring… | Your picture is being taken away. |
| Back to the default image. | Your picture is gone and the original is showing again. |
| Upload failed | The server turned the file down (wrong format, too big or empty). If the server gives a specific reason, that reason is shown instead. |
| Network error while uploading | The connection broke during the upload. Try once more. |
| Could not restore | Your picture could not be removed. Try once more. |

## Setting up a custom domain with HTTPS

This part assumes Naota was deployed with Docker on a VPS, with Caddy (On-Demand TLS) switched on and ports 80/443 open. If that is not done yet, follow `DEPLOY.md` first.

### Step A: type the domain and save it

1. Go to **Preferences → Voice, brand look & access** and find **WEB ADDRESS & SSL**.
2. Type the domain or subdomain you want, for instance `naota.yourname.com`. Leave out `https://`; if you type it, Naota removes it.
3. Press **Save, then check**, or press Enter in the box. Naota shows **Saving, then checking…**, stores the domain, checks DNS and SSL, and draws the three-step guide on the page.
4. If the text is not a valid domain, Naota says so and shows an example of the right form. Correct it and save again.

To **remove** the domain, empty the box and press **Save, then check**. Naota confirms the removal and hides the guide.

### Step B: create the DNS record it asks for

After saving, or after **Look again**, the guide shows step **2. Point the DNS at the VPS** with the record you need and a **Copy this record** button. The record is written on one short line, `A · <domain> · <server IP>`:

1. At the company where you bought the domain, open its DNS management page and add this record:

   | Field | What to enter |
   |---|---|
   | Type | A |
   | Name/Host | the domain you typed, e.g. `naota.yourname.com` |
   | Value/Points to | the IP address of your VPS (Naota finds it and fills it into the guide) |

2. DNS takes anywhere from a few minutes to a few hours to spread. Then press **Look again**. When DNS is right, step 2 gets a ✓ and its text says the A record points at the server IP.

### Step C: press Enable SSL to get the certificate

With step 2 ticked, the guide shows step **3. Turn on HTTPS**, telling you to press Turn on SSL now that DNS is correct so Naota can get the certificate.

1. Press **Turn on SSL**. Naota shows **Switching SSL on, fetching the certificate… (roughly 10 seconds)**.
2. The server notes that SSL should be on and then calls `https://<domain>/health` on itself. That call is what pushes Caddy to fetch the certificate the first time, so you do not have to open a browser for it.
3. Afterwards Naota checks again and refreshes the badges. When the certificate is in place, the status line says **`<domain>` is running on HTTPS.**, the button becomes **Turn back on**, and the guide adds a link **Go https://`<domain>` ↗**.
4. If HTTPS did not come up, Naota explains why. On the Docker build without the HTTPS layer it adds the line **"Run this on the VPS: docker compose -f docker-compose.yml -f docker-compose.https.yml up -d"**.

You can press **Look again** whenever you like. It only reads the current state (showing **Looking…** and then new badges) and never touches the certificate.

On Hostinger there is no **Turn on SSL** button, since certificates there come from hPanel's Traefik. See the Hostinger section further down.

## Remote access on a Windows or macOS computer

The **USE FROM ANYWHERE** section (in Preferences, just under Web address & SSL) puts Naota on the Internet through a **Cloudflare Tunnel**, or keeps it private with **Tailscale** (Option 3). You need no VPS, no port opened on the router and no terminal. Naota downloads `cloudflared`, Cloudflare's free official tool, in the right build for your machine (Windows x64/ARM, macOS Intel/Apple Silicon, Linux), runs it next to Naota and reconnects whenever the network drops. Because the link is HTTPS, the microphone and voice features work on a phone.

**Set a login password before anything else** (in the Sign-in details section). While the tunnel is on, Naota always asks people to sign in and will not let you switch sign-in off. If the password is removed (with `reset-auth`, for example), the tunnel shuts down within seconds.

### Option 1: Quick link (no account needed)

1. Choose **Instant link** and press **Enable remote access**.
2. The first time, Naota downloads `cloudflared` (around 40 MB). Then it shows a link such as `https://three-random-words.trycloudflare.com`.
3. Open the link on your phone and sign in with your password.

This link **is different after every Naota restart**. That is fine for a test or for short-term use.

### Option 2: Your own domain (a link that stays the same)

You need a free Cloudflare account and a domain whose DNS is handled by Cloudflare.

1. On [one.dash.cloudflare.com](https://one.dash.cloudflare.com), go to **Networks**, **Tunnels**, press **Create a tunnel**, choose **Cloudflared** and name it.
2. At the step that installs the connector, copy the command shown (the Windows one or the Mac one, either is fine). **Do not run it.** Paste the whole line into the **Cloudflare tunnel code** box in Naota; Naota finds the token inside it.
3. At the **Public Hostname** step, choose a subdomain (for example `naota.yourdomain.com`), set Service to **HTTP**, and in the URL box enter the service address that Naota shows (normally `127.0.0.1:7777`, with a copy button next to it).
4. Back in Naota, choose **Own domain** and press **Enable remote access**. When the status says **Live**, Naota reads the hostname you set and shows the link `https://naota.yourdomain.com`.

The token is stored encrypted, is never sent back to the browser, and reaches `cloudflared` through an environment variable instead of the command line.

### Option 3: Tailscale (private, your own devices only)

The best choice when you are the only user. The link is not on the public Internet at all, and only devices signed in to your Tailscale account can open it. Naota does not install Tailscale for you (that needs system rights and an account sign-in), but it does everything after that.

1. Install [Tailscale](https://tailscale.com/download) on the computer that runs Naota and on your phone, and sign both in to the same account.
2. In Naota, choose **Tailscale** and press **Enable remote access**. Naota runs `tailscale serve` by itself; you type no commands.
3. The first time, Tailscale may need HTTPS switched on for your network. Naota then shows a **Go to the HTTPS settings page** link. Click it and press **Enable**. Naota tries again by itself.
4. On a phone with Tailscale running, open the `https://machine-name.tailnet-name.ts.net` link.

The Tailscale link keeps working while Naota restarts. **Stop** removes only what Naota added and leaves the rest of your Tailscale settings alone. Since people outside your Tailscale network cannot open the link, it cannot be used for share links or for webhooks from outside services. Use Option 1 or 2 for those.

### Good to know

- If the computer is off or asleep, the link is down as well. For round-the-clock access, turn off Sleep (Windows) or enable "Prevent automatic sleeping" (macOS).
- If you left the tunnel on, Naota starts it again after a restart or an update.
- If Naota reports that Cloudflare points somewhere else, change the service URL in the Public Hostname to the address Naota shows.
- The Docker build on a VPS can still use the older method (`docker compose --profile tunnel`) described in `DEPLOY.md`.

## Badges, buttons and messages at a glance

The two badges sit just under the domain box:

| DNS badge | What it tells you |
|---|---|
| DNS: checking | No answer yet (the page has just opened) |
| DNS: pointing correctly | The A record matches the server IP |
| DNS: wrong IP (`<ip>`) | There is an A record, but it points somewhere else; the IP it points to is in brackets |
| DNS: not pointed | No record could be found for the domain |

| SSL badge | What it tells you |
|---|---|
| SSL: checking | No answer yet |
| SSL: on | HTTPS really works for the domain |
| SSL: via Hostinger | Running on Hostinger, where hPanel's Traefik handles the certificate |
| SSL: pending | SSL is enabled, but the certificate is not in place yet |
| SSL: off | SSL has not been enabled for this domain |

| Button | What it does |
|---|---|
| **Save, then check** | Stores the domain in Naota and then checks DNS and SSL |
| **Turn on SSL** | Notes that SSL is wanted and pushes Caddy to request the certificate now |
| **Turn back on** | The same button under a new name once HTTPS works; press it to request the certificate again |
| **Look again** | Reads the DNS and SSL state only and never touches the certificate |
| **Copy this record** | Puts the line `A · <domain> · <IP>` on the clipboard (the button says "Copied it ✓" for about a second) |
| **Copy the variable** | Only in the Hostinger guide: copies the line `DOMAIN_NAME=<domain>` |

The status line at the foot of the card may show:

| Status line | What it tells you | What to do |
|---|---|---|
| No domain set. | No domain has been saved. | Type a domain and press Save and check. |
| Saving and checking… / Checking… | Work in progress. | Wait a moment. |
| Saved. Checking DNS/SSL… | The domain is stored and DNS is being looked up. | Wait for the answer. |
| Domain removed. | You saved an empty box. | Nothing. |
| HTTPS is running for `<domain>`. | Everything works. | Nothing more. |
| You are on HTTPS | You are already using that domain over HTTPS. | Done. |
| Certificate not valid yet, DNS is not pointing correctly or the certificate has not been issued | The connection works, but the certificate cannot be used. | Look at the DNS badge. If DNS is fine, wait a little and press Enable SSL again. |
| Cannot reach port 443, Caddy/HTTPS is not running or another proxy holds ports 80/443 | Nothing answers on port 443. | Start the HTTPS layer with the command Naota gives, and see whether another service is using ports 80/443. |
| Saved in Naota; the DOMAIN_NAME and Redeploy steps on Hostinger remain. | On Hostinger, the Traefik route does not match the domain yet. | Do step 3 of the Hostinger guide. |
| Enter and save a domain first. | You pressed Enable SSL with an empty domain box. | Type a domain and save it. |
| Invalid domain (e.g. naota.yourname.com) | The text does not look like a domain. | Remove spaces and any path at the end, and write it as `name.yourname.com`. |
| Enabling SSL failed | The server would not enable it. | Read the reason given underneath. |
| Could not check (network error). | The browser could not reach the server. | Try again in a few minutes. |
| Network error while saving / Network error while enabling SSL | The connection broke during the request. | Try again. |

## Caddy and On-Demand TLS, briefly

- Caddy gets and renews HTTPS certificates for Naota automatically from Let's Encrypt, using On-Demand TLS. You never install a certificate by hand.
- To prevent misuse, Caddy first asks Naota (through the internal `/tls-check` gate) and only issues a certificate for the exact domain you entered in the app. A stranger who points DNS at your server IP cannot make it request certificates for anything else.
- To change or remove the domain on a Caddy VPS, edit the **WEB ADDRESS & SSL** box, press **Save, then check**, then press **Turn on SSL** for the new domain. On Hostinger, a change of Traefik route needs a Redeploy.
- Starting Caddy (running `docker compose ... up -d` with the HTTPS config file) and opening ports 80/443 are deployment steps outside this screen. `DEPLOY.md` in the project explains them in detail.
- When you open Naota through your domain over HTTPS, the server marks the login cookie `secure` on its own; you do not need to set `NAOTA_SECURE_COOKIE`. See [Security and accounts](14-security-and-accounts.md).

## Deploying on Hostinger (works differently)

> 🛒 No Hostinger VPS yet? [Get one here](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

A Hostinger VPS already runs the Traefik reverse proxy, which handles SSL and occupies ports 80/443. In Naota you can still type a domain, check DNS and prepare the variable you need, but the container is not allowed to change hPanel's Traefik routes. So **Turn on SSL** is hidden, the SSL badge says **SSL: handled by Hostinger**, and step 3 of the guide turns into **3. Turn on the HTTPS route at Hostinger**:

1. Point DNS with the record `A  <your domain> → <Hostinger VPS IP>`.
2. Deploy using the compose file that carries Hostinger's Traefik labels, `docker-compose.hostinger.yml` (Docker Manager → Compose → URL).
3. Press **Copy the variable** in the guide, set `DOMAIN_NAME=<your domain>` in Docker Manager and press **Redeploy**. The guide also shows the Traefik route currently in use, for comparison.
4. Open `https://<domain>`. Traefik requests the certificate on that first visit. From now on you no longer go in through `:7777`.

If you try to trigger Enable SSL on Hostinger anyway (through the API, say), Naota refuses and explains that Hostinger manages HTTPS through Traefik, so you should set `DOMAIN_NAME` in Docker Manager and Redeploy.

After the Redeploy, go back to Preferences and press **Look again**. More detail and troubleshooting are in the "Domain + HTTPS on Hostinger" section of `DEPLOY.md`; links to both documents are also right under the domain card.

### Reading the SSL badge on Hostinger

At each Check again, Naota opens `https://<domain>` from the server, looks at who answers, and names the broken step on the badge:

- **SSL: active**: finished, the link works.
- **SSL: Hostinger hasn't taken the domain yet**: DNS reaches the VPS, but Traefik has no route for this domain. The project's `traefik...rule=Host(...)` still has the old name. Set `DOMAIN_NAME` to the domain (or change the `Host` line in the YAML yourself) and **Redeploy**. This is the case people hit most: the domain is in Naota and DNS is right, but the stack was never redeployed with the new name.
- **SSL: waiting on the certificate**: the route reaches Naota, but Let's Encrypt has not issued the certificate yet. Wait a few minutes and check again.
- **SSL: proxy cannot reach Naota**: Traefik answers 502. Make sure the Naota container is running.
- **SSL: the domain shows a different site**: the domain leads to a different site or a different Naota (for example a second stack on the same VPS).
- **SSL: can't reach port 443**: nothing answers on the VPS's HTTPS port.

If you change the `Host(...)` line in the YAML instead of setting `DOMAIN_NAME`, Naota stops saying "Redeploy still needed" as soon as the domain works over HTTPS.

## Tips

- Use a square (1:1) logo so it is not cut off strangely; Naota shows it inside a rounded square.
- If the old picture still appears somewhere after an upload, wait about a minute or reload. The logo is cached for a short while, and the favicon for about 5 minutes.
- No VPS or domain, but you still want HTTPS access from outside? Use the **USE FROM ANYWHERE** section described above.
- Create a proper **A** record (IPv4). Avoid a CNAME for this domain unless you know exactly what that implies.
- Do not keep pressing **Turn on SSL** while DNS is still wrong. Every press makes Caddy ask for a certificate, and a run of failed requests runs into the Let's Encrypt rate limits.

## Common problems

- **"Invalid domain" when saving:** check the spelling, and make sure there are no spaces and no path at the end. It should look like `name.yourname.com`.
- **The A record exists, yet the badge says "DNS: not set up":** DNS is still spreading. Give it a few more minutes, or hours, then press **Look again**.
- **The badge says "DNS: points at the wrong IP (...)":** the A record holds a different IP from the Naota server's. Copy the exact IP from step 2 of the guide and update the record.
- **DNS is fine, but Turn on SSL says "Cannot reach port 443":** the HTTPS layer is not running. On a Docker VPS, run exactly the command Naota suggests (`docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`), press the button again, and check that ports 80/443 are open and not taken by another proxy.
- **Turn on SSL says "Certificate not valid yet":** usually DNS has only just become correct and Caddy is still getting the certificate. Wait a minute or two and press again.
- **There is no Turn on SSL button:** you are on Hostinger. Naota hides the button because only hPanel's Traefik can issue the certificate there. Follow the Hostinger guide above.
- **The upload complains about the format or says "too large":** only PNG, JPG, WEBP or GIF files under 5MB are accepted.
- **The Domain box does nothing useful on a personal computer:** it is meant for a Docker deployment on a VPS with ports 80/443. On a personal machine the domain and HTTPS part never activates.

## See also

- [.env configuration](16-env-configuration.md), where the domain variables live
- [Security and accounts](14-security-and-accounts.md)
- [Getting started and first setup](01-getting-started.md)
- [Troubleshooting and FAQ](17-troubleshooting.md)
