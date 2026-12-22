<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA のロゴ">

# NAOTA

### 自分のマシンで動く AI エージェントです。頭脳は入れ替えられます。Second Brain は毎日少しずつ賢くなります。

手元のパソコンでも、小さな VPS でも使えます。声で話しかけることもできます。Claude、ChatGPT、Grok、Gemini など、15 のプロバイダーから好きなものをつなげます。途中で乗り換えても、使えるツールは全部そのままです。あなたが寝ている間も、裏で仕事を続けます。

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

[すぐに始める](#-すぐに始める) · [なぜ Naota なのか](#-なぜ-naota-なのか) · [頭脳の一覧](#-15-の頭脳道具はひとつ) · [できること](#-できること) · [入れ方](#-インストール方法) · [説明書](../../en/README.md)


</div>

---

## ⚡ すぐに始める

**いちばん楽なのは、あなたの AI に入れてもらう方法です。** 自分のマシンの Claude Code か Codex に、このリポジトリのリンクを渡してください。そして *「NAOTA をインストールして」* と頼みます。AI が実行するのは、次のコマンドひとつだけです。

| マシン | これひとつで全部入ります |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

終わったら **http://localhost:7777** を開きます。インストーラーは Python を入れます。月額プランで動く 4 つの CLI 頭脳（`claude`、`codex`、`agy`、`grok`）も入れます。`.env` を作り、最後にサーバーを起動します。各頭脳へのサインインは、**ダッシュボードの Models ページ** で済みます。コマンドを打つ必要はもうありません。

> [!NOTE]
> Naota が動いている **最中に** 別の CLI を入れましたか？ その場合は **Naota を再起動してください。** 動いているプロセスは、起動したときの PATH をずっと使います。そのため、あとから入れた CLI が見えません。

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="動くターミナルの図: 1 行のインストーラーが Python、月額プランの 4 つの CLI 頭脳、.env を用意し、Naota が http://localhost:7777 で動いていると知らせる様子">
</p>

---

## 🤔 なぜ Naota なのか？

NAOTA はただのチャットボット **ではありません**。あなたのマシンや VPS で動く **自前の AI エージェント** です。ファイルを読み書きします。MCP でツールを呼びます。スキルを動かします。裏の仕事を順番待ちに並べ、自分で予定も組みます。操作は **声でも動かせるダッシュボード** から行います。そこには知識がたまっていく **Second Brain**（記憶とウィキ）が付いています。

### 誰も先に言ってくれない「抜け出せなくなる罠」

ひとつの AI アプリを選んで、1 年間毎日使ったとします。そのアプリの中には何がたまっているでしょうか。

- **何百もの会話。** そこには、途中で決めたことや前後の事情が入っています。
- **あなたについての記憶。** あなたが誰で、どう働き、お店で何を売っているか。
- **自分用の指示、アシスタント、プロジェクト。** 何時間もかけて調整したコツです。
- **自動化やエージェント。** ただし、その会社のサービスの上でしか動きません。

これらは全部、その会社のサーバーに、その会社の形式で置かれています。そこへ、よそから優れたモデルが出てきます。試すことはできます。でも、今までの仕事は持っていけません。新しいアプリはあなたのことを何も知りません。指示も引き継げません。履歴も置いてきぼりです。書き出し機能があっても、たいていは会話ログの山です。別のツールが記憶として使える形ではありません。

だから、そのまま使い続けることになります。古いモデルがいちばん良いからではありません。乗り換えると、ゼロからやり直しになるからです。そして会社が値上げしたり、制限を厳しくしたり、モデルを終わらせたり、アカウントを止めたりしても、逃げ道がありません。

### Naota は逆にします: モデルは借りもの、頭脳は自分のもの

Naota では、モデルは取り替えられる部品のひとつです。あなたが育てたものは、すべて手元に残ります。どれも自分で開けるファイルです。

| 育てたもの | 置き場所 | 形式 |
|---|---|---|
| **会話** | 自分のマシンか VPS の `conversations.db`。どの頭脳が答えても同じ場所に入ります | SQLite（全文検索できます） |
| **あなたについての記憶** | 頭脳の中の `memory/`。`MEMORY.md` と、事実ひとつにつきファイルひとつ | Markdown |
| **知識** | 頭脳の中の Wiki フォルダーと Sources フォルダー | Markdown（Obsidian で開けます） |
| **スキル** | `skills/<name>/SKILL.md` | Markdown |
| **エージェントとワークフロー** | `agents/*.md`、`workflows/*.md` | 先頭に設定欄がある Markdown |
| **ループとリマインダー** | `Naota/loops/*.md`、`Naota/reminders.json` | Markdown、JSON |

これで何が良くなるのか:

- **新しいモデルが出たら、Models ページで切り替えるだけです。** そのまま続けられます。同じ記憶を読み、同じスキル、エージェント、ワークフローを動かします。MCP Hub を通して、同じつなぎ先も呼べます。移し替えも作り直しもいりません。
- **頭脳をいくつも同時に使えます。** 会話には強いモデル、裏の仕事には安いモデル、人に見せないメモには手元の Ollama モデル。全部が同じ頭脳の上で働きます。
- **Naota がなくても読めます。** 頭脳は Markdown ファイルの入ったフォルダーです。Obsidian でも、ほかのエディターでも開けます。明日 Naota が消えても、知識はただの文字としてそこに残ります。
- **履歴が残り、持ち運べます。** 学習のたびに git のコミットがひとつできます。ワンタップで取り消せます。頭脳全体を自分の非公開 GitHub リポジトリと同期できます。パソコンと VPS で同じ頭脳を共有できます。
- **データは自分の機械から出ません。** 間に Naota のクラウドはありません。リクエストが行くのは、あなたが選んだモデルの会社だけです。手元の Ollama モデルなら、マシンの外には一切出ません。

### ふつうのチャットボットと並べると

| | ふつうのチャットボット | **NAOTA** |
|---|---|---|
| **頭脳** | ひとつのモデルに固定。メッセージごとに、前を覚えていない API 呼び出しを 1 回するだけ | **入れ替えられます**: 15 のプロバイダー。どれもツール、MCP、スキル、セッションが全部使えます。Ollama で自分のマシンで動かすモデルも含みます |
| **記憶** | セッションが終わるたびに忘れます | **生きている Second Brain**。あなたを覚えていて、会話するたびに厚くなります |
| **データ** | でっち上げか、そもそもありません | つないだサービスから取った **本物の数字**（売上、広告、カレンダー、メール、メッセージ） |
| **仕事** | 答えたら、あとは待つだけ | **裏で回るループ、リマインダー、AI が回すタスクの列**。結果はあなたに報告されます |
| **画面** | チャットの入力欄だけ | ダッシュボード + 知識グラフ + **手を使わない音声操作** + Telegram、Slack、WhatsApp、Zalo + CLI |
| **あなたの仕事** | 会社のサーバーに、会社の形式で残ります | **自分のマシンのふつうのファイル**: 履歴、記憶、スキル、エージェント、ワークフローを新しいモデルへそのまま持っていけます |
| **置き場所** | 他人のクラウド | **自前で運用**: ワンクリックの [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX)、Docker、またはどの VPS でも |

> 💡 **考え方: 力を持つのは Naota で、モデルではありません。** どの頭脳も、ひとつの共通のつなぎ口（MCP Hub）から同じ道具箱を受け取ります。Claude から Gemini に替えても、失うのはシェル操作だけです。シェルは CLI エンジンにしかないからです。

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="動く図: チャットのメッセージが Naota に入り、仕事を終わらせるいちばん小さな道具を選ぶ様子。そのまま答える、タスクを並べる、エージェント、ワークフロー、リマインダー、ループを作る">
</p>

---

## 🧠 15 の頭脳、道具はひとつ

頭脳は **Models** ページで選びます。いつでも好きなときに替えられます。今、Naota が対応しているのは **15 のプロバイダー** です。

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="動く図: 真ん中に Naota の本体と道具箱（MCP Hub、Skills、Second Brain、Tasks、Schedules、Plugins）があり、頭脳が順番に差し込まれても道具はすべて光ったままの様子">
</p>

| 頭脳 | 支払い方 | シェル、ウェブ、サブエージェント |
|---|---|---|
| **Claude Code** | あなたの Claude プラン、または Anthropic の API キー | ✅ |
| **ChatGPT**（Codex 経由） | あなたの ChatGPT プラン | ✅ |
| **Grok Build** | あなたの SuperGrok か X Premium+ のプラン | ✅ |
| **Antigravity CLI** | あなたの Google プラン（Antigravity IDE と同じモデル一覧で、Claude も入っています） | シェル ✅ |
| **OpenRouter** | API キー（キーひとつで何百ものモデル） | Naota のツール経由 |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API キー | Naota のツール経由 |
| **Ollama Cloud** · **このマシンの Ollama** | API キー、または自分の機械なら無料 | Naota のツール経由 |
| **OpenAI 互換または Anthropic 互換の任意のエンドポイント** | そのエンドポイントや販売元が求めるもの | Naota のツール経由 |
| **Muse**（Meta、Muse Gateway 経由） | あなたの Muse アカウント。cookie を貼り付けてつなぎます（非公式） | Naota のツール経由 |

どの頭脳でも、つないだ MCP サーバーを呼べます。頭脳の読み書き、スキルの実行、Kanban の仕事の追加もできます。エージェント、ワークフロー、ループ、リマインダーも作れます。CLI エンジンはそれに加えて、**シェルコマンドを実行** し、**ウェブを取得、検索** し、**サブエージェントを並べて動かせます**。

> [!WARNING]
> **月額プランで裏の仕事をさせる前に、知っておいてください。** Anthropic は Claude Pro/Max を、Claude Code の **ふつうの個人利用** 向けとしています。ずっと裏で動かすこと（ループ、リマインダー、Kanban の仕事、チャットボット）、VPS で動かすこと、何人かで 1 つのアカウントを共有することは、その範囲の外です。そのため、アカウントが **止められる** おそれがあります。ただし、Naota ではこれまで報告はありません。もし起きたら、[Issues](https://github.com/vuongtex/naota/issues/new/choose) から開発者に知らせてください。Naota はあなたのログイン用トークンを読みません。本物の `claude` プログラムを動かしているだけです。それでも、24 時間ずっと裏で使ってよいことにはなりません。安心したいなら、Models ページで Claude Code を **API キー** で動かす設定にしてください。または **裏の仕事用のモデル** を別のプロバイダーに向けてください。xAI のプランにも同じ注意が当てはまります。`server/claude_auth.py` を見てください。

---

## ✨ できること

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="動く知識グラフ: Second Brain が数枚のメモから千枚を超えるまで育つにつれ、メモとリンクがひとつずつ現れる様子">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ 話しかけられる
- **手を使わない音声操作**: 話すと Naota が聞いて、声で答えます（無料の Edge TTS が標準です。OpenAI や ElevenLabs も使えます）。
- **チャットのセッション** は保存でき、あとで開き直せます。中身を全文検索もできます。長いセッションは途中で切らず、要約にまとめて続けます。
- **Telegram、Slack、WhatsApp、Zalo、CLI、ウェブのダッシュボード**。どれも同じ Naota とつながっています（[Slack と WhatsApp の設定](../../en/29-slack-whatsapp.md)）。
- **どの言語でも大丈夫**: あなたが書いた言語で Naota は答えます。画面は英語とベトナム語で用意されています。

### 🧠 全部覚えている
- **Second Brain**: Markdown のノート集（Obsidian で開けます）。長く残る記憶、Wiki、元の資料（Sources）が入っています。
- **知識グラフ**: `[[wikilink]]` でつながったメモを、明るいキャンバスに描きます。ネットがなくても動きます。
- **自分で学ぶ**: 会話のあと、Naota は記憶、ウィキの知識、スキルを取り出してまとめます。学習のたびに git のコミットができるので、**ワンタップで元に戻せます**。
- **GitHub に保存**: どの頭脳も、非公開のリポジトリと双方向に同期できます。パソコンと VPS で共有できます。

</td>
<td width="50%" valign="top">

### ⚙️ 寝ている間も働く
- **タスク（Kanban）**: やってほしいことをふつうの言葉で渡します。AI が仕様を書き、担当を選び、裏で動かします。呼ばれるのは困ったときだけです。
- **ループとリマインダー**: 一定の間隔、決まった時刻、または cron 式で動く裏の仕事です。どれも自分の仕事を自分で確かめます。
- **エージェントとワークフロー**: 自分の記憶を持つ専門のアシスタントです。何段階かのワークフローにつなげられ、確認の手順も入れられます。
- **チャットボット**: エージェントをお客さんの前に立たせます。Telegram、Slack、WhatsApp、Lark、Zalo で専用のボットを持てます。共有の受信箱があり、いつでも人が代わって返事できます。

### 🔌 何でもつなげる
- **MCP のつなぎ先ストア**: 1 つのサービスに複数のアカウントを持てます。権限は 3 段階で、Naota が **必ず守らせます**。
- **スキルとプラグイン**: フォルダーを置くだけで、コツ（スキル）や Python で動く道具（プラグイン）を全エンジンに足せます。
- **画像の生成**: すでにサインインしている ChatGPT のプランで作れます。
- **使った量の記録**: 1 日ごと、プロバイダーごとのトークンと費用です。あなたが打った分と、自動で動いた分に分けて見られます。

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="夜の Kanban ボードの動く図: タスクが Queued から Running、Review、Done へと勝手に進み、朝には Telegram に報告が届く様子">
</p>


## 🏗️ 動くしくみ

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

- **サーバー側:** `server/` にある Python の FastAPI です。エンジン（`claude_sdk_engine.py`、`claude_cli.py`、`antigravity_cli.py`、`engine.py`、`aux_engine.py`）、道具（`mcp_hub.py`、`mcp_store.py`、`plugins_host.py`）、裏の仕事（`tasks.py`、`self_improve.py`、`reminders.py`、`learn.py`）、言語と地域の設定（`lang.py`、`lang_registry.py`、`localefmt.py`）があります。
- **画面側:** `dashboard/` にある、ふつうの HTML/CSS/JS です。フレームワークもビルドの手順もありません。だから小さな VPS でも軽く動きます。画面の文字は `dashboard/i18n/` に入っています。
- **Second Brain:** `brains/<brain name>/` にある Markdown のノート集です。

---

## 🚀 インストール方法

> [!IMPORTANT]
> Naota は、マシンの上で **何でもできる権限** を持った AI 頭脳を動かします。公開された場所（Docker、VPS、Hostinger）で動くときは、Naota が **自分でログインを必須にします**。アプリを開くと、アカウント作成かサインインの画面が出ます。パスワードがなければ、誰も操作できません。

<details open>
<summary><b>方法 1: Hostinger の Docker Manager（ドメインと HTTPS 付き、ワンクリック）</b></summary>

> 🛒 **まだ VPS がありませんか？** [Hostinger の VPS はこちら](https://www.hostinger.com?REFERRALCODE=VUONGTEX)。Docker Manager が最初から付いているので、Naota はワンクリックで入ります。準備ができたら、下の手順に戻ってきてください。

Hostinger VPS → **Docker Manager → Compose → URL** の順に進み、Hostinger 用のファイルを貼り付けて **Deploy** を押します。

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** 欄に入れるのは 3 つだけです: `DOMAIN_NAME`、`NAOTA_ADMIN_USER`、`NAOTA_ADMIN_PASSWORD`。ほかに `NAOTA_AUTO_UPDATE` も入れられます（なくても構いません）。これを `true` にすると、Naota が毎日自分で更新します。

`DOMAIN_NAME` を入れると、Hostinger の Traefik が HTTPS の証明書を出してくれます。
- **無料のリンク**（ドメインを買わない場合）: `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`。ホスト名は hPanel → VPS で見られます（例: `naota.srv1234567.hstgr.cloud`）。
- **自分のドメイン:** `DOMAIN_NAME=example.com` にして、A レコードを VPS の IP に向けます。

証明書ができるまで 1-3 分待ちます。そのあと `https://<DOMAIN_NAME>` を開きます。VPS に Traefik がない場合（素の Ubuntu 26 イメージなど）も、同じリンクを使ってください。ポート 80/443 が空いていれば、付属の `naota-gateway`（Caddy）が自分で証明書を取ります。

**最初に 1 回だけやる 3 つのこと:**
1. **GHCR のイメージを Public にする:** GitHub → リポジトリ → **Packages** → `naota` → *Package settings* → Visibility = **Public**。
2. **管理者アカウントを作る:** `NAOTA_ADMIN_USER` と `NAOTA_ADMIN_PASSWORD` を入れておくのがおすすめです。または、デプロイしてすぐアプリを開いて自分で作ります。管理者がいない間は、最初にリンクを開いた人が作れてしまいます。作ったら **2FA をオンにしてください**（[セキュリティとアカウント](../../en/14-security-and-accounts.md)）。
3. **Models** ページで **頭脳にサインインする**。

くわしい説明と困ったときは: [DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

<details>
<summary><b>方法 2: どの VPS でも Docker で（clone はいりません）</b></summary>

> 🛒 **VPS が必要ですか？** [Hostinger の VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) でもこの方法が使えます。

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777` を開いて、すぐに管理者のユーザー名とパスワード（8 文字以上）を決めてください。または、環境変数に `NAOTA_ADMIN_USER` と `NAOTA_ADMIN_PASSWORD` を先に入れておきます。そのあと 2FA をオンにします。

ドメインなしで外から使いたいとき: `docker compose --profile tunnel up -d` を実行します。次に `docker compose logs tunnel | grep trycloudflare` を実行すると、HTTPS のリンクが表示されます。

</details>

<details>
<summary><b>方法 3: Linux か macOS で、Docker を使わずに</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

このスクリプトは Python、Node、CLI 頭脳を入れます。venv を作り、起動時に立ち上がるサービスを登録して、アクセス先を表示します。

🍎 **macOS ではアプリのように開けます:** `NAOTA.app`（または `Start NAOTA.command`）をダブルクリックします。`./install.sh` を実行すると、ログインしたときに Naota が起動し、ダッシュボードが開くようになります（やめるには: `./bin/naota-autostart.sh uninstall`）。くわしくは: [bin/README.md](../../../bin/README.md)。

</details>

<details>
<summary><b>方法 4: Windows（個人のパソコン）</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` は 1 回で全部やります。Python、venv とライブラリ、月額プランの 4 つの CLI 頭脳（`claude`、`codex`、`agy`、`grok`）、`.env` を用意します。ポート 7777 を空けて、サーバーを起動します。最後に、どの頭脳が使えるかを表で見せます。`winget` がない場合は、先に Python 3.12（「Add python.exe to PATH」にチェック）と Node.js LTS を手で入れます。そのあと、もう一度実行してください。

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **アプリのように開けます:** 1 回目のあとは **`NAOTA.bat`** をダブルクリックします。サーバーは裏で起動し、ダッシュボードは **専用のウィンドウ** で開きます。タスクバーにも専用のアイコンが出ます。インストーラーは、ログインしたときに Naota が起動してダッシュボードが開くように設定します（やめるには: `naota-autostart.bat uninstall`、または Settings のボタン）。

</details>

<details>
<summary><b>1 台の VPS で Naota をいくつも動かす</b></summary>

頭脳、設定、アカウントは、それぞれ完全に分かれています。違うのは 3 つの値だけです: `NAOTA_NAME`、`NAOTA_HOST_PORT`、`DOMAIN_NAME`。

- **Hostinger:** `docker-compose.hostinger.yml` を 2 つ目のスタックとしてもう一度デプロイし、その 3 つを入れます。
- **自分で管理する VPS:** 共有のプロキシ `docker-compose.proxy.yml` を、マシン全体で 1 回だけ動かします。そのあと、`docker-compose.multi.yml` を使って Naota ごとに専用のフォルダーを用意します。プロキシは新しい Naota を自分で見つけ、SSL も自分で申し込みます。
- **Docker を使わない場合:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`。

手順をひとつずつ見るなら: [DEPLOY.en.md](../../../DEPLOY.en.md)。

</details>

### 🎬 はじめて開いたとき

Naota を開くと、設定ウィザードが案内してくれます。言葉はブラウザーの言語に合わせます。

1. **管理者アカウント**: 公開して動かすときは必須です。知らない人を入れないためです。
2. **頭脳を選ぶ**: 月額プランで 1 回サインインするか、API キーを貼り付けます。Claude Code のカードには **「Runs on」** の切り替えがあります。サインイン済みのプランか、Anthropic の API キーかを選べます。
3. **モデルを選ぶ**: あとでプロバイダーを替えても、機能は減りません（シェルコマンドだけは別で、CLI エンジンにしかありません）。
4. **つなぎ先を設定する**（なくても構いません）: **Connections** を開き、サービスを選んで、キーを貼り付けるか QR コードを読み取ります。すると Naota は、そこの本物の数字をもとに報告します。

---

## 📖 Naota の使いかた

左側の列には、ページが **6 つのグループ** に分かれて全部並んでいます。たたまれているのは **Advanced** だけです。名前をクリックすると開きます。どのページにも [docs/en/](../../en/README.md) に説明があります。

| グループ | ページ | 説明 |
|---|---|---|
| **Brain** | Graph、Chat、Files、Self-learning | [Chat and voice](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [File manager](../../en/05-file-manager.md) · [Self-learning](../../en/22-self-learning.md) |
| **Capabilities** | Partners（エージェントとワークフロー）、Teams、Chatbot、Skills | [Agents and workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Customer conversations](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [Recurring jobs and reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections、Naota Store、Channels | [Connections and business data](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal、Plugins、Webhooks、Cookies、Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models、Settings、Account | [Models and engines](../../en/10-models-and-engines.md) · [Getting started](../../en/01-getting-started.md) · [Security and accounts](../../en/14-security-and-accounts.md) · [Usage and cost](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

ほかにも: [Second Brain: memory, Wiki and INGEST](../../en/13-second-brain.md) · [GitHub backup](../../en/18-github-backup.md) · [Tasks and Dataview in notes](../../en/19-tasks-and-dataview.md) · [Branding and custom domains](../../en/15-branding-and-domains.md) · [Troubleshooting](../../en/17-troubleshooting.md)

### 試してみるといいこと

- **数字を聞く:** *「今日の売上は昨日と比べてどう？」* Naota はふさわしいつなぎ先を呼び、本物の数字と提案で答えます。
- **知識を取り込む:** ファイルかメモを入れます。Naota が要約し、大事な点を取り出し、Wiki に書き込み、やることも提案します。
- **裏の仕事を任せる:** **Tasks** → **+ Assign goal** → *「今週の売上をまとめて、売れ残っている商品を見つけて、それを売るための投稿文を 3 つ下書きして」*。AI が仕様を決め、実行し、結果を知らせます。
- **予定を組む:** *「平日は毎朝 8:30 に、広告の予算を確認するよう知らせて」*。チャットでも、**Scheduled** ページでも頼めます。
- **声を使う:** マイクを押して（または手を使わない音声操作をオンにして）話します。Naota は声で答えます。


## ⚙️ 設定ファイル（`.env`）

どの行も空のままで構いません。それでも Naota は動きます。`env.example` → `.env` にコピーして、必要なものだけ足してください。すべての変数と、ひとつずつの説明は [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) にあります。

| 変数 | 意味 | 初期値 |
|---|---|---|
| `NAOTA_HOST` | 待ち受けるアドレス。`127.0.0.1` = このマシンだけ、`0.0.0.0` = 公開 | `127.0.0.1` |
| `NAOTA_PORT` | ポート | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` でログイン必須をオン、オフにします（初期値: 公開しているときはオン） | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | デプロイのときに管理者を作ります | - |
| `NAOTA_ALLOWED_HOSTS` | 許可リストに足すホスト名（CSRF と DNS リバインディングへの対策） | localhost + あなたのドメイン |
| `NAOTA_STATE_DIR` | 設定、セッション、暗号化キーを置く場所 | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | すべての頭脳を入れる親フォルダー | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` にすると自分のプラグインが全部オフになります（プラグインはサーバーの中で本物の Python を動かします） | *(on)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS の声と速さ | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 安全のために

- **公開サーバーでは、まずログインが必要です。** ログインしないと、どの機能も使えません。頭脳がマシンの上で何でもできる権限を持って動くからです。
- **2FA（TOTP）** があります。ログインの試行回数も制限します。パスワードは 8 文字以上です。HTTPS では `Secure` の cookie を使います。セッションは 30 日で切れます。
- **CSRF と DNS リバインディングへの対策**: 知らない場所から来た書き込みのリクエストは、すべて断ります。
- **秘密の情報は暗号化して** `settings.json` に保存します（API キー、OAuth トークン、ボットのトークン）。キーはマシンごとに別です。
- **自分のプラグインは最初から読み込まれます。ただし、アプリで有効にするまでは、ひとつずつオフのままです。** 全部オフにするなら `NAOTA_ENABLE_USER_PLUGINS=false` にします。
- **つなぎ先の権限は、モデルではなく hub が守らせます。** 読むだけのアカウントで、送信、支払い、公開はできません。

弱点を見つけましたか？ 公開の issue は立てずに、[SECURITY.md](../../../SECURITY.md) の手順に従ってください。

---

## 🔄 新しい版にする

アプリの中では **Settings → Updates → Update now** です。進み具合のバーが出ます。新しい版が壊れていたら、元に戻すボタンもあります。VPS では `cd naota && ./update.sh` です（新しいイメージを取ってきて再起動します。ボリュームの中のデータはそのまま残ります）。

---

## 🩺 困ったとき

| 症状 | どうするか |
|---|---|
| CLI は入っているのに、Models ページで「入っていない」と出る | **Naota を再起動します**。動いているプロセスは、起動したときの PATH を使い続けるからです。 |
| ポート 7777 がふさがっていて、新しい版が起動しない | 先に古いプロセスを止めます（`stop-naota.bat`、または PID を kill）。そのあと、もう一度起動します。 |
| Hostinger がイメージを取ってこられない | GHCR のパッケージを **Public** にして、GitHub Action のビルドが終わるまで待ちます。 |
| 頭脳が「サインインしていない」と言う | **Models** → そのプロバイダーのカード → サインイン。 |

ほかの例は [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) にあります。

---

## 📂 リポジトリの構成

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

## 🌍 対応している言語

| 対象 | 今の対応言語 |
|---|---|
| **Naota の返事** | どの言語でも: あなたが書いた言語で答えます。Settings で決めた言語に固定もできます |
| **ダッシュボードとサーバーのメッセージ** | 🇬🇧 English · 🇻🇳 Tiếng Việt。端末ごとに決まります: 自分で選ぶまで、ブラウザーごとに別の言語になります |
| **つなぎ先ストア、プラグイン、新しい頭脳の最初のファイル** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README とクイックスタートのページ** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **すべての説明書** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

言語を増やすのに、コードを書き換える必要はありません。データを足すだけです。`server/lang_registry.py` に 1 項目、`dashboard/i18n/<code>.json` を 1 つ。さらに `system/mcp-catalog.<code>.json` も足せます（なくても構いません）。まだ訳していない部分は英語で表示されます。手伝ってもらえるなら [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) を見てください。

---

## 🤝 協力するには

バグの報告、アイデア、翻訳、プルリクエスト、どれも歓迎です。英語でもベトナム語でも構いません。

| まずここから | 何がわかるか |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | 準備のしかた、テストの動かし方（`python tests/run.py`）、コードの決まりごと |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | 各部分がどう組み合わさるか、サーバーのモジュールの地図 |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | バグ報告、機能の要望、翻訳の申し出 |

[Code of Conduct](../../../CODE_OF_CONDUCT.md) を守ってください。セキュリティの問題は、[SECURITY.md](../../../SECURITY.md) に書いた方法で、人に見えないように知らせてください。

Naota が役に立ったら、リポジトリに ⭐ を付けてください。ほかの人が見つけやすくなります。

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 お世話になったもの

- **頭脳:** [Claude Code](https://claude.com/claude-code) と [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)（Anthropic）、[Codex CLI](https://developers.openai.com/codex/cli)（OpenAI）、[Grok Build](https://x.ai)（xAI）、[Antigravity](https://antigravity.google)（Google）。さらに [OpenRouter](https://openrouter.ai)、OpenAI、[Google Gemini](https://ai.google.dev)、Anthropic、[Groq](https://groq.com)、[Ollama](https://ollama.com) の API。
- **道具の標準:** [Model Context Protocol](https://modelcontextprotocol.io)。Naota のつなぎ先ストアは、全部これの上で動いています。
- Second Brain と、デジタルの Bullet Journal の考え方。

## 📄 ライセンスについて

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai))。All rights reserved。NAOTA コミュニティのメンバーは、NAOTA を無料でダウンロード、インストール、利用できます。[LICENSE](../../../LICENSE) を見てください。


<div align="center">
<br>
<b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b> がベトナムで ☕ を片手に作りました
</div>
