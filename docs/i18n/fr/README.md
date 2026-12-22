<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA logo">

# NAOTA

### Un agent IA installé chez vous. Son cerveau se remplace quand vous voulez, et son Second Brain apprend un peu plus chaque jour.

Il tourne sur votre ordinateur portable ou sur un petit VPS. Vous pouvez lui parler à voix haute. Choisissez Claude, ChatGPT, Grok, Gemini ou un autre des 15 fournisseurs. Si vous changez de fournisseur, vous gardez tous les outils. Et pendant que vous dormez, il continue à travailler en arrière-plan.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 Disponible en 12 langues</b><br><br>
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
<img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français">
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · 🇫🇷 **Français** · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Aider à traduire](../../../CONTRIBUTING.md#translations)

[Démarrer vite](#-démarrer-vite) · [Pourquoi Naota](#-pourquoi-choisir-naota-) · [Cerveaux](#-15-cerveaux-les-mêmes-outils) · [Ce qu'il sait faire](#-ce-que-naota-sait-faire) · [Installer](#-installer-naota) · [Guides](../../../docs/en/README.md)


</div>

> 🌍 Cette page est une traduction de la version anglaise. Naota, lui, vous répond dans la langue de votre message. Pour l'instant, l'interface existe en anglais et en vietnamien. Les guides complets sont en anglais ([docs/en](../../../docs/en/README.md)). Une erreur dans le texte ? Aidez-nous à la corriger ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Démarrer vite

**La méthode facile : demandez à votre IA de faire l'installation.** Ouvrez Claude Code ou Codex sur votre machine, donnez-lui le lien de ce dépôt et écrivez *"installe NAOTA pour moi"*. Il lui suffit de lancer une commande :

| Système | Cette commande installe tout |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Ensuite, allez sur **http://localhost:7777**. Le programme d'installation pose Python, les quatre cerveaux CLI liés à un abonnement (`claude`, `codex`, `agy`, `grok`) et un fichier `.env`. Puis il lance le serveur. Pour vous connecter à chaque cerveau, passez par la **page Models du tableau de bord**. Plus besoin de taper des commandes.

> [!NOTE]
> Vous avez ajouté une CLI **après** le lancement de Naota ? **Relancez Naota.** Un programme déjà ouvert garde le PATH du moment où il a démarré. Il ne peut donc pas trouver une CLI installée plus tard.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animé : la commande d'installation pose Python, les quatre cerveaux CLI par abonnement et un fichier .env, puis annonce que Naota tourne sur http://localhost:7777">
</p>

---

## 🤔 Pourquoi choisir Naota ?

NAOTA n'est **pas** un simple chatbot. C'est une **IA agentique que vous hébergez vous-même**, sur votre machine ou votre VPS. Elle lit et écrit des fichiers. Elle utilise des outils via MCP. Elle lance des skills, met du travail en file d'attente et se planifie toute seule. Vous pilotez tout depuis un **tableau de bord qui obéit à la voix**. Un **Second Brain** (mémoire + wiki) garde le savoir et grossit avec le temps.

### Le piège que personne ne vous montre

Prenez une seule appli d'IA. Utilisez-la tous les jours pendant un an. Puis regardez ce qu'elle contient :

- **Des centaines de conversations**, avec vos décisions et tout le contexte trouvé en chemin.
- **Une mémoire** sur vous : qui vous êtes, comment vous travaillez, ce que vend votre entreprise.
- **Des instructions, des assistants et des projets sur mesure** : un savoir-faire réglé pendant des heures.
- **Des automatisations et des agents** qui ne marchent que sur cette plateforme.

Tout cela est rangé chez le fournisseur, sur ses serveurs et dans son format. Un jour, un meilleur modèle sort ailleurs. Vous pouvez l'essayer, mais votre travail ne vous suit pas. La nouvelle appli ne sait rien de vous. Vos instructions ne passent pas. Votre historique reste de l'autre côté. Quand un export existe, c'est souvent un tas de journaux de discussion. Un autre outil ne peut pas s'en servir comme mémoire.

Alors vous restez. Ce n'est pas parce que l'ancien modèle est encore le meilleur. C'est parce que partir veut dire repartir de zéro. Et si le fournisseur augmente ses prix, réduit ses limites, arrête un modèle ou bloque votre compte, vous n'avez aucune solution de secours.

### Avec Naota, c'est l'inverse : le modèle se loue, le cerveau vous appartient

Dans Naota, le modèle est une pièce qu'on change. Tout ce que vous construisez reste chez vous, sous forme de fichiers que vous pouvez ouvrir :

| Ce que vous construisez | Où c'est rangé | Format |
|---|---|---|
| **Conversations** | `conversations.db` sur votre machine ou votre VPS, une seule base quel que soit le cerveau qui a répondu | SQLite, recherche plein texte |
| **Ce que Naota sait de vous** | `memory/` dans votre cerveau : `MEMORY.md` et un fichier par fait | Markdown |
| **Savoir** | les dossiers Wiki et Sources de votre cerveau | Markdown, lisible par Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agents et workflows** | `agents/*.md`, `workflows/*.md` | Markdown avec en-tête (front matter) |
| **Boucles et rappels** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Ce que vous y gagnez :

- **Un nouveau modèle sort ? Changez-le sur la page Models et continuez.** Il lit la même mémoire. Il lance les mêmes skills, agents et workflows. Il utilise les mêmes connexions grâce au MCP Hub. Rien à déplacer, rien à refaire.
- **Plusieurs cerveaux en même temps.** Un modèle puissant pour discuter, un modèle moins cher pour le travail de fond, un modèle Ollama local pour les notes privées. Tous travaillent sur le même cerveau.
- **Lisible même sans Naota.** Votre cerveau est un dossier de fichiers markdown. Vous l'ouvrez dans Obsidian ou dans n'importe quel éditeur. Si Naota disparaissait demain, votre savoir serait toujours là, en texte simple.
- **Historique de versions et facile à déplacer.** Chaque passe d'apprentissage est un commit git. Vous l'annulez d'un seul geste. Le cerveau entier peut aussi se synchroniser avec votre dépôt GitHub privé, partagé entre votre portable et votre VPS.
- **Vos données restent sur votre matériel.** Il n'y a pas de cloud Naota au milieu. Une demande part seulement chez le fournisseur de modèle que vous avez choisi pour elle. Avec un modèle Ollama local, elle ne quitte jamais votre machine.

### Naota comparé à un chatbot classique

| | Un chatbot classique | **NAOTA** |
|---|---|---|
| **Cerveau** | Bloqué sur un seul modèle, un appel d'API sans mémoire à chaque message | **Remplaçable** : 15 fournisseurs, chacun avec tous les outils, MCP, skills et sessions, y compris des modèles qui tournent sur votre propre machine avec Ollama |
| **Mémoire** | Ne retient rien d'une session à l'autre | **Un Second Brain vivant** : il garde le souvenir de vous et grandit avec chaque échange |
| **Données** | Inventées, ou rien du tout | **De vrais chiffres** venant des connexions que vous branchez (ventes, publicité, agenda, e-mail, messageries) |
| **Travail** | Répond, puis attend | **Boucles de fond, rappels et une file de tâches gérée par l'IA**, qui vous rendent compte |
| **Interface** | Une zone de chat | Tableau de bord + graphe de connaissances + **voix sans les mains** + Telegram, Slack, WhatsApp, Zalo + une CLI |
| **Votre travail** | Reste sur les serveurs du fournisseur, dans son format | **De simples fichiers sur votre machine** : historique, mémoire, skills, agents et workflows passent à n'importe quel nouveau modèle |
| **Hébergement** | Le cloud de quelqu'un d'autre | **Chez vous** : [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) en un clic, Docker, ou n'importe quel VPS |

> 💡 **L'idée de base : les capacités sont dans Naota, pas dans le modèle.** Tous les cerveaux reçoivent la même boîte à outils, via un seul hub de connexions partagé (le MCP Hub). Passer de Claude à Gemini ne vous fait rien perdre, sauf l'accès au shell. Seuls les moteurs CLI l'ont.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Schéma animé : un message de chat arrive dans Naota, qui choisit le plus petit outil capable de finir le travail, de la réponse directe à la mise en file d'une tâche, en passant par la création d'un agent, d'un workflow, d'un rappel ou d'une boucle">
</p>

---

## 🧠 15 cerveaux, les mêmes outils

Vous choisissez le cerveau sur la page **Models**. Vous pouvez en changer à tout moment. Aujourd'hui, Naota gère **15 fournisseurs**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Schéma animé : le cœur de Naota au centre, entouré de ses outils (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins). Les cerveaux viennent se brancher chacun leur tour et tous les outils restent allumés">
</p>

| Cerveau | Mode de paiement | Shell, web, sous-agents |
|---|---|---|
| **Claude Code** | Le forfait Claude que vous avez déjà, ou une clé d'API Anthropic | ✅ |
| **ChatGPT** (via Codex) | Le forfait ChatGPT que vous avez déjà | ✅ |
| **Grok Build** | Un forfait SuperGrok ou X Premium+ | ✅ |
| **Antigravity CLI** | Votre abonnement Google (les mêmes modèles que l'IDE Antigravity, Claude compris) | Shell ✅ |
| **OpenRouter** | Clé d'API (des centaines de modèles avec une seule clé) | avec les outils de Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Clé d'API | avec les outils de Naota |
| **Ollama Cloud** · **Ollama on this machine** | Clé d'API, ou gratuit sur votre propre matériel | avec les outils de Naota |
| **Tout point d'accès compatible OpenAI ou compatible Anthropic** | Ce que demande ce point d'accès ou ce revendeur | avec les outils de Naota |
| **Muse** (Meta, via Muse Gateway) | Vos comptes Muse, reliés en collant un cookie (non officiel) | avec les outils de Naota |

Chaque cerveau peut appeler vos serveurs MCP connectés. Il peut lire et écrire dans le cerveau, lancer des skills et mettre du travail dans le Kanban. Il peut aussi créer des agents, des workflows, des boucles et des rappels. Les moteurs CLI font un peu plus : ils lancent des **commandes shell**, **cherchent et lisent des pages web**, et **démarrent des sous-agents en parallèle**.

> [!WARNING]
> **À lire avant de confier du travail de fond à un abonnement.** Pour Anthropic, Claude Pro/Max sert à un **usage personnel normal** de Claude Code. Certains usages sortent de ce cadre : le travail de fond sans arrêt (boucles, rappels, tâches Kanban, chatbots), l'utilisation sur un VPS, ou un compte partagé par plusieurs personnes. Le compte peut alors **être bloqué**. Aucun utilisateur de Naota n'a signalé ce cas pour l'instant. Si cela vous arrive, dites-le au développeur via les [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota ne lit jamais votre jeton de connexion : il lance le vrai programme `claude`. Mais cela ne rend pas normal un usage de fond jour et nuit. Pour être tranquille, faites tourner Claude Code avec une **clé d'API** sur la page Models. Ou bien envoyez le **modèle du travail de fond** vers un autre fournisseur. La même prudence vaut pour l'abonnement xAI. Voir `server/claude_auth.py`.

---

## ✨ Ce que Naota sait faire

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Graphe de connaissances animé : les notes et leurs liens apparaissent une à une, et le Second Brain passe de quelques notes à plus de mille">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Lui parler
- **Voix sans les mains** : vous parlez, Naota écoute et répond à voix haute (Edge TTS gratuit par défaut, ou bien OpenAI et ElevenLabs).
- **Sessions de chat** à garder, rouvrir et fouiller en plein texte. Quand une session devient longue, elle est résumée au lieu d'être coupée.
- **Telegram, Slack, WhatsApp, Zalo, une CLI et un tableau de bord web** parlent tous au même Naota ([réglage de Slack et WhatsApp](../../../docs/en/29-slack-whatsapp.md)).
- **Toutes les langues** : Naota répond dans la langue de votre message. L'interface est livrée en anglais et en vietnamien.

### 🧠 Tout garder en mémoire
- **Second Brain** : un coffre de notes markdown (lisible par Obsidian) avec une mémoire longue, un Wiki et des Sources brutes.
- **Graphe de connaissances** de vos notes, reliées par `[[wikilink]]`, sur un fond clair qui marche sans internet.
- **Apprend tout seul** : après chaque conversation, Naota en tire des souvenirs, du savoir pour le wiki et des skills. Chaque passe d'apprentissage est un commit git. Vous pouvez donc **l'annuler d'un geste**.
- **Sauvegarde sur GitHub** : chaque cerveau se synchronise dans les deux sens avec un dépôt privé, partagé entre votre portable et votre VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Travailler pendant votre sommeil
- **Tasks (Kanban)** : donnez un objectif avec des mots simples. L'IA rédige le cahier des charges, choisit qui fait le travail, le lance en arrière-plan. Elle ne vous appelle qu'en cas de problème.
- **Boucles et rappels** : des travaux de fond qui reviennent à intervalle, à une heure fixe ou selon une expression cron. Chacun vérifie son propre travail.
- **Agents et workflows** : des assistants spécialisés, chacun avec sa mémoire. Vous les enchaînez en workflows à plusieurs étapes, avec vérification.
- **Chatbots** : placez un agent face à vos clients, sur son propre bot Telegram, Slack, WhatsApp, Lark ou Zalo. Une boîte de réception commune vous permet de reprendre la main.

### 🔌 Tout brancher
- **Magasin de connexions MCP**, avec plusieurs comptes par service et trois niveaux de droits que Naota **applique de force**.
- **Skills et plugins** : déposez un dossier pour ajouter un savoir-faire (skill) ou un outil Python natif (plugin), valable pour tous les moteurs.
- **Création d'images** avec l'abonnement ChatGPT sur lequel vous êtes déjà connecté.
- **Suivi de la consommation** : jetons et coût par jour et par fournisseur. Ce que vous avez tapé et ce qui a tourné tout seul sont comptés à part.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Tableau Kanban animé, la nuit : les tâches passent toutes seules de En attente à En cours, puis Relecture et Terminé, et un compte rendu arrive sur Telegram le matin">
</p>


## 🏗️ Comment ça fonctionne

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

- **Backend (partie serveur) :** Python FastAPI dans `server/`. On y trouve les moteurs (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), les outils (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), le travail de fond (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), et la langue et les formats régionaux (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend (partie visible) :** du HTML/CSS/JS simple dans `dashboard/`. Pas de framework, pas d'étape de compilation. Il reste donc léger, même sur un petit VPS. Les textes de l'interface sont dans `dashboard/i18n/`.
- **Second Brain :** un coffre de notes markdown dans `brains/<brain name>/`.

---

## 🚀 Installer Naota

> [!IMPORTANT]
> Naota fait tourner un cerveau IA qui a **tous les droits** sur la machine. Quand il est ouvert au public (Docker, VPS, Hostinger), Naota **exige la connexion de lui-même**. À l'ouverture, l'appli affiche un écran pour créer un compte ou se connecter. Sans mot de passe, personne ne peut s'en servir.

<details open>
<summary><b>Option 1 : Hostinger Docker Manager (nom de domaine + HTTPS, en un clic)</b></summary>

> 🛒 **Vous n'avez pas encore de VPS ?** [Prenez un VPS Hostinger ici](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager est déjà inclus, donc Naota s'installe en un clic. Quand le VPS est prêt, revenez suivre les étapes ci-dessous.

Dans votre VPS Hostinger, allez dans **Docker Manager → Compose → URL**. Collez le fichier pour Hostinger et cliquez sur **Deploy** :

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Dans la case **Environment**, trois champs suffisent : `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. Vous pouvez ajouter `NAOTA_AUTO_UPDATE` si vous voulez (mettez `true` et Naota se met à jour seul chaque jour).

Remplissez `DOMAIN_NAME` pour que le Traefik de Hostinger fournisse le HTTPS :
- **Lien gratuit** (sans acheter de domaine) : `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (le nom d'hôte se trouve dans hPanel → VPS, par exemple `naota.srv1234567.hstgr.cloud`).
- **Votre propre domaine :** `DOMAIN_NAME=example.com`, puis créez un enregistrement A qui pointe vers l'adresse IP du VPS.

Attendez 1 à 3 minutes que le certificat arrive. Ouvrez ensuite `https://<DOMAIN_NAME>`. Votre VPS n'a pas Traefik (une image Ubuntu 26 toute simple) ? Gardez le même lien. Le `naota-gateway` fourni (Caddy) crée alors le certificat lui-même, si les ports 80/443 sont libres.

**À faire une fois, en trois étapes :**
1. **Rendez l'image GHCR publique :** GitHub → dépôt → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Créez le compte admin :** remplissez `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (conseillé). Sinon, ouvrez l'appli juste après le déploiement et créez-le vous-même. Tant qu'il n'y a pas d'admin, la première personne qui ouvre le lien peut le créer. Ensuite, **activez la 2FA** ([Sécurité et comptes](../../../docs/en/14-security-and-accounts.md)).
3. **Connectez-vous à un cerveau** sur la page **Models**.

Détails et solutions aux problèmes : [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Option 2 : Docker sur n'importe quel VPS (pas besoin de cloner)</b></summary>

> 🛒 **Il vous faut un VPS ?** Cette option marche aussi sur un [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Ouvrez `http://<vps-ip>:7777`. Choisissez tout de suite le nom et le mot de passe de l'admin (8 caractères au moins). Vous pouvez aussi les définir à l'avance avec `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` dans l'environnement. Ensuite, activez la 2FA.

Pour y accéder à distance sans nom de domaine : lancez `docker compose --profile tunnel up -d`. Puis `docker compose logs tunnel | grep trycloudflare` vous affiche un lien HTTPS.

</details>

<details>
<summary><b>Option 3 : Linux ou macOS, installation sans Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Le script installe Python, Node et les cerveaux CLI. Il crée un venv et enregistre un service qui démarre avec la machine. À la fin, il affiche l'adresse.

🍎 **Sur macOS, ouvrez-le comme une appli :** double-cliquez sur `NAOTA.app` (ou sur `Start NAOTA.command`). Avec `./install.sh`, Naota démarre à l'ouverture de session et ouvre le tableau de bord (pour arrêter cela : `./bin/naota-autostart.sh uninstall`). Détails : [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Option 4 : Windows (ordinateur personnel)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` fait tout d'un coup : Python, le venv et les bibliothèques, les quatre cerveaux CLI par abonnement (`claude`, `codex`, `agy`, `grok`), le `.env`. Il libère aussi le port 7777 et lance le serveur. À la fin, un tableau montre quels cerveaux sont prêts. Si vous n'avez pas `winget`, installez d'abord à la main Python 3.12 (cochez "Add python.exe to PATH") et Node.js LTS. Puis relancez le script.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Ouvrez-le comme une appli :** après le premier lancement, double-cliquez sur **`NAOTA.bat`**. Le serveur démarre en arrière-plan. Le tableau de bord s'ouvre dans **sa propre fenêtre**, avec sa propre icône dans la barre des tâches. Le programme d'installation fait démarrer Naota à l'ouverture de session et ouvre le tableau de bord (pour arrêter cela : `naota-autostart.bat uninstall` ou le bouton dans Settings).

</details>

<details>
<summary><b>Plusieurs Naota sur un seul VPS</b></summary>

Chaque instance garde ses cerveaux, ses réglages et ses comptes bien à part. Seules trois valeurs changent d'une instance à l'autre : `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger :** déployez encore `docker-compose.hostinger.yml`, comme une deuxième pile, et remplissez ces trois champs.
- **VPS que vous gérez vous-même :** lancez une fois le proxy commun `docker-compose.proxy.yml` pour toute la machine. Ensuite, donnez à chaque instance son propre dossier avec `docker-compose.multi.yml`. Le proxy trouve seul les nouvelles instances et demande le certificat SSL.
- **Sans Docker :** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Le détail étape par étape : [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 La première ouverture

Quand vous ouvrez Naota, un assistant de démarrage vous guide, dans la langue de votre navigateur :

1. **Compte admin** : obligatoire si Naota est ouvert au public, pour bloquer les inconnus.
2. **Choisir un cerveau** : connectez-vous une fois avec un abonnement, ou collez une clé d'API. La carte Claude Code a un bouton **"Runs on"**. Il permet de choisir entre votre abonnement connecté et une clé d'API Anthropic.
3. **Choisir un modèle** : si vous changez de fournisseur plus tard, vous ne perdez aucune fonction (sauf les commandes shell, réservées aux moteurs CLI).
4. **Brancher des connexions** (facultatif) : ouvrez **Connections**, choisissez un service, puis collez une clé ou scannez un QR code. Naota vous donne alors des chiffres réels venant de ce service.

---

## 📖 Se servir de Naota

La barre de gauche range les pages en **6 groupes** et les affiche toutes à la fois. Seul le groupe **Advanced** se replie : cliquez sur son nom pour l'ouvrir. Chaque page a son guide dans [docs/en/](../../../docs/en/README.md).

| Rubrique | Pages | Guides à lire |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat et voix](../../../docs/en/02-chat-and-voice.md) · [Graphe de connaissances](../../../docs/en/03-knowledge-graph.md) · [Sessions](../../../docs/en/04-sessions.md) · [Gestion des fichiers](../../../docs/en/05-file-manager.md) · [Apprentissage automatique](../../../docs/en/22-self-learning.md) |
| **Capabilities** | Partners (agents et workflows), Teams, Chatbot, Skills | [Agents et workflows](../../../docs/en/07-agents-and-workflows.md) · [Chatbots](../../../docs/en/25-chatbots.md) · [Conversations avec les clients](../../../docs/en/28-customer-conversations.md) · [Skills](../../../docs/en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../../docs/en/21-kanban-work.md) · [Travaux réguliers et rappels](../../../docs/en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connexions et données de l'entreprise](../../../docs/en/09-connections-and-business-data.md) · [Telegram](../../../docs/en/11-telegram.md) · [Zalo](../../../docs/en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../../docs/en/27-code-terminal.md) · [Plugins](../../../docs/en/20-plugins.md) |
| **System** | Models, Settings, Account | [Modèles et moteurs](../../../docs/en/10-models-and-engines.md) · [Bien commencer](../../../docs/en/01-getting-started.md) · [Sécurité et comptes](../../../docs/en/14-security-and-accounts.md) · [Consommation et coût](../../../docs/en/23-usage-and-cost.md) · [Naota CLI](../../../docs/en/24-cli.md) |

Pour aller plus loin : [Second Brain : mémoire, Wiki et INGEST](../../../docs/en/13-second-brain.md) · [Sauvegarde GitHub](../../../docs/en/18-github-backup.md) · [Tâches et Dataview dans les notes](../../../docs/en/19-tasks-and-dataview.md) · [Marque et domaines personnalisés](../../../docs/en/15-branding-and-domains.md) · [Résoudre les problèmes](../../../docs/en/17-troubleshooting.md)

### Quelques idées pour commencer

- **Demandez des chiffres :** *"Le chiffre d'affaires d'aujourd'hui, ça donne quoi par rapport à hier ?"* Naota interroge la bonne connexion. Il répond avec de vrais chiffres et des conseils.
- **Faites-lui digérer du savoir :** déposez un fichier ou une note. Naota le résume, en tire les idées utiles, l'écrit dans le Wiki et propose des tâches.
- **Confiez du travail de fond :** **Tasks** → **+ Assign goal** → *"fais le bilan des ventes de la semaine, trouve les produits qui se vendent mal, écris trois légendes pour les relancer"*. L'IA prépare le travail, le lance et vous fait un compte rendu.
- **Programmez quelque chose :** *"rappelle-moi chaque jour de semaine à 8 h 30 de vérifier le budget pub"*, dans le chat ou sur la page **Scheduled**.
- **Servez-vous de votre voix :** appuyez sur le micro (ou activez le mode mains libres), parlez, et Naota vous répond à voix haute.


## ⚙️ Réglages (`.env`)

Vous pouvez laisser chaque ligne vide : Naota fonctionne quand même. Copiez `env.example` → `.env`, puis ajoutez ce dont vous avez besoin. La liste complète, avec une explication pour chaque variable, est dans [docs/en/16-env-configuration.md](../../../docs/en/16-env-configuration.md).

| Variable | À quoi elle sert | Par défaut |
|---|---|---|
| `NAOTA_HOST` | Adresse d'écoute. `127.0.0.1` = cette machine seulement, `0.0.0.0` = ouvert au public | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` pour forcer la connexion ou non (par défaut : activée quand Naota est ouvert au public) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Crée l'admin au moment du déploiement | - |
| `NAOTA_ALLOWED_HOSTS` | Noms d'hôte en plus dans la liste autorisée (protection contre CSRF et DNS rebinding) | localhost + votre domaine |
| `NAOTA_STATE_DIR` | Dossier des réglages, des sessions et de la clé de chiffrement | `server/` (Docker : `/data/state`) |
| `BRAINS_DIR` | Dossier parent qui contient tous les cerveaux | `brains/` (Docker : `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` coupe vos propres plugins (ils lancent du vrai Python dans le serveur) | *(activé)* |
| `TTS_VOICE` / `TTS_RATE` | Voix utilisée par Edge TTS et vitesse de parole | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Sécurité et protection

- **La connexion est obligatoire** sur un serveur public, avant toute fonction. La raison : le cerveau a tous les droits sur la machine.
- **2FA (TOTP)**, limite du nombre d'essais de connexion, mots de passe de 8 caractères au moins, cookies `Secure` en HTTPS, sessions qui expirent après 30 jours.
- **Protection contre CSRF et DNS rebinding** : toute demande d'écriture venant d'une origine inconnue est refusée.
- **Les secrets sont chiffrés** dans `settings.json` (clés d'API, jetons OAuth, jetons de bots), avec une clé propre à chaque machine.
- **Vos propres plugins se chargent par défaut, mais chacun reste éteint tant que vous ne l'activez pas** dans l'appli. Mettez `NAOTA_ENABLE_USER_PLUGINS=false` pour tous les couper.
- **Les droits des connexions sont appliqués** par le hub, pas par le modèle. Un compte en lecture seule ne peut pas servir à envoyer, payer ou publier.

Vous avez trouvé une faille ? Suivez [SECURITY.md](../../../SECURITY.md) au lieu d'ouvrir une issue publique.

---

## 🔄 Mettre à jour

Dans l'appli : **Settings → Updates → Update now**. Une barre montre l'avancement, et un bouton permet de revenir en arrière si la nouvelle version ne marche pas. Sur un VPS : `cd naota && ./update.sh` (récupère la nouvelle image et redémarre ; vos données dans les volumes sont gardées).

---

## 🩺 En cas de problème

| Ce que vous voyez | Quoi faire |
|---|---|
| La page Models dit qu'une CLI n'est pas installée, alors qu'elle l'est | **Relancez Naota** : le programme en cours garde le PATH du moment où il a démarré. |
| Le port 7777 est pris et la nouvelle version ne démarre pas | Arrêtez d'abord l'ancien programme (`stop-naota.bat`, ou tuez son PID), puis relancez. |
| Hostinger n'arrive pas à récupérer l'image | Passez le paquet GHCR en **Public** et attendez la fin de la construction par GitHub Action. |
| Un cerveau dit qu'il n'est pas connecté | **Models** → la carte de ce fournisseur → connectez-vous. |

Plus d'aide dans [docs/en/17-troubleshooting.md](../../../docs/en/17-troubleshooting.md).

---

## 📂 Organisation du dépôt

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

## 🌍 Langues disponibles

| Quoi | Langues aujourd'hui |
|---|---|
| **Réponses de Naota** | Toutes : il répond dans la langue de votre message, ou dans celle que vous fixez dans Settings |
| **Tableau de bord et messages du serveur** | 🇬🇧 English · 🇻🇳 Tiếng Việt, réglé par appareil : chaque navigateur a sa propre langue jusqu'à ce que vous en choisissiez une |
| **Magasin de connexions, plugins, fichiers de départ d'un nouveau cerveau** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README et démarrage rapide** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Guides complets** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Ajouter une langue, c'est changer des données, pas du code. Il faut une entrée dans `server/lang_registry.py` et un fichier `dashboard/i18n/<code>.json`. Vous pouvez aussi ajouter `system/mcp-catalog.<code>.json`. Tout ce qui n'est pas encore traduit s'affiche en anglais. Envie d'aider ? Lisez [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Participer

Rapports de bugs, idées, traductions et pull requests : tout est bienvenu, en anglais ou en vietnamien.

| Par où commencer | Ce que vous y trouvez |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Préparer son poste, lancer les tests (`python tests/run.py`), les règles d'écriture du code |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Comment les morceaux s'assemblent, et une carte des modules du serveur |
| [Modèles d'issue](https://github.com/vuongtex/naota/issues/new/choose) | Signaler un bug, demander une fonction, proposer une traduction |

Merci de respecter le [Code de conduite](../../../CODE_OF_CONDUCT.md). Les problèmes de sécurité se signalent en privé, comme l'explique [SECURITY.md](../../../SECURITY.md).

Naota vous rend service ? Une ⭐ sur le dépôt aide d'autres personnes à le découvrir.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Merci à

- **Les cerveaux :** [Claude Code](https://claude.com/claude-code) avec le [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), ainsi que les API de [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) et [Ollama](https://ollama.com).
- **Norme des outils :** [Model Context Protocol](https://modelcontextprotocol.io). Tout le magasin de connexions de Naota repose dessus.
- Les méthodes du Second Brain et du Bullet Journal numérique.

## 📄 Licence d'utilisation

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Tous droits réservés. Les membres de la communauté NAOTA peuvent télécharger, installer et utiliser NAOTA gratuitement. Voir [LICENSE](../../../LICENSE).


<div align="center">
<br>
Fait avec ☕ au Vietnam par <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
