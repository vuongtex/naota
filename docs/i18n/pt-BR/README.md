<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo do NAOTA">

# NAOTA

### Um agente de IA que roda no seu próprio servidor, com cérebro trocável e um Second Brain que aprende mais a cada dia.

Instale no seu notebook ou numa VPS pequena. Fale com ele por voz. Use Claude, ChatGPT, Grok, Gemini ou qualquer um de 15 provedores, troque de modelo sem perder nenhuma ferramenta e deixe o trabalho rodando em segundo plano enquanto você dorme.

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

[Início rápido](#-início-rápido) · [Por que o Naota](#-por-que-o-naota) · [Cérebros](#-15-cérebros-as-mesmas-ferramentas) · [Recursos](#-recursos) · [Instalação](#-instalação) · [Documentação](../../../docs/en/README.md)


</div>

> 🌍 Este texto foi traduzido automaticamente do README em inglês. O Naota responde no idioma em que você escrever; a interface, por ora, existe em inglês e vietnamita. A documentação completa está em inglês ([docs/en](../../../docs/en/README.md)). Sugestões de correção são bem-vindas ([CONTRIBUTING](../../../CONTRIBUTING.md#translations)).

---

## ⚡ Início rápido

**O jeito mais fácil: peça para a sua própria IA instalar.** Passe o link deste repositório para o Claude Code ou o Codex no seu computador e diga *"instale o NAOTA para mim"*. Basta rodar um único comando:

| Máquina | Um comando instala tudo |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Depois abra **http://localhost:7777**. O instalador prepara o Python, os quatro cérebros CLI de assinatura (`claude`, `codex`, `agy`, `grok`) e um `.env`, e então sobe o servidor. O login em cada cérebro é feito **na página Models do dashboard**, sem precisar digitar comandos.

> [!NOTE]
> Instalou outra CLI **depois** que o Naota já estava rodando? **Reinicie o Naota.** Um processo em execução continua com o PATH de quando foi iniciado, então ele não enxerga uma CLI instalada mais tarde.

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="Terminal animado: o instalador de uma linha prepara o Python, os quatro cérebros CLI de assinatura e um .env, e avisa que o Naota está rodando em http://localhost:7777">
</p>

---

## 🤔 Por que o Naota?

O NAOTA **não** é um chatbot. É uma **IA agêntica self-hosted** que roda na sua máquina ou na sua VPS: lê e grava arquivos, chama ferramentas via MCP, executa skills, coloca trabalho na fila em segundo plano e agenda tarefas para si mesma. Tudo isso fica por trás de um **dashboard controlado por voz**, com um **Second Brain** (memória + wiki) que acumula conhecimento com o tempo.

### A prisão de que ninguém avisa

Escolha um app de IA e use todo dia durante um ano. Depois veja o que foi se juntando lá dentro:

- **Centenas de conversas**, com as decisões e o contexto que você construiu pelo caminho.
- **Memória** sobre quem você é, como você trabalha e o que o seu negócio vende.
- **Instruções personalizadas, assistentes e projetos**: um know-how que levou horas para ajustar.
- **Automações e agentes** que só funcionam naquela plataforma.

Tudo isso fica nos servidores do fornecedor, no formato do fornecedor. Aí sai um modelo melhor em outro lugar. Você pode testar, mas não consegue levar o seu trabalho junto: o app novo não sabe nada sobre você, suas instruções não vão junto e o seu histórico fica para trás. A exportação, quando existe, costuma ser um despejo de logs de chat, não uma memória que outra ferramenta consiga usar.

Então você fica. Não porque o modelo antigo ainda é o melhor, mas porque sair significa começar do zero. E quando o fornecedor aumenta o preço, aperta os limites, aposenta um modelo ou bloqueia a sua conta, não existe plano B.

### O Naota inverte o jogo: alugue o modelo, seja dono do cérebro

No Naota, o modelo é uma peça que se troca. Tudo o que você constrói fica com você, em arquivos que você pode abrir:

| O que você constrói | Onde fica | Formato |
|---|---|---|
| **Conversas** | `conversations.db` na sua máquina ou VPS, um único armazenamento seja qual for o cérebro que respondeu | SQLite, com busca em texto completo |
| **Memória sobre você** | `memory/` no seu cérebro: `MEMORY.md` mais um arquivo por fato | Markdown |
| **Conhecimento** | as pastas Wiki e Sources do seu cérebro | Markdown, compatível com Obsidian |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agentes e workflows** | `agents/*.md`, `workflows/*.md` | Markdown com front matter |
| **Loops e lembretes** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

O que você ganha com isso:

- **Saiu um modelo novo? Troque na página Models e siga em frente.** Ele lê a mesma memória, executa as mesmas skills, agentes e workflows e chama as mesmas conexões pelo MCP Hub. Nada para migrar, nada para refazer.
- **Use vários cérebros ao mesmo tempo.** Um modelo forte para a conversa, um mais barato para o trabalho em segundo plano, um modelo local do Ollama para notas privadas, todos trabalhando no mesmo cérebro.
- **Dá para ler sem o Naota.** O seu cérebro é uma pasta de markdown. Abra no Obsidian ou em qualquer editor. Se o Naota sumisse amanhã, o seu conhecimento continuaria lá, em texto puro.
- **Com histórico de versões e fácil de levar.** Cada rodada de aprendizado é um commit git que você desfaz com um toque, e o cérebro inteiro pode sincronizar com um repositório privado seu no GitHub, compartilhado entre o notebook e a VPS.
- **Seus dados ficam no seu hardware.** Não existe uma nuvem do Naota no meio. Cada pedido vai só para o provedor de modelo que você escolheu para ele e, com um modelo local do Ollama, nem sai da sua máquina.

### O Naota ao lado de um chatbot comum

| | Um chatbot comum | **NAOTA** |
|---|---|---|
| **Cérebro** | Preso a um modelo, uma chamada de API sem estado por mensagem | **Trocável**: 15 provedores, cada um com o conjunto completo de ferramentas, MCP, skills e sessões, incluindo modelos que rodam na sua máquina via Ollama |
| **Memória** | Esquece tudo a cada sessão | **Um Second Brain vivo** que lembra de você e fica mais rico a cada conversa |
| **Dados** | Inventados ou inexistentes | **Números reais** das conexões que você liga (vendas, anúncios, agenda, e-mail, mensagens) |
| **Trabalho** | Responde e fica esperando | **Loops em segundo plano, lembretes e uma fila de tarefas tocada pela IA** que te devolvem o resultado |
| **Interface** | Uma caixa de chat | Dashboard + grafo de conhecimento + **voz sem usar as mãos** + Telegram, Slack, WhatsApp, Zalo + uma CLI |
| **Seu trabalho** | Fica nos servidores do fornecedor, no formato do fornecedor | **Arquivos comuns na sua máquina**: histórico, memória, skills, agentes e workflows passam para qualquer modelo novo |
| **Implantação** | A nuvem de outra pessoa | **Self-hosted**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) com um clique, Docker ou qualquer VPS |

> 💡 **A filosofia: a capacidade mora no Naota, não no modelo.** Todo cérebro recebe a mesma caixa de ferramentas por um único hub de conexões compartilhado (o MCP Hub). Trocar do Claude para o Gemini não custa nada, a não ser o acesso ao shell, que só os motores CLI têm.

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="Diagrama animado: uma mensagem de chat entra no Naota, que escolhe a menor ferramenta capaz de resolver, de responder direto a colocar uma tarefa na fila, criar um agente, um workflow, um lembrete ou um loop">
</p>

---

## 🧠 15 cérebros, as mesmas ferramentas

Escolha o cérebro na página **Models** e mude quando quiser. Hoje o Naota suporta **15 provedores**.

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="Diagrama animado: o núcleo do Naota no centro com suas ferramentas (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins) em volta, enquanto os cérebros se revezam na conexão e todas as ferramentas continuam acesas">
</p>

| Cérebro | Como você paga | Shell, web, subagentes |
|---|---|---|
| **Claude Code** | Seu plano do Claude ou uma API key da Anthropic | ✅ |
| **ChatGPT** (via Codex) | Seu plano do ChatGPT | ✅ |
| **Grok Build** | Seu plano SuperGrok ou X Premium+ | ✅ |
| **Antigravity CLI** | Seu plano do Google (a mesma lista de modelos da Antigravity IDE, Claude incluso) | Shell ✅ |
| **OpenRouter** | API key (centenas de modelos com uma só chave) | via ferramentas do Naota |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | via ferramentas do Naota |
| **Ollama Cloud** · **Ollama nesta máquina** | API key, ou grátis no seu próprio hardware | via ferramentas do Naota |
| **Qualquer endpoint compatível com OpenAI ou com Anthropic** | O que esse endpoint ou revendedor exigir | via ferramentas do Naota |
| **Muse** (Meta, pelo Muse Gateway) | Suas contas Muse, conectadas colando um cookie (não oficial) | via ferramentas do Naota |

Todo cérebro pode chamar os seus servidores MCP conectados, ler e gravar no cérebro, executar skills, colocar trabalho no Kanban e criar agentes, workflows, loops e lembretes. Os motores CLI também executam **comandos de shell**, **buscam e leem páginas da web** e **disparam subagentes em paralelo**.

> [!WARNING]
> **Um aviso antes de deixar uma assinatura fazer trabalho em segundo plano.** A Anthropic limita o Claude Pro/Max ao **uso pessoal comum** do Claude Code. Execução contínua em segundo plano (loops, lembretes, jobs do Kanban, chatbots), rodar numa VPS ou várias pessoas dividindo uma conta ficam fora desse escopo, então existe o risco de a conta **ser bloqueada**, embora até agora nenhum caso tenha sido relatado com o Naota. Se acontecer com você, conte ao desenvolvedor pelas [Issues](https://github.com/vuongtex/naota/issues/new/choose). O Naota nunca lê o seu token de login: ele roda o binário real do `claude`, mas isso não torna legítimo o uso em segundo plano 24 horas por dia. Para ficar tranquilo, configure o Claude Code para usar uma **API key** na página Models, ou aponte o **modelo do trabalho em segundo plano** para outro provedor. O mesmo cuidado vale para o plano da xAI. Veja `server/claude_auth.py`.

---

## ✨ Recursos

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="Grafo de conhecimento animado: notas e ligações surgem uma a uma enquanto o Second Brain cresce de um punhado de notas para mais de mil">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ Converse com ele
- **Voz sem usar as mãos**: você fala, o Naota escuta e responde em voz alta (Edge TTS grátis por padrão, ou OpenAI e ElevenLabs).
- **Sessões de chat** que você salva, reabre e pesquisa em texto completo. Sessões longas são condensadas em resumos em vez de serem cortadas.
- **Telegram, Slack, WhatsApp, Zalo, uma CLI e um dashboard web**, todos falando com o mesmo Naota ([configuração do Slack e do WhatsApp](../../../docs/en/29-slack-whatsapp.md)).
- **Qualquer idioma**: o Naota responde no idioma em que você escreve. A interface vem em inglês e vietnamita.

### 🧠 Lembre de tudo
- **Second Brain**: um vault de markdown (compatível com Obsidian) com memória de longo prazo, uma Wiki e Sources brutas.
- **Grafo de conhecimento** das suas notas ligadas por `[[wikilink]]`, numa tela clara que funciona offline.
- **Autoaprendizado**: depois de cada conversa, o Naota extrai memórias, conhecimento para a wiki e skills. Cada rodada de aprendizado é um commit git, então dá para **desfazer com um toque**.
- **Backup no GitHub**: sincronização nos dois sentidos de cada cérebro com um repositório privado, compartilhado entre o notebook e a VPS.

</td>
<td width="50%" valign="top">

### ⚙️ Trabalhe enquanto dorme
- **Tarefas (Kanban)**: entregue um objetivo em palavras simples. A IA escreve a especificação, escolhe quem vai executar, roda em segundo plano e só te chama quando algo foge do normal.
- **Loops e lembretes**: jobs em segundo plano por intervalo, horário fixo ou expressão cron, cada um conferindo o próprio trabalho.
- **Agentes e workflows**: assistentes especialistas com memória própria, encadeados em workflows de várias etapas com verificação.
- **Chatbots**: coloque um agente para atender seus clientes no próprio bot de Telegram, Slack, WhatsApp, Lark ou Zalo, com uma caixa de entrada compartilhada em que você pode assumir a conversa.

### 🔌 Conecte qualquer coisa
- **Loja de conexões MCP** com várias contas por serviço e três níveis de permissão que o Naota **impõe de forma rígida**.
- **Skills e plugins**: coloque uma pasta para adicionar know-how (skill) ou uma ferramenta nativa em Python (plugin) para todos os motores.
- **Geração de imagens** com o plano do ChatGPT em que você já está logado.
- **Controle de uso**: tokens e custo por dia, por provedor, separando o que você digitou do que rodou sozinho.

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="Quadro Kanban animado à noite: as tarefas passam sozinhas de Na fila para Rodando, Revisão e Concluído, e um relatório chega no Telegram de manhã">
</p>


## 🏗️ Como funciona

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

- **Backend:** Python FastAPI em `server/`: motores (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), ferramentas (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), trabalho em segundo plano (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), idioma e formatos regionais (`lang.py`, `lang_registry.py`, `localefmt.py`).
- **Frontend:** HTML/CSS/JS puro em `dashboard/`. Sem framework e sem etapa de build, para continuar leve numa VPS pequena. Os textos da interface ficam em `dashboard/i18n/`.
- **Second Brain:** um vault de markdown em `brains/<brain name>/`.

---

## 🚀 Instalação

> [!IMPORTANT]
> O Naota roda um cérebro de IA com **acesso total** à máquina. Quando roda em público (Docker, VPS, Hostinger), o Naota **exige login por conta própria**: ao abrir o app aparece uma tela para criar conta ou entrar, e ninguém consegue usá-lo sem senha.

<details open>
<summary><b>Opção 1: Hostinger Docker Manager (domínio + HTTPS, um clique)</b></summary>

> 🛒 **Ainda não tem VPS?** [Contrate uma VPS da Hostinger aqui](https://www.hostinger.com?REFERRALCODE=VUONGTEX). O Docker Manager já vem incluso, então o Naota instala com um clique. Quando ela estiver pronta, volte para os passos abaixo.

VPS da Hostinger → **Docker Manager → Compose → URL** → cole o arquivo da Hostinger e clique em **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

A caixa **Environment** só precisa de três campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, mais um opcional, `NAOTA_AUTO_UPDATE` (defina como `true` e o Naota se atualiza sozinho todo dia).

Preencha `DOMAIN_NAME` para que o Traefik da Hostinger emita o HTTPS:
- **Link grátis** (sem comprar domínio): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (o hostname fica em hPanel → VPS, por exemplo `naota.srv1234567.hstgr.cloud`).
- **Seu próprio domínio:** `DOMAIN_NAME=example.com` e aponte um registro A para o IP da VPS.

Espere de 1 a 3 minutos pelo certificado e abra `https://<DOMAIN_NAME>`. A VPS não tem Traefik (uma imagem Ubuntu 26 limpa)? Use o mesmo link: o `naota-gateway` (Caddy) que vem junto emite o certificado sozinho quando as portas 80/443 estão livres.

**Três passos feitos uma única vez:**
1. **Deixe a imagem do GHCR pública:** GitHub → repositório → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crie a conta de admin:** preencha `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` (recomendado), ou abra o app logo após o deploy e crie uma você mesmo. Enquanto não houver admin, quem abrir o link primeiro pode criá-lo. Depois **ative o 2FA** ([Segurança e contas](../../../docs/en/14-security-and-accounts.md)).
3. **Faça login em um cérebro** na página **Models**.

Detalhes e solução de problemas: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

<details>
<summary><b>Opção 2: Docker em qualquer VPS (sem clonar)</b></summary>

> 🛒 **Precisa de uma VPS?** Uma [VPS da Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) também roda esta opção.

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

Abra `http://<vps-ip>:7777` e defina na hora o usuário e a senha do admin (pelo menos 8 caracteres), ou deixe `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` prontos no ambiente. Depois ative o 2FA.

Acesso remoto sem domínio: `docker compose --profile tunnel up -d`, e então `docker compose logs tunnel | grep trycloudflare` mostra um link HTTPS.

</details>

<details>
<summary><b>Opção 3: Linux ou macOS, sem Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

O script instala o Python, o Node e os cérebros CLI, cria um venv, registra um serviço que sobe junto com o sistema e mostra o endereço.

🍎 **macOS, abra como um app:** dê dois cliques em `NAOTA.app` (ou `Start NAOTA.command`). O `./install.sh` faz o Naota iniciar no login e abrir o dashboard (para desligar: `./bin/naota-autostart.sh uninstall`). Detalhes: [bin/README.md](../../../bin/README.md).

</details>

<details>
<summary><b>Opção 4: Windows (computador pessoal)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

O `install.ps1` faz tudo de uma vez: Python, venv e bibliotecas, os quatro cérebros CLI de assinatura (`claude`, `codex`, `agy`, `grok`), o `.env`, libera a porta 7777 e sobe o servidor. No final, mostra uma tabela com os cérebros que estão prontos. Sem `winget`, instale antes à mão o Python 3.12 (marque "Add python.exe to PATH") e o Node.js LTS, e rode de novo.

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **Abra como um app:** depois da primeira execução, dê dois cliques em **`NAOTA.bat`**. O servidor sobe em segundo plano e o dashboard abre em **uma janela própria**, com ícone próprio na barra de tarefas. O instalador faz o Naota iniciar no login e abrir o dashboard (para desligar: `naota-autostart.bat uninstall` ou o botão em Settings).

</details>

<details>
<summary><b>Várias instâncias do Naota numa mesma VPS</b></summary>

Cérebros, configurações e contas ficam totalmente separados em cada instância. Só três valores mudam entre elas: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** faça o deploy de `docker-compose.hostinger.yml` de novo como uma segunda stack e preencha esses três campos.
- **VPS gerenciada por você:** rode uma vez o proxy compartilhado `docker-compose.proxy.yml` para a máquina toda e dê a cada instância uma pasta própria com `docker-compose.multi.yml`. O proxy descobre as instâncias novas e pede o SSL sozinho.
- **Nativo:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Passo a passo: [DEPLOY.en.md](../../../DEPLOY.en.md).

</details>

### 🎬 Primeira execução

Ao abrir o Naota, o assistente de configuração te guia, no idioma do seu navegador:

1. **Conta de admin**: obrigatória quando roda em público, para manter estranhos de fora.
2. **Escolha um cérebro**: faça login uma vez com uma assinatura, ou cole uma API key. O card do Claude Code tem uma chave **"Runs on"** para alternar entre o plano em que você está logado e uma API key da Anthropic.
3. **Escolha um modelo**: trocar de provedor depois não tira nenhum recurso (com exceção dos comandos de shell, que só os motores CLI têm).
4. **Ligue as conexões** (opcional): abra **Connections**, escolha um serviço e cole uma chave ou leia um QR code. A partir daí o Naota faz relatórios com os números reais desse serviço.

---

## 📖 Usando o Naota

A barra lateral esquerda reúne as páginas em **6 grupos** e mostra todos de uma vez; só o **Advanced** fica recolhido, clique no nome dele para abrir. Cada página tem um guia em [docs/en/](../../../docs/en/README.md).

| Grupo | Páginas | Guias |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat e voz](../../../docs/en/02-chat-and-voice.md) · [Grafo de conhecimento](../../../docs/en/03-knowledge-graph.md) · [Sessões](../../../docs/en/04-sessions.md) · [Gerenciador de arquivos](../../../docs/en/05-file-manager.md) · [Autoaprendizado](../../../docs/en/22-self-learning.md) |
| **Capabilities** | Partners (agentes e workflows), Teams, Chatbot, Skills | [Agentes e workflows](../../../docs/en/07-agents-and-workflows.md) · [Chatbots](../../../docs/en/25-chatbots.md) · [Conversas com clientes](../../../docs/en/28-customer-conversations.md) · [Skills](../../../docs/en/06-skills.md) |
| **Work** | Tasks | [Tarefas (Kanban)](../../../docs/en/21-kanban-work.md) · [Jobs recorrentes e lembretes](../../../docs/en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Conexões e dados do negócio](../../../docs/en/09-connections-and-business-data.md) · [Telegram](../../../docs/en/11-telegram.md) · [Zalo](../../../docs/en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../../docs/en/27-code-terminal.md) · [Plugins](../../../docs/en/20-plugins.md) |
| **System** | Models, Settings, Account | [Modelos e motores](../../../docs/en/10-models-and-engines.md) · [Primeiros passos](../../../docs/en/01-getting-started.md) · [Segurança e contas](../../../docs/en/14-security-and-accounts.md) · [Uso e custo](../../../docs/en/23-usage-and-cost.md) · [Naota CLI](../../../docs/en/24-cli.md) |

Mais: [Second Brain: memória, Wiki e INGEST](../../../docs/en/13-second-brain.md) · [Backup no GitHub](../../../docs/en/18-github-backup.md) · [Tarefas e Dataview nas notas](../../../docs/en/19-tasks-and-dataview.md) · [Marca e domínios próprios](../../../docs/en/15-branding-and-domains.md) · [Solução de problemas](../../../docs/en/17-troubleshooting.md)

### Algumas coisas para testar

- **Peça números:** *"Como está o faturamento de hoje comparado com ontem?"* O Naota chama a conexão certa e responde com valores reais e sugestões.
- **Digira conhecimento:** solte um arquivo ou uma nota. O Naota resume, tira os insights, grava na Wiki e propõe tarefas.
- **Entregue trabalho em segundo plano:** **Tasks** → **+ Assign goal** → *"resuma as vendas desta semana, encontre o estoque parado e escreva três legendas para girar esse estoque"*. A IA especifica, executa e te devolve o resultado.
- **Agende algo:** *"me lembre todo dia útil às 8:30 de conferir o orçamento dos anúncios"*, no chat ou na página **Scheduled**.
- **Use a voz:** aperte o microfone (ou ative o modo sem mãos), fale, e o Naota responde em voz alta.


## ⚙️ Configuração (`.env`)

Qualquer linha pode ficar em branco e o Naota continua funcionando. Copie `env.example` → `.env` e adicione o que precisar. A lista completa, com a explicação de cada variável, está em [docs/en/16-env-configuration.md](../../../docs/en/16-env-configuration.md).

| Variável | Significado | Padrão |
|---|---|---|
| `NAOTA_HOST` | Endereço de escuta. `127.0.0.1` = só esta máquina, `0.0.0.0` = público | `127.0.0.1` |
| `NAOTA_PORT` | Porta | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` para forçar o login ligado ou desligado (padrão: ligado quando exposto em público) | *(automático)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Cria o admin no momento do deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Hostnames extras na lista de permitidos (proteção contra CSRF e DNS rebinding) | localhost + o seu domínio |
| `NAOTA_STATE_DIR` | Onde ficam as configurações, as sessões e a chave de criptografia | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Pasta que guarda todos os cérebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` desliga os seus próprios plugins (eles rodam Python de verdade dentro do servidor) | *(ligado)* |
| `TTS_VOICE` / `TTS_RATE` | Voz e velocidade do Edge TTS | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 Segurança

- **O login é obrigatório** num servidor público antes de qualquer recurso funcionar, porque o cérebro roda com acesso total à máquina.
- **2FA (TOTP)**, limite de tentativas de login, senhas de pelo menos 8 caracteres, cookies `Secure` sob HTTPS e sessões que expiram depois de 30 dias.
- **Proteção contra CSRF e DNS rebinding**: qualquer pedido de escrita vindo de uma origem desconhecida é recusado.
- **Os segredos ficam criptografados** em `settings.json` (API keys, tokens OAuth, tokens de bot) com uma chave própria de cada máquina.
- **Os seus próprios plugins carregam por padrão, mas cada um fica desligado até você ativá-lo** no app; defina `NAOTA_ENABLE_USER_PLUGINS=false` para desligar todos.
- **As permissões das conexões são aplicadas** pelo hub, não pelo modelo: uma conta só de leitura não pode ser usada para enviar, pagar ou publicar.

Encontrou uma vulnerabilidade? Siga o [SECURITY.md](../../../SECURITY.md) em vez de abrir uma issue pública.

---

## 🔄 Atualização

No app: **Settings → Updates → Update now**, com barra de progresso e um botão para voltar à versão anterior se a nova der problema. Numa VPS: `cd naota && ./update.sh` (baixa a imagem nova e reinicia; os seus dados nos volumes são mantidos).

---

## 🩺 Solução de problemas

| Sintoma | O que fazer |
|---|---|
| A página Models diz que uma CLI não está instalada, mas ela está | **Reinicie o Naota**: o processo em execução guarda o PATH de quando foi iniciado. |
| A porta 7777 está ocupada e a versão nova não sobe | Pare o processo antigo primeiro (`stop-naota.bat`, ou mate o PID) e inicie de novo. |
| A Hostinger não consegue baixar a imagem | Deixe o pacote do GHCR como **Public** e espere o build da GitHub Action terminar. |
| Um cérebro diz que não está logado | **Models** → card desse provedor → faça login. |

Mais em [docs/en/17-troubleshooting.md](../../../docs/en/17-troubleshooting.md).

---

## 📂 Estrutura do repositório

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

## 🌍 Idiomas

| O quê | Idiomas hoje |
|---|---|
| **Respostas do Naota** | Qualquer idioma: ele responde no idioma em que você escreve, ou num idioma fixado em Settings |
| **Dashboard e mensagens do servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, por dispositivo: cada navegador tem o próprio idioma até você escolher um |
| **Loja de conexões, plugins, arquivos iniciais de um cérebro novo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README e início rápido** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Documentação completa** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Adicionar um idioma é uma mudança de dados, não de código: uma entrada em `server/lang_registry.py` mais um `dashboard/i18n/<code>.json` e, se quiser, `system/mcp-catalog.<code>.json`. O que ainda não foi traduzido aparece em inglês. Veja o [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) se quiser ajudar.

---

## 🤝 Contribuindo

Relatos de bug, ideias, traduções e pull requests são todos bem-vindos, em inglês ou vietnamita.

| Comece por aqui | O que você encontra |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Como preparar o ambiente, rodar os testes (`python tests/run.py`) e as convenções de código |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | Como as peças se encaixam e um mapa dos módulos do servidor |
| [Modelos de issue](https://github.com/vuongtex/naota/issues/new/choose) | Relato de bug, pedido de recurso, oferta de tradução |

Siga o [Código de Conduta](../../../CODE_OF_CONDUCT.md) e relate problemas de segurança em particular, como explica o [SECURITY.md](../../../SECURITY.md).

Se o Naota for útil para você, uma ⭐ no repositório ajuda outras pessoas a encontrá-lo.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 Créditos

- **Cérebros:** [Claude Code](https://claude.com/claude-code) e o [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), além das APIs de [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) e [Ollama](https://ollama.com).
- **Padrão de ferramentas:** [Model Context Protocol](https://modelcontextprotocol.io). Toda a loja de conexões do Naota funciona sobre ele.
- Os padrões de Second Brain e de Bullet Journal digital.

## 📄 Licença

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Todos os direitos reservados. Membros da comunidade NAOTA podem baixar, instalar e usar o NAOTA sem custo. Veja [LICENSE](../../../LICENSE).


<div align="center">
<br>
Feito com ☕ no Vietnã por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
