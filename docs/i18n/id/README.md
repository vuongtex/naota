<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo NAOTA">

# NAOTA

### AI yang bekerja untuk Anda, di komputer Anda sendiri. Anda yang memilih otaknya. Catatan dan ingatan tetap milik Anda.

Dibuat oleh **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)

<!-- flags:start -->
<p align="center">
<strong>🌐 Tersedia dalam 12 bahasa</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" title="Bahasa Indonesia" width="30">
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · 🇮🇩 **Bahasa Indonesia** · [🌍 Bantu menerjemahkan](../../../CONTRIBUTING.md#translations)

</div>

> Halaman ini terjemahan mesin. Versi asli bahasa Inggris: [README.en.md](../../../README.en.md).

## Pasang

Pilih baris untuk komputer Anda lalu tempel di terminal. Satu baris itu mengerjakan semuanya.

| Komputer Anda | Tempel ini |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux atau macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Malas mengetik? Buka Claude Code atau Codex, berikan tautan repo ini, lalu katakan *"pasangkan NAOTA untuk saya"*. Ia akan menjalankan baris yang sama.

Setelah selesai, buka **http://localhost:7777**. Pemasang menyiapkan Python, file `.env`, dan empat otak yang berjalan dengan langganan yang mungkin sudah Anda bayar: `claude`, `codex`, `agy`, dan `grok`. Anda masuk ke masing-masing di halaman **Models**. Tidak perlu perintah lagi.

Mau ikon aplikasi biasa? Pemasang desktop untuk Windows dan macOS ada di [QUICKSTART.md](QUICKSTART.md).

> **Perlu diketahui:** memasang CLI baru saat NAOTA sudah berjalan? **Mulai ulang NAOTA.** Program yang sedang berjalan hanya tahu PATH saat ia dimulai, jadi CLI baru tidak terlihat sampai ia dimulai lagi.

![Terminal memutar pemasangan satu baris: Python, empat otak langganan, dan .env masuk, lalu NAOTA mengabarkan sudah hidup di http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## Apa itu NAOTA

NAOTA bukan sekadar kotak obrolan. Ini AI yang menyelesaikan pekerjaan. Ia membaca dan menulis file. Ia memanggil layanan yang Anda hubungkan. Ia menjalankan skill. Ia menerima tugas yang berjalan di latar belakang, dan bisa menjadwalkan sesuatu.

Anda memakainya dari satu dasbor. Bisa mengetik atau berbicara. Di baliknya ada **Second Brain**: folder berisi catatan, ingatan, dan halaman wiki yang bertambah setiap kali Anda memakainya.

Tiga gagasan ada di semua bagian:

- **Anda memilih otaknya, dan bisa menggantinya kapan saja.** Pakai langganan Claude, ChatGPT, Grok, atau Google yang sudah Anda punya, atau cukup sebuah API key.
- **Kemampuan milik NAOTA, bukan milik model.** Setiap otak mendapat alat yang sama. Berganti otak tidak merugikan apa pun.
- **Hanya angka nyata.** Hubungkan aplikasi penjualan, iklan, kalender, atau email, dan NAOTA melapor dari sana. Kalau sumbernya belum terhubung, ia bilang begitu, bukan menebak.

![Pesan obrolan masuk ke NAOTA, yang memilih cara paling ringan untuk menyelesaikannya: jawaban biasa, tugas di antrean, agen baru, alur kerja, pengingat, atau loop](../../assets/diagrams/chat-to-action.svg)

## Pekerjaan Anda tetap milik Anda

Kebanyakan aplikasi AI menyimpan apa yang Anda bangun di dalamnya. Obrolan, ingatan tentang Anda, instruksi khusus, dan otomatisasi Anda semuanya ada di server mereka. Saat model yang lebih baik muncul di tempat lain, Anda mulai lagi dari nol. Saat harga naik atau model dihentikan, Anda tidak punya pilihan.

NAOTA membaliknya. Modelnya Anda sewa. Otaknya milik Anda. Semua yang Anda bangun adalah file di disk Anda sendiri:

| Yang Anda kumpulkan | Disimpan di mana | Jenis file |
|---|---|---|
| Riwayat obrolan | `conversations.db` di komputer atau VPS Anda, dipakai bersama semua otak | SQLite dengan pencarian teks penuh |
| Ingatan tentang Anda | `memory/` di dalam otak Anda: `MEMORY.md` ditambah satu file per fakta | Markdown |
| Pengetahuan | folder Wiki dan Sources di otak Anda | Markdown yang bisa dibuka Obsidian |
| Skill | `skills/<name>/SKILL.md` | Markdown |
| Agen dan alur kerja | `agents/*.md` dan `workflows/*.md` | Markdown dengan front matter |
| Loop dan pengingat | `Naota/loops/*.md` dan `Naota/reminders.json` | Markdown dan JSON |

Yang Anda dapatkan:

- **Ada model baru? Ganti di halaman Models dan lanjutkan.** Otak baru membaca ingatan yang sama dan menjalankan skill, agen, dan alur kerja yang sama.
- **Campur beberapa otak.** Model kuat untuk obrolan, model murah untuk tugas latar belakang, model Ollama lokal untuk catatan pribadi. Semuanya bekerja pada satu otak.
- **Bisa dibaca tanpa NAOTA.** Isinya markdown biasa. Kalau NAOTA hilang besok, catatan Anda tetap ada.
- **Setiap perubahan bisa dibatalkan.** Setiap putaran belajar adalah satu commit git. Seluruh otak bisa disinkronkan ke repo GitHub pribadi Anda, sehingga laptop dan VPS memakai yang sama.
- **Tidak ada cloud NAOTA di tengah.** Permintaan hanya pergi ke penyedia model yang Anda pilih. Dengan model Ollama lokal, tidak ada yang keluar dari komputer Anda.

## Otak yang bisa dipasang

Saat ini NAOTA bekerja dengan **15 penyedia**. Anda memilih di halaman **Models**.

![Inti NAOTA di tengah dengan alat-alatnya di sekeliling: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Otak dipasang bergantian dan setiap alat tetap menyala](../../assets/diagrams/swappable-brain.svg)

**Dengan langganan yang sudah Anda bayar** (tidak perlu membeli API key):

- **Claude Code**: langganan Claude Anda, atau API key Anthropic jika Anda mau.
- **ChatGPT lewat Codex**: langganan ChatGPT Anda.
- **Grok Build**: langganan SuperGrok atau X Premium+ Anda.
- **Antigravity CLI**: langganan Google Anda, dengan daftar model yang sama seperti Antigravity IDE, termasuk model Claude.

**Dengan API key:** OpenRouter (ratusan model di balik satu key), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek, dan Ollama Cloud.

**Jalan lain:** Ollama di komputer Anda sendiri (gratis), endpoint apa pun yang memakai format OpenAI atau Anthropic, dan Muse dari Meta lewat Muse Gateway (jalur tidak resmi yang memakai cookie yang ditempel).

Setiap otak bisa memakai koneksi Anda, membaca dan menulis otak Anda, menjalankan skill, mengantrekan tugas, serta membuat agen, alur kerja, loop, dan pengingat. Otak API mendapat shell sungguhan dan pencarian web lewat alat milik NAOTA sendiri. Otak CLI menambahkan shell bawaan, alat web, dan sub-agen paralel, dan bisa melanjutkan sesi sebelumnya.

> ⚠️ **Sebelum membiarkan langganan menjalankan tugas seharian.** Anthropic menjual Claude Pro dan Max untuk pemakaian pribadi yang wajar. Kerja latar belakang tanpa henti (loop, pengingat, antrean tugas, chatbot), berjalan di VPS, atau beberapa orang memakai satu akun sudah melewati batas itu. Akun bisa dikunci, meski sejauh ini belum ada pengguna NAOTA yang melaporkannya. Kalau terjadi pada Anda, kabari kami lewat [Issues](https://github.com/vuongtex/naota/issues/new/choose). NAOTA tidak membaca token login Anda; ia menjalankan program `claude` yang asli. Itu tetap tidak membuat pemakaian 24/7 menjadi diizinkan. Supaya tenang, ubah Claude Code ke **API key** di halaman Models, atau kirim kerja latar belakang ke penyedia lain. Hal yang sama berlaku untuk langganan xAI. Lihat `server/claude_auth.py`.

## Apa saja yang bisa dilakukan

![Graf pengetahuan terisi: catatan dan tautan muncul satu per satu saat Second Brain tumbuh dari beberapa catatan menjadi lebih dari seribu](../../assets/diagrams/second-brain-grows.svg)

**Bicara dengannya**

- Bicaralah dan ia menjawab dengan suara, tanpa tangan. Edge TTS gratis dan aktif secara bawaan; suara OpenAI dan ElevenLabs juga bisa.
- Obrolan disimpan, bisa dibuka lagi, dan bisa dicari kata per kata. Obrolan panjang diringkas, bukan dipotong.
- Jangkau NAOTA yang sama dari dasbor web, Telegram, Slack, WhatsApp, Zalo, atau terminal ([pengaturan Slack dan WhatsApp](../../en/29-slack-whatsapp.md)).
- Ia membalas dalam bahasa apa pun yang Anda pakai. Tampilannya tersedia dalam bahasa Inggris dan Vietnam.

**Mengingat**

- Otak Anda adalah folder markdown dengan ingatan jangka panjang, Wiki, dan Sources mentah. Obsidian bisa membukanya.
- Graf pengetahuan menunjukkan cara catatan Anda terhubung lewat `[[wikilink]]`. Bisa dipakai tanpa internet.
- Setelah setiap obrolan, NAOTA mencatat hal yang layak disimpan: ingatan, halaman wiki, skill. Setiap putaran adalah commit git, jadi satu ketukan bisa membatalkannya.
- Cadangkan setiap otak ke repo GitHub pribadi, dua arah.

**Bekerja saat Anda pergi**

- **Tasks** (tugas): jelaskan tujuan dengan kata-kata biasa. AI menuliskannya, memilih siapa yang mengerjakan, menjalankannya di latar belakang, dan hanya bertanya kalau ada yang tidak beres.
- **Loop dan pengingat**: tugas dengan pengatur waktu, pada jam tertentu, atau dengan jadwal cron. Masing-masing memeriksa hasilnya sendiri.
- **Agen dan alur kerja**: pembantu dengan ingatan sendiri, dirangkai menjadi langkah-langkah yang saling memeriksa.
- **Chatbot**: tempatkan agen untuk melayani pelanggan di Telegram, Slack, WhatsApp, Lark, atau Zalo. Obrolan mereka masuk ke satu kotak masuk, dan Anda bisa mengambil alih kapan saja.

**Hubungkan alat Anda**

- Toko koneksi. Satu layanan bisa punya beberapa akun, masing-masing dengan tingkat izin sendiri, dan NAOTA memblokir apa pun di atas tingkat itu.
- Tambahkan pengetahuan sebagai skill, atau alat Python sungguhan sebagai plugin. Setiap otak bisa memakai keduanya.
- Buat gambar dengan langganan ChatGPT yang sudah Anda masuki.
- Lihat token dan biaya per hari dan per penyedia, dengan obrolan Anda dipisah dari kerja latar belakang.

![Papan tugas di malam hari: kartu berpindah sendiri dari Queued ke Running ke Review ke Done, dan laporan sampai di Telegram pagi harinya](../../assets/diagrams/background-work.svg)

**Bagaimana bagian-bagiannya terhubung**

```mermaid
flowchart TB
    In["Anda: dasbor, suara, Telegram, Zalo, CLI"] --> Core["Server NAOTA (FastAPI)"]
    Jobs["Tugas, loop, pengingat"] --> Core
    Core --> Pick{"Otak yang mana?"}
    Pick --> Plans["CLI langganan: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Otak API: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: satu kotak alat untuk semua otak"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: ingatan, wiki, sumber")]
    Hub --> Apps["Layanan Anda: penjualan, iklan, kalender, email"]
```

Server ada di `server/`. Dasbor ditulis dengan HTML, CSS, dan JavaScript biasa di `dashboard/`, tanpa langkah build, jadi tetap ringan di VPS kecil. Teks tampilan ada di `dashboard/i18n/`. Setiap otak adalah satu folder di `brains/<brain name>/`.

## Cara pasang lainnya

> 🔒 Otak AI punya **hak penuh** di komputer tempat ia berjalan. Jadi saat NAOTA bisa dijangkau dari internet (Docker, VPS, Hostinger), ia **selalu meminta login**. Layar pertama meminta Anda membuat akun atau masuk.

### Hostinger Docker Manager: domain sendiri dan HTTPS dalam satu klik

> 🛒 **Belum punya VPS?** [Ambil VPS Hostinger di sini](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Sudah ada Docker Manager, jadi NAOTA terpasang dalam satu klik.

Di VPS, buka **Docker Manager → Compose → URL**, tempel tautan ini lalu tekan **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Kotak **Environment** butuh tiga isian: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, dan `NAOTA_ADMIN_PASSWORD`. Anda bisa menambah `NAOTA_AUTO_UPDATE=true` kalau ingin NAOTA memperbarui dirinya setiap hari.

`DOMAIN_NAME` membuat Traefik dari Hostinger memberi Anda HTTPS:

- **Alamat gratis:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Nama host ada di hPanel → VPS, misalnya `naota.srv1234567.hstgr.cloud`.
- **Domain sendiri:** `DOMAIN_NAME=example.com`, lalu arahkan record A ke IP VPS.

Tunggu satu sampai tiga menit untuk sertifikat, lalu buka `https://<DOMAIN_NAME>`. VPS Ubuntu polos tanpa Traefik bisa memakai tautan yang sama: `naota-gateway` (Caddy) bawaan akan mengambil sertifikat sendiri bila port 80 dan 443 kosong.

Lakukan tiga hal ini sekali saja:

1. **Jadikan image publik:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Buat admin:** isi `NAOTA_ADMIN_USER` dan `NAOTA_ADMIN_PASSWORD`, atau buka aplikasi tepat setelah deploy dan buat sendiri. Selama belum ada admin, siapa pun yang pertama membuka tautan bisa membuatnya. Lalu nyalakan 2FA ([Keamanan dan akun](../../en/14-security-and-accounts.md)).
3. **Hubungkan otak:** buka halaman **Models** lalu masuk.

Bantuan lebih lanjut: [DEPLOY.en.md](../../../DEPLOY.en.md).

### Docker di VPS mana pun, tanpa clone

> 🛒 **Perlu VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) juga cocok untuk cara ini.

```bash
# Perlu Docker. Belum punya Docker?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # opsional: masuk ke Claude sekali
docker compose up -d                                          # tarik image dan jalankan
```

Buka `http://<vps-ip>:7777` dan segera atur nama dan kata sandi admin (minimal 8 karakter). Anda juga bisa mengisi `NAOTA_ADMIN_USER` dan `NAOTA_ADMIN_PASSWORD` sebelumnya. Lalu nyalakan 2FA.

Tidak punya domain tapi ingin mengakses dari luar? Jalankan `docker compose --profile tunnel up -d`, lalu `docker compose logs tunnel | grep trycloudflare` menampilkan tautan HTTPS.

### Linux atau macOS tanpa Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Skrip ini memasang Python, Node, dan otak CLI, membuat venv, mengatur NAOTA agar menyala bersama komputer, dan mencetak alamat yang harus dibuka.

🍎 **Di Mac, buka seperti aplikasi:** klik dua kali `NAOTA.app` (atau `Start NAOTA.command`). `./install.sh` juga membuat NAOTA menyala saat Anda login dan membuka dasbor. Untuk mematikannya: `./bin/naota-autostart.sh uninstall`. Selengkapnya di [bin/README.md](../../../bin/README.md).

### Windows, di PC Anda sendiri

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` mengerjakan semuanya sekaligus: Python, venv dan pustaka, empat otak langganan (`claude`, `codex`, `agy`, `grok`), file `.env`, membebaskan port 7777, dan menyalakan server. Di akhir ia menampilkan tabel otak mana yang siap. Kalau PC Anda tidak punya `winget`, pasang sendiri Python 3.12 (centang "Add python.exe to PATH") dan Node.js LTS, lalu jalankan lagi.

```
Jalan dengan jendela dan log langsung:  setup.bat
Jalan diam-diam setelahnya:             start-naota.vbs   (log di server\naota.log)
Berhenti:                               stop-naota.bat
Dasbor:                                 http://localhost:7777
```

🪟 **Buka seperti aplikasi:** setelah jalan pertama, klik dua kali **`NAOTA.bat`**. Server menyala tanpa terlihat dan dasbor terbuka di **jendelanya sendiri** dengan tombol sendiri di taskbar. Pemasang juga membuat NAOTA menyala saat Anda login. Untuk mematikannya, jalankan `naota-autostart.bat uninstall` atau pakai tombol di Settings.

### Lebih dari satu NAOTA di VPS yang sama

Setiap salinan punya otak, pengaturan, dan akun sendiri. Hanya tiga nilai yang berbeda antar salinan: `NAOTA_NAME`, `NAOTA_HOST_PORT`, dan `DOMAIN_NAME`.

- **Hostinger:** deploy `docker-compose.hostinger.yml` lagi sebagai stack baru dan isi ketiganya.
- **VPS Anda sendiri:** jalankan proxy bersama `docker-compose.proxy.yml` sekali untuk seluruh mesin. Lalu beri setiap salinan foldernya sendiri dengan `docker-compose.multi.yml`. Proxy menemukan salinan baru dan mengurus SSL-nya sendiri.
- **Tanpa Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Panduan lengkap langkah demi langkah ada di [DEPLOY.en.md](../../../DEPLOY.en.md).

## Langkah pertama setelah pasang

Saat pertama membuka NAOTA, panduan singkat mengajak Anda melewati empat langkah, dalam bahasa browser Anda:

1. **Akun admin.** Wajib di server publik, supaya orang asing tidak masuk.
2. **Pilih otak.** Masuk sekali dengan langganan, atau tempel API key. Kartu Claude Code punya sakelar **Powered by** (berjalan dengan): langganan yang Anda masuki, atau API key Anthropic.
3. **Pilih model.** Anda bisa mengganti penyedia nanti tanpa kehilangan fitur apa pun.
4. **Tambahkan koneksi** kalau mau. Buka **Connections**, pilih layanan, lalu tempel key atau pindai kode QR. Sejak itu NAOTA melapor dengan angka nyata dari sana.

## Menemukan jalan

Halaman-halaman terbagi dalam **6 grup** di sisi kiri layar. Yang jarang dipakai (Command line, Plugins, Integrations, Saved logins, Shared links) ada di bawah **Advanced** pada menu akun di bagian bawah. Setiap halaman punya panduan di [docs/en/](../../en/README.md).

| Grup | Halaman di dalamnya | Baca lebih lanjut |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [Obrolan dan suara](../../en/02-chat-and-voice.md) · [Graf pengetahuan](../../en/03-knowledge-graph.md) · [Sesi](../../en/04-sessions.md) · [File](../../en/05-file-manager.md) · [Belajar sendiri](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [Agen dan alur kerja](../../en/07-agents-and-workflows.md) · [Chatbot](../../en/25-chatbots.md) · [Percakapan pelanggan](../../en/28-customer-conversations.md) · [Skill](../../en/06-skills.md) · [Browser](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [Tugas](../../en/21-kanban-work.md) · [Tugas berulang dan pengingat](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [Koneksi dan data bisnis](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [Terminal](../../en/27-code-terminal.md) · [Plugin](../../en/20-plugins.md) · [Brankas login](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [Model dan mesin](../../en/10-models-and-engines.md) · [Memulai](../../en/01-getting-started.md) · [Keamanan dan akun](../../en/14-security-and-accounts.md) · [Pemakaian dan biaya](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

Layak dilihat juga: [Second Brain: ingatan, Wiki, dan INGEST](../../en/13-second-brain.md) · [Cadangan GitHub](../../en/18-github-backup.md) · [Tugas dan Dataview di catatan](../../en/19-tasks-and-dataview.md) · [Merek dan domain sendiri](../../en/15-branding-and-domains.md) · [Mengatasi masalah](../../en/17-troubleshooting.md)

Hal yang bisa dicoba di hari pertama:

- **Tanyakan angka:** *"Bagaimana penjualan hari ini dibanding kemarin?"* NAOTA bertanya ke koneksi yang tepat dan menjawab dengan angka nyata plus satu dua saran.
- **Beri ia file:** jatuhkan dokumen atau catatan. NAOTA merangkumnya, mengambil poin pentingnya, menambahkannya ke Wiki, dan menyarankan langkah berikutnya.
- **Serahkan pekerjaan:** di **Tasks**, tekan **Give Naota a task** (beri tugas) dan tulis misalnya *"rangkum penjualan minggu ini, cari stok yang lambat, buat draf tiga posting untuk menjualnya"*. Ia merencanakan, mengerjakan, dan melapor kembali.
- **Pasang pengingat:** *"setiap hari kerja jam 8:30, ingatkan saya cek anggaran iklan"*. Katakan di obrolan; Anda akan menemukannya di daftar berulang pada halaman Tasks.
- **Pakai suara:** tekan mikrofon, atau nyalakan mode tanpa tangan, lalu bicara saja.

## Pengaturan di .env

NAOTA tetap berjalan meski semua baris kosong. Salin `env.example` ke `.env` dan tambahkan yang Anda perlukan saja. Setiap variabel dijelaskan di [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variabel | Fungsinya | Bawaan |
|---|---|---|
| `NAOTA_HOST` | Alamat untuk mendengarkan. `127.0.0.1` = hanya komputer ini, `0.0.0.0` = terbuka ke jaringan | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` atau `0` untuk memaksa login menyala atau mati (bawaannya menyala bila server publik) | *(otomatis)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Buat admin saat deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Nama host tambahan yang diterima (melindungi dari CSRF dan DNS rebinding) | localhost + domain Anda |
| `NAOTA_STATE_DIR` | Tempat pengaturan, sesi, dan kunci enkripsi disimpan | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Folder yang menampung semua otak | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` mematikan plugin yang Anda tambahkan sendiri (mereka menjalankan Python sungguhan di server) | *(menyala)* |
| `TTS_VOICE` / `TTS_RATE` | Suara Edge TTS mana yang berbicara, dan seberapa cepat | `en-US-EmmaMultilingualNeural` / `+5%` |

## Menjaga keamanan

- Di server publik, tidak ada yang berfungsi sebelum Anda login, karena otak punya hak penuh di komputer.
- 2FA dengan aplikasi autentikator, batas login gagal, kata sandi minimal 8 karakter, cookie `Secure` di bawah HTTPS, dan sesi yang berakhir setelah 30 hari.
- Permintaan tulis dari asal yang tidak dikenal ditolak (perlindungan CSRF dan DNS rebinding).
- API key, token OAuth, dan token bot di `settings.json` dienkripsi dengan kunci yang unik untuk komputer itu.
- Plugin yang Anda tambahkan dimuat secara bawaan, tetapi masing-masing tetap mati sampai Anda menyalakannya di aplikasi. `NAOTA_ENABLE_USER_PLUGINS=false` mematikan semuanya.
- Tingkat izin koneksi ditegakkan oleh NAOTA sendiri, bukan diserahkan ke model. Akun hanya-baca tidak bisa mengirim, membayar, atau memposting.

Menemukan celah keamanan? Ikuti [SECURITY.md](../../../SECURITY.md), jangan membuka issue publik.

## Pembaruan

Di aplikasi, tekan nomor versi di bagian bawah sisi kiri untuk membuka **Releases**, lalu tekan **Update right away**. Anda melihat bilah kemajuan, dan bisa kembali ke versi lama bila versi baru bermasalah. Di VPS: `cd naota && ./update.sh` menarik image baru dan memulai ulang. Data Anda di volume tetap aman.

## Kalau ada masalah

| Yang Anda lihat | Yang harus dilakukan |
|---|---|
| Halaman Models bilang CLI tidak ada, padahal sudah dipasang | **Mulai ulang NAOTA.** Program yang sedang berjalan masih memakai PATH lama. |
| Port 7777 sedang dipakai dan versi baru tidak mau jalan | Hentikan yang lama dulu (`stop-naota.bat`, atau akhiri prosesnya), lalu jalankan lagi. |
| Hostinger tidak bisa menarik image | Jadikan paket GHCR **Public** dan tunggu build di GitHub selesai. |
| Otak bilang belum masuk | Buka **Models**, buka kartu penyedia itu, lalu masuk. |

Solusi lain di [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## Isi repo ini

```
naota/
├── server/          # Backend: otak, koneksi, tugas latar belakang, kanal, ingatan
├── dashboard/       # Tampilan (JavaScript biasa, tanpa build)
│   └── i18n/        # Teks tampilan, satu file JSON per bahasa
├── brains/          # Semua Second Brain (yang pertama: brains/Brain Default)
├── system/          # Ikut bersama aplikasi: plugin bawaan, skill sistem, daftar koneksi
├── docs/            # Panduan: bahasa Inggris di docs/en/, terjemahan di docs/i18n/
├── tests/           # Tes Python dan JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # skrip pasang dan pembaruan
├── Dockerfile, docker-compose*.yml      # pengaturan kontainer
└── CLAUDE.md        # System prompt yang dipakai NAOTA
```

## Bahasa

| Bagian | Bahasa |
|---|---|
| **Jawaban NAOTA** | Bahasa apa pun. Ia menjawab dalam bahasa yang Anda pakai, atau yang Anda atur di Preferences |
| **Tampilan dan pesan server** | 🇬🇧 English · 🇻🇳 Tiếng Việt, dipilih per perangkat sampai Anda memilih sendiri |
| **Daftar koneksi, plugin, file awal otak baru** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Halaman ini dan panduan cepat** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Panduan lengkap** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Bahasa baru cukup butuh data, bukan kode: satu entri di `server/lang_registry.py` dan satu `dashboard/i18n/<code>.json`, ditambah `system/mcp-catalog.<code>.json` bila mau. Yang belum diterjemahkan tampil dalam bahasa Inggris. Mau membantu? Lihat [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Ikut membantu

Laporan bug, ide, terjemahan, dan pull request dipersilakan, dalam bahasa Inggris atau Vietnam.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): menyiapkan salinan pengembangan, menjalankan tes (`python tests/run.py`), mengikuti gaya kode.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): bagaimana bagian-bagian terhubung, dengan peta modul server.
- [Formulir issue](https://github.com/vuongtex/naota/issues/new/choose): melaporkan bug, meminta fitur, menawarkan terjemahan.

Mohon patuhi [Kode Etik](../../../CODE_OF_CONDUCT.md), dan laporkan masalah keamanan secara pribadi seperti dijelaskan di [SECURITY.md](../../../SECURITY.md).

Kalau NAOTA membantu Anda, sebuah ⭐ di repo membantu orang lain menemukannya.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Lisensi

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Hak cipta dilindungi. Anggota komunitas NAOTA boleh mengunduh, memasang, dan memakai NAOTA secara gratis. Lihat [LICENSE](../../../LICENSE).

NAOTA bekerja dengan otak dan alat buatan pihak lain: [Claude Code](https://claude.com/claude-code) dan [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) dari Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) dari OpenAI, [Grok Build](https://x.ai) dari xAI, [Antigravity](https://antigravity.google) dari Google, serta API dari [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com), dan [Ollama](https://ollama.com). Semua koneksi berjalan di atas [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Dibuat dengan ☕ di Vietnam oleh <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
