<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo NAOTA">

# NAOTA

### Une IA qui travaille pour vous, sur votre propre machine. Vous choisissez le cerveau. Vos notes et votre mémoire restent à vous.

Créé par **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)

<!-- flags:start -->
<p align="center">
<strong>🌐 Disponible en 12 langues</strong><br><br>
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
<img src="../../assets/flags/fr.svg" alt="Français" title="Français" width="30">
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · 🇫🇷 **Français** · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Aider à traduire](../../../CONTRIBUTING.md#translations)

</div>

> Cette page est une traduction. L'original en anglais est [README.en.md](../../../README.en.md).

## L'installer

Choisissez la ligne de votre machine et collez-la dans un terminal. Cette seule ligne fait tout le travail.

| Votre machine | Collez ceci |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux ou macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Vous préférez ne rien taper ? Ouvrez Claude Code ou Codex, donnez-lui le lien de ce dépôt et dites *« installe NAOTA pour moi »*. Il lance la même ligne.

Une fois terminé, ouvrez **http://localhost:7777**. L'installateur ajoute Python, un fichier `.env` et quatre cerveaux qui tournent sur des abonnements que vous payez peut-être déjà : `claude`, `codex`, `agy` et `grok`. Vous vous connectez à chacun sur la page **Models**. Plus aucune commande.

Vous voulez plutôt une icône d'application classique ? Les installateurs de bureau pour Windows et macOS sont décrits dans [QUICKSTART.md](QUICKSTART.md).

> **Bon à savoir :** vous avez ajouté un nouveau CLI alors que NAOTA tournait déjà ? **Redémarrez NAOTA.** Un programme en cours ne connaît que le PATH de son démarrage. Il ne verra donc pas le nouveau CLI avant de redémarrer.

![Un terminal joue l'installation en une ligne : Python, quatre cerveaux sur abonnement et un .env s'installent, puis NAOTA annonce qu'il tourne sur http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## Ce qu'est NAOTA

NAOTA n'est pas une simple fenêtre de chat. C'est une IA qui fait le travail. Elle lit et écrit des fichiers. Elle appelle vos services connectés. Elle lance des skills. Elle prend des tâches qui tournent en arrière-plan, et elle sait planifier des choses.

Tout se pilote depuis un seul tableau de bord. Vous pouvez écrire ou parler. Derrière, il y a un **Second Brain** : un dossier de notes, de mémoire et de pages wiki qui grandit à chaque utilisation.

Trois idées guident tout le reste :

- **Vous choisissez le cerveau, et vous pouvez en changer quand vous voulez.** Utilisez un abonnement Claude, ChatGPT, Grok ou Google que vous avez déjà, ou simplement une clé API.
- **Les capacités appartiennent à NAOTA, pas au modèle.** Chaque cerveau reçoit les mêmes outils. Changer ne vous coûte rien.
- **Seulement des chiffres réels.** Connectez votre logiciel de vente, vos pubs, votre agenda ou vos e-mails, et NAOTA s'appuie sur eux. Si une source n'est pas connectée, il le dit au lieu de deviner.

![Un message de chat entre dans NAOTA, qui choisit la façon la plus légère de le traiter : une simple réponse, une tâche en file, un nouvel agent, un workflow, un rappel ou une boucle](../../assets/diagrams/chat-to-action.svg)

## Votre travail reste à vous

La plupart des applis d'IA gardent ce que vous construisez chez elles. Vos discussions, ce qu'elles savent de vous, vos instructions et vos automatisations vivent sur leurs serveurs. Quand un meilleur modèle sort ailleurs, vous repartez de zéro. Quand les prix montent ou qu'un modèle disparaît, vous n'avez nulle part où aller.

NAOTA renverse la situation. Vous louez le modèle. Le cerveau vous appartient. Tout ce que vous construisez est un fichier sur votre propre disque :

| Ce que vous accumulez | Où c'est rangé | Type de fichier |
|---|---|---|
| Historique des discussions | `conversations.db` sur votre machine ou votre VPS, partagé par tous les cerveaux | SQLite avec recherche plein texte |
| Mémoire sur vous | `memory/` dans votre cerveau : `MEMORY.md` plus un fichier par fait | Markdown |
| Connaissances | les dossiers Wiki et Sources de votre cerveau | Markdown lisible par Obsidian |
| Skills | `skills/<name>/SKILL.md` | Markdown |
| Agents et workflows | `agents/*.md` et `workflows/*.md` | Markdown avec front matter |
| Boucles et rappels | `Naota/loops/*.md` et `Naota/reminders.json` | Markdown et JSON |

Ce que cela vous apporte :

- **Un nouveau modèle sort ? Changez sur la page Models et continuez.** Le nouveau cerveau lit la même mémoire et lance les mêmes skills, agents et workflows.
- **Mélangez les cerveaux.** Un modèle puissant pour le chat, un moins cher pour les tâches de fond, un modèle Ollama local pour les notes privées. Tous travaillent sur le même cerveau.
- **Lisible sans NAOTA.** C'est du markdown tout simple. Si NAOTA disparaissait demain, vos notes seraient toujours là.
- **Chaque changement peut être annulé.** Chaque passe d'apprentissage est un commit git. Le cerveau entier peut se synchroniser avec votre dépôt GitHub privé, pour le partager entre votre portable et votre VPS.
- **Pas de cloud NAOTA au milieu.** Une requête part seulement vers le fournisseur de modèle que vous avez choisi. Avec un modèle Ollama local, rien ne quitte votre machine.

## Les cerveaux que vous pouvez brancher

NAOTA fonctionne aujourd'hui avec **15 fournisseurs**. Vous choisissez sur la page **Models**.

![Le cœur de NAOTA au centre avec ses outils autour : MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Les cerveaux se branchent l'un après l'autre et chaque outil reste allumé](../../assets/diagrams/swappable-brain.svg)

**Avec un abonnement que vous payez déjà** (pas de clé API à acheter) :

- **Claude Code** : votre abonnement Claude, ou une clé API Anthropic si vous préférez.
- **ChatGPT via Codex** : votre abonnement ChatGPT.
- **Grok Build** : votre abonnement SuperGrok ou X Premium+.
- **Antigravity CLI** : votre abonnement Google, avec la même liste de modèles que l'IDE Antigravity, modèles Claude compris.

**Avec une clé API :** OpenRouter (des centaines de modèles derrière une seule clé), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek et Ollama Cloud.

**Autres possibilités :** Ollama sur votre propre machine (gratuit), tout point d'accès au format OpenAI ou Anthropic, et Muse de Meta via Muse Gateway (une voie non officielle qui utilise un cookie collé).

Chaque cerveau peut utiliser vos connexions, lire et écrire dans votre cerveau, lancer des skills, mettre des tâches en file et créer des agents, des workflows, des boucles et des rappels. Les cerveaux API ont un vrai terminal et la recherche web grâce aux outils de NAOTA. Les cerveaux CLI ajoutent leur terminal natif, leurs outils web et des sous-agents en parallèle, et ils peuvent reprendre une session précédente.

> ⚠️ **Avant de laisser un abonnement tourner toute la journée.** Anthropic vend Claude Pro et Max pour un usage personnel normal. Un travail de fond sans arrêt (boucles, rappels, files de tâches, chatbots), l'usage sur un VPS ou plusieurs personnes sur un même compte vont au-delà. Le compte pourrait être bloqué, même si aucun utilisateur de NAOTA ne l'a signalé à ce jour. Si cela vous arrive, prévenez-nous via les [Issues](https://github.com/vuongtex/naota/issues/new/choose). NAOTA ne lit pas votre jeton de connexion ; il lance le vrai programme `claude`. Cela ne rend pas pour autant un usage 24 h/24 autorisé. Pour être tranquille, passez Claude Code sur une **clé API** dans la page Models, ou envoyez le travail de fond vers un autre fournisseur. La même prudence vaut pour l'abonnement xAI. Voir `server/claude_auth.py`.

## Ce qu'il sait faire

![Un graphe de connaissances se remplit : notes et liens apparaissent un par un pendant que le Second Brain passe de quelques notes à plus d'un millier](../../assets/diagrams/second-brain-grows.svg)

**Lui parler**

- Parlez, il répond à voix haute, sans les mains. Edge TTS est gratuit et activé par défaut ; les voix OpenAI et ElevenLabs marchent aussi.
- Les discussions sont enregistrées, peuvent être rouvertes et se cherchent mot par mot. Les longues discussions sont résumées au lieu d'être coupées.
- Joignez le même NAOTA depuis le tableau de bord web, Telegram, Slack, WhatsApp, Zalo ou un terminal ([configurer Slack et WhatsApp](../../en/29-slack-whatsapp.md)).
- Il répond dans la langue où vous écrivez. Les écrans existent en anglais et en vietnamien.

**Se souvenir**

- Votre cerveau est un dossier markdown avec une mémoire à long terme, un Wiki et des Sources brutes. Obsidian peut l'ouvrir.
- Un graphe de connaissances montre comment vos notes se relient par `[[wikilink]]`. Il marche hors ligne.
- Après chaque discussion, NAOTA note ce qui mérite d'être gardé : souvenirs, pages wiki, skills. Chaque passe est un commit git, un clic suffit pour l'annuler.
- Sauvegardez chaque cerveau sur un dépôt GitHub privé, dans les deux sens.

**Travailler pendant votre absence**

- **Tasks** : décrivez un objectif avec des mots simples. L'IA le rédige, choisit qui s'en charge, le lance en arrière-plan et ne vous sollicite qu'en cas de souci.
- **Boucles et rappels** : des tâches sur minuterie, à heure fixe ou selon un planning cron. Chacune vérifie son propre résultat.
- **Agents et workflows** : des assistants avec leur propre mémoire, enchaînés en étapes qui se vérifient entre elles.
- **Chatbots** : placez un agent face à vos clients sur Telegram, Slack, WhatsApp, Lark ou Zalo. Leurs messages arrivent dans une seule boîte, et vous pouvez reprendre la main à tout moment.

**Connecter vos outils**

- Un magasin de connexions. Un service peut avoir plusieurs comptes, chacun avec son niveau de droits, et NAOTA bloque tout ce qui dépasse ce niveau.
- Ajoutez un savoir-faire sous forme de skill, ou un vrai outil Python sous forme de plugin. Chaque cerveau peut utiliser les deux.
- Créez des images avec l'abonnement ChatGPT sur lequel vous êtes connecté.
- Suivez les tokens et le coût par jour et par fournisseur, vos propres discussions étant séparées du travail de fond.

![Un tableau de tâches la nuit : les cartes passent seules de Queued à Running, Review puis Done, et un rapport arrive sur Telegram au matin](../../assets/diagrams/background-work.svg)

**Comment les pièces s'assemblent**

```mermaid
flowchart TB
    In["Vous : tableau de bord, voix, Telegram, Zalo, CLI"] --> Core["Serveur NAOTA (FastAPI)"]
    Jobs["Tâches, boucles, rappels"] --> Core
    Core --> Pick{"Quel cerveau ?"}
    Pick --> Plans["CLI sur abonnement : Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Cerveaux API : OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub : une boîte à outils pour tous les cerveaux"]
    Keys --> Hub
    Hub --> Brain[("Second Brain : mémoire, wiki, sources")]
    Hub --> Apps["Vos services : ventes, pubs, agenda, e-mail"]
```

Le serveur se trouve dans `server/`. Le tableau de bord est en HTML, CSS et JavaScript simples dans `dashboard/`, sans étape de build, donc il reste léger sur un petit VPS. Les textes des écrans sont dans `dashboard/i18n/`. Chaque cerveau est un dossier dans `brains/<brain name>/`.

## Autres façons d'installer

> 🔒 Le cerveau IA a **tous les droits** sur la machine où il tourne. Donc dès que NAOTA est joignable depuis Internet (Docker, VPS, Hostinger), il **demande toujours une connexion**. Le premier écran vous invite à créer un compte ou à vous connecter.

### Hostinger Docker Manager : votre domaine et HTTPS en un clic

> 🛒 **Pas encore de VPS ?** [Prenez un VPS Hostinger ici](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Il inclut Docker Manager, NAOTA s'installe donc en un clic.

Sur le VPS, ouvrez **Docker Manager → Compose → URL**, collez ce lien et appuyez sur **Deploy** :

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

La case **Environment** demande trois champs : `DOMAIN_NAME`, `NAOTA_ADMIN_USER` et `NAOTA_ADMIN_PASSWORD`. Ajoutez `NAOTA_AUTO_UPDATE=true` si vous voulez que NAOTA se mette à jour chaque jour.

`DOMAIN_NAME` permet au Traefik de Hostinger de vous fournir HTTPS :

- **Adresse gratuite :** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Le nom d'hôte se trouve dans hPanel → VPS, par exemple `naota.srv1234567.hstgr.cloud`.
- **Votre propre domaine :** `DOMAIN_NAME=example.com`, puis faites pointer un enregistrement A vers l'IP du VPS.

Comptez une à trois minutes pour le certificat, puis ouvrez `https://<DOMAIN_NAME>`. Un VPS Ubuntu nu, sans Traefik, peut utiliser le même lien : le `naota-gateway` fourni (Caddy) obtient lui-même le certificat si les ports 80 et 443 sont libres.

À faire une seule fois :

1. **Rendre l'image publique :** GitHub → dépôt → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Créer l'admin :** remplissez `NAOTA_ADMIN_USER` et `NAOTA_ADMIN_PASSWORD`, ou ouvrez l'appli juste après le déploiement et créez-en un. Tant qu'il n'y a pas d'admin, la première personne qui ouvre le lien peut le créer. Activez ensuite la 2FA ([Sécurité et comptes](../../en/14-security-and-accounts.md)).
3. **Brancher un cerveau :** ouvrez la page **Models** et connectez-vous.

Plus d'aide : [DEPLOY.en.md](../../../DEPLOY.en.md).

### Docker sur n'importe quel VPS, rien à cloner

> 🛒 **Besoin d'un VPS ?** Un [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) convient aussi ici.

```bash
# Docker requis. Pas encore Docker ?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # facultatif : se connecter à Claude une fois
docker compose up -d                                          # récupérer l'image et démarrer
```

Ouvrez `http://<vps-ip>:7777` et définissez tout de suite le nom et le mot de passe admin (8 caractères ou plus). Vous pouvez aussi régler `NAOTA_ADMIN_USER` et `NAOTA_ADMIN_PASSWORD` à l'avance. Activez ensuite la 2FA.

Pas de domaine mais besoin d'y accéder de l'extérieur ? Lancez `docker compose --profile tunnel up -d`, puis `docker compose logs tunnel | grep trycloudflare` affiche un lien HTTPS.

### Linux ou macOS sans Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Le script installe Python, Node et les cerveaux CLI, crée un venv, fait démarrer NAOTA avec la machine et affiche l'adresse à ouvrir.

🍎 **Sur Mac, ouvrez-le comme une appli :** double-cliquez sur `NAOTA.app` (ou `Start NAOTA.command`). `./install.sh` fait aussi démarrer NAOTA à l'ouverture de session et ouvre le tableau de bord. Pour arrêter cela : `./bin/naota-autostart.sh uninstall`. Plus de détails dans [bin/README.md](../../../bin/README.md).

### Windows, sur votre PC

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` fait tout d'un coup : Python, le venv et les bibliothèques, les quatre cerveaux sur abonnement (`claude`, `codex`, `agy`, `grok`), le fichier `.env`, la libération du port 7777 et le démarrage du serveur. À la fin, il affiche un tableau des cerveaux prêts. Si votre PC n'a pas `winget`, installez vous-même Python 3.12 (cochez "Add python.exe to PATH") et Node.js LTS, puis relancez.

```
Démarrer avec une fenêtre et le journal en direct :  setup.bat
Démarrer en silence ensuite :                        start-naota.vbs   (journal dans server\naota.log)
Arrêter :                                            stop-naota.bat
Tableau de bord :                                    http://localhost:7777
```

🪟 **Ouvrez-le comme une appli :** après le premier lancement, double-cliquez sur **`NAOTA.bat`**. Le serveur démarre en arrière-plan et le tableau de bord s'ouvre dans **sa propre fenêtre** avec son bouton dans la barre des tâches. L'installateur fait aussi démarrer NAOTA à l'ouverture de session. Pour arrêter cela, lancez `naota-autostart.bat uninstall` ou utilisez le bouton dans Settings.

### Plusieurs NAOTA sur le même VPS

Chaque copie garde ses propres cerveaux, réglages et comptes. Seules trois valeurs changent d'une copie à l'autre : `NAOTA_NAME`, `NAOTA_HOST_PORT` et `DOMAIN_NAME`.

- **Hostinger :** déployez à nouveau `docker-compose.hostinger.yml` comme nouvelle stack et remplissez ces trois champs.
- **Votre propre VPS :** lancez une fois le proxy partagé `docker-compose.proxy.yml` pour toute la machine. Donnez ensuite à chaque copie son dossier avec `docker-compose.multi.yml`. Le proxy trouve les nouvelles copies et obtient leur SSL tout seul.
- **Sans Docker :** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Le guide complet est dans [DEPLOY.en.md](../../../DEPLOY.en.md).

## Premiers pas après l'installation

À la première ouverture, un court assistant vous guide en quatre étapes, dans la langue de votre navigateur :

1. **Compte admin.** Obligatoire sur un serveur public, pour tenir les inconnus à l'écart.
2. **Choisir un cerveau.** Connectez-vous une fois avec un abonnement, ou collez une clé API. La carte Claude Code a un interrupteur **Powered by** (tourne avec) : votre abonnement connecté, ou une clé API Anthropic.
3. **Choisir un modèle.** Vous pourrez changer de fournisseur plus tard en gardant toutes les fonctions.
4. **Ajouter des connexions** si vous voulez. Ouvrez **Connections**, choisissez un service, puis collez une clé ou scannez un QR code. Dès lors, NAOTA donne des chiffres réels tirés de ce service.

## S'y retrouver

Les pages sont réparties en **6 groupes** sur le côté gauche de l'écran. Les moins utilisées (Command line, Plugins, Integrations, Saved logins, Shared links) attendent sous **Advanced** dans le menu du compte, en bas. Chaque page a son guide dans [docs/en/](../../en/README.md).

| Groupe | Pages | En savoir plus |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [Chat et voix](../../en/02-chat-and-voice.md) · [Graphe de connaissances](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [Fichiers](../../en/05-file-manager.md) · [Auto-apprentissage](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [Agents et workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [Conversations clients](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) · [Navigateur](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [Tâches](../../en/21-kanban-work.md) · [Tâches récurrentes et rappels](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [Connexions et données métier](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) · [Coffre de connexions](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [Modèles et moteurs](../../en/10-models-and-engines.md) · [Bien démarrer](../../en/01-getting-started.md) · [Sécurité et comptes](../../en/14-security-and-accounts.md) · [Consommation et coût](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

À voir aussi : [Second Brain : mémoire, Wiki et INGEST](../../en/13-second-brain.md) · [Sauvegarde GitHub](../../en/18-github-backup.md) · [Tâches et Dataview dans les notes](../../en/19-tasks-and-dataview.md) · [Votre marque et votre domaine](../../en/15-branding-and-domains.md) · [Dépannage](../../en/17-troubleshooting.md)

À essayer dès le premier jour :

- **Demander des chiffres :** *« Comment vont les ventes aujourd'hui par rapport à hier ? »* NAOTA interroge la bonne connexion et répond avec des chiffres réels et une ou deux suggestions.
- **Lui donner un fichier :** déposez un document ou une note. NAOTA le résume, en tire les points clés, les ajoute au Wiki et propose la suite.
- **Confier un travail :** dans **Tasks**, appuyez sur **Give Naota a task** (confier une tâche à NAOTA) et écrivez par exemple *« résume les ventes de la semaine, trouve le stock qui part lentement, rédige trois posts pour l'écouler »*. Il planifie, exécute et vous fait un compte rendu.
- **Créer un rappel :** *« chaque jour de semaine à 8 h 30, rappelle-moi de vérifier le budget pub »*. Dites-le dans le chat ; vous le retrouverez dans la liste des tâches récurrentes de la page Tasks.
- **Utiliser votre voix :** appuyez sur le micro, ou activez le mode mains libres, et parlez.

## Réglages dans .env

NAOTA fonctionne même si toutes les lignes sont vides. Copiez `env.example` vers `.env` et ajoutez seulement ce dont vous avez besoin. Chaque variable est expliquée dans [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variable | Rôle | Par défaut |
|---|---|---|
| `NAOTA_HOST` | Adresse d'écoute. `127.0.0.1` = cette machine seulement, `0.0.0.0` = ouvert au réseau | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` ou `0` pour forcer la connexion ou la couper (par défaut, active quand le serveur est public) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Créer l'admin au déploiement | - |
| `NAOTA_ALLOWED_HOSTS` | Noms d'hôte supplémentaires acceptés (protège contre CSRF et le DNS rebinding) | localhost + votre domaine |
| `NAOTA_STATE_DIR` | Où sont gardés les réglages, les sessions et la clé de chiffrement | `server/` (Docker : `/data/state`) |
| `BRAINS_DIR` | Le dossier qui contient tous les cerveaux | `brains/` (Docker : `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` coupe les plugins ajoutés par vous (ils exécutent du vrai Python dans le serveur) | *(actif)* |
| `TTS_VOICE` / `TTS_RATE` | La voix Edge TTS utilisée, et sa vitesse | `en-US-EmmaMultilingualNeural` / `+5%` |

## Rester en sécurité

- Sur un serveur public, rien ne marche avant la connexion, car le cerveau a tous les droits sur la machine.
- 2FA avec une appli d'authentification, limite des tentatives ratées, mots de passe de 8 caractères ou plus, cookies `Secure` sous HTTPS et sessions qui expirent après 30 jours.
- Les requêtes d'écriture venant d'une origine inconnue sont refusées (protection CSRF et DNS rebinding).
- Les clés API, jetons OAuth et jetons de bots dans `settings.json` sont chiffrés avec une clé propre à la machine.
- Les plugins que vous ajoutez sont chargés par défaut, mais chacun reste éteint tant que vous ne l'activez pas dans l'appli. `NAOTA_ENABLE_USER_PLUGINS=false` les coupe tous.
- Les niveaux de droits des connexions sont imposés par NAOTA lui-même, pas laissés au modèle. Un compte en lecture seule ne peut ni envoyer, ni payer, ni publier.

Vous avez trouvé une faille ? Suivez [SECURITY.md](../../../SECURITY.md) plutôt que d'ouvrir une issue publique.

## Mises à jour

Dans l'appli, appuyez sur le numéro de version en bas du côté gauche pour ouvrir **Releases**, puis sur **Update right away**. Une barre de progression s'affiche, et vous pouvez revenir en arrière si la nouvelle version pose problème. Sur un VPS : `cd naota && ./update.sh` récupère la nouvelle image et redémarre. Vos données dans les volumes restent en place.

## Quand quelque chose coince

| Ce que vous voyez | Que faire |
|---|---|
| La page Models dit qu'un CLI manque, alors que vous l'avez installé | **Redémarrez NAOTA.** Le programme en cours a encore son ancien PATH. |
| Le port 7777 est pris et la nouvelle version ne démarre pas | Arrêtez d'abord l'ancienne (`stop-naota.bat`, ou terminez son processus), puis relancez. |
| Hostinger n'arrive pas à récupérer l'image | Passez le paquet GHCR en **Public** et attendez la fin du build GitHub. |
| Un cerveau dit qu'il n'est pas connecté | Allez dans **Models**, ouvrez la carte de ce fournisseur et connectez-vous. |

D'autres solutions dans [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## Contenu de ce dépôt

```
naota/
├── server/          # Le backend : cerveaux, connexions, tâches de fond, canaux, mémoire
├── dashboard/       # Les écrans (JavaScript simple, sans build)
│   └── i18n/        # Textes des écrans, un fichier JSON par langue
├── brains/          # Tous les Second Brains (le premier est brains/Brain Default)
├── system/          # Livré avec l'appli : plugins intégrés, skills système, liste des connexions
├── docs/            # Guides : anglais dans docs/en/, traductions dans docs/i18n/
├── tests/           # Tests Python et JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # scripts d'installation et de mise à jour
├── Dockerfile, docker-compose*.yml      # la configuration des conteneurs
└── CLAUDE.md        # Le prompt système sur lequel tourne NAOTA
```

## Langues

| Partie | Langues |
|---|---|
| **Réponses de NAOTA** | N'importe quelle langue. Il répond dans la langue où vous écrivez, ou celle choisie dans Preferences |
| **Écrans et messages du serveur** | 🇬🇧 English · 🇻🇳 Tiếng Việt, choisi par appareil tant que vous n'en fixez pas une |
| **Liste des connexions, plugins, fichiers de départ d'un nouveau cerveau** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Cette page et le démarrage rapide** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Guides complets** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Une nouvelle langue demande des données, pas du code : une entrée dans `server/lang_registry.py` et un `dashboard/i18n/<code>.json`, plus `system/mcp-catalog.<code>.json` si vous le souhaitez. Ce qui n'est pas encore traduit s'affiche en anglais. Envie d'aider ? Voir [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Donner un coup de main

Rapports de bugs, idées, traductions et pull requests sont les bienvenus, en anglais ou en vietnamien.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md) : préparer une copie de dev, lancer les tests (`python tests/run.py`), suivre le style de code.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md) : comment les parties se relient, avec une carte des modules du serveur.
- [Formulaires d'issue](https://github.com/vuongtex/naota/issues/new/choose) : signaler un bug, demander une fonction, proposer une traduction.

Merci de respecter le [Code de conduite](../../../CODE_OF_CONDUCT.md) et de signaler les problèmes de sécurité en privé comme l'explique [SECURITY.md](../../../SECURITY.md).

Si NAOTA vous aide, une ⭐ sur le dépôt aide d'autres personnes à le trouver.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Licence

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Tous droits réservés. Les membres de la communauté NAOTA peuvent télécharger, installer et utiliser NAOTA gratuitement. Voir [LICENSE](../../../LICENSE).

NAOTA dialogue avec des cerveaux et des outils créés par d'autres : [Claude Code](https://claude.com/claude-code) et le [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) d'Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) d'OpenAI, [Grok Build](https://x.ai) de xAI, [Antigravity](https://antigravity.google) de Google, et les API d'[OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) et [Ollama](https://ollama.com). Toutes les connexions reposent sur le [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Fait avec ☕ au Vietnam par <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
