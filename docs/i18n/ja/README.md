<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA のロゴ">

# NAOTA

### 自分のマシンで、あなたの代わりに働く AI。頭脳は自分で選べて、ノートと記憶は自分のものに残ります。

制作: **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 12 言語で読めます</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<img src="../../assets/flags/jp.svg" alt="日本語" title="日本語" width="30">
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · 🇯🇵 **日本語** · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 翻訳に協力する](../../../CONTRIBUTING.md#translations)

</div>

> このページは英語の原文 [README.en.md](../../../README.en.md) を機械翻訳したものです。内容が食い違うときは原文が正しいです。

## インストール

自分のマシンに合う行を選び、ターミナルに貼り付けてください。その 1 行ですべて済みます。

| マシン | 貼り付けるコマンド |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux または macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

入力したくない場合は、Claude Code か Codex を開き、このリポジトリのリンクを渡して *「NAOTA をインストールして」* と頼んでください。同じ 1 行を実行してくれます。

終わったら **http://localhost:7777** を開きます。インストーラーは Python、`.env` ファイル、そしてすでに契約しているかもしれないプランで動く 4 つの頭脳 (`claude`、`codex`、`agy`、`grok`) を入れます。ログインは **Models** (モデル) ページでそれぞれ行います。コマンドはもう要りません。

普通のアプリのアイコンがいいですか。Windows と macOS 向けのデスクトップ版インストーラーは [QUICKSTART.md](QUICKSTART.md) にあります。

> **ひとこと:** NAOTA が動いている最中に新しい CLI を入れましたか。**NAOTA を再起動してください。** 動いているプログラムは起動したときの PATH しか知らないので、再起動するまで新しい CLI を見つけられません。

![ターミナルで 1 行インストールが進みます。Python、プランで動く 4 つの頭脳、.env が入り、NAOTA が http://localhost:7777 で動いていると表示します](../../assets/diagrams/install-terminal.svg)

## NAOTA とは

NAOTA はチャット画面ではありません。仕事を片づける AI です。ファイルを読み書きします。つないだサービスを呼び出します。スキルを実行します。裏で動く仕事を引き受け、予定に組み込むこともできます。

使うのはダッシュボード 1 つだけです。文字でも声でも話しかけられます。その奥には **Second Brain** があります。ノート、記憶、Wiki ページを入れたフォルダーで、使うたびに育っていきます。

すべての土台に 3 つの考えがあります。

- **頭脳は自分で選べて、いつでも替えられます。** 手持ちの Claude、ChatGPT、Grok、Google のプランか、API キー 1 つで使えます。
- **能力はモデルではなく NAOTA にあります。** どの頭脳にも同じ道具が渡ります。乗り換えても何も失いません。
- **本物の数字だけを使います。** 販売アプリ、広告、カレンダー、メールをつなぐと、NAOTA はそこから報告します。つながっていなければ、推測せずにそう伝えます。

![チャットのメッセージが NAOTA に入ると、NAOTA は一番軽いやり方を選びます。そのまま答える、タスクに積む、新しいエージェント、ワークフロー、リマインダー、ループ](../../assets/diagrams/chat-to-action.svg)

## あなたの仕事はあなたのもの

多くの AI アプリは、あなたが積み上げたものをアプリの中にしまいます。会話、あなたについての記憶、独自の指示、自動化はすべて相手のサーバーにあります。もっと良いモデルが別の場所に出ると、ゼロからやり直しです。値上げやモデルの終了があっても、行き場がありません。

NAOTA は逆です。モデルは借りるもの、頭脳は自分のものです。積み上げたものはすべて自分のディスク上のファイルです。

| 積み上がるもの | 置き場所 | ファイルの種類 |
|---|---|---|
| 会話の履歴 | 自分のマシンか VPS の `conversations.db`。どの頭脳も共通で使う | 全文検索できる SQLite |
| あなたについての記憶 | 頭脳の中の `memory/`: `MEMORY.md` と、事実 1 つにつきファイル 1 つ | Markdown |
| 知識 | 頭脳の Wiki と Sources フォルダー | Obsidian で開ける Markdown |
| スキル | `skills/<name>/SKILL.md` | Markdown |
| エージェントとワークフロー | `agents/*.md` と `workflows/*.md` | front matter 付きの Markdown |
| ループとリマインダー | `Naota/loops/*.md` と `Naota/reminders.json` | Markdown と JSON |

そこから得られること:

- **新しいモデルが出たら、Models ページで切り替えて続けるだけ。** 新しい頭脳も同じ記憶を読み、同じスキル、エージェント、ワークフローを動かします。
- **頭脳を組み合わせられます。** 会話には強いモデル、裏の仕事には安いモデル、個人的なノートには手元の Ollama モデル。どれも 1 つの頭脳の上で働きます。
- **NAOTA がなくても読めます。** ただの Markdown です。明日 NAOTA が消えても、ノートは残ります。
- **どの変更も元に戻せます。** 学習 1 回が git のコミット 1 つです。頭脳全体を自分の非公開 GitHub リポジトリと同期すれば、ノート PC と VPS で共有できます。
- **間に NAOTA のクラウドはありません。** リクエストは自分で選んだモデルの提供元にだけ届きます。手元の Ollama モデルなら、何もマシンの外に出ません。

## つなげる頭脳

NAOTA は現在 **15 の提供元**に対応しています。**Models** ページで選びます。

![中央に NAOTA の本体があり、周りに道具が並びます: MCP Hub、Skills、Second Brain、Tasks、Schedules、Plugins。頭脳が順に差し込まれても、どの道具も点いたままです](../../assets/diagrams/swappable-brain.svg)

**すでに払っているプランで** (API キーを別に買う必要なし):

- **Claude Code**: Claude のプラン。好みで Anthropic API キーでも。
- **Codex 経由の ChatGPT**: ChatGPT のプラン。
- **Grok Build**: SuperGrok か X Premium+ のプラン。
- **Antigravity CLI**: Google のプラン。Antigravity IDE と同じモデル一覧で、Claude のモデルも入っています。

**API キーで:** OpenRouter (キー 1 つで数百のモデル)、OpenAI API、Anthropic API、Google Gemini、Groq、DeepSeek、Ollama Cloud。

**ほかの入り口:** 手元のマシンの Ollama (無料)、OpenAI か Anthropic の形式を話すあらゆるエンドポイント、Muse Gateway 経由の Meta の Muse (Cookie を貼り付ける非公式の方法)。

どの頭脳も、つないだサービスを使い、頭脳を読み書きし、スキルを動かし、仕事を積み、エージェント、ワークフロー、ループ、リマインダーを作れます。API の頭脳は NAOTA 自身の道具で本物のシェルと Web 検索を使えます。CLI の頭脳はそれに加えて自前のシェル、Web 機能、並列のサブエージェントを持ち、前のセッションの続きもできます。

> ⚠️ **サブスクリプションで一日中仕事を回す前に。** Anthropic は Claude Pro と Max を、ふつうの個人利用向けに売っています。休まず続く裏の仕事 (ループ、リマインダー、タスクの列、チャットボット)、VPS での実行、1 つのアカウントを複数人で使うことは、その範囲を超えます。アカウントがロックされるおそれがありますが、今のところ NAOTA の利用者からそうした報告はありません。もし起きたら [Issues](https://github.com/vuongtex/naota/issues/new/choose) で知らせてください。NAOTA はログイントークンを読まず、本物の `claude` プログラムを動かします。それでも 24 時間の利用が認められるわけではありません。安心して使うなら、Models ページで Claude Code を **API キー** に切り替えるか、裏の仕事を別の提供元に回してください。xAI のプランにも同じ注意が当てはまります。`server/claude_auth.py` を参照してください。

## できること

![知識グラフが埋まっていきます。Second Brain が数個のノートから千を超えるまで育つにつれ、ノートとリンクが 1 つずつ現れます](../../assets/diagrams/second-brain-grows.svg)

**話しかける**

- 話すと声で答えます。手は要りません。Edge TTS は無料で最初から有効です。OpenAI と ElevenLabs の声も使えます。
- 会話は保存され、開き直せて、単語 1 つでも検索できます。長い会話は途中で切らずに要約します。
- Web のダッシュボード、Telegram、Slack、WhatsApp、Zalo、ターミナルのどこからでも同じ NAOTA に届きます ([Slack と WhatsApp の設定](../../en/29-slack-whatsapp.md))。
- 書いた言語で返事をします。画面は英語とベトナム語です。

**覚える**

- 頭脳は、長期の記憶、Wiki、元の Sources が入った Markdown のフォルダーです。Obsidian で開けます。
- 知識グラフが、`[[wikilink]]` でつながるノートを見せます。オフラインでも動きます。
- 会話のたびに、NAOTA は残す価値のあるものを書き留めます。記憶、Wiki ページ、スキルです。1 回ごとに git のコミットなので、ワンタップで取り消せます。
- すべての頭脳を非公開の GitHub リポジトリへ双方向でバックアップします。

**留守のあいだに働く**

- **Tasks** (タスク): 目標をふつうの言葉で書きます。AI が中身をまとめ、担当を選び、裏で実行し、困ったときだけ相談してきます。
- **ループとリマインダー**: タイマー、決まった時刻、cron の予定で動く仕事です。どれも自分の結果を確かめます。
- **エージェントとワークフロー**: 自分の記憶を持つ助手を、互いに確かめ合う手順につなげます。
- **チャットボット**: Telegram、Slack、WhatsApp、Lark、Zalo でお客さんの前にエージェントを立てます。会話は 1 つの受信箱に集まり、いつでも自分が引き継げます。

**道具をつなぐ**

- 接続のストアがあります。1 つのサービスに複数のアカウントを置き、アカウントごとに権限の段階を決められます。NAOTA はその段階を超える操作を止めます。
- ノウハウはスキルとして、本物の Python の道具はプラグインとして足せます。どの頭脳も両方使えます。
- ログインしている ChatGPT のプランで画像を作れます。
- 日ごと、提供元ごとのトークンと費用を見られます。自分の会話と裏の仕事は分けて数えます。

![夜のタスクボード: カードが Queued から Running、Review、Done へひとりでに進み、朝には報告が Telegram に届きます](../../assets/diagrams/background-work.svg)

**部品のつながり方**

```mermaid
flowchart TB
    In["あなた: ダッシュボード、声、Telegram、Zalo、CLI"] --> Core["NAOTA サーバー (FastAPI)"]
    Jobs["タスク、ループ、リマインダー"] --> Core
    Core --> Pick{"どの頭脳?"}
    Pick --> Plans["プランの CLI: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["API の頭脳: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: どの頭脳も使う道具箱"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: 記憶、Wiki、ソース")]
    Hub --> Apps["あなたのサービス: 販売、広告、カレンダー、メール"]
```

サーバーは `server/` にあります。ダッシュボードは `dashboard/` にあるただの HTML、CSS、JavaScript で、ビルドの手順がないので小さな VPS でも軽く動きます。画面の文言は `dashboard/i18n/` にあります。頭脳はそれぞれ `brains/<brain name>/` のフォルダーです。

## ほかのインストール方法

> 🔒 AI の頭脳は、動いているマシンで**すべての権限**を持ちます。そのため NAOTA がインターネットから見える場合 (Docker、VPS、Hostinger) は**必ずログインを求めます**。最初の画面でアカウントを作るか、サインインします。

### Hostinger Docker Manager: 自分のドメインと HTTPS をワンクリックで

> 🛒 **まだ VPS がないなら** [ここで Hostinger VPS を用意できます](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。Docker Manager が付いているので、NAOTA はワンクリックで入ります。

VPS で **Docker Manager → Compose → URL** を開き、次のリンクを貼り付けて **Deploy** を押します。

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** の欄で埋めるのは 3 つだけです: `DOMAIN_NAME`、`NAOTA_ADMIN_USER`、`NAOTA_ADMIN_PASSWORD`。NAOTA に毎日自動で更新させたいなら `NAOTA_AUTO_UPDATE=true` を足してください。

`DOMAIN_NAME` があると、Hostinger の Traefik が HTTPS を用意します。

- **無料のアドレス:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`。ホスト名は hPanel → VPS にあります。例: `naota.srv1234567.hstgr.cloud`。
- **自分のドメイン:** `DOMAIN_NAME=example.com` とし、A レコードを VPS の IP に向けます。

証明書が出るまで 1 分から 3 分待ち、`https://<DOMAIN_NAME>` を開きます。Traefik のない素の Ubuntu VPS でも同じリンクが使えます。80 番と 443 番のポートが空いていれば、同梱の `naota-gateway` (Caddy) が自分で証明書を取ります。

最初に一度だけやること:

1. **イメージを公開にする:** GitHub → リポジトリ → **Packages** → `naota` → *Package settings* → Visibility = **Public**。
2. **管理者を作る:** `NAOTA_ADMIN_USER` と `NAOTA_ADMIN_PASSWORD` を埋めるか、デプロイ直後にアプリを開いて作ります。管理者がいないあいだは、最初にリンクを開いた人が作れてしまいます。そのあと 2FA を有効にします ([セキュリティとアカウント](../../en/14-security-and-accounts.md))。
3. **頭脳をつなぐ:** **Models** ページを開いてサインインします。

詳しい手順: [DEPLOY.en.md](../../../DEPLOY.en.md)。


### 任意の VPS で Docker、クローン不要

> 🛒 **VPS が必要なら** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) でもこの方法が使えます。

```bash
# Docker が必要です。まだないなら:  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # 任意: Claude に一度だけサインイン
docker compose up -d                                          # イメージを取得して起動
```

`http://<vps-ip>:7777` を開き、すぐに管理者の名前とパスワード (8 文字以上) を決めます。`NAOTA_ADMIN_USER` と `NAOTA_ADMIN_PASSWORD` を前もって設定しておくこともできます。そのあと 2FA を有効にします。

ドメインはないけれど外から使いたいなら、`docker compose --profile tunnel up -d` を実行し、`docker compose logs tunnel | grep trycloudflare` で HTTPS のリンクが表示されます。


### Docker なしの Linux または macOS

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

スクリプトが Python、Node、CLI の頭脳を入れ、venv を作り、マシンの起動と一緒に NAOTA が動くようにし、開くアドレスを表示します。

🍎 **Mac でアプリのように開く:** `NAOTA.app` (または `Start NAOTA.command`) をダブルクリックします。`./install.sh` はログイン時に NAOTA を起動してダッシュボードを開くようにもします。やめるには `./bin/naota-autostart.sh uninstall`。詳しくは [bin/README.md](../../../bin/README.md)。


### 自分の PC の Windows

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` が一度に全部やります。Python、venv とライブラリ、プランで動く 4 つの頭脳 (`claude`、`codex`、`agy`、`grok`)、`.env` ファイル、7777 番ポートの解放、サーバーの起動です。最後に、どの頭脳が使えるかを表で見せます。PC に `winget` がない場合は、Python 3.12 (「Add python.exe to PATH」にチェック) と Node.js LTS を自分で入れてから、もう一度実行します。

```
ウィンドウとリアルタイムのログ付きで起動:  setup.bat
次回からは静かに起動:                      start-naota.vbs   (ログは server\naota.log)
停止:                                      stop-naota.bat
ダッシュボード:                            http://localhost:7777
```

🪟 **アプリのように開く:** 初回のあとは **`NAOTA.bat`** をダブルクリックするだけです。サーバーは見えないところで起動し、ダッシュボードはタスクバーのボタンも別になった**専用のウィンドウ**で開きます。インストーラーはログイン時に NAOTA が起動するようにもします。やめるには `naota-autostart.bat uninstall` を実行するか、Settings (設定) のボタンを使います。


### 1 台の VPS に複数の NAOTA

コピーごとに頭脳、設定、アカウントは別々です。コピーごとに変わる値は 3 つだけです: `NAOTA_NAME`、`NAOTA_HOST_PORT`、`DOMAIN_NAME`。

- **Hostinger:** `docker-compose.hostinger.yml` を新しいスタックとしてもう一度デプロイし、その 3 つを埋めます。
- **自分の VPS:** 共通のプロキシ `docker-compose.proxy.yml` をマシン全体で一度だけ起動します。そのあと、コピーごとに `docker-compose.multi.yml` で別のフォルダーを用意します。プロキシが新しいコピーを見つけ、SSL を自分で取ります。
- **Docker なし:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

手順のすべては [DEPLOY.en.md](../../../DEPLOY.en.md) にあります。


## インストール後の最初の一歩

NAOTA を初めて開くと、短い設定ガイドがブラウザーの言語で 4 つの手順を案内します。

1. **管理者アカウント。** 公開サーバーでは必須です。知らない人が入れないようにします。
2. **頭脳を選ぶ。** プランで一度サインインするか、API キーを貼り付けます。Claude Code のカードには **Powered by** (実行方法) の切り替えがあり、サインイン中のプランか Anthropic API キーかを選べます。
3. **モデルを選ぶ。** あとで提供元を替えても、機能はすべて残ります。
4. **接続を足す** (お好みで)。**Connections** (接続) を開いてサービスを選び、キーを貼り付けるか QR コードを読み取ります。それ以降、NAOTA はそこからの本物の数字で報告します。

## 画面の歩き方

ページは画面の左側で **6 つのグループ**に分かれています。あまり使わないページ (Command line、Plugins、Integrations、Saved logins、Shared links) は、下のアカウントメニューの **Advanced** (詳細) にあります。どのページにも [docs/en/](../../en/README.md) に案内があります。

| グループ | 入っているページ | 詳しく読む |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [チャットと声](../../en/02-chat-and-voice.md) · [知識グラフ](../../en/03-knowledge-graph.md) · [セッション](../../en/04-sessions.md) · [ファイル](../../en/05-file-manager.md) · [自己学習](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [エージェントとワークフロー](../../en/07-agents-and-workflows.md) · [チャットボット](../../en/25-chatbots.md) · [お客さんとの会話](../../en/28-customer-conversations.md) · [スキル](../../en/06-skills.md) · [ブラウザー](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [タスク](../../en/21-kanban-work.md) · [定期の仕事とリマインダー](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [接続とビジネスデータ](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [ターミナル](../../en/27-code-terminal.md) · [プラグイン](../../en/20-plugins.md) · [ログインの保管庫](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [モデルとエンジン](../../en/10-models-and-engines.md) · [はじめに](../../en/01-getting-started.md) · [セキュリティとアカウント](../../en/14-security-and-accounts.md) · [使用量と費用](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

あわせて読みたいもの: [Second Brain: 記憶、Wiki、INGEST](../../en/13-second-brain.md) · [GitHub へのバックアップ](../../en/18-github-backup.md) · [ノートの中のタスクと Dataview](../../en/19-tasks-and-dataview.md) · [ブランドと自分のドメイン](../../en/15-branding-and-domains.md) · [困ったとき](../../en/17-troubleshooting.md)

初日に試したいこと:

- **数字を聞く:** *「今日の売上は昨日と比べてどう?」* NAOTA は合う接続に問い合わせ、本物の数字と一つ二つの提案で答えます。
- **ファイルを渡す:** 文書やノートを入れます。NAOTA が要約し、要点を抜き出し、Wiki に加え、次の一手を提案します。
- **仕事を任せる:** **Tasks** で **Give Naota a task** (NAOTA に仕事を任せる) を押し、*「今週の売上をまとめて、売れ残りを見つけて、それを売る投稿を 3 本書いて」* のように書きます。計画し、実行し、報告します。
- **リマインダーを置く:** *「平日の 8 時 30 分に広告予算を確認するよう知らせて」*。チャットで言えば、Tasks ページの定期の一覧に入ります。
- **声で使う:** マイクを押すか、ハンズフリーをオンにして話すだけです。

## .env の設定

すべての行を空のままでも NAOTA は動きます。`env.example` を `.env` にコピーし、必要なものだけ足してください。すべての変数の説明は [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) にあります。

| 変数 | 役割 | 既定値 |
|---|---|---|
| `NAOTA_HOST` | 待ち受けるアドレス。`127.0.0.1` = このマシンだけ、`0.0.0.0` = ネットワークに公開 | `127.0.0.1` |
| `NAOTA_PORT` | ポート | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` か `0` でログインを強制的にオンかオフに (既定ではサーバーが公開ならオン) | *(自動)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | デプロイ時に管理者を作る | - |
| `NAOTA_ALLOWED_HOSTS` | 受け付けるホスト名の追加 (CSRF と DNS rebinding の対策) | localhost + 自分のドメイン |
| `NAOTA_STATE_DIR` | 設定、セッション、暗号化キーの置き場所 | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | すべての頭脳が入るフォルダー | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` で自分で足したプラグインをオフに (サーバー内で本物の Python を動かすため) | *(オン)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS のどの声で、どの速さで話すか | `en-US-EmmaMultilingualNeural` / `+5%` |

## 安全に使う

- 公開サーバーでは、ログインするまで何も動きません。頭脳がマシン上ですべての権限を持つからです。
- 認証アプリによる 2FA、ログイン失敗の回数制限、8 文字以上のパスワード、HTTPS での `Secure` Cookie、30 日で切れるセッション。
- 知らない出どころからの書き込みリクエストは断ります (CSRF と DNS rebinding の対策)。
- `settings.json` の API キー、OAuth トークン、ボットのトークンは、マシンごとに違うキーで暗号化します。
- 自分で足したプラグインは既定で読み込まれますが、アプリで有効にするまで 1 つずつオフのままです。`NAOTA_ENABLE_USER_PLUGINS=false` で全部オフになります。
- 接続の権限の段階は、モデル任せにせず NAOTA 自身が守ります。読み取り専用のアカウントでは、送信も支払いも投稿もできません。

セキュリティの穴を見つけたら、公開の Issue ではなく [SECURITY.md](../../../SECURITY.md) の手順に従ってください。

## アップデート

アプリの左下にあるバージョン番号を押して **Releases** (リリース) を開き、**Update right away** (今すぐ更新) を押します。進み具合のバーが出て、新しい版に問題があれば元に戻せます。VPS では `cd naota && ./update.sh` が新しいイメージを取ってきて再起動します。ボリュームの中のデータはそのまま残ります。

## 困ったとき

| 見えている症状 | やること |
|---|---|
| CLI を入れたのに、Models ページでは見つからないと出る | **NAOTA を再起動してください。** 動いているプログラムがまだ古い PATH を持っています。 |
| 7777 番ポートが使用中で、新しい版が起動しない | 先に古いほうを止め (`stop-naota.bat`、またはプロセスを終了)、もう一度起動します。 |
| Hostinger がイメージを取得できない | GHCR のパッケージを **Public** にし、GitHub のビルドが終わるのを待ちます。 |
| 頭脳がサインインしていないと言う | **Models** でその提供元のカードを開き、サインインします。 |

ほかの解決法は [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) にあります。

## このリポジトリの中身

```
naota/
├── server/          # バックエンド: 頭脳、接続、裏の仕事、チャンネル、記憶
├── dashboard/       # 画面 (素の JavaScript、ビルド不要)
│   └── i18n/        # 画面の文言、言語ごとに JSON ファイル 1 つ
├── brains/          # すべての Second Brain (最初のものは brains/Brain Default)
├── system/          # アプリに同梱: 組み込みプラグイン、システムのスキル、接続の一覧
├── docs/            # 案内: 英語は docs/en/、翻訳は docs/i18n/
├── tests/           # Python と JavaScript のテスト (python tests/run.py)
├── install.sh, install.ps1, update.sh   # インストールと更新のスクリプト
├── Dockerfile, docker-compose*.yml      # コンテナの設定
└── CLAUDE.md        # NAOTA が従うシステムプロンプト
```

## 言語

| 部分 | 言語 |
|---|---|
| **NAOTA の返事** | どの言語でも。書いた言語か、Preferences で決めた言語で答えます |
| **画面とサーバーのメッセージ** | 🇬🇧 English · 🇻🇳 Tiếng Việt。自分で選ぶまでは端末ごとに決まります |
| **接続の一覧、プラグイン、新しい頭脳の初期ファイル** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **このページとクイックスタート** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **すべての案内** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

新しい言語に必要なのはコードではなくデータです。`server/lang_registry.py` に 1 項目、`dashboard/i18n/<code>.json` を 1 つ、必要なら `system/mcp-catalog.<code>.json` も。まだ訳されていない部分は英語で出ます。手伝ってくださる方は [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) をご覧ください。

## 参加する

バグの報告、アイデア、翻訳、プルリクエスト、どれも歓迎です。英語かベトナム語でどうぞ。

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): 開発用のコピーの用意、テストの実行 (`python tests/run.py`)、コードの書き方。
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): 部品のつながり方と、サーバーのモジュールの地図。
- [Issue のフォーム](https://github.com/vuongtex/naota/issues/new/choose): バグの報告、機能の要望、翻訳の申し出。

[行動規範](../../../CODE_OF_CONDUCT.md)を守り、セキュリティの問題は [SECURITY.md](../../../SECURITY.md) にあるとおり非公開で知らせてください。

NAOTA が役に立ったら、リポジトリに ⭐ を付けてもらえると、ほかの人が見つけやすくなります。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## ライセンス

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai))。All rights reserved。NAOTA コミュニティのメンバーは、NAOTA を無料でダウンロード、インストール、利用できます。[LICENSE](../../../LICENSE) を参照してください。

NAOTA はほかの会社が作った頭脳や道具と一緒に働きます: Anthropic の [Claude Code](https://claude.com/claude-code) と [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)、OpenAI の [Codex CLI](https://developers.openai.com/codex/cli)、xAI の [Grok Build](https://x.ai)、Google の [Antigravity](https://antigravity.google)、そして [OpenRouter](https://openrouter.ai)、[Google Gemini](https://ai.google.dev)、[Groq](https://groq.com)、[Ollama](https://ollama.com) の API です。すべての接続は [Model Context Protocol](https://modelcontextprotocol.io) の上で動きます。

<p align="center">ベトナムで ☕ と一緒に作りました: <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
