<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo do NAOTA">

# NAOTA

### Seu agente de IA hospedado por você mesmo, com um cérebro que se troca e um Second Brain que fica mais esperto a cada dia.

Ele roda no seu notebook ou numa VPS pequena. Você conversa com ele pela voz. Conecte Claude, ChatGPT, Grok, Gemini ou qualquer um dos 15 provedores. Ao trocar de modelo, todas as ferramentas continuam lá. E ele segue trabalhando nos bastidores enquanto você dorme.

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 Disponível em 12 idiomas</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português">
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · 🇧🇷 **Português** · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Ajude a traduzir](../../../CONTRIBUTING.md#translations)

[Começar já](#-começar-já) · [Por que usar o Naota](#-por-que-usar-o-naota) · [Cérebros](#-15-cérebros-uma-só-caixa-de-ferramentas) · [O que ele faz](#-o-que-ele-faz) · [Instalar](#-como-instalar) · [Guias](../../../docs/en/README.md)


</div>

> 🌍 Esta página é uma tradução do README em inglês. O Naota sempre responde na língua que você usar para escrever. Por enquanto, a interface só existe em inglês e vietnamita, e os guias completos estão em inglês ([docs/en](../../../docs/en/README.md)). Achou algo para melhorar na tradução? Veja como ajudar em [CONTRIBUTING](../../../CONTRIBUTING.md#translations).

---

## ⚡ Começar já

**O caminho mais simples: deixe a sua própria IA fazer a instalação.** Abra o Claude Code ou o Codex no seu computador, mande o link deste repositório e peça *"instale o NAOTA para mim"*. Ela só precisa rodar um comando:

| Computador | Um só comando instala tudo |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Em seguida, entre em **http://localhost:7777**. O instalador cuida do Python, dos quatro cérebros CLI que usam assinatura (`claude`, `codex`, `agy`, `grok`) e de um arquivo `.env`. No fim, ele liga o servidor. Para entrar em cada cérebro, use **a página Models do painel**. Não é preciso digitar mais nenhum comando.

> [!NOTE]
> Você instalou mais uma CLI **depois** de o Naota já estar ligado? Então **reinicie o Naota.** Um programa que já está rodando guarda o PATH do momento em que começou. Por isso ele não vê uma CLI que chegou depois.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animado: o instalador de uma linha prepara o Python, os quatro cérebros CLI por assinatura e um .env, e depois avisa que o Naota está rodando em http://localhost:7777">
</p>

---

## 🤔 Por que usar o Naota?

O NAOTA **não** é um chatbot. Ele é uma **IA agêntica que você mesmo hospeda**, no seu computador ou na sua VPS. Ele lê e grava arquivos, usa ferramentas pelo MCP, roda skills, coloca tarefas na fila de fundo e cria a própria agenda. Tudo isso fica atrás de um **painel que você comanda pela voz**, junto com um **Second Brain** (memória + wiki) que junta conhecimento com o tempo.

### A prisão que ninguém conta

Escolha um app de IA e use todo dia por um ano. Depois, olhe o que ficou guardado lá dentro:

- **Centenas de conversas**, com as decisões e o contexto que você montou no caminho.
- **Uma memória** sobre quem você é, como você trabalha e o que a sua empresa vende.
- **Instruções próprias, assistentes e projetos**: um saber que levou horas para acertar.
- **Automações e agentes** que só funcionam naquela plataforma.

Tudo isso está nos servidores da empresa, no formato dela. Um dia sai um modelo melhor em outro lugar. Dá para testar, mas o seu trabalho não vai junto. O app novo não sabe nada de você. Suas instruções não passam para lá. Seu histórico fica para trás. Quando existe exportação, ela costuma ser só um monte de conversas soltas, e não uma memória que outra ferramenta consiga usar.

Aí você fica. Não porque o modelo antigo ainda é o melhor, mas porque sair é recomeçar do zero. E se a empresa aumentar o preço, apertar os limites, aposentar um modelo ou bloquear a sua conta, você não tem para onde ir.

### O Naota vira esse jogo: alugue o modelo, seja dono do cérebro

No Naota, o modelo é uma peça que se troca. Tudo o que você constrói fica com você, em arquivos que você consegue abrir:

| O que você junta | Lugar onde fica guardado | Tipo de arquivo |
|---|---|---|
| **Conversas** | `conversations.db` no seu computador ou VPS, um só lugar, não importa qual cérebro respondeu | SQLite, com busca no texto todo |
| **Memória sobre você** | `memory/` no seu cérebro: `MEMORY.md` e um arquivo para cada fato | Markdown |
| **Conhecimento** | as pastas Wiki e Sources do seu cérebro | Markdown, funciona com o Obsidian |
| **Skills (habilidades)** | `skills/<name>/SKILL.md` | Markdown |
| **Agentes e workflows** | `agents/*.md`, `workflows/*.md` | Markdown com front matter |
| **Loops e lembretes** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Na prática, isso quer dizer:

- **Saiu um modelo novo? Troque na página Models e continue.** Ele lê a mesma memória, roda as mesmas skills, agentes e workflows, e usa as mesmas conexões pelo MCP Hub. Não há nada para migrar nem para refazer.
- **Use vários cérebros ao mesmo tempo.** Um modelo forte para conversar, um mais barato para o trabalho de fundo, um modelo local do Ollama para notas privadas. Todos mexem no mesmo cérebro.
- **Dá para ler sem o Naota.** O seu cérebro é uma pasta de arquivos markdown. Abra no Obsidian ou em qualquer editor. Se o Naota sumisse amanhã, o seu conhecimento continuaria ali, em texto simples.
- **Com histórico de versões e fácil de levar.** Cada rodada de aprendizado vira um commit no git, que você desfaz com um toque. O cérebro inteiro pode sincronizar com um repositório privado seu no GitHub, dividido entre o notebook e a VPS.
- **Seus dados ficam no seu equipamento.** Não existe uma nuvem do Naota no meio. Cada pedido vai só para o provedor de modelo que você escolheu. Com um modelo local do Ollama, nada sai do seu computador.

### O Naota lado a lado com um chatbot comum

| | Um chatbot comum | **NAOTA** |
|---|---|---|
| **Cérebro** | Preso a um modelo, uma chamada de API sem memória a cada mensagem | **Trocável**: 15 provedores, cada um com todas as ferramentas, MCP, skills e sessões, inclusive modelos que rodam na sua máquina pelo Ollama |
| **Memória** | Esquece tudo ao fim de cada sessão | **Um Second Brain vivo** que lembra de você e cresce a cada conversa |
| **Dados** | Inventados, ou nenhum | **Números reais** das conexões que você liga (vendas, anúncios, agenda, e-mail, mensagens) |
| **Trabalho** | Responde e fica parado | **Loops de fundo, lembretes e uma fila de tarefas tocada pela IA**, que te dão retorno |
| **Interface** | Uma caixa de chat | Painel + mapa de conhecimento + **voz sem usar as mãos** + Telegram, Slack, WhatsApp, Zalo + uma CLI |
| **Seu trabalho** | Fica nos servidores da empresa, no formato dela | **Arquivos simples no seu computador**: histórico, memória, skills, agentes e workflows passam para qualquer modelo novo |
| **Onde roda** | Na nuvem de outra pessoa | **Hospedado por você**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) em um clique, Docker ou qualquer VPS |

> 💡 **A ideia central: a capacidade mora no Naota, não no modelo.** Todo cérebro recebe a mesma caixa de ferramentas, por um único ponto de conexão compartilhado (o MCP Hub). Trocar o Claude pelo Gemini não tira nada de você, a não ser o acesso ao shell, que só os motores CLI têm.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Diagrama animado: uma mensagem de chat entra no Naota, que escolhe a menor ferramenta capaz de resolver, desde responder direto até colocar uma tarefa na fila, criar um agente, um workflow, um lembrete ou um loop">
</p>

---

## 🧠 15 cérebros, uma só caixa de ferramentas

Escolha o cérebro na página **Models** e troque quando quiser. Hoje o Naota aceita **15 provedores**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Diagrama animado: o núcleo do Naota no centro, cercado pelas ferramentas (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), enquanto os cérebros se encaixam um de cada vez e todas as ferramentas continuam acesas">
</p>

| Cérebro | Forma de pagamento | Shell, web e subagentes |
|---|---|---|
| **Claude Code** | Seu plano do Claude, ou uma chave de API da Anthropic | ✅ |
| **ChatGPT** (via Codex) | A assinatura do ChatGPT que você já tem | ✅ |
| **Grok Build** | A sua assinatura SuperGrok ou X Premium+ | ✅ |
| **Antigravity CLI** | Seu plano do Google (os mesmos modelos do Antigravity IDE, inclusive o Claude) | Shell ✅ |
| **OpenRouter** | Chave de API (centenas de modelos com uma só chave) | pelas ferramentas do Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | Chave de API | pelas ferramentas do Naota |
| **Ollama Cloud** · **Ollama nesta máquina** | Chave de API, ou grátis no seu próprio equipamento | pelas ferramentas do Naota |
| **Qualquer endpoint compatível com OpenAI ou com Anthropic** | O que aquele endpoint ou revendedor pedir | pelas ferramentas do Naota |
| **Muse** (Meta, pelo Muse Gateway) | Suas contas Muse, ligadas com um cookie colado (não oficial) | pelas ferramentas do Naota |

Qualquer cérebro pode chamar os seus servidores MCP conectados, ler e gravar no cérebro, rodar skills, pôr trabalho no Kanban e criar agentes, workflows, loops e lembretes. Os motores CLI fazem ainda mais: rodam **comandos de shell**, **buscam e leem páginas da web** e **abrem subagentes em paralelo**.

> [!WARNING]
> **Leia antes de deixar uma assinatura fazer trabalho de fundo.** A Anthropic limita o Claude Pro/Max ao **uso pessoal comum** do Claude Code. Rodar coisas em segundo plano sem parar (loops, lembretes, tarefas do Kanban, chatbots), rodar numa VPS ou dividir uma conta entre várias pessoas fica fora desse limite. Por isso existe o risco de a conta **ser bloqueada**, embora até agora nenhum caso tenha sido relatado no Naota. Se acontecer com você, conte ao desenvolvedor pelas [Issues](https://github.com/vuongtex/naota/issues/new/choose). O Naota nunca lê o seu token de login. Ele roda o programa `claude` de verdade, mas isso não torna legítimo o uso de fundo o dia todo. Para ficar tranquilo, coloque o Claude Code para rodar com uma **chave de API** na página Models, ou mande o **modelo do trabalho de fundo** para outro provedor. O mesmo cuidado vale para o plano da xAI. Veja `server/claude_auth.py`.

---

## ✨ O que ele faz

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Mapa de conhecimento animado: notas e ligações aparecem uma a uma enquanto o Second Brain cresce de umas poucas notas até mais de mil">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Fale com o Naota
- **Voz sem usar as mãos**: você fala, o Naota escuta e responde em voz alta (Edge TTS, grátis, por padrão, ou OpenAI e ElevenLabs).
- **Sessões de chat** que você salva, reabre e pesquisa pelo texto. Sessões longas viram resumos em vez de serem cortadas.
- **Telegram, Slack, WhatsApp, Zalo, uma CLI e um painel web**, todos falando com o mesmo Naota ([como ligar o Slack e o WhatsApp](../../../docs/en/29-slack-whatsapp.md)).
- **Qualquer idioma**: o Naota responde na língua em que você escreve. A interface vem em inglês e vietnamita.

### 🧠 Lembra de tudo
- **Second Brain**: um cofre de markdown (funciona com o Obsidian) com memória de longo prazo, uma Wiki e as Sources brutas.
- **Mapa de conhecimento** das suas notas ligadas por `[[wikilink]]`, numa tela clara que funciona sem internet.
- **Aprende sozinho**: depois de cada conversa, o Naota tira memórias, conhecimento para a wiki e skills. Cada rodada de aprendizado é um commit no git, então dá para **desfazer com um toque**.
- **Cópia no GitHub**: sincronização nos dois sentidos de cada cérebro com um repositório privado, dividido entre o notebook e a VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Ele trabalha na sua hora de dormir
- **Tasks (Kanban)**: diga a meta com palavras simples. A IA escreve o plano, escolhe quem faz, roda nos bastidores e só te chama quando algo sai do normal.
- **Loops e lembretes**: tarefas de fundo a cada intervalo, num horário fixo ou numa expressão cron. Cada uma confere o próprio trabalho.
- **Agentes e workflows**: assistentes especialistas com memória própria, ligados em workflows de várias etapas com conferência.
- **Chatbots**: coloque um agente para atender seus clientes num bot próprio de Telegram, Slack, WhatsApp, Lark ou Zalo, com uma caixa de entrada única que você pode assumir.

### 🔌 Conecta com tudo
- **Loja de conexões MCP**, com várias contas por serviço e três níveis de permissão que o Naota **faz cumprir à força**.
- **Skills e plugins**: solte uma pasta para somar um saber (skill) ou uma ferramenta Python nativa (plugin) para todos os motores.
- **Criação de imagens** com o plano do ChatGPT em que você já está logado.
- **Controle de uso**: tokens e custo por dia e por provedor, separando o que você digitou do que rodou sozinho.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Quadro Kanban animado à noite: as tarefas passam sozinhas de Queued para Running, Review e Done, e de manhã um relatório chega no Telegram">
</p>


## 🏗️ Como funciona por dentro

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

- **Servidor (backend):** Python FastAPI na pasta `server/`. Motores: `claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`. Ferramentas: `mcp_hub.py`, `mcp_store.py`, `plugins_host.py`. Trabalho de fundo: `tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`. Idioma e formato regional: `lang.py`, `lang_registry.py`, `localefmt.py`.
- **Tela (frontend):** HTML/CSS/JS puro em `dashboard/`. Sem framework e sem etapa de build, então continua leve numa VPS pequena. Os textos da interface ficam em `dashboard/i18n/`.
- **Second Brain:** um cofre de markdown em `brains/<brain name>/`.

---

## 🚀 Como instalar

> [!IMPORTANT]
> O Naota roda um cérebro de IA com **acesso total** à máquina. Quando ele fica aberto ao público (Docker, VPS, Hostinger), o próprio Naota **exige login**. Ao abrir o app, aparece uma tela para criar conta ou entrar, e ninguém consegue usá-lo sem senha.

<details open>
<summary><b>Opção 1: Hostinger Docker Manager (domínio + HTTPS, um clique)</b></summary>

> 🛒 **Ainda não tem VPS?** [Pegue uma VPS da Hostinger aqui](https://www.hostinger.com?REFERRALCODE=VUONGTEX). O Docker Manager já vem incluído, então o Naota instala com um clique. Quando ela estiver pronta, volte para os passos abaixo.

Na VPS da Hostinger, vá em **Docker Manager → Compose → URL**, cole o arquivo da Hostinger e aperte **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

A caixa **Environment** só pede três campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. Há também um opcional, `NAOTA_AUTO_UPDATE`: com o valor `true`, o Naota se atualiza sozinho todo dia.

Preencha `DOMAIN_NAME` para o Traefik da Hostinger gerar o HTTPS:
- **Link grátis** (sem comprar domínio): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (o hostname fica em hPanel → VPS, por exemplo `naota.srv1234567.hstgr.cloud`).
- **Seu próprio domínio:** `DOMAIN_NAME=example.com`, e aponte um registro A para o IP da VPS.

Espere de 1 a 3 minutos pelo certificado e depois abra `https://<DOMAIN_NAME>`. A VPS não tem Traefik (por exemplo, uma imagem Ubuntu 26 limpa)? Use o mesmo link. O `naota-gateway` (Caddy) que vem junto gera o certificado sozinho, desde que as portas 80/443 estejam livres.

**Três passos que você faz uma vez só:**
1. **Deixe a imagem do GHCR pública:** GitHub → repositório → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crie a conta de admin:** preencha `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (o recomendado), ou abra o app logo depois do deploy e crie você mesmo. Enquanto não houver admin, quem abrir o link primeiro consegue criar. Depois, **ligue o 2FA** ([Security and accounts](../../../docs/en/14-security-and-accounts.md)).
3. **Entre num cérebro** na página **Models**.

Mais detalhes e solução de problemas: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Opção 2: Docker em qualquer VPS (sem clonar nada)</b></summary>

> 🛒 **Precisa de uma VPS?** Uma [VPS da Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) também serve para esta opção.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Abra `http://<vps-ip>:7777` e defina logo o usuário e a senha do admin (no mínimo 8 caracteres). Outra saída é deixar `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` prontos no ambiente. Depois, ligue o 2FA.

Para acessar de fora sem domínio: rode `docker compose --profile tunnel up -d`. Em seguida, `docker compose logs tunnel | grep trycloudflare` mostra um link HTTPS.

</details>

<details>
<summary><b>Opção 3: Linux ou macOS, direto, sem usar Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

O script instala Python, Node e os cérebros CLI. Ele também cria um venv, registra um serviço que liga junto com o computador e mostra o endereço no fim.

🍎 **No macOS, abra como um app:** dê dois cliques em `NAOTA.app` (ou em `Start NAOTA.command`). O `./install.sh` faz o Naota ligar quando você entra na sessão e abrir o painel (para desligar isso: `./bin/naota-autostart.sh uninstall`). Detalhes: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Opção 4: Windows (computador pessoal)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

O `install.ps1` faz tudo de uma vez: Python, venv e bibliotecas, os quatro cérebros CLI por assinatura (`claude`, `codex`, `agy`, `grok`), o `.env`, a liberação da porta 7777 e a partida do servidor. No fim, ele mostra uma tabela com os cérebros que estão prontos. Se não houver `winget`, instale antes, à mão, o Python 3.12 (marque "Add python.exe to PATH") e o Node.js LTS. Depois rode de novo.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Abra como um app:** depois da primeira vez, dê dois cliques em **`NAOTA.bat`**. O servidor liga em segundo plano e o painel abre **numa janela própria**, com ícone próprio na barra de tarefas. O instalador faz o Naota ligar quando você entra no Windows e abrir o painel (para desligar isso: `naota-autostart.bat uninstall` ou o botão em Settings).

</details>

<details>
<summary><b>Vários Naota numa mesma VPS</b></summary>

Cada cópia tem seus próprios cérebros, configurações e contas, tudo separado. Só três valores mudam de uma para outra: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** faça o deploy de `docker-compose.hostinger.yml` outra vez, como uma segunda stack, e preencha esses três campos.
- **VPS que você mesmo cuida:** rode uma vez o proxy compartilhado `docker-compose.proxy.yml` para a máquina toda. Depois, dê a cada cópia uma pasta própria com `docker-compose.multi.yml`. O proxy acha as cópias novas e pede o SSL sozinho.
- **Sem Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Guia com cada passo: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 A primeira vez

Ao abrir o Naota, um assistente de configuração guia você, na língua do seu navegador:

1. **Conta de admin**: obrigatória quando o Naota está aberto ao público, para barrar estranhos.
2. **Escolha um cérebro**: entre uma vez com uma assinatura, ou cole uma chave de API. O cartão do Claude Code tem uma chave **"Runs on"** para escolher entre o plano em que você está logado e uma chave de API da Anthropic.
3. **Escolha um modelo**: trocar de provedor depois não tira nenhum recurso (menos os comandos de shell, que só os motores CLI têm).
4. **Ligue as conexões** (opcional): abra **Connections**, escolha um serviço e cole uma chave ou leia um QR code. A partir daí, o Naota passa a falar com base nos números reais desse serviço.

---

## 📖 Usando o Naota no dia a dia

A barra da esquerda junta as páginas em **6 grupos** e mostra todos de uma vez. Só o **Advanced** fica fechado: clique no nome dele para abrir. Cada página tem um guia em [docs/en/](../../../docs/en/README.md).

| Grupo | Páginas que ele reúne | Guias de uso |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat and voice](../../../docs/en/02-chat-and-voice.md) · [Knowledge graph](../../../docs/en/03-knowledge-graph.md) · [Sessions](../../../docs/en/04-sessions.md) · [File manager](../../../docs/en/05-file-manager.md) · [Self-learning](../../../docs/en/22-self-learning.md) |
| **Capabilities** | Partners (agentes e workflows), Teams, Chatbot, Skills | [Agents and workflows](../../../docs/en/07-agents-and-workflows.md) · [Chatbots](../../../docs/en/25-chatbots.md) · [Customer conversations](../../../docs/en/28-customer-conversations.md) · [Skills](../../../docs/en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../../docs/en/21-kanban-work.md) · [Recurring jobs and reminders](../../../docs/en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections and business data](../../../docs/en/09-connections-and-business-data.md) · [Telegram](../../../docs/en/11-telegram.md) · [Zalo](../../../docs/en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../../docs/en/27-code-terminal.md) · [Plugins](../../../docs/en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models and engines](../../../docs/en/10-models-and-engines.md) · [Getting started](../../../docs/en/01-getting-started.md) · [Security and accounts](../../../docs/en/14-security-and-accounts.md) · [Usage and cost](../../../docs/en/23-usage-and-cost.md) · [Naota CLI](../../../docs/en/24-cli.md) |

Tem mais: [Second Brain: memory, Wiki and INGEST](../../../docs/en/13-second-brain.md) · [GitHub backup](../../../docs/en/18-github-backup.md) · [Tasks and Dataview in notes](../../../docs/en/19-tasks-and-dataview.md) · [Branding and custom domains](../../../docs/en/15-branding-and-domains.md) · [Troubleshooting](../../../docs/en/17-troubleshooting.md)

### Algumas coisas para testar

- **Peça números:** *"Como está o faturamento de hoje perto do de ontem?"* O Naota chama a conexão certa e responde com valores reais, mais algumas sugestões.
- **Faça ele estudar um conteúdo:** solte um arquivo ou uma nota. O Naota resume, tira as ideias principais, grava tudo na Wiki e sugere tarefas.
- **Passe um trabalho de fundo:** **Tasks** → **+ Assign goal** → *"resuma as vendas desta semana, ache o estoque que está parado e escreva três legendas para fazê-lo girar"*. A IA monta o plano, executa e te dá o retorno.
- **Marque algo na agenda:** *"me lembre todo dia útil às 8h30 de conferir o orçamento dos anúncios"*, pelo chat ou na página **Scheduled**.
- **Use a voz:** aperte o microfone (ou ligue o modo sem mãos), fale, e o Naota responde em voz alta.


## ⚙️ Configurações (`.env`)

Todas as linhas podem ficar vazias, e o Naota roda do mesmo jeito. Copie `env.example` → `.env` e preencha só o que precisar. A lista completa, com a explicação de cada variável, está em [docs/en/16-env-configuration.md](../../../docs/en/16-env-configuration.md).

| Variável | Para que serve | Padrão |
|---|---|---|
| `NAOTA_HOST` | Endereço em que ele escuta. `127.0.0.1` = só esta máquina, `0.0.0.0` = aberto ao público | `127.0.0.1` |
| `NAOTA_PORT` | Porta | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` para obrigar ou dispensar o login (padrão: obrigatório quando aberto ao público) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Cria o admin na hora do deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Nomes de host extras na lista permitida (proteção contra CSRF e DNS rebinding) | localhost + o seu domínio |
| `NAOTA_STATE_DIR` | Onde ficam as configurações, as sessões e a chave de criptografia | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Pasta que guarda todos os cérebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` desliga os seus próprios plugins (eles rodam Python de verdade dentro do servidor) | *(ligado)* |
| `TTS_VOICE` / `TTS_RATE` | Qual voz o Edge TTS usa e a rapidez da fala | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Proteção e segurança

- **O login é obrigatório** num servidor público antes de qualquer recurso funcionar, porque o cérebro roda com acesso total à máquina.
- **2FA (TOTP)**, limite de tentativas de login, senhas de pelo menos 8 caracteres, cookies `Secure` quando há HTTPS e sessões que vencem depois de 30 dias.
- **Proteção contra CSRF e DNS rebinding**: qualquer pedido de gravação vindo de uma origem desconhecida é recusado.
- **Os segredos ficam criptografados** no `settings.json` (chaves de API, tokens OAuth, tokens de bot), com uma chave própria de cada máquina.
- **Os seus próprios plugins carregam por padrão, mas cada um fica desligado até você ativar** no app. Para desligar todos de uma vez, use `NAOTA_ENABLE_USER_PLUGINS=false`.
- **As permissões das conexões são impostas** pelo hub, e não pelo modelo: uma conta só de leitura não serve para enviar, pagar ou publicar.

Achou uma falha de segurança? Siga o [SECURITY.md](../../../SECURITY.md) em vez de abrir uma issue pública.

---

## 🔄 Como atualizar

No app: **Settings → Updates → Update now**. Há uma barra de progresso e um botão para voltar atrás se a versão nova quebrar algo. Numa VPS: `cd naota && ./update.sh` (baixa a imagem nova e reinicia; os seus dados nos volumes ficam guardados).

---

## 🩺 Quando algo dá errado

| O que acontece | O que fazer |
|---|---|
| A página Models diz que uma CLI não está instalada, mas ela está | **Reinicie o Naota**: o programa em execução guarda o PATH de quando começou. |
| A porta 7777 está ocupada e a versão nova não liga | Pare primeiro o processo antigo (`stop-naota.bat`, ou encerre o PID) e ligue de novo. |
| A Hostinger não consegue baixar a imagem | Deixe o pacote do GHCR como **Public** e espere a build da GitHub Action terminar. |
| Um cérebro diz que você não entrou | **Models** → o cartão daquele provedor → entre na conta. |

Outros casos em [docs/en/17-troubleshooting.md](../../../docs/en/17-troubleshooting.md).

---

## 📂 Como o repositório está organizado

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

## 🌍 Línguas disponíveis

| O quê | Línguas hoje |
|---|---|
| **Respostas do Naota** | Qualquer uma: ele responde na língua em que você escreve, ou numa que você fixar em Settings |
| **Painel e mensagens do servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, por aparelho: cada navegador tem a sua língua até você escolher uma |
| **Loja de conexões, plugins, arquivos iniciais de um cérebro novo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README e guia rápido** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Todos os guias de uso** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Para somar uma língua, você muda dados, não código: uma entrada em `server/lang_registry.py` e um arquivo `dashboard/i18n/<code>.json`, e, se quiser, `system/mcp-catalog.<code>.json`. O que ainda não foi traduzido aparece em inglês. Quer ajudar? Veja o [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

---

## 🤝 Como contribuir

Relatos de bugs, ideias, traduções e pull requests são todos bem-vindos, em inglês ou em vietnamita.

| Por onde começar | O que tem lá |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Como preparar o ambiente, rodar os testes (`python tests/run.py`) e as regras do código |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Como as partes se encaixam, e um mapa dos módulos do servidor |
| [Modelos de issue](https://github.com/vuongtex/naota/issues/new/choose) | Relato de bug, pedido de recurso, oferta de tradução |

Siga o [Code of Conduct](../../../CODE_OF_CONDUCT.md). Problemas de segurança devem ser avisados em particular, como explica o [SECURITY.md](../../../SECURITY.md).

Se o Naota te ajuda, uma ⭐ no repositório faz outras pessoas o encontrarem.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Agradecimentos

- **Os cérebros:** o [Claude Code](https://claude.com/claude-code) e o [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), além das APIs de [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) e [Ollama](https://ollama.com).
- **Padrão de ferramentas:** [Model Context Protocol](https://modelcontextprotocol.io). Toda a loja de conexões do Naota roda sobre ele.
- Os modelos de Second Brain e de Bullet Journal digital.

## 📄 Licença de uso

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Todos os direitos reservados. Quem faz parte da comunidade NAOTA pode baixar, instalar e usar o NAOTA sem pagar nada. Veja o [LICENSE](../../../LICENSE).


<div align="center">
<br>
Feito com ☕ no Vietnã por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
