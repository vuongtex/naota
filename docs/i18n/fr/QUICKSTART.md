<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - Démarrage rapide

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · **Français** · [Bahasa Indonesia](../id/QUICKSTART.md)*

> Ce guide de démarrage rapide a été traduit automatiquement depuis la version anglaise.

Cette page vous mène de zéro à un NAOTA opérationnel en quelques minutes. Chaque fonctionnalité a son propre guide dans [docs/en/](../../../docs/en/README.md).

## Ordinateur personnel (Windows, macOS) - télécharger l'installeur

Sur un ordinateur que vous utilisez tous les jours, NAOTA s'installe comme une application ordinaire. Vous lancez un seul fichier, et ensuite une icône NAOTA suffit pour l'ouvrir. L'installeur regarde ce que la machine possède déjà (Git, Python, Node, les cerveaux IA) et n'ajoute que ce qui manque.

- **Windows 10/11 :** téléchargez [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), double-cliquez dessus et appuyez sur Suivant jusqu'au bout. Chaque étape de l'installation s'affiche dans la fenêtre d'installation, sans fenêtre noire supplémentaire, et l'ensemble prend quelques minutes. À la fin, une icône NAOTA vous attend sur le Bureau et dans le menu Démarrer.
- **macOS 11 ou plus récent :** ouvrez **Terminal** (depuis le Launchpad, tapez Terminal), collez la ligne ci-dessous et appuyez sur Entrée. macOS n'affiche aucun avertissement pour une application installée de cette façon :
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  Le script télécharge NAOTA, place **NAOTA** dans **Applications** et termine l'installation dans cette même fenêtre Terminal. Il peut vous demander une fois un compte administrateur NAOTA et le mot de passe de votre Mac. Lancez ensuite NAOTA depuis le Launchpad.

  Vous pouvez aussi passer par un fichier : téléchargez [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), ouvrez-le, faites glisser **NAOTA** dans **Applications** et lancez-le depuis le Launchpad. L'application n'a pas encore de signature Apple Developer ID, donc macOS refuse le premier lancement ; consultez les indications "bloqué" plus bas pour l'autoriser.

L'icône ouvre NAOTA dans une fenêtre dédiée, sans barre d'adresse. NAOTA démarre aussi tout seul en même temps que l'ordinateur, et le bouton **Mettre à jour** de l'application fonctionne comme sur toute autre installation. Vos données sont conservées dans le dossier `Naota` de votre dossier utilisateur, et désinstaller l'application laisse ce dossier en place.

**Windows : la méthode sans écran d'avertissement (recommandée).** L'installeur Windows n'a pas encore de signature de code, si bien qu'un navigateur le bloque la première fois que vous le téléchargez. Une commande d'une ligne récupère le même installeur, logo NAOTA compris, sans ce blocage. Appuyez sur Démarrer, tapez `PowerShell`, ouvrez-le, collez cette ligne et appuyez sur Entrée :
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Si le téléchargement par le navigateur a été bloqué :
- Edge ou Chrome indique que "Naota-Setup.exe n'est pas couramment téléchargé" et ne garde rien : dans la liste des téléchargements, survolez cette ligne, cliquez sur les trois points, choisissez **Conserver**, puis **Afficher plus** et **Conserver quand même**.
- Windows affiche "Windows a protégé votre ordinateur" : cliquez sur **Informations complémentaires**, puis **Exécuter quand même**.
- L'antivirus supprime le fichier, ou Windows le bloque sans proposer **Exécuter quand même** (Smart App Control est activé) : laissez tomber le .exe. Installez [Git](https://git-scm.com/download/win), ouvrez PowerShell, collez cette ligne et appuyez sur Entrée. Une fois terminé, NAOTA est accessible sur http://localhost:7777 et démarre avec l'ordinateur :
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS refuse d'ouvrir l'application : ouvrez **Réglages Système → Confidentialité et sécurité**, faites défiler jusqu'en bas, cliquez sur **Ouvrir quand même**, puis relancez NAOTA.

## Option 1 - Un VPS Hostinger avec Docker Manager (en un clic)

