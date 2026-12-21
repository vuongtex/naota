<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo NAOTA">

# NAOTA

### Agen AI yang Anda hosting sendiri, dengan otak yang bisa ditukar dan Second Brain yang bertambah pintar setiap hari.

Jalankan di laptop atau VPS kecil. Ajak bicara lewat suara. Hubungkan Claude, ChatGPT, Grok, Gemini, atau salah satu dari 15 penyedia lainnya, semua tool tetap tersedia saat Anda berganti, lalu biarkan ia bekerja di latar belakang selama Anda tidur.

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

[Mulai cepat](#-mulai-cepat) · [Mengapa Naota](#-mengapa-naota) · [Otak](#-15-otak-satu-toolkit) · [Fitur](#-fitur) · [Instalasi](#-instalasi) · [Dokumentasi](../../en/README.md)


</div>

> 🌍 Halaman ini adalah terjemahan otomatis dari README berbahasa Inggris. Naota menjawab dalam bahasa apa pun yang Anda pakai saat menulis; untuk saat ini antarmukanya tersedia dalam bahasa Inggris dan Vietnam. Dokumentasi lengkap ada dalam bahasa Inggris ([docs/en](../../en/README.md)). Koreksi sangat kami harapkan ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Mulai cepat

**Cara termudah: minta AI Anda sendiri yang memasangnya.** Berikan tautan repo ini kepada Claude Code atau Codex di komputer Anda, lalu katakan *"pasang NAOTA untuk saya"*. Ia hanya perlu menjalankan satu perintah:

| Mesin | Satu perintah memasang semuanya |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Setelah itu buka **http://localhost:7777**. Penginstal menyiapkan Python, empat otak CLI berbasis langganan (`claude`, `codex`, `agy`, `grok`) dan file `.env`, lalu menyalakan server. Anda masuk ke setiap otak **di halaman Models pada dashboard**, tidak perlu lagi mengetik perintah.

> [!NOTE]
> Memasang CLI tambahan **setelah** Naota sudah berjalan? **Mulai ulang Naota.** Proses yang sedang berjalan tetap memakai PATH dari saat ia dinyalakan, jadi CLI yang dipasang belakangan tidak terlihat olehnya.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animasi: penginstal satu baris menyiapkan Python, empat otak CLI berbasis langganan dan file .env, lalu memberi tahu bahwa Naota berjalan di http://localhost:7777">
</p>

---

## 🤔 Mengapa Naota?

NAOTA **bukan** chatbot. NAOTA adalah **AI agentik yang Anda hosting sendiri** dan berjalan di komputer atau VPS milik Anda: ia membaca dan menulis file, memanggil tool lewat MCP, menjalankan skill, mengantrekan pekerjaan latar belakang, dan menjadwalkan dirinya sendiri. Semua itu dikendalikan dari **dashboard yang bisa diperintah dengan suara**, dilengkapi **Second Brain** (memori + wiki) yang terus menghimpun pengetahuan.

### Jebakan yang jarang diperingatkan orang

Pilih satu aplikasi AI dan pakai setiap hari selama setahun. Lalu lihat apa saja yang sudah menumpuk di dalamnya:

- **Ratusan percakapan**, berisi keputusan dan konteks yang Anda susun sepanjang jalan.
- **Memori** tentang siapa Anda, cara kerja Anda, dan apa yang dijual bisnis Anda.
- **Instruksi khusus, asisten, dan proyek**: pengetahuan praktis yang Anda setel berjam-jam.
- **Otomasi dan agen** yang hanya bisa berjalan di platform itu.

Semuanya tersimpan di server vendor, dalam format vendor. Kemudian model yang lebih bagus rilis di tempat lain. Anda bisa mencobanya, tetapi tidak bisa membawa hasil kerja Anda: aplikasi baru tidak mengenal Anda sama sekali, instruksi Anda tidak ikut pindah, dan riwayat Anda tertinggal. Fitur ekspor, kalau ada, biasanya hanya tumpukan log obrolan, bukan memori yang bisa dipakai tool lain.

Akhirnya Anda bertahan. Bukan karena model lama masih yang terbaik, melainkan karena pindah berarti mulai dari nol. Dan ketika vendor menaikkan harga, memperketat batas, mempensiunkan model, atau mengunci akun Anda, tidak ada rencana cadangan.

### Naota membaliknya: sewa modelnya, miliki otaknya

Di Naota, model hanyalah komponen yang bisa ditukar. Semua yang Anda bangun tetap bersama Anda, dalam bentuk file yang bisa Anda buka:

| Yang Anda bangun | Tempat penyimpanannya | Format |
|---|---|---|
| **Percakapan** | `conversations.db` di komputer atau VPS Anda sendiri, satu tempat apa pun otak yang menjawab | SQLite, bisa dicari teks lengkap |
| **Memori tentang Anda** | `memory/` di dalam brain Anda: `MEMORY.md` ditambah satu file per fakta | Markdown |
| **Pengetahuan** | folder Wiki dan Sources di brain Anda | Markdown, kompatibel dengan Obsidian |
| **Skill** | `skills/<name>/SKILL.md` | Markdown |
| **Agen dan workflow** | `agents/*.md`, `workflows/*.md` | Markdown dengan front matter |
| **Loop dan pengingat** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Apa untungnya bagi Anda:

- **Ada model baru? Ganti di halaman Models lalu lanjutkan.** Model itu membaca memori yang sama, menjalankan skill, agen, dan workflow yang sama, serta memanggil koneksi yang sama lewat MCP Hub. Tidak ada yang perlu dipindahkan atau dibangun ulang.
- **Pakai beberapa otak sekaligus.** Model yang kuat untuk percakapan, model yang lebih murah untuk pekerjaan latar belakang, model Ollama lokal untuk catatan pribadi, semuanya bekerja pada brain yang sama.
- **Tetap bisa dibaca tanpa Naota.** Brain Anda adalah folder berisi markdown. Buka di Obsidian atau editor apa pun. Kalau besok Naota hilang, pengetahuan Anda tetap ada dalam teks biasa.
- **Punya riwayat versi dan mudah dibawa.** Setiap sesi belajar adalah satu commit git yang bisa dibatalkan dengan sekali ketuk, dan seluruh brain bisa disinkronkan ke repo GitHub pribadi Anda, dipakai bersama oleh laptop dan VPS.
- **Data tetap di perangkat Anda.** Tidak ada cloud Naota di tengah. Permintaan hanya dikirim ke penyedia model yang Anda pilih, dan dengan model Ollama lokal permintaan itu tidak pernah keluar dari komputer Anda.

### Naota dibandingkan chatbot biasa

| | Chatbot biasa | **NAOTA** |
|---|---|---|
| **Otak** | Terkunci pada satu model, satu panggilan API tanpa status untuk tiap pesan | **Bisa ditukar**: 15 penyedia, masing-masing dengan perangkat lengkap berupa tool, MCP, skill, dan sesi, termasuk model yang berjalan di komputer Anda sendiri lewat Ollama |
| **Memori** | Lupa setelah setiap sesi | **Second Brain yang hidup**, mengingat Anda dan makin tebal di setiap percakapan |
| **Data** | Dikarang, atau tidak ada | **Angka nyata** dari koneksi yang Anda pasang (penjualan, iklan, kalender, email, pesan) |
| **Kerja** | Menjawab, lalu menunggu | **Loop latar belakang, pengingat, dan antrean tugas yang dijalankan AI**, lalu melapor kepada Anda |
| **Antarmuka** | Kotak obrolan | Dashboard + knowledge graph + **suara tanpa tangan** + Telegram, Slack, WhatsApp, Zalo + CLI |
| **Hasil kerja Anda** | Tetap di server vendor, dalam format vendor | **File biasa di komputer Anda**: riwayat, memori, skill, agen, dan workflow ikut pindah ke model baru mana pun |
| **Penerapan** | Cloud milik orang lain | **Hosting sendiri**: sekali klik di [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), Docker, atau VPS apa saja |

> 💡 **Filosofinya: kemampuan ada di Naota, bukan di model.** Setiap otak mendapat kotak perkakas yang sama lewat satu pusat koneksi bersama (MCP Hub). Pindah dari Claude ke Gemini tidak membuat Anda kehilangan apa pun kecuali akses shell, yang hanya dimiliki engine CLI.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Diagram animasi: sebuah pesan obrolan masuk ke Naota, yang memilih tool terkecil yang cukup untuk menyelesaikan pekerjaan, mulai dari menjawab langsung hingga mengantrekan tugas, membuat agen, workflow, pengingat, atau loop">
</p>

---

## 🧠 15 otak, satu toolkit

Pilih otak di halaman **Models** dan ganti kapan pun Anda mau. Saat ini Naota mendukung **15 penyedia**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Diagram animasi: inti Naota di tengah dikelilingi toolkit-nya (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), sementara otak-otak bergantian terpasang dan semua tool tetap menyala">
</p>

| Otak | Cara membayar | Shell, web, sub-agen |
|---|---|---|
| **Claude Code** | Paket Claude Anda, atau API key Anthropic | ✅ |
| **ChatGPT** (lewat Codex) | Paket ChatGPT Anda | ✅ |
| **Grok Build** | Paket SuperGrok atau X Premium+ Anda | ✅ |
| **Antigravity CLI** | Paket Google Anda (deretan model sama dengan Antigravity IDE, termasuk Claude) | Shell ✅ |
| **OpenRouter** | API key (ratusan model di balik satu key) | lewat tool Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | lewat tool Naota |
| **Ollama Cloud** · **Ollama di komputer ini** | API key, atau gratis di perangkat Anda sendiri | lewat tool Naota |
| **Endpoint apa pun yang kompatibel dengan OpenAI atau Anthropic** | Sesuai kebutuhan endpoint atau reseller tersebut | lewat tool Naota |
| **Muse** (Meta, lewat Muse Gateway) | Akun Muse Anda, dihubungkan dengan menempelkan cookie (tidak resmi) | lewat tool Naota |

Setiap otak bisa memanggil server MCP yang Anda hubungkan, membaca dan menulis brain, menjalankan skill, mengantrekan pekerjaan Kanban, serta membuat agen, workflow, loop, dan pengingat. Engine CLI juga bisa menjalankan **perintah shell**, **mengambil dan mencari di web**, dan **memunculkan sub-agen paralel**.

> [!WARNING]
> **Catatan sebelum membiarkan langganan menjalankan pekerjaan latar belakang.** Anthropic membatasi Claude Pro/Max untuk **pemakaian pribadi biasa** atas Claude Code. Eksekusi latar belakang terus-menerus (loop, pengingat, tugas Kanban, chatbot), menjalankannya di VPS, atau beberapa orang berbagi satu akun berada di luar cakupan itu, sehingga ada risiko akun **dikunci**, meskipun sejauh ini belum ada kasus yang dilaporkan pengguna Naota. Kalau hal itu terjadi pada Anda, mohon beri tahu pengembang lewat [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota tidak pernah membaca token login Anda: ia menjalankan biner `claude` yang asli, tetapi itu tidak membuat pemakaian latar belakang sepanjang waktu menjadi sah. Agar aman, atur Claude Code agar berjalan dengan **API key** di halaman Models, atau arahkan **model untuk pekerjaan latar belakang** ke penyedia lain. Kehati-hatian yang sama berlaku untuk paket xAI. Lihat `server/claude_auth.py`.

---

## ✨ Fitur

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Knowledge graph animasi: catatan dan tautan muncul satu per satu saat Second Brain tumbuh dari segelintir catatan menjadi lebih dari seribu">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Ajak bicara
- **Suara tanpa tangan**: Anda berbicara, Naota mendengarkan lalu menjawab dengan suara (bawaannya Edge TTS gratis, atau OpenAI dan ElevenLabs).
- **Sesi obrolan** yang bisa disimpan, dibuka lagi, dan dicari teks lengkapnya. Sesi yang panjang diringkas, bukan dipotong.
- **Telegram, Slack, WhatsApp, Zalo, CLI, dan dashboard web**, semuanya berbicara dengan Naota yang sama ([pengaturan Slack dan WhatsApp](../../en/29-slack-whatsapp.md)).
- **Bahasa apa pun**: Naota menjawab dalam bahasa yang Anda pakai saat menulis. Antarmukanya tersedia dalam bahasa Inggris dan Vietnam.

### 🧠 Mengingat segalanya
- **Second Brain**: vault markdown (kompatibel dengan Obsidian) berisi memori jangka panjang, Wiki, dan Sources mentah.
- **Knowledge graph** dari catatan Anda yang saling terhubung lewat `[[wikilink]]`, di kanvas terang yang tetap jalan tanpa internet.
- **Belajar mandiri**: setelah setiap percakapan, Naota menyaring memori, pengetahuan wiki, dan skill. Setiap sesi belajar adalah satu commit git, jadi **bisa dibatalkan dengan sekali ketuk**.
- **Cadangkan ke GitHub**: sinkronisasi dua arah setiap brain ke repo pribadi, dipakai bersama oleh laptop dan VPS Anda.

</td>
<td width="50%" valign="top">

### ⚙️ Bekerja selagi Anda tidur
- **Tasks (Kanban)**: serahkan sebuah tujuan dengan kata-kata biasa. AI menulis spesifikasinya, memilih pelaksana, menjalankannya di latar belakang, dan hanya memanggil Anda saat ada pengecualian.
- **Loop dan pengingat**: pekerjaan latar belakang dengan interval, jam tertentu, atau ekspresi cron, masing-masing memeriksa hasil kerjanya sendiri.
- **Agen dan workflow**: asisten spesialis dengan memori masing-masing, dirangkai menjadi workflow bertahap dengan verifikasi.
- **Chatbot**: tempatkan agen di depan pelanggan Anda pada bot Telegram, Slack, WhatsApp, Lark, atau Zalo miliknya sendiri, dengan kotak masuk bersama yang bisa Anda ambil alih.

### 🔌 Hubungkan apa saja
- **Toko koneksi MCP** dengan beberapa akun per layanan dan tiga tingkat izin yang **ditegakkan secara ketat** oleh Naota.
- **Skill dan plugin**: taruh sebuah folder untuk menambah pengetahuan praktis (skill) atau tool Python native (plugin) bagi setiap engine.
- **Pembuatan gambar** memakai paket ChatGPT yang sudah Anda masuki.
- **Pelacakan pemakaian**: token dan biaya per hari, per penyedia, dipisah antara yang Anda ketik dan yang berjalan sendiri.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Papan Kanban animasi pada malam hari: tugas berpindah sendiri dari Queued ke Running ke Review ke Done, dan sebuah laporan masuk ke Telegram di pagi hari">
</p>


## 🏗️ Cara kerjanya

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

- **Backend:** Python FastAPI di `server/`: engine (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), tool (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), pekerjaan latar belakang (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), bahasa dan lokal (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** HTML/CSS/JS biasa di `dashboard/`. Tanpa framework dan tanpa langkah build, jadi tetap ringan di VPS kecil. Teks antarmuka ada di `dashboard/i18n/`.
- **Second Brain:** vault markdown di `brains/<brain name>/`.

---

## 🚀 Instalasi

> [!IMPORTANT]
> Naota menjalankan otak AI dengan **hak penuh** atas komputer. Saat berjalan secara publik (Docker, VPS, Hostinger), Naota **mewajibkan login dengan sendirinya**: membuka aplikasi akan menampilkan layar buat akun atau masuk, dan tidak ada yang bisa mengendalikannya tanpa kata sandi.

<details open>
<summary><b>Opsi 1: Hostinger Docker Manager (domain + HTTPS, sekali klik)</b></summary>

> 🛒 **Belum punya VPS?** [Dapatkan VPS Hostinger di sini](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager sudah terpasang di dalamnya, jadi Naota bisa dipasang dengan sekali klik. Setelah siap, kembali ke langkah di bawah.

VPS Hostinger → **Docker Manager → Compose → URL** → tempel file Hostinger lalu tekan **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Kotak **Environment** hanya butuh tiga isian: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, ditambah `NAOTA_AUTO_UPDATE` yang opsional (isi dengan `true` agar Naota memperbarui dirinya setiap hari).

Isi `DOMAIN_NAME` supaya Traefik milik Hostinger menerbitkan HTTPS:
- **Tautan gratis** (tanpa membeli domain): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (hostname ada di hPanel → VPS, misalnya `naota.srv1234567.hstgr.cloud`).
- **Domain Anda sendiri:** `DOMAIN_NAME=example.com` lalu arahkan record A ke IP VPS.

Tunggu 1-3 menit sampai sertifikat terbit, lalu buka `https://<DOMAIN_NAME>`. VPS Anda tidak punya Traefik (image Ubuntu 26 polos)? Pakai tautan yang sama: `naota-gateway` (Caddy) yang ikut di dalamnya akan menerbitkan sertifikat sendiri asalkan port 80/443 kosong.

**Tiga langkah yang cukup dilakukan sekali:**
1. **Jadikan image GHCR Public:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Buat akun admin:** isi `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (disarankan), atau buka aplikasi segera setelah deploy lalu buat sendiri. Selama belum ada admin, siapa pun yang pertama membuka tautan bisa membuatnya. Setelah itu **aktifkan 2FA** ([Keamanan dan akun](../../en/14-security-and-accounts.md)).
3. **Masuk ke sebuah otak** di halaman **Models**.

Rincian dan pemecahan masalah: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Opsi 2: Docker di VPS mana pun (tidak perlu clone)</b></summary>

> 🛒 **Butuh VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) juga bisa menjalankan opsi ini.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Buka `http://<vps-ip>:7777` dan segera tetapkan nama pengguna serta kata sandi admin (minimal 8 karakter), atau isi lebih dulu `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` di environment. Lalu aktifkan 2FA.

Akses jarak jauh tanpa domain: `docker compose --profile tunnel up -d`, lalu `docker compose logs tunnel | grep trycloudflare` akan menampilkan tautan HTTPS.

</details>

<details>
<summary><b>Opsi 3: Linux atau macOS, tanpa Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Script ini memasang Python, Node, dan otak-otak CLI, membuat venv, mendaftarkan layanan yang menyala saat komputer dihidupkan, lalu menampilkan alamatnya.

🍎 **macOS, buka seperti aplikasi:** klik dua kali `NAOTA.app` (atau `Start NAOTA.command`). `./install.sh` membuat Naota menyala saat Anda login dan membuka dashboard (untuk mematikan: `./bin/naota-autostart.sh uninstall`). Rinciannya: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Opsi 4: Windows (komputer pribadi)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` mengerjakan semuanya dalam satu kali jalan: Python, venv dan library, empat otak CLI berbasis langganan (`claude`, `codex`, `agy`, `grok`), file `.env`, mengosongkan port 7777, lalu menyalakan server. Di akhir ia menampilkan tabel otak mana saja yang sudah siap. Tanpa `winget`, pasang dulu Python 3.12 (centang "Add python.exe to PATH") dan Node.js LTS secara manual, lalu jalankan lagi.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Buka seperti aplikasi:** setelah dijalankan pertama kali, klik dua kali **`NAOTA.bat`**. Server menyala di latar belakang dan dashboard terbuka di **jendelanya sendiri** dengan ikon sendiri di taskbar. Penginstal membuat Naota menyala saat Anda login dan membuka dashboard (untuk mematikan: `naota-autostart.bat uninstall` atau tombolnya di Settings).

</details>

<details>
<summary><b>Beberapa instance Naota di satu VPS</b></summary>

Brain, pengaturan, dan akun benar-benar terpisah untuk setiap instance. Hanya tiga nilai yang berbeda di antara mereka: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** deploy lagi `docker-compose.hostinger.yml` sebagai stack kedua dan isi ketiga nilai itu.
- **VPS yang Anda kelola sendiri:** jalankan proxy bersama `docker-compose.proxy.yml` sekali untuk seluruh mesin, lalu beri setiap instance foldernya sendiri dengan `docker-compose.multi.yml`. Proxy akan menemukan instance baru dan meminta SSL dengan sendirinya.
- **Native:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Langkah demi langkah: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Pertama kali dijalankan

Buka Naota dan wizard penyiapan akan memandu Anda, dalam bahasa browser Anda:

1. **Akun admin**: wajib saat berjalan secara publik, agar orang asing tidak bisa masuk.
2. **Pilih otak**: masuk sekali dengan langganan, atau tempel API key. Kartu Claude Code punya sakelar **"Runs on"** untuk memilih antara paket yang sudah Anda masuki dan API key Anthropic.
3. **Pilih model**: berganti penyedia nanti tidak menghilangkan fitur apa pun (kecuali perintah shell, yang hanya dimiliki engine CLI).
4. **Pasang koneksi** (opsional): buka **Connections**, pilih layanan, lalu tempel key atau pindai kode QR. Setelah itu Naota melapor berdasarkan angka nyata dari layanan tersebut.

---

## 📖 Menggunakan Naota

Menu di sisi kiri mengelompokkan halaman menjadi **6 grup** dan menampilkan semuanya sekaligus; hanya **Advanced** yang terlipat, klik namanya untuk membukanya. Setiap halaman punya panduan di [docs/en/](../../en/README.md).

| Grup | Halaman | Panduan |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Obrolan dan suara](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sesi](../../en/04-sessions.md) · [Pengelola file](../../en/05-file-manager.md) · [Belajar mandiri](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agen dan workflow), Teams, Chatbot, Skills | [Agen dan workflow](../../en/07-agents-and-workflows.md) · [Chatbot](../../en/25-chatbots.md) · [Percakapan pelanggan](../../en/28-customer-conversations.md) · [Skill](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [Pekerjaan berulang dan pengingat](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Koneksi dan data bisnis](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugin](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Model dan engine](../../en/10-models-and-engines.md) · [Memulai](../../en/01-getting-started.md) · [Keamanan dan akun](../../en/14-security-and-accounts.md) · [Pemakaian dan biaya](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Lainnya: [Second Brain: memori, Wiki dan INGEST](../../en/13-second-brain.md) · [Cadangan GitHub](../../en/18-github-backup.md) · [Tasks dan Dataview di catatan](../../en/19-tasks-and-dataview.md) · [Branding dan domain khusus](../../en/15-branding-and-domains.md) · [Pemecahan masalah](../../en/17-troubleshooting.md)

### Beberapa hal untuk dicoba

- **Minta angka:** *"Bagaimana pendapatan hari ini dibanding kemarin?"* Naota memanggil koneksi yang tepat dan menjawab dengan angka nyata beserta saran.
- **Olah pengetahuan:** masukkan sebuah file atau catatan. Naota merangkumnya, menarik wawasan, menuliskannya ke Wiki, dan mengusulkan tugas.
- **Serahkan pekerjaan latar belakang:** **Tasks** → **+ Assign goal** → *"rangkum penjualan minggu ini, cari stok yang lambat laku, buat tiga draf caption untuk mendorongnya"*. AI menyusun spesifikasinya, menjalankannya, lalu melapor kembali.
- **Jadwalkan sesuatu:** *"ingatkan saya setiap hari kerja jam 8:30 untuk memeriksa anggaran iklan"*, lewat obrolan atau di halaman **Scheduled**.
- **Pakai suara:** tekan mikrofon (atau aktifkan mode tanpa tangan), bicaralah, dan Naota menjawab dengan suara.


## ⚙️ Konfigurasi (`.env`)

Setiap baris boleh dibiarkan kosong dan Naota tetap berjalan. Salin `env.example` → `.env` lalu tambahkan yang Anda perlukan. Daftar lengkap beserta penjelasan setiap variabel ada di [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variabel | Arti | Bawaan |
|---|---|---|
| `NAOTA_HOST` | Alamat yang didengarkan. `127.0.0.1` = hanya komputer ini, `0.0.0.0` = publik | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` untuk memaksa login aktif atau mati (bawaan: aktif saat terbuka untuk publik) | *(otomatis)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Membuat admin saat deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Hostname tambahan di daftar izin (perlindungan CSRF dan DNS-rebinding) | localhost + domain Anda |
| `NAOTA_STATE_DIR` | Tempat menyimpan pengaturan, sesi, dan kunci enkripsi | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Folder induk yang menampung setiap brain | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` mematikan plugin buatan Anda sendiri (plugin itu menjalankan Python sungguhan di dalam server) | *(aktif)* |
| `TTS_VOICE` / `TTS_RATE` | Suara dan kecepatan untuk Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Keamanan

- **Login wajib** di server publik sebelum fitur apa pun bisa dipakai, karena otak berjalan dengan hak penuh atas komputer.
- **2FA (TOTP)**, pembatasan percobaan login, kata sandi minimal 8 karakter, cookie `Secure` di bawah HTTPS, sesi yang kedaluwarsa setelah 30 hari.
- **Perlindungan CSRF dan DNS-rebinding**: setiap permintaan tulis dari asal yang tidak dikenal akan ditolak.
- **Rahasia dienkripsi** di `settings.json` (API key, token OAuth, token bot) dengan kunci khusus untuk tiap mesin.
- **Plugin buatan Anda dimuat secara bawaan, tetapi masing-masing tetap mati sampai Anda mengaktifkannya** di aplikasi; isi `NAOTA_ENABLE_USER_PLUGINS=false` untuk mematikan semuanya.
- **Izin koneksi ditegakkan** oleh hub, bukan oleh model: akun yang hanya boleh membaca tidak bisa dipakai untuk mengirim, membayar, atau menerbitkan.

Menemukan celah keamanan? Silakan ikuti [SECURITY.md](../../../SECURITY.md), jangan membuka issue publik.

---

## 🔄 Pembaruan

Di aplikasi: **Settings → Updates → Update now**, lengkap dengan bilah kemajuan dan tombol kembalikan jika build baru bermasalah. Di VPS: `cd naota && ./update.sh` (menarik image baru dan menyalakan ulang; data Anda di volume tetap tersimpan).

---

## 🩺 Pemecahan masalah

| Gejala | Yang perlu dilakukan |
|---|---|
| Halaman Models bilang sebuah CLI belum terpasang, padahal sudah | **Mulai ulang Naota**: proses yang berjalan tetap memakai PATH dari saat ia dinyalakan. |
| Port 7777 sedang dipakai dan build baru tidak mau menyala | Hentikan dulu proses lama (`stop-naota.bat`, atau matikan PID-nya), lalu nyalakan lagi. |
| Hostinger tidak bisa menarik image | Atur paket GHCR menjadi **Public** dan tunggu build GitHub Action selesai. |
| Sebuah otak bilang belum masuk | **Models** → kartu penyedia tersebut → masuk. |

Selengkapnya di [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Struktur repositori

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

## 🌍 Bahasa

| Apa | Bahasa saat ini |
|---|---|
| **Jawaban Naota** | Bahasa apa pun: ia menjawab dalam bahasa yang Anda pakai saat menulis, atau bahasa yang Anda tetapkan di Settings |
| **Dashboard dan pesan server** | 🇬🇧 English · 🇻🇳 Tiếng Việt, per perangkat: setiap browser memakai bahasanya sendiri sampai Anda memilih satu |
| **Toko koneksi, plugin, file awal untuk brain baru** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README dan panduan mulai cepat** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Dokumentasi lengkap** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Menambah bahasa adalah perubahan data, bukan perubahan kode: satu entri di `server/lang_registry.py` ditambah satu file `dashboard/i18n/<code>.json`, dan bila perlu `system/mcp-catalog.<code>.json`. Apa pun yang belum diterjemahkan akan tampil dalam bahasa Inggris. Lihat [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) kalau Anda ingin membantu.

---

## 🤝 Berkontribusi

Laporan bug, ide, terjemahan, dan pull request semuanya disambut, dalam bahasa Inggris atau Vietnam.

| Mulai dari sini | Apa yang Anda dapat |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Cara menyiapkan, menjalankan tes (`python tests/run.py`), dan aturan penulisan kode |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Bagaimana bagian-bagiannya saling terhubung, dan peta modul server |
| [Template issue](https://github.com/vuongtex/naota/issues/new/choose) | Laporan bug, permintaan fitur, tawaran menerjemahkan |

Mohon patuhi [Code of Conduct](../../../CODE_OF_CONDUCT.md), dan laporkan masalah keamanan secara pribadi seperti dijelaskan di [SECURITY.md](../../../SECURITY.md).

Kalau Naota bermanfaat bagi Anda, sebuah ⭐ di repo ini membantu orang lain menemukannya.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Kredit

- **Otak:** [Claude Code](https://claude.com/claude-code) dan [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), serta API dari [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) dan [Ollama](https://ollama.com).
- **Standar tool:** [Model Context Protocol](https://modelcontextprotocol.io). Seluruh toko koneksi Naota dibangun di atasnya.
- Pola Second Brain dan Bullet Journal digital.

## 📄 Lisensi

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Hak cipta dilindungi undang-undang. Anggota komunitas NAOTA boleh mengunduh, memasang, dan memakai NAOTA tanpa biaya. Lihat [LICENSE](../../../LICENSE).


<div align="center">
<br>
Dibuat dengan ☕ di Vietnam oleh <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
