<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - クイックスタート

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · **日本語** · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> このページは英語版クイックスタートを機械翻訳したものです。

このページに沿えば、何もない状態から数分で NAOTA が動くようになります。機能ごとの詳しいガイドは [docs/en/](../../en/README.md) にあります。

## 自分のパソコン（Windows、macOS）- インストーラーを使う

毎日使うパソコンなら、NAOTA は普通のアプリと同じようにインストールできます。ファイルを 1 つ実行すれば、あとは NAOTA のアイコンから開けます。インストーラーはそのマシンにすでにあるもの（Git、Python、Node、AI の頭脳）を調べ、足りないものだけを追加します。

- **Windows 10/11：** [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe) を入手してダブルクリックし、Next を押し続けます。インストールの各段階は Setup ウィンドウの中に表示され、黒いウィンドウが別に開くことはありません。全体で数分です。終わるとデスクトップとスタートメニューに NAOTA のアイコンができます。
- **macOS 11 以降：** **ターミナル** を開き（Launchpad で Terminal と入力）、下の 1 行を貼り付けて Enter を押します。この方法で入れたアプリには、macOS は警告を出しません。
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  スクリプトが NAOTA をダウンロードし、**NAOTA** を **Applications** に置いて、そのターミナルウィンドウの中でインストールを最後まで進めます。途中で一度、NAOTA の管理者アカウントと Mac のパスワードを聞かれることがあります。終わったら Launchpad から NAOTA を起動します。

  ファイルから入れることもできます。[Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg) を入手して開き、**NAOTA** を **Applications** にドラッグして、Launchpad から起動します。このアプリにはまだ Apple Developer ID の署名がないため、最初の起動は macOS に拒否されます。通す方法は下の「ブロックされたとき」を見てください。

アイコンから開くと、NAOTA はアドレスバーのない専用ウィンドウで表示されます。パソコンを起動すると NAOTA も自動で立ち上がり、アプリ内の **Update** ボタンもほかの入れ方と同じように使えます。データはユーザーフォルダの中の `Naota` フォルダに保存され、アプリを削除してもこのフォルダは残ります。

**Windows：警告画面を出さずに入れる方法（おすすめ）。** Windows 用インストーラーにはまだコード署名がないため、ブラウザでダウンロードすると最初はブロックされます。代わりに 1 行のコマンドを使えば、NAOTA のロゴ入りの同じインストーラーをブロックされずに取得できます。スタートを押して `PowerShell` と入力して開き、次の 1 行を貼り付けて Enter を押します。
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

