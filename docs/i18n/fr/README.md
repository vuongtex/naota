<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo de NAOTA">

# NAOTA

### Un agent IA que vous hébergez vous-même, dont le cerveau se change à volonté, avec un Second Brain qui s'enrichit chaque jour.

Installez-le sur votre portable ou sur un petit VPS. Pilotez-le à la voix. Branchez Claude, ChatGPT, Grok, Gemini ou l'un des 15 fournisseurs pris en charge, conservez tous vos outils quand vous passez de l'un à l'autre, et laissez-le travailler en coulisses pendant votre sommeil.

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

[Démarrage rapide](#-démarrage-rapide) · [Pourquoi Naota](#-pourquoi-naota-) · [Cerveaux](#-15-cerveaux-une-seule-boîte-à-outils) · [Fonctionnalités](#-fonctionnalités) · [Installation](#-installation) · [Documentation](../../../docs/en/README.md)


</div>

> 🌍 Ce README a été traduit automatiquement depuis la version anglaise. Naota vous répond dans la langue que vous utilisez pour lui écrire ; l'interface existe pour le moment en anglais et en vietnamien. La documentation complète est rédigée en anglais ([docs/en](../../../docs/en/README.md)). Toute correction est la bienvenue ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Démarrage rapide

**Le plus simple : confiez l'installation à votre propre IA.** Donnez le lien de ce dépôt à Claude Code ou à Codex sur votre machine et dites-lui *"installe NAOTA pour moi"*. Une seule commande suffit :

| Machine | Une commande installe tout |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Ouvrez ensuite **http://localhost:7777**. L'installeur met en place Python, les quatre cerveaux CLI par abonnement (`claude`, `codex`, `agy`, `grok`) ainsi qu'un fichier `.env`, puis démarre le serveur. La connexion à chaque cerveau se fait **sur la page Modèles du tableau de bord**, sans plus taper de commandes.

> [!NOTE]
> Vous avez installé une CLI supplémentaire **alors que** Naota tournait déjà ? **Redémarrez Naota.** Un processus en cours garde le PATH qu'il avait au démarrage : il ne voit donc pas une CLI ajoutée après coup.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animé : l'installeur en une ligne met en place Python, les quatre cerveaux CLI par abonnement et un .env, puis annonce que Naota tourne sur http://localhost:7777">
</p>

---

## 🤔 Pourquoi Naota ?

NAOTA n'est **pas** un chatbot. C'est une **IA agentique auto-hébergée** qui tourne sur votre machine ou votre VPS : elle lit et écrit des fichiers, appelle des outils via MCP, exécute des skills, met du travail en file d'attente en arrière-plan et se programme elle-même. Le tout se pilote depuis un **tableau de bord à commande vocale**, adossé à un **Second Brain** (mémoire + wiki) qui accumule du savoir au fil du temps.

### L'enfermement dont personne ne parle

Choisissez une application d'IA et servez-vous-en chaque jour pendant un an. Regardez ensuite ce qui s'y est entassé :

- **Des centaines de conversations**, avec les décisions et le contexte que vous avez construits en chemin.
- **Une mémoire** de qui vous êtes, de votre façon de travailler et de ce que vend votre entreprise.
- **Des instructions personnalisées, des assistants et des projets** : un savoir-faire que vous avez mis des heures à régler.
- **Des automatisations et des agents** qui ne fonctionnent que sur cette plateforme-là.

Tout cela reste sur les serveurs de l'éditeur, dans son format à lui. Puis un meilleur modèle sort ailleurs. Vous pouvez l'essayer, mais pas y emporter votre travail : la nouvelle application ne sait rien de vous, vos instructions ne suivent pas et votre historique reste derrière. Quand un export existe, c'est en général une simple copie des fils de discussion, pas une mémoire qu'un autre outil saurait exploiter.

Alors vous restez. Pas parce que l'ancien modèle est encore le meilleur, mais parce que partir revient à repartir de zéro. Et le jour où l'éditeur augmente ses prix, réduit ses quotas, retire un modèle ou bloque votre compte, vous n'avez aucune solution de repli.

### Naota inverse la logique : louez le modèle, gardez le cerveau

Dans Naota, le modèle est une pièce interchangeable. Tout ce que vous accumulez reste chez vous, sous forme de fichiers que vous pouvez ouvrir :

| Ce que vous accumulez | Où c'est stocké | Format |
|---|---|---|
| **Conversations** | `conversations.db` sur votre machine ou votre VPS, un seul stockage quel que soit le cerveau qui a répondu | SQLite, recherche plein texte |
| **Ce que Naota sait de vous** | `memory/` dans votre cerveau : `MEMORY.md` plus un fichier par fait | Markdown |
| **Connaissances** | les dossiers Wiki et Sources de votre cerveau | Markdown, compatible Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agents et workflows** | `agents/*.md`, `workflows/*.md` | Markdown avec front matter |
| **Boucles et rappels** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Ce que vous y gagnez :

- **Un nouveau modèle sort ? Changez-le sur la page Modèles et continuez.** Il lit la même mémoire, exécute les mêmes skills, agents et workflows, et appelle les mêmes connexions via le MCP Hub. Rien à migrer, rien à reconstruire.
- **Utilisez plusieurs cerveaux en même temps.** Un modèle puissant pour la conversation, un moins cher pour le travail de fond, un modèle Ollama local pour les notes privées, tous sur le même cerveau.
- **Lisible sans Naota.** Votre cerveau est un dossier de fichiers markdown. Ouvrez-le dans Obsidian ou dans n'importe quel éditeur. Si Naota disparaissait demain, vos connaissances seraient toujours là, en texte brut.
- **Versionné et transportable.** Chaque passe d'apprentissage est un commit git que vous annulez d'un geste, et tout le cerveau peut se synchroniser avec votre propre dépôt GitHub privé, partagé entre votre portable et votre VPS.
- **Vos données restent sur votre matériel.** Aucun cloud Naota ne s'intercale. Une requête ne part que vers le fournisseur de modèle que vous avez choisi pour elle, et avec un modèle Ollama local elle ne quitte jamais votre machine.

### Naota face à un chatbot ordinaire

| | Un chatbot ordinaire | **NAOTA** |
|---|---|---|
| **Cerveau** | Lié à un seul modèle, un appel d'API sans état par message | **Interchangeable** : 15 fournisseurs, chacun avec tous les outils, MCP, skills et sessions, y compris des modèles qui tournent sur votre propre machine via Ollama |
| **Mémoire** | Oublie tout après chaque session | **Un Second Brain vivant** qui se souvient de vous et s'étoffe à chaque conversation |
| **Données** | Inventées, ou inexistantes | **De vrais chiffres** issus des connexions que vous branchez (ventes, publicité, agenda, e-mail, messagerie) |
| **Travail** | Répond, puis attend | **Boucles en arrière-plan, rappels et file de tâches gérée par l'IA** qui vous rendent compte |
| **Interface** | Une zone de chat | Tableau de bord + graphe de connaissances + **voix mains libres** + Telegram, Slack, WhatsApp, Zalo + une CLI |
| **Votre travail** | Reste sur les serveurs de l'éditeur, dans son format | **Des fichiers simples sur votre machine** : historique, mémoire, skills, agents et workflows passent tels quels à n'importe quel nouveau modèle |
| **Déploiement** | Le cloud de quelqu'un d'autre | **Auto-hébergé** : [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) en un clic, Docker, ou n'importe quel VPS |

> 💡 **Le principe : les capacités sont dans Naota, pas dans le modèle.** Chaque cerveau dispose de la même boîte à outils grâce à un hub de connexions commun (le MCP Hub). Passer de Claude à Gemini ne vous coûte rien, sauf l'accès au shell, réservé aux moteurs CLI.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Schéma animé : un message de chat arrive dans Naota, qui choisit le plus petit outil capable de faire le travail, de la réponse directe à la mise en file d'une tâche, en passant par la création d'un agent, d'un workflow, d'un rappel ou d'une boucle">
</p>

---

## 🧠 15 cerveaux, une seule boîte à outils

Choisissez le cerveau sur la page **Modèles** et changez-en quand vous voulez. Naota prend aujourd'hui en charge **15 fournisseurs**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Schéma animé : le cœur de Naota au centre, entouré de sa boîte à outils (MCP Hub, Skills, Second Brain, Tâches, Planifications, Plugins), pendant que les cerveaux se branchent tour à tour et que chaque outil reste allumé">
</p>

| Cerveau | Mode de paiement | Shell, web, sous-agents |
|---|---|---|
| **Claude Code** | Votre abonnement Claude, ou une clé d'API Anthropic | ✅ |
| **ChatGPT** (via Codex) | Votre abonnement ChatGPT | ✅ |
| **Grok Build** | Votre abonnement SuperGrok ou X Premium+ | ✅ |
| **Antigravity CLI** | Votre abonnement Google (mêmes modèles que l'IDE Antigravity, Claude compris) | Shell ✅ |
| **OpenRouter** | Clé d'API (des centaines de modèles derrière une seule clé) | via les outils Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Clé d'API | via les outils Naota |
| **Ollama Cloud** · **Ollama sur cette machine** | Clé d'API, ou gratuit sur votre propre matériel | via les outils Naota |
| **Tout point d'accès compatible OpenAI ou Anthropic** | Ce que demande ce point d'accès ou ce revendeur | via les outils Naota |
| **Muse** (Meta, via Muse Gateway) | Vos comptes Muse, connectés en collant un cookie (non officiel) | via les outils Naota |

Chaque cerveau peut appeler vos serveurs MCP connectés, lire et écrire dans le cerveau, exécuter des skills, mettre des tâches dans le Kanban et créer des agents, des workflows, des boucles et des rappels. Les moteurs CLI savent en plus lancer des **commandes shell**, **consulter et chercher sur le web** et **démarrer des sous-agents en parallèle**.

> [!WARNING]
> **Une précaution avant de confier du travail de fond à un abonnement.** Anthropic réserve Claude Pro/Max à un **usage personnel ordinaire** de Claude Code. L'exécution continue en arrière-plan (boucles, rappels, tâches Kanban, chatbots), le fonctionnement sur un VPS ou le partage d'un compte entre plusieurs personnes sortent de ce cadre : le compte risque donc d'**être bloqué**, même si aucun cas n'a été signalé avec Naota à ce jour. Si cela vous arrive, prévenez le développeur via les [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota ne lit jamais votre jeton de connexion : il exécute le vrai binaire `claude`, mais cela ne rend pas légitime un usage en arrière-plan jour et nuit. Pour être tranquille, réglez Claude Code sur une **clé d'API** dans la page Modèles, ou faites pointer le **modèle de travail de fond** vers un autre fournisseur. La même prudence vaut pour l'abonnement xAI. Voir `server/claude_auth.py`.

---

## ✨ Fonctionnalités

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Graphe de connaissances animé : les notes et les liens apparaissent un à un tandis que le Second Brain passe de quelques notes à plus d'un millier">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Parlez-lui
- **Voix mains libres** : vous parlez, Naota écoute et répond à voix haute (Edge TTS gratuit par défaut, ou OpenAI et ElevenLabs).
- **Sessions de chat** que vous pouvez enregistrer, rouvrir et fouiller en plein texte. Les longues sessions sont condensées en résumés au lieu d'être coupées.
- **Telegram, Slack, WhatsApp, Zalo, une CLI et un tableau de bord web**, tous reliés au même Naota ([configuration de Slack et WhatsApp](../../en/29-slack-whatsapp.md)).
- **Toutes les langues** : Naota répond dans la langue dans laquelle vous écrivez. L'interface est fournie en anglais et en vietnamien.

### 🧠 Retenez tout
- **Second Brain** : un coffre markdown (compatible Obsidian) avec une mémoire à long terme, un Wiki et des Sources brutes.
- **Graphe de connaissances** de vos notes reliées par `[[wikilink]]`, sur un canevas clair qui fonctionne hors ligne.
- **Auto-apprentissage** : après chaque conversation, Naota en extrait des souvenirs, des connaissances pour le wiki et des skills. Chaque passe d'apprentissage est un commit git, donc **annulable d'un geste**.
- **Sauvegarde sur GitHub** : synchronisation dans les deux sens de chaque cerveau avec un dépôt privé, partagé entre votre portable et votre VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Travaillez pendant votre sommeil
- **Tâches (Kanban)** : confiez un objectif en langage courant. L'IA rédige le cahier des charges, choisit un exécutant, lance le travail en arrière-plan et ne vous sollicite qu'en cas d'imprévu.
- **Boucles et rappels** : des travaux de fond à intervalle régulier, à heure fixe ou selon une expression cron, chacun vérifiant son propre résultat.
- **Agents et workflows** : des assistants spécialisés dotés de leur propre mémoire, enchaînés en workflows à plusieurs étapes avec vérification.
- **Chatbots** : placez un agent face à vos clients sur son propre bot Telegram, Slack, WhatsApp, Lark ou Zalo, avec une boîte de réception commune où vous pouvez prendre la main.

### 🔌 Connectez tout
- **Boutique de connexions MCP** avec plusieurs comptes par service et trois niveaux d'autorisation que Naota **impose de façon stricte**.
- **Skills et plugins** : déposez un dossier pour ajouter un savoir-faire (skill) ou un outil Python natif (plugin) à tous les moteurs.
- **Génération d'images** avec l'abonnement ChatGPT sur lequel vous êtes déjà connecté.
- **Suivi de consommation** : jetons et coût par jour et par fournisseur, en distinguant ce que vous avez tapé de ce qui a tourné tout seul.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Tableau Kanban animé la nuit : les tâches passent d'elles-mêmes de En file à En cours, puis À relire et Terminé, et un compte rendu arrive sur Telegram au matin">
</p>


## 🏗️ Comment ça marche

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

- **Backend :** Python FastAPI dans `server/` : les moteurs (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), les outils (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), le travail de fond (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), la langue et les formats régionaux (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend :** HTML/CSS/JS simples dans `dashboard/`. Aucun framework ni étape de build, ce qui le garde léger sur un petit VPS. Les textes de l'interface se trouvent dans `dashboard/i18n/`.
- **Second Brain :** un coffre markdown dans `brains/<brain name>/`.

---

## 🚀 Installation

> [!IMPORTANT]
> Naota fait tourner un cerveau IA avec **tous les droits** sur la machine. Lorsqu'il est exposé publiquement (Docker, VPS, Hostinger), Naota **impose de lui-même la connexion** : en ouvrant l'application, on tombe sur un écran de création de compte ou de connexion, et personne ne peut s'en servir sans mot de passe.

<details open>
<summary><b>Option 1 : Hostinger Docker Manager (domaine + HTTPS, en un clic)</b></summary>

> 🛒 **Pas encore de VPS ?** [Prenez un VPS Hostinger ici](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Docker Manager y est intégré, ce qui permet d'installer Naota en un clic. Une fois le VPS prêt, revenez aux étapes ci-dessous.

VPS Hostinger → **Docker Manager → Compose → URL** → collez le fichier Hostinger et appuyez sur **Deploy** :

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Le champ **Environment** n'a besoin que de trois valeurs : `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, plus `NAOTA_AUTO_UPDATE` en option (mettez `true` et Naota se met à jour tout seul chaque jour).

Renseignez `DOMAIN_NAME` pour que le Traefik d'Hostinger délivre le HTTPS :
- **Lien gratuit** (sans acheter de domaine) : `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (le nom d'hôte figure dans hPanel → VPS, par exemple `naota.srv1234567.hstgr.cloud`).
- **Votre propre domaine :** `DOMAIN_NAME=example.com`, puis faites pointer un enregistrement A vers l'IP du VPS.

Comptez 1-3 minutes pour le certificat, puis ouvrez `https://<DOMAIN_NAME>`. Pas de Traefik sur le VPS (une image Ubuntu 26 de base) ? Utilisez le même lien : le `naota-gateway` (Caddy) fourni obtient le certificat lui-même si les ports 80/443 sont libres.

**Trois étapes à faire une seule fois :**
1. **Rendre l'image GHCR publique :** GitHub → dépôt → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Créer le compte administrateur :** renseignez `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (recommandé), ou ouvrez l'application juste après le déploiement et créez-le vous-même. Tant qu'aucun administrateur n'existe, la première personne qui ouvre le lien peut le créer. Ensuite, **activez la 2FA** ([Sécurité et comptes](../../en/14-security-and-accounts.md)).
3. **Se connecter à un cerveau** sur la page **Modèles**.

Détails et dépannage : [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Option 2 : Docker sur n'importe quel VPS (pas besoin de cloner)</b></summary>

> 🛒 **Besoin d'un VPS ?** Un [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) convient aussi pour cette option.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Ouvrez `http://<vps-ip>:7777` et définissez tout de suite l'identifiant et le mot de passe administrateur (8 caractères minimum), ou fixez à l'avance `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` dans l'environnement. Activez ensuite la 2FA.

Accès à distance sans domaine : `docker compose --profile tunnel up -d`, puis `docker compose logs tunnel | grep trycloudflare` affiche un lien HTTPS.

</details>

<details>
<summary><b>Option 3 : Linux ou macOS, sans Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Le script installe Python, Node et les cerveaux CLI, crée un venv, enregistre un service lancé au démarrage et affiche l'adresse.

🍎 **macOS, ouvrez-le comme une application :** double-cliquez sur `NAOTA.app` (ou `Start NAOTA.command`). `./install.sh` fait démarrer Naota à l'ouverture de session et ouvre le tableau de bord (pour désactiver : `./bin/naota-autostart.sh uninstall`). Détails : [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Option 4 : Windows (ordinateur personnel)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` fait tout en une passe : Python, venv et bibliothèques, les quatre cerveaux CLI par abonnement (`claude`, `codex`, `agy`, `grok`), le `.env`, la libération du port 7777 et le démarrage du serveur. Il se termine par un tableau indiquant quels cerveaux sont prêts. Sans `winget`, installez d'abord à la main Python 3.12 (cochez "Add python.exe to PATH") et Node.js LTS, puis relancez-le.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Ouvrez-le comme une application :** après le premier lancement, double-cliquez sur **`NAOTA.bat`**. Le serveur démarre en arrière-plan et le tableau de bord s'ouvre dans **sa propre fenêtre**, avec sa propre entrée dans la barre des tâches. L'installeur fait démarrer Naota à l'ouverture de session et ouvre le tableau de bord (pour désactiver : `naota-autostart.bat uninstall` ou le bouton dans Paramètres).

</details>

<details>
<summary><b>Plusieurs instances de Naota sur un même VPS</b></summary>

Cerveaux, paramètres et comptes restent totalement séparés d'une instance à l'autre. Seules trois valeurs changent entre elles : `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger :** déployez de nouveau `docker-compose.hostinger.yml` comme deuxième stack et remplissez ces trois champs.
- **VPS géré par vous-même :** lancez une seule fois le proxy commun `docker-compose.proxy.yml` pour toute la machine, puis donnez à chaque instance son propre dossier avec `docker-compose.multi.yml`. Le proxy détecte les nouvelles instances et demande lui-même le certificat SSL.
- **Natif :** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Pas à pas : [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Premier lancement

Ouvrez Naota : l'assistant de configuration vous guide, dans la langue de votre navigateur.

1. **Compte administrateur** : obligatoire en accès public, pour tenir les inconnus à l'écart.
2. **Choisir un cerveau** : connectez-vous une fois avec un abonnement, ou collez une clé d'API. La carte Claude Code propose un sélecteur **"Fonctionne avec"** pour basculer entre votre abonnement connecté et une clé d'API Anthropic.
3. **Choisir un modèle** : changer de fournisseur plus tard ne fait perdre aucune fonction (sauf les commandes shell, réservées aux moteurs CLI).
4. **Brancher des connexions** (facultatif) : ouvrez **Connexions**, choisissez un service, puis collez une clé ou scannez un QR code. Naota s'appuie alors sur ses vrais chiffres pour ses comptes rendus.

---

## 📖 Utiliser Naota

La barre latérale gauche range les pages en **6 groupes** et les affiche tous d'un coup ; seul **Avancé** se replie, cliquez sur son nom pour l'ouvrir. Chaque page a son guide dans [docs/en/](../../en/README.md).

| Groupe | Pages | Guides |
|---|---|---|
| **Cerveau** | Graphe, Chat, Fichiers, Auto-apprentissage | [Chat et voix](../../en/02-chat-and-voice.md) · [Graphe de connaissances](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [Gestionnaire de fichiers](../../en/05-file-manager.md) · [Auto-apprentissage](../../en/22-self-learning.md) |
| **Capacités** | Partenaires (agents et workflows), Équipes, Chatbot, Skills | [Agents et workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Conversations clients](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Travail** | Tâches | [Tâches (Kanban)](../../en/21-kanban-work.md) · [Travaux récurrents et rappels](../../en/08-recurring-jobs.md) |
| **Connexions** | Connexions, Naota Store, Canaux | [Connexions et données métier](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Avancé** | Terminal, Plugins, Webhooks, Cookies, Liens de partage | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **Système** | Modèles, Paramètres, Compte | [Modèles et moteurs](../../en/10-models-and-engines.md) · [Prise en main](../../en/01-getting-started.md) · [Sécurité et comptes](../../en/14-security-and-accounts.md) · [Consommation et coût](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

Et aussi : [Second Brain : mémoire, Wiki et INGEST](../../en/13-second-brain.md) · [Sauvegarde GitHub](../../en/18-github-backup.md) · [Tâches et Dataview dans les notes](../../en/19-tasks-and-dataview.md) · [Image de marque et domaines personnalisés](../../en/15-branding-and-domains.md) · [Dépannage](../../en/17-troubleshooting.md)

### Quelques idées à essayer

- **Demandez des chiffres :** *"Où en est le chiffre d'affaires aujourd'hui par rapport à hier ?"* Naota interroge la bonne connexion et répond avec de vrais chiffres, accompagnés de suggestions.
- **Faites digérer des connaissances :** déposez un fichier ou une note. Naota le résume, en tire les enseignements, les inscrit dans le Wiki et propose des tâches.
- **Confiez du travail de fond :** **Tâches** → **+ Confier un objectif** → *"résume les ventes de la semaine, repère les produits qui se vendent mal, rédige trois légendes pour les relancer"*. L'IA rédige le cahier des charges, l'exécute et vous fait un compte rendu.
- **Programmez quelque chose :** *"rappelle-moi chaque jour de semaine à 8 h 30 de vérifier le budget publicitaire"*, dans le chat ou sur la page **Planifiés**.
- **Servez-vous de votre voix :** appuyez sur le micro (ou activez le mode mains libres), parlez, et Naota vous répond à voix haute.


## ⚙️ Configuration (`.env`)

Toutes les lignes peuvent rester vides, Naota fonctionne quand même. Copiez `env.example` → `.env` et ajoutez ce dont vous avez besoin. La liste complète, avec une explication pour chaque variable, se trouve dans [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Signification | Valeur par défaut |
|---|---|---|
| `NAOTA_HOST` | Adresse d'écoute. `127.0.0.1` = cette machine seulement, `0.0.0.0` = public | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` pour forcer la connexion ou la désactiver (par défaut : activée en accès public) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Crée l'administrateur au moment du déploiement | - |
| `NAOTA_ALLOWED_HOSTS` | Noms d'hôte supplémentaires dans la liste autorisée (protection CSRF et DNS rebinding) | localhost + votre domaine |
| `NAOTA_STATE_DIR` | Emplacement des paramètres, des sessions et de la clé de chiffrement | `server/` (Docker : `/data/state`) |
| `BRAINS_DIR` | Dossier parent qui contient tous les cerveaux | `brains/` (Docker : `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` désactive vos propres plugins (ils exécutent du vrai Python dans le serveur) | *(activé)* |
| `TTS_VOICE` / `TTS_RATE` | Voix et vitesse d'Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Sécurité

- **La connexion est obligatoire** sur un serveur public avant toute utilisation, car le cerveau dispose de tous les droits sur la machine.
- **2FA (TOTP)**, limitation des tentatives de connexion, mots de passe d'au moins 8 caractères, cookies `Secure` en HTTPS, sessions qui expirent au bout de 30 jours.
- **Protection CSRF et DNS rebinding** : toute requête d'écriture venant d'une origine inconnue est refusée.
- **Les secrets sont chiffrés** dans `settings.json` (clés d'API, jetons OAuth, jetons de bot) avec une clé propre à chaque machine.
- **Vos propres plugins se chargent par défaut, mais chacun reste désactivé tant que vous ne l'activez pas** dans l'application ; mettez `NAOTA_ENABLE_USER_PLUGINS=false` pour tous les couper.
- **Les autorisations des connexions sont appliquées** par le hub, pas par le modèle : un compte en lecture seule ne peut pas servir à envoyer, payer ou publier.

Vous avez trouvé une faille ? Suivez [SECURITY.md](../../../SECURITY.md) plutôt que d'ouvrir une issue publique.

---

## 🔄 Mise à jour

Dans l'application : **Paramètres → Mises à jour → Mettre à jour maintenant**, avec une barre de progression et un bouton de retour en arrière si la nouvelle version pose problème. Sur un VPS : `cd naota && ./update.sh` (récupère la nouvelle image et redémarre ; vos données dans les volumes sont conservées).

---

## 🩺 Dépannage

| Symptôme | Que faire |
|---|---|
| La page Modèles indique qu'une CLI n'est pas installée alors qu'elle l'est | **Redémarrez Naota** : le processus en cours garde le PATH qu'il avait au démarrage. |
| Le port 7777 est occupé et la nouvelle version ne démarre pas | Arrêtez d'abord l'ancien processus (`stop-naota.bat`, ou tuez le PID), puis relancez. |
| Hostinger n'arrive pas à récupérer l'image | Passez le paquet GHCR en **Public** et attendez la fin du build de la GitHub Action. |
| Un cerveau indique qu'il n'est pas connecté | **Modèles** → la carte de ce fournisseur → se connecter. |

Plus d'informations dans [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

---

## 📂 Structure du dépôt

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

## 🌍 Langues

| Quoi | Langues disponibles aujourd'hui |
|---|---|
| **Réponses de Naota** | Toutes les langues : Naota répond dans celle que vous utilisez, ou dans celle que vous fixez dans Paramètres |
| **Tableau de bord et messages du serveur** | 🇬🇧 English · 🇻🇳 Tiếng Việt, par appareil : chaque navigateur a sa propre langue tant que vous n'en choisissez pas une |
| **Boutique de connexions, plugins, fichiers de départ d'un nouveau cerveau** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README et démarrage rapide** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Documentation complète** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Ajouter une langue est une affaire de données, pas de code : une entrée dans `server/lang_registry.py` plus un fichier `dashboard/i18n/<code>.json`, et éventuellement `system/mcp-catalog.<code>.json`. Tout ce qui n'est pas encore traduit s'affiche en anglais. Consultez [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) si vous souhaitez donner un coup de main.

---

## 🤝 Contribuer

Signalements de bugs, idées, traductions et pull requests sont tous les bienvenus, en anglais ou en vietnamien.

| Par où commencer | Ce que vous y trouvez |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | La mise en place, l'exécution des tests (`python tests/run.py`), les conventions de code |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Comment les pièces s'assemblent, et une carte des modules du serveur |
| [Modèles d'issues](https://github.com/vuongtex/naota/issues/new/choose) | Signalement de bug, demande de fonctionnalité, proposition de traduction |

Merci de respecter le [Code de conduite](../../../CODE_OF_CONDUCT.md) et de signaler les problèmes de sécurité en privé, comme indiqué dans [SECURITY.md](../../../SECURITY.md).

Si Naota vous est utile, une ⭐ sur le dépôt aide d'autres personnes à le découvrir.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Remerciements

- **Cerveaux :** [Claude Code](https://claude.com/claude-code) et le [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), ainsi que les API d'[OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) et [Ollama](https://ollama.com).
- **Standard d'outils :** [Model Context Protocol](https://modelcontextprotocol.io). Toute la boutique de connexions de Naota repose sur lui.
- Les méthodes du Second Brain et du Bullet Journal numérique.

## 📄 Licence

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Tous droits réservés. Les membres de la communauté NAOTA peuvent télécharger, installer et utiliser NAOTA gratuitement. Voir [LICENSE](../../../LICENSE).


<div align="center">
<br>
Fait avec ☕ au Vietnam par <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
