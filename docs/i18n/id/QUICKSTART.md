<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - Mulai cepat

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · **Bahasa Indonesia***

> Halaman ini adalah terjemahan otomatis dari panduan mulai cepat berbahasa Inggris.

Halaman ini membawa Anda dari nol sampai NAOTA siap dipakai dalam beberapa menit. Setiap fitur punya panduannya sendiri di [docs/en/](../../en/README.md).

## Komputer pribadi (Windows, macOS) - unduh penginstal

Di komputer yang Anda pakai sehari-hari, NAOTA terpasang seperti aplikasi biasa. Anda menjalankan satu file, dan sejak itu ikon NAOTA yang membukanya. Penginstal memeriksa apa yang sudah ada di komputer (Git, Python, Node, otak AI) dan hanya menambahkan yang belum ada.

- **Windows 10/11:** unduh [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), klik dua kali, lalu terus tekan Next. Setiap langkah pemasangan tampil di dalam jendela Setup, tanpa jendela hitam tambahan, dan semuanya selesai dalam beberapa menit. Di akhir, ikon NAOTA muncul di Desktop dan di menu Start.
- **macOS 11 atau lebih baru:** buka **Terminal** (dari Launchpad, ketik Terminal), tempel baris di bawah ini lalu tekan Enter. macOS tidak menampilkan peringatan untuk aplikasi yang dipasang dengan cara ini:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  Script ini mengunduh NAOTA, menaruh **NAOTA** di **Applications**, dan menuntaskan pemasangan di jendela Terminal tersebut. Mungkin ia sekali meminta akun admin NAOTA dan kata sandi Mac Anda. Setelah itu, buka NAOTA dari Launchpad.

  Anda juga bisa memakai file: unduh [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), buka, seret **NAOTA** ke **Applications**, lalu jalankan dari Launchpad. Aplikasi ini belum punya tanda tangan Apple Developer ID, jadi macOS menolak saat pertama kali dibuka; lihat catatan "diblokir" di bawah untuk mengizinkannya.

Ikon itu membuka NAOTA di jendelanya sendiri, tanpa bilah alamat. NAOTA juga menyala sendiri saat komputer dinyalakan, dan tombol **Update** di dalam aplikasi bekerja sama seperti pada pemasangan lainnya. Data Anda disimpan di folder `Naota` di dalam folder pengguna Anda, dan menghapus aplikasi tidak menghapus folder itu.