> 🛒 **Pas encore de VPS ?** [Un VPS Hostinger est disponible ici](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Il est livré avec Docker Manager, qui installe NAOTA en un clic. Quand le VPS est prêt, suivez les étapes ci-dessous.

1. Dans hPanel, allez dans VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Collez cette adresse :
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Facultatif, pour un domaine en HTTPS) mettez ceci dans le champ **Environment** :
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (Le nom d'hôte figure dans hPanel → VPS, par exemple `naota.srv1234567.hstgr.cloud`.)
4. Appuyez sur **Deploy** et patientez 1 à 3 minutes. Le bouton **Open** (ou `https://<DOMAIN_NAME>`) ouvre ensuite l'application.
5. Le premier écran vous demande de créer un compte administrateur. Ensuite, connectez Claude Code une fois depuis le terminal du conteneur : `claude auth login --claudeai`.

Sur un VPS sous **Ubuntu 26**, ou sur un système de base sans le Traefik d'Hostinger, collez la même adresse et laissez `DOMAIN_NAME` vide si vous le souhaitez. **Open** vous envoie alors vers `https://naota.srvXXXX.hstgr.cloud` ou `https://srvXXXX.hstgr.cloud`, et **Préférences → Domaine** vous indique quand cette adresse est en ligne. Le conteneur `naota-gateway` de la stack obtient un certificat HTTPS pour `DOMAIN_NAME` tant que les ports 80 et 443 sont libres : ouvrez-les donc tous les deux dans le pare-feu.

Mise à jour : appuyez sur **⬆ Mettre à jour maintenant** dans la page Versions de l'application, ou sur **Redeploy** dans Docker Manager (l'image est `:latest` avec `pull_policy: always`). Dans les deux cas, les données du cerveau restent dans leur volume.

## Option 2 - Docker sur n'importe quel ordinateur ou VPS

> 🛒 **Vous cherchez un VPS ?** Cette option fonctionne aussi sur un [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Ouvrez ensuite http://localhost:7777. Ajoutez `-f docker-compose.https.yml` à la commande pour passer en HTTPS via Caddy.

## Option 3 - Directement sous Windows, sans Docker

1. Installez Python 3.12 et Node 22.
2. Lancez une fois `setup.bat` dans le dossier du projet. Il crée le .venv, installe les dépendances ainsi que les deux moteurs CLI, Claude Code et Codex.
3. Lancez `start-naota.bat` pour démarrer NAOTA en arrière-plan, et `stop-naota.bat` pour l'arrêter.
4. Rendez-vous sur http://localhost:7777 dans un navigateur.

## Une fois démarré

- **Choisissez un moteur et un modèle** sur la page **Modèles** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Connectez vos données** (caisse, publicité, agenda, Zalo...) sur la page **Connexions**, pour que les comptes rendus reposent sur de vrais chiffres. Voir [docs/09](../../../docs/en/09-connections-and-business-data.md).
- **Sauvegardez le cerveau sur GitHub** depuis la page **Mémoire**, pour ne perdre aucune donnée. Voir [docs/18](../../../docs/en/18-github-backup.md).
- **Surveillez votre consommation de jetons** dans l'onglet **Consommation** des **Préférences**. Voir [docs/23](../../../docs/en/23-usage-and-cost.md).

## Tous les guides

[docs/en/README.md](../../../docs/en/README.md) recense un guide par fonctionnalité : chat et voix, graphe de connaissances, skills, agents, workflows, travaux récurrents, Kanban, auto-apprentissage, connexions, Telegram, Zalo, plugins, sécurité, sauvegarde et bien plus. Les guides en vietnamien se trouvent dans [docs/README.md](../../../docs/README.md).

## Problèmes fréquents

- **Le bouton Mettre à jour ne fait rien sur Hostinger.** Il s'appuie sur le conteneur `naota-watchtower`, fourni dans la stack. Si la stack affiche "Partially running", lisez le journal de ce conteneur. Si rien n'y fait, mettez à jour avec **Redeploy** dans Docker Manager.
- **ChatGPT/Codex répond "model not supported".** Choisissez un modèle Codex sur la page Modèles, par exemple `gpt-5.5`. `gpt-5-mini` et `gpt-4o` sont des modèles d'API, qu'un compte Codex ne peut pas faire tourner.
- Pour tout le reste : [docs/17 - Dépannage](../../../docs/en/17-troubleshooting.md).
