<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA ロゴ">

# NAOTA

### 頭脳を付け替えられる自分専用の AI エージェント。そして日ごとに賢くなる Second Brain。

ノート PC でも小さな VPS でも動かせます。声で話しかけられます。Claude、ChatGPT、Grok、Gemini をはじめ 15 のプロバイダーから選んでつなげられ、乗り換えてもツールはひとつも失われません。あなたが眠っている間も、裏で仕事を進めてくれます。

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 12 言語で読めます</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語">
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · 🇯🇵 **日本語** · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 翻訳に協力する](../../../CONTRIBUTING.md#translations)

[はじめかた](#-はじめかた) · [Naota を使う理由](#-naota-を使う理由) · [頭脳](#-15-の頭脳に共通のツール) · [機能](#-機能) · [インストール](#-インストール) · [ドキュメント](../../en/README.md)


</div>

> 🌍 このページは英語版 README を機械翻訳したものです。Naota そのものは、あなたが書き込んだ言語で返事をします。画面表示は今のところ英語とベトナム語のみです。詳しい説明書は英語版（[docs/en](../../en/README.md)）にあります。訳の誤りに気づいたら、ぜひ修正をお寄せください（[CONTRIBUTING](../../../CONTRIBUTING.md#translations)）。

---

## ⚡ はじめかた

**いちばん楽なのは、手元の AI にインストールを任せる方法です。** お使いのマシンにある Claude Code か Codex にこのリポジトリの URL を渡して、*「NAOTA をインストールして」* と伝えてください。実行するコマンドはひとつだけです。

| マシン | 1 行ですべてインストール |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

終わったら **http://localhost:7777** を開きます。インストーラーは Python、サブスクリプションで使える 4 つの CLI 頭脳（`claude`、`codex`、`agy`、`grok`）、`.env` を用意し、サーバーを立ち上げます。各頭脳へのサインインは **ダッシュボードの Models ページ** から行えるので、コマンドを打ち込む必要はもうありません。

> [!NOTE]
> Naota が動いている **最中に** 別の CLI をインストールしたときは、**Naota を再起動してください。** 動作中のプロセスは起動時の PATH を使い続けるため、あとから入れた CLI を認識できません。

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="ターミナルのアニメーション：1 行のインストーラーが Python、4 つのサブスクリプション CLI 頭脳、.env を用意し、Naota が http://localhost:7777 で起動したと知らせます">
</p>

---

## 🤔 Naota を使う理由

NAOTA はただのチャットボット **ではありません**。あなた自身のマシンや VPS で動く **セルフホスト型のエージェント AI** です。ファイルの読み書き、MCP を通じたツール呼び出し、Skill の実行、バックグラウンド作業の登録、自分自身の予定の設定までこなします。それらを **声で操作できるダッシュボード** と、使うほど知識がたまっていく **Second Brain**（メモリ + Wiki）がまとめています。

### 誰も教えてくれない「囲い込み」

ある AI アプリを 1 年間、毎日使い続けたとします。その中に何がたまっているか、振り返ってみてください。

- **何百もの会話**。そこには、途中で固めた判断や前提がたくさん含まれています。
- あなたが何者で、どんなやり方で働き、事業で何を売っているかという **記憶**。
- **カスタム指示、アシスタント、プロジェクト**。何時間もかけて磨いたノウハウです。
- そのプラットフォームの上でしか動かない **自動化やエージェント**。

これらはすべてベンダーのサーバーに、ベンダー独自の形式で置かれています。そんなとき、よそでもっと良いモデルが登場します。試してはみられますが、これまでの積み重ねは持ち出せません。新しいアプリはあなたについて何も知らず、指示も移せず、履歴も残してくるしかありません。エクスポート機能があっても、多くはチャットログを書き出すだけで、ほかのツールが記憶として使える形にはなっていません。

だから人は乗り換えません。古いモデルが今も最高だからではなく、離れるとゼロからやり直しになるからです。ベンダーが値上げしても、上限を絞っても、モデルを終了しても、アカウントを凍結しても、ほかに逃げ道はありません。

### Naota は発想を逆にします：モデルは借りる、頭脳は自分のもの

Naota では、モデルは取り替えのきく部品です。あなたが育てたものはすべて、自分で開けるファイルとして手元に残ります。

| 育てていくもの | 置き場所 | 形式 |
|---|---|---|
| **会話** | 自分のマシンや VPS にある `conversations.db`。どの頭脳が答えても同じひとつの保存先 | SQLite、全文検索に対応 |
| **あなたについての記憶** | 頭脳の中の `memory/`：`MEMORY.md` と、ひとつの事実につき 1 ファイル | Markdown |
| **知識** | 頭脳の Wiki フォルダと Sources フォルダ | Markdown、Obsidian と互換 |
| **Skill** | `skills/<name>/SKILL.md` | Markdown |
| **Agent と Workflow** | `agents/*.md`、`workflows/*.md` | フロントマター付き Markdown |
| **Loop とリマインダー** | `Naota/loops/*.md`、`Naota/reminders.json` | Markdown、JSON |

その結果、こんなことができます。

- **新しいモデルが出たら、Models ページで切り替えてそのまま続行。** 同じ記憶を読み込み、同じ Skill、Agent、Workflow を動かし、MCP Hub 経由で同じ接続を使います。移行作業も作り直しも不要です。
- **複数の頭脳を並行して使えます。** 会話には高性能なモデル、裏の作業には安いモデル、個人的なメモにはローカルの Ollama モデル。すべて同じ頭脳を共有して働きます。
- **Naota がなくても中身を読めます。** 頭脳は Markdown ファイルが入ったフォルダです。Obsidian でも普通のエディタでも開けます。たとえ明日 Naota が消えても、知識はプレーンテキストとして残ります。
- **履歴を管理でき、持ち運びも自由。** 学習のたびに git コミットが作られるので、ワンタップで元に戻せます。頭脳全体を自分専用の非公開 GitHub リポジトリと同期すれば、ノート PC と VPS で同じ頭脳を使えます。
- **データは自分の機器に置いたまま。** 間に Naota のクラウドは挟まりません。リクエストは、その用途に選んだモデルのプロバイダーにだけ届きます。ローカルの Ollama モデルなら、マシンの外へ出ることもありません。

### よくあるチャットボットと Naota の違い

| | よくあるチャットボット | **NAOTA** |
|---|---|---|
| **頭脳** | 1 つのモデルに縛られ、メッセージごとに状態を持たない API 呼び出しを 1 回 | **付け替え自由**：15 のプロバイダー。どれもツール、MCP、Skill、セッションをすべて使え、Ollama で自分のマシン上のモデルも動かせる |
| **記憶** | セッションごとに忘れる | あなたを覚えていて、会話するたびに中身が増えていく **生きた Second Brain** |
| **データ** | 作り話か、そもそもない | つないだ接続（売上、広告、カレンダー、メール、メッセージ）から取った **本物の数字** |
| **仕事** | 答えて、あとは待つだけ | 結果を知らせてくれる **バックグラウンドの Loop、リマインダー、AI が回すタスクキュー** |
| **画面** | チャット欄だけ | ダッシュボード + ナレッジグラフ + **手を使わない音声操作** + Telegram、Slack、WhatsApp、Zalo + CLI |
| **あなたの成果物** | ベンダーのサーバーに、ベンダーの形式のまま | **自分のマシン上のただのファイル**：履歴、記憶、Skill、Agent、Workflow をどの新モデルにも持ち越せる |
| **設置場所** | 他人のクラウド | **セルフホスト**：ワンクリックの [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX)、Docker、どんな VPS でも |

> 💡 **考え方：能力を持つのはモデルではなく Naota。** どの頭脳も、ひとつの共有接続ハブ（MCP Hub）を通して同じ道具箱を使えます。Claude から Gemini に乗り換えても、失うのはシェルの操作だけです。シェルは CLI エンジンにしかありません。

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="アニメーション図：チャットのメッセージが Naota に届き、Naota は仕事を片付けられるいちばん小さな手段を選びます。そのまま答える、タスクに登録する、Agent、Workflow、リマインダー、Loop を作る、のいずれかです">
</p>

---

## 🧠 15 の頭脳に共通のツール

頭脳は **Models** ページで選び、いつでも好きなときに替えられます。Naota は現在 **15 のプロバイダー** に対応しています。

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="アニメーション図：中央に Naota の中核があり、そのまわりに道具一式（MCP Hub、Skills、Second Brain、Tasks、Schedules、Plugins）が並びます。頭脳が入れ替わりでつながっても、道具はすべて点灯したままです">
</p>

| 頭脳 | 支払い方 | シェル、Web、サブエージェント |
|---|---|---|
| **Claude Code** | 契約中の Claude プラン、または Anthropic API キー | ✅ |
| **ChatGPT**（Codex 経由） | 契約中の ChatGPT プラン | ✅ |
| **Grok Build** | 契約中の SuperGrok または X Premium+ プラン | ✅ |
| **Antigravity CLI** | 契約中の Google プラン（Antigravity IDE と同じモデル一覧で、Claude も使える） | シェル ✅ |
| **OpenRouter** | API キー（1 つのキーで数百のモデル） | Naota のツールを通じて |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API キー | Naota のツールを通じて |
| **Ollama Cloud** · **このマシンの Ollama** | API キー、または自分の機器なら無料 | Naota のツールを通じて |
| **OpenAI 互換または Anthropic 互換のあらゆるエンドポイント** | そのエンドポイントや再販業者が求めるもの | Naota のツールを通じて |
| **Muse**（Meta、Muse Gateway 経由） | 自分の Muse アカウント。Cookie を貼り付けて接続（非公式） | Naota のツールを通じて |

どの頭脳でも、接続した MCP サーバーの呼び出し、頭脳の読み書き、Skill の実行、Kanban への作業登録、Agent、Workflow、Loop、リマインダーの作成ができます。CLI エンジンではさらに **シェルコマンドの実行**、**Web の取得と検索**、**サブエージェントの並列起動** も使えます。

> [!WARNING]
> **サブスクリプションでバックグラウンド作業を動かす前に。** Anthropic は Claude Pro/Max を、Claude Code の **一般的な個人利用** の範囲で提供しています。止まらずに続くバックグラウンド実行（Loop、リマインダー、Kanban ジョブ、チャットボット）、VPS での実行、1 つのアカウントを複数人で使うことは、この範囲から外れます。そのため **アカウントがロックされる** おそれがありますが、Naota では今のところ報告例はありません。もし起きたら [Issues](https://github.com/vuongtex/naota/issues/new/choose) から開発者に知らせてください。Naota はログイントークンを読みません。動かしているのは本物の `claude` バイナリですが、それで 24 時間のバックグラウンド利用が認められるわけではありません。安心して使うには、Models ページで Claude Code を **API キー** で動かす設定にするか、**バックグラウンド作業用のモデル** を別のプロバイダーにしてください。xAI のプランにも同じ注意が必要です。詳しくは `server/claude_auth.py` を見てください。

---

## ✨ 機能

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="ナレッジグラフのアニメーション：ノートとリンクが 1 つずつ増え、Second Brain が数件のノートから 1,000 件を超えるまで育っていきます">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 話しかける
- **手を使わない音声操作**：話しかけると Naota が聞き取って声で答えます（標準は無料の Edge TTS。OpenAI や ElevenLabs も選べます）。
- **チャットセッション** は保存、再開、全文検索ができます。長いセッションは打ち切らず、要約にまとめて続けます。
- **Telegram、Slack、WhatsApp、Zalo、CLI、Web ダッシュボード** のどこからでも、同じ Naota とやり取りできます（[Slack と WhatsApp の設定方法](../../en/29-slack-whatsapp.md)）。
- **どんな言語でも**：Naota はあなたが書いた言語で返事をします。画面表示は英語とベトナム語で用意されています。

### 🧠 何でも覚えておく
- **Second Brain**：長期記憶、Wiki、元資料の Sources を持つ Markdown の Vault（Obsidian と互換）。
- `[[wikilink]]` でつながったノートを **ナレッジグラフ** で表示。明るいキャンバスで、オフラインでも動きます。
- **自己学習**：会話のあと、Naota が記憶、Wiki 向けの知識、Skill を抜き出します。学習のたびに git コミットになるので、**ワンタップで元に戻せます**。
- **GitHub にバックアップ**：すべての頭脳を非公開リポジトリと双方向に同期し、ノート PC と VPS で共有できます。

</td>
<td width="50%" valign="top">

### ⚙️ 寝ている間も働く
- **タスク（Kanban）**：目標をふだんの言葉で伝えるだけ。AI が仕様を書き、担当を決め、裏で実行し、想定外のことが起きたときだけ声をかけてきます。
- **Loop とリマインダー**：一定の間隔、決まった時刻、cron 式で動くバックグラウンドジョブ。どれも自分の仕事を自分で確認します。
- **Agent と Workflow**：自分の記憶を持つ専門アシスタントを、確認付きの複数ステップの Workflow としてつなげられます。
- **チャットボット**：Agent を専用の Telegram、Slack、WhatsApp、Lark、Zalo ボットにしてお客様の応対を任せられます。共有の受信箱から、いつでもあなたが代わって対応できます。

### 🔌 何でもつなげる
- **MCP 接続ストア**：1 つのサービスに複数のアカウントを登録でき、3 段階の権限を Naota が **確実に守らせます**。
- **Skill と Plugin**：フォルダを置くだけで、すべてのエンジンにノウハウ（Skill）や Python で書いたネイティブツール（Plugin）を追加できます。
- **画像生成**：すでにサインインしている ChatGPT プランで使えます。
- **使用量の記録**：日ごと、プロバイダーごとのトークン数と費用を、あなたが入力した分と自動で動いた分に分けて表示します。

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="夜の Kanban ボードのアニメーション：タスクがひとりでに Queued から Running、Review、Done へと進み、朝には Telegram に報告が届きます">
</p>


## 🏗️ 仕組み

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

- **バックエンド：** `server/` にある Python の FastAPI。エンジン（`claude_sdk_engine.py`、`claude_cli.py`、`antigravity_cli.py`、`engine.py`、`aux_engine.py`）、ツール（`mcp_hub.py`、`mcp_store.py`、`plugins_host.py`）、バックグラウンド作業（`tasks.py`、`self_improve.py`、`reminders.py`、`learn.py`）、言語と地域設定（`lang.py`、`lang_registry.py`、`localefmt.py`）から成ります。
- **フロントエンド：** `dashboard/` にある素の HTML/CSS/JS。フレームワークもビルドも使わないので、小さな VPS でも軽快です。画面の文言は `dashboard/i18n/` にまとめてあります。
- **Second Brain：** `brains/<brain name>/` にある Markdown の Vault です。

---

## 🚀 インストール

> [!IMPORTANT]
> Naota はマシン上で **すべての権限** を持つ AI 頭脳を動かします。そのため、外部に公開して動かす場合（Docker、VPS、Hostinger）は、Naota が **自分でログインを必須にします**。アプリを開くとアカウント作成かサインインの画面が出て、パスワードを知らない人は操作できません。

<details open>
<summary><b>方法 1：Hostinger Docker Manager（ドメイン + HTTPS をワンクリックで）</b></summary>

> 🛒 **まだ VPS がない場合は** [こちらから Hostinger VPS を用意できます](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。Docker Manager が最初から入っているので、Naota はワンクリックで入ります。準備ができたら、下の手順に戻ってきてください。

Hostinger VPS → **Docker Manager → Compose → URL** → Hostinger 用ファイルの URL を貼り付け、**Deploy** を押します。

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 欄で必要なのは `DOMAIN_NAME`、`NAOTA_ADMIN_USER`、`NAOTA_ADMIN_PASSWORD` の 3 つだけです。必要なら `NAOTA_AUTO_UPDATE` も加えられます（`true` にすると Naota が毎日自分で更新します）。

Hostinger の Traefik に HTTPS を発行してもらうため、`DOMAIN_NAME` を設定します。
- **無料のアドレス**（ドメインを買わない場合）：`DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`（ホスト名は hPanel → VPS に載っています。例：`naota.srv1234567.hstgr.cloud`）。
- **自分のドメイン：** `DOMAIN_NAME=example.com` とし、A レコードを VPS の IP に向けます。

証明書ができるまで 1-3 分待ち、`https://<DOMAIN_NAME>` を開きます。VPS に Traefik がない場合（素の Ubuntu 26 イメージなど）も、同じ URL で大丈夫です。ポート 80/443 が空いていれば、同梱の `naota-gateway`（Caddy）が自分で証明書を取得します。

**最初に一度だけやる 3 つのこと：**
1. **GHCR イメージを Public にする：** GitHub → リポジトリ → **Packages** → `naota` → *Package settings* → Visibility = **Public**。
2. **管理者アカウントを作る：** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` を入れておく（おすすめ）か、デプロイ直後にアプリを開いて自分で設定します。管理者がいない間は、最初にリンクを開いた人が管理者を作れてしまいます。そのあと **2FA を有効にしてください**（[セキュリティとアカウント](../../en/14-security-and-accounts.md)）。
3. **Models** ページで **頭脳にサインインします**。

詳しい説明とトラブル対処：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

<details>
<summary><b>方法 2：どの VPS でも使える Docker（clone 不要）</b></summary>

> 🛒 **VPS をお探しなら** この方法も [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) で動きます。

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777` を開き、すぐに管理者のユーザー名とパスワード（8 文字以上）を決めます。環境変数に `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` を先に入れておくこともできます。そのあと 2FA を有効にしてください。

ドメインなしで外からアクセスしたいときは、`docker compose --profile tunnel up -d` を実行し、`docker compose logs tunnel | grep trycloudflare` で HTTPS のリンクを確認します。

</details>

<details>
<summary><b>方法 3：Linux または macOS（Docker なし）</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

このスクリプトは Python、Node、CLI 頭脳を入れ、venv を作り、起動時に自動で立ち上がるサービスを登録し、最後にアクセス先のアドレスを表示します。

🍎 **macOS ではアプリとして開けます：** `NAOTA.app`（または `Start NAOTA.command`）をダブルクリックします。`./install.sh` を実行すると、ログイン時に Naota が起動してダッシュボードが開くようになります（やめるには `./bin/naota-autostart.sh uninstall`）。詳しくは [bin/README.md](../../../bin/README.md)。

</details>

<details>
<summary><b>方法 4：Windows（個人のパソコン）</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` は、Python、venv とライブラリ、サブスクリプションで使える 4 つの CLI 頭脳（`claude`、`codex`、`agy`、`grok`）、`.env` の用意、ポート 7777 の確保、サーバーの起動までを一気に済ませます。最後に、どの頭脳が使える状態かを表で見せてくれます。`winget` がない場合は、先に Python 3.12（「Add python.exe to PATH」にチェック）と Node.js LTS を手で入れてから、もう一度実行してください。

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **アプリとして開けます：** 初回の実行が済んだら **`NAOTA.bat`** をダブルクリックします。サーバーが裏で起動し、ダッシュボードが **専用のウィンドウ** で開いて、タスクバーにも独立したアイコンが出ます。インストーラーは、ログイン時に Naota が起動してダッシュボードが開くように設定します（やめるには `naota-autostart.bat uninstall`、または Settings のボタン）。

</details>

<details>
<summary><b>1 台の VPS で Naota を複数動かす</b></summary>

頭脳、設定、アカウントはインスタンスごとに完全に分かれます。インスタンスごとに変えるのは `NAOTA_NAME`、`NAOTA_HOST_PORT`、`DOMAIN_NAME` の 3 つの値だけです。

- **Hostinger：** `docker-compose.hostinger.yml` を 2 つ目のスタックとして再びデプロイし、この 3 項目を入れます。
- **自分で管理する VPS：** マシン全体で 1 つの共有プロキシ `docker-compose.proxy.yml` を一度だけ起動し、インスタンスごとに `docker-compose.multi.yml` を使った専用フォルダを用意します。新しいインスタンスはプロキシが自分で見つけ、SSL も自動で取得します。
- **ネイティブ：** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

手順を順に追った説明：[DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

### 🎬 初めて起動したとき

Naota を開くと、ブラウザの言語でセットアップウィザードが案内してくれます。

1. **管理者アカウント**：外部に公開して動かすなら必須です。知らない人が入れないようにするためです。
2. **頭脳を選ぶ**：サブスクリプションで一度サインインするか、API キーを貼り付けます。Claude Code のカードには、サインイン済みのプランと Anthropic API キーを切り替える **「Runs on」** スイッチがあります。
3. **モデルを選ぶ**：あとでプロバイダーを替えても機能は減りません（CLI エンジンだけが持つシェルコマンドは別です）。
4. **接続を設定する**（任意）：**Connections** を開いてサービスを選び、キーを貼り付けるか QR コードを読み取ります。以後、Naota はそこから得た本物の数字で報告します。

---

## 📖 Naota の使い方

左側のメニューはページを **6 つのグループ** に分け、すべて一度に表示します。折りたたまれるのは **Advanced** だけで、名前をクリックすると開きます。各ページのガイドは [docs/en/](../../en/README.md) にあります。

| グループ | ページ | ガイド |
|---|---|---|
| **Brain** | Graph、Chat、Files、Self-learning | [チャットと音声](../../en/02-chat-and-voice.md) · [ナレッジグラフ](../../en/03-knowledge-graph.md) · [セッション](../../en/04-sessions.md) · [ファイル管理](../../en/05-file-manager.md) · [自己学習](../../en/22-self-learning.md) |
| **Capabilities** | Partners（Agent と Workflow）、Teams、Chatbot、Skills | [Agent と Workflow](../../en/07-agents-and-workflows.md) · [チャットボット](../../en/25-chatbots.md) · [お客様との会話](../../en/28-customer-conversations.md) · [Skill](../../en/06-skills.md) |
| **Work** | Tasks | [タスク（Kanban）](../../en/21-kanban-work.md) · [定期ジョブとリマインダー](../../en/08-recurring-jobs.md) |
| **Connections** | Connections、Naota Store、Channels | [接続と事業データ](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal、Plugins、Webhooks、Cookies、Share links | [ターミナル](../../en/27-code-terminal.md) · [Plugin](../../en/20-plugins.md) |
| **System** | Models、Settings、Account | [モデルとエンジン](../../en/10-models-and-engines.md) · [はじめに](../../en/01-getting-started.md) · [セキュリティとアカウント](../../en/14-security-and-accounts.md) · [使用量と費用](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

ほかにも：[Second Brain：メモリ、Wiki、INGEST](../../en/13-second-brain.md) · [GitHub バックアップ](../../en/18-github-backup.md) · [ノートの中のタスクと Dataview](../../en/19-tasks-and-dataview.md) · [ブランドと独自ドメイン](../../en/15-branding-and-domains.md) · [トラブル対処](../../en/17-troubleshooting.md)

### まず試してほしいこと

- **数字を聞いてみる：** *「今日の売上、昨日と比べてどう？」* Naota が適切な接続を呼び出し、本物の数字に提案を添えて答えます。
- **知識を取り込ませる：** ファイルやメモを入れるだけ。Naota が要約し、要点を抜き出して Wiki に書き、やるべきタスクを提案します。
- **裏の仕事を任せる：** **Tasks** → **+ Assign goal** → *「今週の売上をまとめて、売れ残っている在庫を見つけて、それを売るためのキャプションを 3 つ考えて」*。AI が仕様を立て、実行し、結果を報告します。
- **予定を入れる：** *「平日の毎朝 8:30 に広告予算を確認するよう知らせて」*。チャットでも **Scheduled** ページでも登録できます。
- **声で話す：** マイクを押して（またはハンズフリーをオンにして）話しかけると、Naota が声で返事をします。


## ⚙️ 設定（`.env`）

どの行も空欄のままで Naota は動きます。`env.example` → `.env` にコピーして、必要な項目だけ書き足してください。変数ごとの説明が付いた一覧は [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) にあります。

| 変数 | 意味 | 既定値 |
|---|---|---|
| `NAOTA_HOST` | 待ち受けるアドレス。`127.0.0.1` = このマシンだけ、`0.0.0.0` = 外部に公開 | `127.0.0.1` |
| `NAOTA_PORT` | ポート | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` でログイン必須を強制的にオンまたはオフ（既定では、公開アドレスで待ち受けるときにオン） | *（自動）* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | デプロイの時点で管理者を作る | - |
| `NAOTA_ALLOWED_HOSTS` | 許可リストに加えるホスト名（CSRF と DNS リバインディングへの対策） | localhost + あなたのドメイン |
| `NAOTA_STATE_DIR` | 設定、セッション、暗号鍵を置く場所 | `server/`（Docker：`/data/state`） |
| `BRAINS_DIR` | すべての頭脳を入れる親フォルダ | `brains/`（Docker：`/brains`） |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` にすると自作の Plugin をすべて止めます（サーバーの中で本物の Python を動かすため） | *（オン）* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS の声と話す速さ | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 セキュリティ

- 公開サーバーでは、どの機能を使うにも先に **ログインが必要** です。頭脳がマシン上ですべての権限を持って動くからです。
- **2FA（TOTP）**、ログイン回数の制限、8 文字以上のパスワード、HTTPS での `Secure` Cookie、30 日で切れるセッション。
- **CSRF と DNS リバインディングへの対策**：見知らぬオリジンから来た書き込みリクエストはすべて断ります。
- **秘密情報は暗号化** して `settings.json` に保存します（API キー、OAuth トークン、ボットトークン）。暗号鍵はマシンごとに別です。
- **自作の Plugin は既定で読み込まれますが、アプリで有効にするまでは 1 つずつオフのまま** です。すべて止めたいときは `NAOTA_ENABLE_USER_PLUGINS=false` を設定します。
- **接続の権限を守らせるのはモデルではなくハブです**：読み取り専用のアカウントで送信、支払い、公開をすることはできません。

脆弱性を見つけたときは、公開の Issue ではなく [SECURITY.md](../../../SECURITY.md) の手順で知らせてください。

---

## 🔄 アップデート

アプリの中なら **Settings → Updates → Update now** から。進み具合がバーで表示され、新しいビルドに問題があれば元に戻すボタンも使えます。VPS では `cd naota && ./update.sh` を実行します（新しいイメージを取ってきて再起動します。ボリュームに入っているデータはそのまま残ります）。

---

## 🩺 トラブル対処

| 症状 | 対処法 |
|---|---|
| CLI を入れたのに Models ページで「未インストール」と出る | **Naota を再起動してください**：動作中のプロセスは起動したときの PATH を使い続けます。 |
| ポート 7777 がふさがっていて新しいビルドが起動しない | まず古いプロセスを止めて（`stop-naota.bat`、または PID を kill）、もう一度起動します。 |
| Hostinger がイメージを取得できない | GHCR のパッケージを **Public** にして、GitHub Action のビルドが終わるのを待ちます。 |
| 頭脳が「サインインしていない」と言う | **Models** → そのプロバイダーのカード → サインイン。 |

ほかの症状は [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) を見てください。

---

## 📂 リポジトリの中身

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

## 🌍 言語

| 対象 | 今使える言語 |
|---|---|
| **Naota の返事** | どの言語でも：あなたが書いた言語、または Settings で固定した言語で答えます |
| **ダッシュボードとサーバーのメッセージ** | 🇬🇧 English · 🇻🇳 Tiếng Việt。端末ごとに決まり、言語を選ぶまでは各ブラウザが自分の言語を使います |
| **接続ストア、Plugin、新しい頭脳の初期ファイル** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README とクイックスタート** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **詳しい説明書** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

言語を増やすのに必要なのはデータの追加で、コードの変更ではありません。`server/lang_registry.py` に 1 項目、`dashboard/i18n/<code>.json` を 1 つ、必要なら `system/mcp-catalog.<code>.json` も加えます。まだ訳されていない部分は英語で表示されます。手伝ってくださる方は [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) をご覧ください。

---

## 🤝 参加する

バグ報告、アイデア、翻訳、プルリクエスト、どれも大歓迎です。英語でもベトナム語でもかまいません。

| まずここから | わかること |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 開発環境の準備、テストの実行（`python tests/run.py`）、コードの決まりごと |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 各部分がどう組み合わさっているか、サーバーのモジュールの見取り図 |
| [Issue テンプレート](https://github.com/vuongtex/naota/issues/new/choose) | バグ報告、機能の要望、翻訳の申し出 |

[行動規範](../../../CODE_OF_CONDUCT.md) を守ってください。セキュリティの問題は、[SECURITY.md](../../../SECURITY.md) に書かれた方法で非公開で知らせてください。

Naota が役に立ったら、リポジトリに ⭐ を付けてもらえると、ほかの人にも見つけてもらいやすくなります。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 謝辞

- **頭脳：** [Claude Code](https://claude.com/claude-code) と [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)（Anthropic）、[Codex CLI](https://developers.openai.com/codex/cli)（OpenAI）、[Grok Build](https://x.ai)（xAI）、[Antigravity](https://antigravity.google)（Google）、そして [OpenRouter](https://openrouter.ai)、OpenAI、[Google Gemini](https://ai.google.dev)、Anthropic、[Groq](https://groq.com)、[Ollama](https://ollama.com) の API。
- **ツールの標準：** [Model Context Protocol](https://modelcontextprotocol.io)。Naota の接続ストアはすべてこの上で動いています。
- Second Brain とデジタル版 Bullet Journal の考え方。

## 📄 ライセンス

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai))。権利はすべて著作者が保有しています。NAOTA コミュニティのメンバーは、NAOTA を無料でダウンロード、インストール、利用できます。詳しくは [LICENSE](../../../LICENSE) をご覧ください。


<div align="center">
<br>
<b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b> がベトナムで ☕ を片手に作りました
</div>
