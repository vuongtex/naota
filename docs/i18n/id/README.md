<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo NAOTA">

# NAOTA

### Agen AI di server Anda sendiri. Otaknya bisa diganti, dan Second Brain-nya makin pintar setiap hari.

Pasang di laptop atau VPS kecil. Bicara dengannya pakai suara. Sambungkan Claude, ChatGPT, Grok, Gemini, atau penyedia lain dari total 15 pilihan. Saat Anda pindah model, semua alat tetap ada. Ia juga bisa terus bekerja di belakang layar waktu Anda tidur.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 Tersedia dalam 12 bahasa</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia">
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · 🇮🇩 **Bahasa Indonesia** · [🌍 Bantu menerjemahkan](../../../CONTRIBUTING.md#translations)

[Langkah cepat](#-langkah-cepat) · [Kenapa Naota](#-kenapa-naota) · [Otak](#-15-otak-satu-set-alat) · [Fitur](#-apa-saja-fiturnya) · [Pemasangan](#-cara-memasang) · [Panduan](../../en/README.md)


</div>

> 🌍 Halaman ini diterjemahkan dengan bantuan mesin dari README bahasa Inggris. Naota membalas dalam bahasa yang Anda pakai untuk menulis. Tampilan aplikasinya untuk sekarang baru ada dalam bahasa Inggris dan Vietnam. Panduan lengkap tersedia dalam bahasa Inggris ([docs/en](../../en/README.md)). Kalau ada yang salah, bantu perbaiki ya ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Langkah cepat

**Cara paling gampang: minta AI Anda sendiri yang memasangnya.** Berikan link repo ini ke Claude Code atau Codex di komputer Anda, lalu bilang *"pasangkan NAOTA untuk saya"*. Ia cukup menjalankan satu perintah:

| Jenis komputer | Satu perintah untuk memasang semuanya |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Sesudah itu, buka **http://localhost:7777**. Pemasang akan menyiapkan Python, empat otak CLI yang memakai langganan (`claude`, `codex`, `agy`, `grok`), dan file `.env`. Lalu ia menyalakan server. Masuk ke tiap otak dilakukan **di halaman Models pada dashboard**, jadi tidak perlu lagi mengetik perintah.

> [!NOTE]
> Anda memasang CLI tambahan **sesudah** Naota menyala? **Restart Naota.** Program yang sedang jalan hanya mengenal PATH dari saat ia mulai. Karena itu CLI yang baru dipasang belum kelihatan olehnya.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Animasi terminal: satu baris perintah memasang Python, empat otak CLI berlangganan, dan file .env, lalu mengabarkan Naota sudah jalan di http://localhost:7777">
</p>

---

## 🤔 Kenapa Naota?

NAOTA **bukan** sekadar chatbot. Ini **AI agen yang Anda jalankan sendiri**, di komputer atau VPS milik Anda. Ia bisa membaca dan menulis file, memakai alat lewat MCP, menjalankan skill, mengantrekan kerja di belakang layar, dan membuat jadwal untuk dirinya sendiri. Semua itu dikendalikan dari **dashboard yang bisa diperintah dengan suara**. Ada juga **Second Brain** (memori + wiki) yang mengumpulkan pengetahuan dari waktu ke waktu.

### Jebakan yang jarang dibicarakan

Coba pakai satu aplikasi AI setiap hari selama setahun. Lalu lihat apa saja yang sudah menumpuk di sana:

- **Ratusan obrolan**, berisi keputusan dan latar belakang yang Anda susun pelan-pelan.
- **Ingatan** tentang siapa Anda, cara Anda bekerja, dan apa yang dijual bisnis Anda.
- **Instruksi khusus, asisten, dan proyek**: cara kerja yang Anda setel berjam-jam.
- **Otomatisasi dan agen** yang cuma bisa jalan di platform itu.

Semuanya tersimpan di server penyedia, dengan format milik penyedia. Lalu muncul model yang lebih bagus di tempat lain. Anda bisa mencobanya, tapi hasil kerja Anda tidak bisa ikut. Aplikasi baru itu tidak kenal Anda. Instruksi Anda tidak terbawa. Riwayat Anda tertinggal. Fitur ekspor, kalau ada, biasanya cuma tumpukan log obrolan. Itu bukan memori yang bisa dipakai alat lain.

Akhirnya Anda bertahan. Bukan karena model lama masih yang terbaik. Tapi karena pindah artinya mulai lagi dari nol. Saat penyedia menaikkan harga, memperketat batas, mematikan model, atau mengunci akun Anda, tidak ada rencana cadangan.

### Naota membaliknya: modelnya disewa, otaknya milik Anda

Di Naota, model hanyalah satu bagian yang bisa ditukar. Semua yang Anda kumpulkan tetap bersama Anda, dalam bentuk file yang bisa dibuka:

| Yang Anda kumpulkan | Disimpan di mana | Bentuk file |
|---|---|---|
| **Obrolan** | `conversations.db` di komputer atau VPS Anda, satu tempat untuk semua otak yang menjawab | SQLite, bisa dicari kata per kata |
| **Ingatan tentang Anda** | `memory/` di dalam brain: `MEMORY.md` dan satu file untuk tiap fakta | Markdown |
| **Pengetahuan** | folder Wiki dan Sources di brain Anda | Markdown, bisa dibuka di Obsidian |
| **Skill** | `skills/<name>/SKILL.md` | Markdown |
| **Agen dan alur kerja** | `agents/*.md`, `workflows/*.md` | Markdown dengan front matter |
| **Loop dan pengingat** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Apa untungnya buat Anda:

- **Ada model baru? Ganti saja di halaman Models, lalu lanjut.** Model baru membaca ingatan yang sama. Ia menjalankan skill, agen, dan alur kerja yang sama, dan memakai sambungan yang sama lewat MCP Hub. Tidak ada yang perlu dipindah atau dibangun ulang.
- **Pakai beberapa otak sekaligus.** Misalnya model kuat untuk ngobrol, model murah untuk kerja di belakang layar, dan model Ollama lokal untuk catatan pribadi. Semuanya bekerja di brain yang sama.
- **Bisa dibaca tanpa Naota.** Brain Anda hanyalah folder berisi file markdown. Buka saja di Obsidian atau editor apa pun. Kalau besok Naota hilang, pengetahuan Anda masih utuh dalam teks biasa.
- **Ada riwayat versi dan mudah dibawa.** Setiap kali Naota belajar, hasilnya jadi satu commit git. Anda bisa membatalkannya dengan satu ketukan. Seluruh brain juga bisa disinkronkan ke repo GitHub pribadi Anda, dan dipakai bersama oleh laptop dan VPS.
- **Data tetap di perangkat Anda.** Tidak ada cloud Naota di tengah-tengah. Permintaan hanya dikirim ke penyedia model yang Anda pilih. Dengan model Ollama lokal, data bahkan tidak keluar dari komputer Anda.

### Naota dibanding chatbot biasa

| | Chatbot biasa | **NAOTA** |
|---|---|---|
| **Otak** | Terikat pada satu model, tiap pesan adalah satu panggilan API yang tidak ingat apa-apa | **Bisa ditukar**: 15 penyedia, masing-masing dapat alat, MCP, skill, dan sesi yang lengkap, termasuk model yang jalan di komputer Anda lewat Ollama |
| **Ingatan** | Lupa setiap kali sesi selesai | **Second Brain yang hidup**, ingat siapa Anda dan makin kaya di tiap obrolan |
| **Data** | Mengarang, atau tidak ada sama sekali | **Angka sungguhan** dari sambungan yang Anda pasang (penjualan, iklan, kalender, email, pesan) |
| **Kerja** | Menjawab, lalu diam menunggu | **Loop di belakang layar, pengingat, dan antrean tugas yang diurus AI**, lalu melapor balik ke Anda |
| **Tampilan** | Satu kotak obrolan | Dashboard + peta pengetahuan + **suara tanpa pegang perangkat** + Telegram, Slack, WhatsApp, Zalo + CLI |
| **Hasil kerja Anda** | Tinggal di server penyedia, dalam format penyedia | **File biasa di komputer Anda**: riwayat, ingatan, skill, agen, dan alur kerja bisa dipakai model baru mana pun |
| **Tempat jalan** | Cloud milik orang lain | **Di server sendiri**: sekali klik di [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), Docker, atau VPS apa saja |

> 💡 **Prinsipnya: kemampuan ada di Naota, bukan di model.** Semua otak dapat kotak alat yang sama lewat satu pusat sambungan bersama (MCP Hub). Pindah dari Claude ke Gemini tidak membuat Anda rugi apa-apa, kecuali akses shell. Akses itu hanya ada di mesin CLI.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Animasi diagram: satu pesan obrolan masuk ke Naota, lalu Naota memilih alat paling kecil yang cukup untuk tugas itu, dari menjawab langsung sampai mengantrekan tugas, membuat agen, alur kerja, pengingat, atau loop">
</p>

---

## 🧠 15 otak, satu set alat

Pilih otak di halaman **Models**, dan ganti kapan saja Anda mau. Saat ini Naota mendukung **15 penyedia**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Animasi diagram: inti Naota di tengah, dikelilingi alat-alatnya (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins). Otak-otak dipasang bergantian, dan semua alat tetap menyala">
</p>

| Otak | Cara bayar | Shell, web, sub-agen |
|---|---|---|
| **Claude Code** | Langganan Claude Anda, atau API key Anthropic | ✅ |
| **ChatGPT** (lewat Codex) | Langganan ChatGPT Anda | ✅ |
| **Grok Build** | Langganan SuperGrok atau X Premium+ Anda | ✅ |
| **Antigravity CLI** | Langganan Google Anda (pilihan modelnya sama dengan Antigravity IDE, Claude juga ada) | Shell ✅ |
| **OpenRouter** | API key (ratusan model cukup dengan satu key) | lewat alat Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | lewat alat Naota |
| **Ollama Cloud** · **Ollama di komputer ini** | API key, atau gratis di perangkat Anda sendiri | lewat alat Naota |
| **Endpoint apa saja yang cocok dengan OpenAI atau Anthropic** | Tergantung syarat endpoint atau penjualnya | lewat alat Naota |
| **Muse** (Meta, lewat Muse Gateway) | Akun Muse Anda, disambungkan dengan menempel cookie (tidak resmi) | lewat alat Naota |

Semua otak bisa memakai server MCP yang Anda sambungkan. Semuanya bisa membaca dan menulis brain, menjalankan skill, mengantrekan kerja Kanban, serta membuat agen, alur kerja, loop, dan pengingat. Mesin CLI punya kemampuan tambahan: menjalankan **perintah shell**, **membuka dan mencari di web**, dan **membuat sub-agen yang kerja bersamaan**.

> [!WARNING]
> **Baca dulu sebelum menyuruh langganan bekerja di belakang layar.** Anthropic membatasi Claude Pro/Max untuk **pemakaian pribadi biasa** di Claude Code. Kerja di belakang layar tanpa henti (loop, pengingat, tugas Kanban, chatbot), jalan di VPS, atau satu akun dipakai beberapa orang, semuanya di luar batas itu. Jadi ada risiko akun Anda **dikunci**. Meski begitu, sampai sekarang belum ada laporan kasus seperti itu dari pengguna Naota. Kalau Anda mengalaminya, tolong kabari pengembang lewat [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota tidak pernah membaca token login Anda. Ia menjalankan program `claude` yang asli, tapi itu tidak membuat pemakaian di belakang layar sepanjang hari jadi boleh. Supaya aman, atur Claude Code memakai **API key** di halaman Models, atau pakai penyedia lain untuk **model kerja di belakang layar**. Hati-hati yang sama juga berlaku untuk langganan xAI. Lihat `server/claude_auth.py`.

---

## ✨ Apa saja fiturnya

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Animasi peta pengetahuan: catatan dan tautan muncul satu demi satu, sampai Second Brain tumbuh dari beberapa catatan menjadi lebih dari seribu">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Ngobrol dengannya
- **Suara tanpa pegang perangkat**: Anda bicara, Naota mendengar dan menjawab dengan suara (bawaannya Edge TTS yang gratis, bisa juga OpenAI dan ElevenLabs).
- **Sesi obrolan** bisa disimpan, dibuka lagi, dan dicari isinya. Sesi yang panjang dipadatkan jadi ringkasan, tidak dipotong.
- **Telegram, Slack, WhatsApp, Zalo, CLI, dan dashboard web**, semuanya tersambung ke Naota yang sama ([cara memasang Slack dan WhatsApp](../../en/29-slack-whatsapp.md)).
- **Bahasa apa saja**: Naota membalas dengan bahasa yang Anda pakai. Tampilannya tersedia dalam bahasa Inggris dan Vietnam.

### 🧠 Tidak lupa apa pun
- **Second Brain**: kumpulan file markdown (bisa dibuka di Obsidian) berisi ingatan jangka panjang, Wiki, dan Sources mentah.
- **Peta pengetahuan** dari catatan Anda yang saling tersambung lewat `[[wikilink]]`, di kanvas terang yang tetap jalan tanpa internet.
- **Belajar sendiri**: setiap selesai obrolan, Naota menyaring ingatan, pengetahuan wiki, dan skill. Tiap kali belajar jadi satu commit git, jadi **bisa dibatalkan dengan satu ketukan**.
- **Cadangan ke GitHub**: setiap brain disinkronkan dua arah ke repo pribadi, dan dipakai bersama oleh laptop dan VPS Anda.

</td>
<td width="50%" valign="top">

### ⚙️ Kerja saat Anda tidur
- **Tasks (Kanban)**: tulis tujuan Anda dengan kata-kata biasa. AI menyusun rinciannya, memilih siapa yang mengerjakan, menjalankannya di belakang layar, dan hanya memanggil Anda kalau ada masalah.
- **Loop dan pengingat**: kerja di belakang layar tiap selang waktu, di jam tertentu, atau dengan jadwal cron. Masing-masing memeriksa hasil kerjanya sendiri.
- **Agen dan alur kerja**: asisten khusus dengan ingatannya sendiri, yang bisa dirangkai jadi alur beberapa langkah lengkap dengan pengecekan.
- **Chatbot**: taruh satu agen di depan pelanggan Anda, lewat bot Telegram, Slack, WhatsApp, Lark, atau Zalo miliknya sendiri. Ada kotak masuk bersama yang bisa Anda ambil alih.

### 🔌 Sambungkan apa saja
- **Toko sambungan MCP**, bisa beberapa akun untuk satu layanan, dengan tiga tingkat izin yang **dijaga ketat** oleh Naota.
- **Skill dan plugin**: taruh satu folder untuk menambah cara kerja (skill) atau alat Python asli (plugin) bagi semua mesin.
- **Membuat gambar** dengan langganan ChatGPT yang sudah Anda pakai untuk masuk.
- **Catatan pemakaian**: token dan biaya per hari, per penyedia, dipisah antara yang Anda ketik sendiri dan yang jalan otomatis.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Animasi papan Kanban di malam hari: tugas bergeser sendiri dari Queued ke Running ke Review ke Done, lalu pagi harinya laporan masuk ke Telegram">
</p>


## 🏗️ Bagaimana Naota bekerja

```mermaid
flowchart LR
    subgraph You
        W[Web dashboard<br>voice + graph]
        T[Telegram]
        C[Naota CLI]
        Z[Zalo / bot channels]
    end
    subgraph Naota["NAOTA (FastAPI, self-hosted)"]
        R[Engine router]
        H[MCP Hub<br>shared toolbox]
        B[(Second Brain<br>Memory + Wiki + Sources)]
        Q[Background work<br>Tasks, loops, reminders]
    end
    subgraph Brains
        S[Subscription CLIs<br>Claude Code, Codex, Grok, Antigravity]
        A[API engines<br>OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama]
    end
    W & T & C & Z --> R
    R --> S & A
    S & A --> H
    H --> B
    H --> M[Your MCP servers<br>sales, ads, calendar, email...]
    Q --> R
```

- **Backend:** Python FastAPI di `server/`. Isinya mesin (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), alat (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), kerja di belakang layar (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), serta bahasa dan format lokal (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** HTML/CSS/JS biasa di `dashboard/`. Tanpa framework dan tanpa proses build, jadi tetap ringan di VPS kecil. Teks tampilan ada di `dashboard/i18n/`.
- **Second Brain:** kumpulan file markdown di `brains/<brain name>/`.

---

## 🚀 Cara memasang

> [!IMPORTANT]
> Otak AI di Naota punya **hak penuh** atas komputer. Kalau Naota dibuka untuk publik (Docker, VPS, Hostinger), ia **otomatis mewajibkan login**. Saat aplikasi dibuka, muncul layar untuk membuat akun atau masuk. Tanpa kata sandi, tidak ada yang bisa memakainya.

<details open>
<summary><b>Pilihan 1: Hostinger Docker Manager (domain + HTTPS, sekali klik)</b></summary>

> 🛒 **Belum punya VPS?** [Ambil VPS Hostinger di sini](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager sudah ada di dalamnya, jadi Naota bisa dipasang dengan sekali klik. Kalau VPS sudah siap, lanjutkan ke langkah di bawah.

Di VPS Hostinger, buka **Docker Manager → Compose → URL**, tempel link file Hostinger ini, lalu tekan **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Kotak **Environment** cukup diisi tiga kolom: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. Ada satu kolom tambahan yang boleh diisi, `NAOTA_AUTO_UPDATE`. Kalau diisi `true`, Naota memperbarui dirinya setiap hari.

Isi `DOMAIN_NAME` supaya Traefik di Hostinger membuatkan HTTPS:
- **Link gratis** (tanpa beli domain): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Nama host ada di hPanel → VPS, contohnya `naota.srv1234567.hstgr.cloud`.
- **Domain milik sendiri:** `DOMAIN_NAME=example.com`, lalu arahkan A record ke IP VPS.

Tunggu 1-3 menit sampai sertifikat jadi, lalu buka `https://<DOMAIN_NAME>`. VPS Anda tidak punya Traefik (misalnya image Ubuntu 26 polos)? Pakai link yang sama. `naota-gateway` (Caddy) yang ikut terpasang akan membuat sertifikat sendiri, asalkan port 80/443 tidak dipakai.

**Tiga langkah, cukup sekali:**
1. **Buat image GHCR jadi Public:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Buat akun admin:** isi `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (disarankan), atau buka aplikasi tepat sesudah deploy dan buat sendiri. Selama admin belum ada, siapa pun yang pertama membuka link bisa membuatnya. Sesudah itu **nyalakan 2FA** ([Keamanan dan akun](../../en/14-security-and-accounts.md)).
3. **Masuk ke satu otak** di halaman **Models**.

Rincian dan cara mengatasi masalah: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Pilihan 2: Docker di VPS apa saja (tidak perlu clone)</b></summary>

> 🛒 **Perlu VPS?** Pilihan ini juga jalan di [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Buka `http://<vps-ip>:7777`, lalu langsung buat nama pengguna dan kata sandi admin (paling sedikit 8 karakter). Bisa juga diisi lebih dulu lewat `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` di environment. Sesudah itu nyalakan 2FA.

Mau akses dari jauh tanpa domain? Jalankan `docker compose --profile tunnel up -d`, lalu `docker compose logs tunnel | grep trycloudflare` akan menampilkan link HTTPS.

</details>

<details>
<summary><b>Pilihan 3: Linux atau macOS, tanpa Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Skrip ini memasang Python, Node, dan otak-otak CLI. Ia juga membuat venv, mendaftarkan layanan yang menyala saat komputer hidup, lalu menampilkan alamatnya.

🍎 **macOS, buka seperti aplikasi biasa:** klik dua kali `NAOTA.app` (atau `Start NAOTA.command`). `./install.sh` membuat Naota menyala saat Anda login dan membuka dashboard (untuk mematikan: `./bin/naota-autostart.sh uninstall`). Rinciannya: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Pilihan 4: Windows (komputer pribadi)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` mengerjakan semuanya sekali jalan: Python, venv dan pustaka, empat otak CLI berlangganan (`claude`, `codex`, `agy`, `grok`), file `.env`, mengosongkan port 7777, lalu menyalakan server. Di akhir, ia menampilkan tabel otak mana saja yang sudah siap. Kalau tidak ada `winget`, pasang dulu Python 3.12 secara manual (centang "Add python.exe to PATH") dan Node.js LTS, lalu jalankan lagi.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Buka seperti aplikasi biasa:** sesudah jalan pertama kali, klik dua kali **`NAOTA.bat`**. Server menyala di belakang layar, dan dashboard terbuka di **jendelanya sendiri**, lengkap dengan ikon sendiri di taskbar. Pemasang membuat Naota menyala saat Anda login dan membuka dashboard (untuk mematikan: `naota-autostart.bat uninstall` atau tombol di Settings).

</details>

<details>
<summary><b>Beberapa Naota di satu VPS</b></summary>

Setiap Naota punya brain, pengaturan, dan akun yang benar-benar terpisah. Hanya tiga nilai yang berbeda di antara mereka: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** deploy lagi `docker-compose.hostinger.yml` sebagai stack kedua, lalu isi tiga kolom tadi.
- **VPS yang Anda urus sendiri:** jalankan proxy bersama `docker-compose.proxy.yml` sekali saja untuk satu mesin. Lalu beri tiap Naota folder sendiri dengan `docker-compose.multi.yml`. Proxy akan menemukan Naota baru dan meminta SSL dengan sendirinya.
- **Tanpa Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Panduan lengkapnya: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Pertama kali dibuka

Buka Naota, dan panduan awal akan menuntun Anda, dalam bahasa yang dipakai browser Anda:

1. **Akun admin**: wajib kalau Naota dibuka untuk publik, supaya orang asing tidak bisa masuk.
2. **Pilih otak**: masuk sekali dengan langganan, atau tempel API key. Kartu Claude Code punya sakelar **"Runs on"** untuk memilih antara langganan yang sedang dipakai masuk dan API key Anthropic.
3. **Pilih model**: kalau nanti ganti penyedia, tidak ada fitur yang hilang (kecuali perintah shell, yang hanya ada di mesin CLI).
4. **Pasang sambungan** (boleh dilewati): buka **Connections**, pilih layanan, lalu tempel key atau pindai kode QR. Setelah itu Naota melapor dengan angka sungguhan dari layanan itu.

---

## 📖 Memakai Naota

Menu di sisi kiri membagi halaman ke dalam **6 kelompok** dan menampilkan semuanya sekaligus. Hanya **Advanced** yang terlipat. Klik namanya untuk membukanya. Setiap halaman punya panduan di [docs/en/](../../en/README.md).

| Kelompok | Halaman | Bacaan |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat and voice](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [File manager](../../en/05-file-manager.md) · [Self-learning](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agen dan alur kerja), Teams, Chatbot, Skills | [Agents and workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Customer conversations](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [Recurring jobs and reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections and business data](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models and engines](../../en/10-models-and-engines.md) · [Getting started](../../en/01-getting-started.md) · [Security and accounts](../../en/14-security-and-accounts.md) · [Usage and cost](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Lainnya: [Second Brain: memori, Wiki, dan INGEST](../../en/13-second-brain.md) · [Cadangan ke GitHub](../../en/18-github-backup.md) · [Tasks dan Dataview di catatan](../../en/19-tasks-and-dataview.md) · [Merek dan domain sendiri](../../en/15-branding-and-domains.md) · [Mengatasi masalah](../../en/17-troubleshooting.md)

### Coba hal-hal ini

- **Tanya angka:** *"Penjualan hari ini dibanding kemarin bagaimana?"* Naota memakai sambungan yang tepat, lalu menjawab dengan angka sungguhan dan beberapa saran.
- **Olah pengetahuan:** masukkan sebuah file atau catatan. Naota membuat ringkasannya, mengambil poin penting, menuliskannya ke Wiki, dan mengusulkan tugas.
- **Titipkan kerja di belakang layar:** **Tasks** → **+ Assign goal** → *"rangkum penjualan minggu ini, cari barang yang lambat laku, tulis tiga caption untuk mendorongnya"*. AI merinci tugasnya, mengerjakannya, lalu melapor.
- **Buat jadwal:** *"ingatkan saya setiap hari kerja jam 8:30 untuk cek anggaran iklan"*, lewat chat atau di halaman **Scheduled**.
- **Pakai suara:** tekan tombol mikrofon (atau nyalakan mode tanpa pegang perangkat), bicara, lalu Naota menjawab dengan suara.


## ⚙️ Pengaturan (`.env`)

Semua baris boleh dibiarkan kosong, dan Naota tetap jalan. Salin `env.example` → `.env`, lalu isi yang Anda perlukan. Daftar lengkap beserta penjelasan tiap variabel ada di [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variabel | Artinya | Bawaan |
|---|---|---|
| `NAOTA_HOST` | Alamat yang didengarkan. `127.0.0.1` = hanya komputer ini, `0.0.0.0` = terbuka untuk publik | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` untuk memaksa login nyala atau mati (bawaan: nyala kalau dibuka untuk publik) | *(otomatis)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Membuat admin saat deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Nama host tambahan yang diizinkan (pelindung CSRF dan DNS-rebinding) | localhost + domain Anda |
| `NAOTA_STATE_DIR` | Tempat menyimpan pengaturan, sesi, dan kunci enkripsi | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Folder induk yang berisi semua brain | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` mematikan plugin buatan Anda sendiri (plugin menjalankan Python sungguhan di dalam server) | *(nyala)* |
| `TTS_VOICE` / `TTS_RATE` | Suara dan kecepatan bicara untuk Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Soal keamanan

- **Login wajib** di server publik sebelum fitur apa pun bisa dipakai, karena otak AI punya hak penuh atas komputer.
- **2FA (TOTP)**, batas jumlah percobaan login, kata sandi paling sedikit 8 karakter, cookie `Secure` saat memakai HTTPS, dan sesi yang habis setelah 30 hari.
- **Pelindung CSRF dan DNS-rebinding**: setiap permintaan tulis dari asal yang tidak dikenal akan ditolak.
- **Data rahasia dienkripsi** di `settings.json` (API key, token OAuth, token bot) dengan kunci khusus untuk tiap komputer.
- **Plugin buatan Anda dimuat secara bawaan, tapi tiap plugin tetap mati sampai Anda menyalakannya** di aplikasi. Isi `NAOTA_ENABLE_USER_PLUGINS=false` untuk mematikan semuanya.
- **Izin sambungan dijaga** oleh hub, bukan oleh model. Akun yang hanya boleh membaca tidak bisa dipakai untuk mengirim, membayar, atau menerbitkan.

Menemukan celah keamanan? Ikuti [SECURITY.md](../../../SECURITY.md), jangan buka issue publik.

---

## 🔄 Memperbarui

Di aplikasi: **Settings → Updates → Update now**. Ada bilah kemajuan, dan tombol untuk kembali ke versi lama kalau versi baru bermasalah. Di VPS: `cd naota && ./update.sh` (mengambil image baru lalu menyalakan ulang, data Anda di volume tetap aman).

---

## 🩺 Mengatasi masalah

| Gejala | Yang perlu dilakukan |
|---|---|
| Halaman Models bilang CLI belum terpasang, padahal sudah | **Restart Naota**: program yang sedang jalan masih memakai PATH dari saat ia mulai. |
| Port 7777 sudah dipakai, dan versi baru tidak mau menyala | Hentikan dulu program lama (`stop-naota.bat`, atau matikan PID-nya), lalu nyalakan lagi. |
| Hostinger tidak bisa mengambil image | Ubah paket GHCR jadi **Public**, lalu tunggu proses build GitHub Action selesai. |
| Satu otak bilang belum masuk | **Models** → kartu penyedia itu → masuk. |

Lebih lengkap di [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Susunan repo

```
naota/
├── server/          # FastAPI backend: engines, connections, background work, channels, memory
├── dashboard/       # Frontend (plain JS, no build step)
│   └── i18n/        # Interface strings, one JSON file per language
├── brains/          # Every Second Brain (default: brains/Brain Default)
├── system/          # Ships with the app: bundled plugins, system skills, connection catalogue
├── docs/            # User guides (docs/en/ in English) and translations (docs/i18n/)
├── tests/           # Python + JS test suite (python tests/run.py)
├── install.sh · install.ps1 · update.sh
├── Dockerfile · docker-compose*.yml
└── CLAUDE.md        # The system prompt Naota runs on
```

---

## 🌍 Bahasa yang didukung

| Bagian | Bahasa yang tersedia sekarang |
|---|---|
| **Balasan Naota** | Bahasa apa saja: ia membalas dengan bahasa yang Anda pakai, atau bahasa yang Anda kunci di Settings |
| **Dashboard dan pesan server** | 🇬🇧 English · 🇻🇳 Tiếng Việt, diatur per perangkat: tiap browser punya bahasanya sendiri sampai Anda memilih |
| **Toko sambungan, plugin, file awal untuk brain baru** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README dan langkah cepat** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Panduan lengkap** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Menambah bahasa cukup dengan menambah data, tidak perlu mengubah kode. Isi satu entri di `server/lang_registry.py` dan satu file `dashboard/i18n/<code>.json`. Kalau mau, tambahkan juga `system/mcp-catalog.<code>.json`. Bagian yang belum diterjemahkan akan tampil dalam bahasa Inggris. Mau ikut membantu? Lihat [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Ikut berkontribusi

Laporan bug, ide, terjemahan, dan pull request semuanya kami terima, dalam bahasa Inggris atau Vietnam.

| Mulai dari sini | Isinya |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Cara menyiapkan, menjalankan tes (`python tests/run.py`), dan aturan menulis kode |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Bagaimana bagian-bagiannya saling terhubung, plus peta modul server |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | Laporan bug, usulan fitur, tawaran menerjemahkan |

Mohon ikuti [Code of Conduct](../../../CODE_OF_CONDUCT.md). Masalah keamanan dilaporkan secara pribadi, sesuai cara di [SECURITY.md](../../../SECURITY.md).

Kalau Naota berguna untuk Anda, beri ⭐ pada repo ini supaya orang lain lebih mudah menemukannya.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Terima kasih

- **Otak:** [Claude Code](https://claude.com/claude-code) dan [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), serta API dari [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com), dan [Ollama](https://ollama.com).
- **Standar alat:** [Model Context Protocol](https://modelcontextprotocol.io). Seluruh toko sambungan Naota berjalan di atasnya.
- Ide Second Brain dan Bullet Journal versi digital.

## 📄 Izin pemakaian (lisensi)

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Semua hak dilindungi. Anggota komunitas NAOTA boleh mengunduh, memasang, dan memakai NAOTA tanpa biaya. Lihat [LICENSE](../../../LICENSE).


<div align="center">
<br>
Dibuat dengan ☕ di Vietnam oleh <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