**Windows: cara tanpa layar peringatan (disarankan).** Penginstal Windows belum punya tanda tangan kode, jadi browser memblokirnya saat pertama kali diunduh. Satu baris perintah mengambil penginstal yang sama, lengkap dengan logo NAOTA, tanpa diblokir. Tekan Start, ketik `PowerShell`, buka, tempel baris ini lalu tekan Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Kalau unduhan lewat browser diblokir:
- Edge atau Chrome menampilkan "Naota-Setup.exe isn't commonly downloaded" dan tidak menyimpan apa pun: di daftar Downloads, arahkan kursor ke baris itu, tekan tiga titik, pilih **Keep**, lalu **Show more** dan **Keep anyway**.
- Windows menampilkan "Windows protected your PC": tekan **More info**, lalu **Run anyway**.
- Antivirus menghapus file itu, atau Windows memblokirnya tanpa menawarkan **Run anyway** (Smart App Control aktif): lewati file .exe. Pasang [Git](https://git-scm.com/download/win), buka PowerShell, tempel baris ini lalu tekan Enter. Setelah selesai, NAOTA ada di http://localhost:7777 dan menyala bersama komputer:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS menolak membuka aplikasi: buka **System Settings → Privacy & Security**, gulir ke paling bawah, tekan **Open Anyway**, lalu jalankan NAOTA lagi.

## Opsi 1 - VPS Hostinger dengan Docker Manager (sekali klik)

> 🛒 **Belum punya VPS?** [VPS Hostinger tersedia di sini](https://www.hostinger.com?REFERRALCODE=VUONGTEX). VPS ini sudah dilengkapi Docker Manager, yang memasang NAOTA dengan sekali klik. Setelah VPS siap, ikuti langkah di bawah.

1. Di hPanel, buka VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Tempel alamat ini:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Opsional, untuk domain dengan HTTPS) isikan ini di kotak **Environment**:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (Hostname tercantum di hPanel → VPS, misalnya `naota.srv1234567.hstgr.cloud`.)
4. Tekan **Deploy** dan tunggu 1 sampai 3 menit. Tombol **Open** (atau `https://<DOMAIN_NAME>`) lalu membuka aplikasinya.
5. Layar pertama meminta Anda membuat akun admin. Setelah itu, masukkan Claude Code sekali dari terminal container: `claude auth login --claudeai`.

Di VPS dengan **Ubuntu 26**, atau sistem polos tanpa Traefik milik Hostinger, tempel alamat yang sama dan biarkan `DOMAIN_NAME` kosong kalau mau. Tombol **Open** lalu mengarahkan Anda ke `https://naota.srvXXXX.hstgr.cloud` atau `https://srvXXXX.hstgr.cloud`, dan **Preferences → Domain** memberi tahu kapan alamat itu sudah aktif. Container `naota-gateway` di dalam stack mendapatkan sertifikat HTTPS untuk `DOMAIN_NAME` selama port 80 dan 443 kosong, jadi buka kedua port itu di firewall.

Memperbarui: tekan **⬆ Update right away** di halaman Releases pada aplikasi, atau **Redeploy** di Docker Manager (image-nya `:latest` dengan `pull_policy: always`). Data brain tetap tersimpan di volume-nya dengan cara mana pun.

## Opsi 2 - Docker di komputer atau VPS apa pun

> 🛒 **Sedang mencari VPS?** Opsi ini juga berjalan di [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Lalu buka http://localhost:7777. Tambahkan `-f docker-compose.https.yml` ke perintah itu untuk HTTPS lewat Caddy.

## Opsi 3 - Langsung di Windows, tanpa Docker

1. Pasang Python 3.12 dan Node 22.
2. Jalankan `setup.bat` sekali di folder proyek. Script ini membuat .venv, memasang dependensi, dan juga memasang dua engine CLI, Claude Code dan Codex.
3. Jalankan `start-naota.bat` untuk menyalakan NAOTA di latar belakang, dan `stop-naota.bat` untuk menghentikannya.
4. Buka http://localhost:7777 di browser.

## Setelah menyala

- **Pilih engine dan model** di halaman **Models** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Hubungkan data Anda** (POS, iklan, kalender, Zalo...) di halaman **Connections**, agar laporan memakai angka nyata. Lihat [docs/09](../../en/09-connections-and-business-data.md).
- **Cadangkan brain ke GitHub** di halaman **Memory**, agar tidak ada data yang hilang. Lihat [docs/18](../../en/18-github-backup.md).
- **Pantau pemakaian token** di tab **Amount used** pada **Preferences**. Lihat [docs/23](../../en/23-usage-and-cost.md).

## Semua panduan

[docs/en/README.md](../../en/README.md) memuat satu panduan untuk setiap fitur: obrolan dan suara, knowledge graph, skill, agen, workflow, pekerjaan berulang, Kanban, belajar mandiri, koneksi, Telegram, Zalo, plugin, keamanan, cadangan, dan lainnya. Panduan berbahasa Vietnam ada di [docs/README.md](../../README.md).

## Masalah yang sering muncul

- **Tombol Update tidak melakukan apa-apa di Hostinger.** Tombol itu bergantung pada container `naota-watchtower`, yang sudah ikut di dalam stack. Kalau stack menampilkan "Partially running", baca log container tersebut. Kalau tidak bisa diperbaiki, perbarui dengan **Redeploy** di Docker Manager.
- **ChatGPT/Codex menjawab "model not supported".** Pilih model Codex di halaman Models, misalnya `gpt-5.5`. `gpt-5-mini` dan `gpt-4o` adalah model API, dan akun Codex tidak bisa menjalankannya.
- Masalah lainnya: [docs/17 - Pemecahan masalah](../../en/17-troubleshooting.md).