ブラウザでのダウンロードがブロックされたとき：
- Edge や Chrome に「Naota-Setup.exe isn't commonly downloaded」と出てファイルが残らない場合：ダウンロード一覧でその行にマウスを合わせ、3 つの点を押して **Keep** を選び、続けて **Show more**、**Keep anyway** を押します。
- Windows に「Windows protected your PC」と出た場合：**More info** を押し、次に **Run anyway** を押します。
- ウイルス対策ソフトがファイルを消してしまう、または Windows がブロックして **Run anyway** が出ない場合（Smart App Control がオン）：.exe は使いません。[Git](https://git-scm.com/download/win) を入れてから PowerShell を開き、次の 1 行を貼り付けて Enter を押します。完了すると NAOTA が http://localhost:7777 で使えるようになり、パソコンの起動と一緒に立ち上がります。
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS がアプリを開かせてくれない場合：**System Settings → Privacy & Security** を開いて一番下までスクロールし、**Open Anyway** を押してから、もう一度 NAOTA を起動します。

## 方法 1 - Docker Manager 付きの Hostinger VPS（ワンクリック）

> 🛒 **まだ VPS がない場合は** [こちらから Hostinger VPS を用意できます](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。Docker Manager が付いていて、NAOTA をワンクリックで入れられます。VPS の準備ができたら、下の手順に進んでください。

1. hPanel で VPS → **Docker Manager** → **Compose** → **Compose from URL** と進みます。
2. 次のアドレスを貼り付けます。
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. （任意。HTTPS 付きのドメインを使う場合）**Environment** 欄に次を書きます。
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   （ホスト名は hPanel → VPS に載っています。例：`naota.srv1234567.hstgr.cloud`。）
4. **Deploy** を押して 1 分から 3 分ほど待ちます。その後 **Open** ボタン（または `https://<DOMAIN_NAME>`）でアプリが開きます。
5. 最初の画面で管理者アカウントの作成を求められます。そのあと、コンテナのターミナルから Claude Code に一度だけサインインします：`claude auth login --claudeai`。

**Ubuntu 26** の VPS や、Hostinger の Traefik がない素のシステムでも、同じアドレスを貼り付ければ大丈夫です。`DOMAIN_NAME` は空のままでもかまいません。その場合 **Open** を押すと `https://naota.srvXXXX.hstgr.cloud` か `https://srvXXXX.hstgr.cloud` に移動し、そのアドレスが使えるようになったかは **Preferences → Domain** で確認できます。スタックに含まれる `naota-gateway` コンテナは、ポート 80 と 443 が空いていれば `DOMAIN_NAME` 用の HTTPS 証明書を取得します。ファイアウォールで両方を開けておいてください。

アップデート：アプリの Releases ページで **⬆ Update right away** を押すか、Docker Manager で **Redeploy** を押します（イメージは `:latest` で、`pull_policy: always` です）。どちらの方法でも、頭脳のデータはボリュームに残ります。

## 方法 2 - どのパソコンや VPS でも使える Docker

> 🛒 **VPS をお探しなら** この方法も [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) で動きます。

```
docker compose -f docker-compose.yml up -d
```
そのあと http://localhost:7777 を開きます。Caddy を通して HTTPS にしたい場合は、コマンドに `-f docker-compose.https.yml` を加えます。

## 方法 3 - Docker を使わず Windows で直接動かす

1. Python 3.12 と Node 22 をインストールします。
2. プロジェクトのフォルダで `setup.bat` を一度実行します。.venv を作り、必要なライブラリを入れ、2 つの CLI エンジン（Claude Code と Codex）もインストールします。
3. `start-naota.bat` で NAOTA を裏で起動し、`stop-naota.bat` で止めます。
4. ブラウザで http://localhost:7777 にアクセスします。

## 起動したあとは

- **Models** ページで **エンジンとモデルを選びます**（Claude Code、ChatGPT/Codex、Antigravity CLI、OpenRouter、OpenAI、Google Gemini、Anthropic API、Groq、DeepSeek、Ollama）。
- **Connections** ページで **データをつなぎます**（POS、広告、カレンダー、Zalo など）。レポートが本物の数字で作られるようになります。[docs/09](../../en/09-connections-and-business-data.md) を参照してください。
- **Memory** ページで **頭脳を GitHub にバックアップします**。これでデータを失いません。[docs/18](../../en/18-github-backup.md) を参照してください。
- **Preferences** の **Amount used** タブで **トークンの使用量を見守ります**。[docs/23](../../en/23-usage-and-cost.md) を参照してください。

## ガイドの一覧

[docs/en/README.md](../../en/README.md) に、機能ごとのガイドが並んでいます。チャットと音声、ナレッジグラフ、Skill、Agent、Workflow、定期ジョブ、Kanban、自己学習、接続、Telegram、Zalo、Plugin、セキュリティ、バックアップなどです。ベトナム語のガイドは [docs/README.md](../../README.md) にあります。

## よくあるトラブル

- **Hostinger で Update ボタンを押しても何も起きない。** このボタンは、スタックに含まれる `naota-watchtower` コンテナに頼っています。スタックが「Partially running」と表示されている場合は、そのコンテナのログを見てください。直せないときは、Docker Manager の **Redeploy** でアップデートします。
- **ChatGPT/Codex が「model not supported」と答える。** Models ページで `gpt-5.5` などの Codex モデルを選んでください。`gpt-5-mini` や `gpt-4o` は API 用のモデルで、Codex アカウントでは動かせません。
- そのほか：[docs/17 - トラブル対処](../../en/17-troubleshooting.md)。
