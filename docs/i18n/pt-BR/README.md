<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo do NAOTA">

# NAOTA

### Uma IA que trabalha para você, na sua própria máquina. Você escolhe o cérebro. Suas notas e sua memória continuam suas.

Feito por **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)

<!-- flags:start -->
<p align="center">
<strong>🌐 Disponível em 12 idiomas</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<img src="../../assets/flags/br.svg" alt="Português" title="Português" width="30">
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · 🇧🇷 **Português** · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Ajude a traduzir](../../../CONTRIBUTING.md#translations)

</div>

> Esta página é uma tradução. O original em inglês está em [README.en.md](../../../README.en.md).

## Instalação

Escolha a linha da sua máquina e cole num terminal. Essa única linha faz todo o trabalho.

| Sua máquina | Cole isto |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux ou macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Não quer digitar nada? Abra o Claude Code ou o Codex, passe o link deste repositório e diga *"instale o NAOTA para mim"*. Ele roda a mesma linha.

Quando terminar, abra **http://localhost:7777**. O instalador traz o Python, um arquivo `.env` e quatro cérebros que rodam em planos que você talvez já pague: `claude`, `codex`, `agy` e `grok`. Você entra em cada um na página **Models**. Nada de comandos.

Prefere um ícone de aplicativo normal? Os instaladores de desktop para Windows e macOS estão no [QUICKSTART.md](QUICKSTART.md).

> **Bom saber:** instalou um CLI novo com o NAOTA já rodando? **Reinicie o NAOTA.** Um programa em execução só conhece o PATH com que começou, então não vai achar o CLI novo até iniciar de novo.

![Um terminal mostra a instalação de uma linha: entram Python, quatro cérebros de assinatura e um .env, e o NAOTA avisa que está no ar em http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## O que é o NAOTA

O NAOTA não é uma caixa de chat. É uma IA que faz o trabalho. Ele lê e grava arquivos. Chama os serviços que você conectou. Roda habilidades. Aceita tarefas que rodam em segundo plano e consegue agendar coisas.

Você usa tudo de um único painel. Pode digitar ou falar. Por trás fica um **Second Brain**: uma pasta de notas, memória e páginas de wiki que cresce a cada uso.

Três ideias passam por tudo:

- **Você escolhe o cérebro e pode trocar quando quiser.** Use um plano Claude, ChatGPT, Grok ou Google que você já tem, ou só uma chave de API.
- **As capacidades são do NAOTA, não do modelo.** Todo cérebro recebe as mesmas ferramentas. Trocar não custa nada.
- **Só números reais.** Conecte seu sistema de vendas, anúncios, agenda ou e-mail, e o NAOTA reporta a partir deles. Se uma fonte não está conectada, ele diz isso em vez de chutar.

![Uma mensagem de chat entra no NAOTA, que escolhe o jeito mais leve de resolver: uma resposta direta, uma tarefa na fila, um agente novo, um fluxo de trabalho, um lembrete ou um loop](../../assets/diagrams/chat-to-action.svg)

## Seu trabalho continua seu

A maioria dos apps de IA guarda lá dentro o que você constrói. Suas conversas, o que eles lembram de você, suas instruções e suas automações ficam nos servidores deles. Quando sai um modelo melhor em outro lugar, você começa do zero. Quando o preço sobe ou um modelo é aposentado, você não tem para onde ir.

O NAOTA inverte isso. O modelo você aluga. O cérebro é seu. Tudo o que você constrói é um arquivo no seu próprio disco:

| O que você acumula | Onde fica guardado | Tipo de arquivo |
|---|---|---|
| Histórico de conversas | `conversations.db` na sua máquina ou VPS, compartilhado por todos os cérebros | SQLite com busca de texto completo |
| O que ele sabe de você | `memory/` dentro do seu cérebro: `MEMORY.md` e um arquivo por fato | Markdown |
| Conhecimento | as pastas Wiki e Sources do seu cérebro | Markdown que o Obsidian abre |
| Habilidades | `skills/<name>/SKILL.md` | Markdown |
| Agentes e fluxos de trabalho | `agents/*.md` e `workflows/*.md` | Markdown com front matter |
| Loops e lembretes | `Naota/loops/*.md` e `Naota/reminders.json` | Markdown e JSON |

O que você ganha com isso:

- **Saiu um modelo novo? Troque na página Models e siga em frente.** O cérebro novo lê a mesma memória e roda as mesmas habilidades, agentes e fluxos.
- **Misture cérebros.** Um modelo forte para conversar, um mais barato para o trabalho de fundo, um modelo local do Ollama para notas privadas. Todos trabalham sobre um mesmo cérebro.
- **Dá para ler sem o NAOTA.** É markdown simples. Se o NAOTA sumisse amanhã, suas notas continuariam lá.
- **Toda mudança pode ser desfeita.** Cada rodada de aprendizado é um commit git. O cérebro inteiro pode sincronizar com o seu repositório privado no GitHub, e assim seu notebook e sua VPS compartilham o mesmo.
- **Nenhuma nuvem do NAOTA no meio.** Cada pedido vai só para o provedor de modelo que você escolheu. Com um modelo local do Ollama, nada sai da sua máquina.

## Cérebros que você pode plugar

Hoje o NAOTA funciona com **15 provedores**. Você escolhe na página **Models**.

![O núcleo do NAOTA fica no meio com as ferramentas em volta: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Os cérebros se conectam um depois do outro e todas as ferramentas continuam acesas](../../assets/diagrams/swappable-brain.svg)

**Num plano que você já paga** (sem comprar chave de API):

- **Claude Code**: seu plano Claude, ou uma chave de API da Anthropic se preferir.
- **ChatGPT via Codex**: seu plano ChatGPT.
- **Grok Build**: seu plano SuperGrok ou X Premium+.
- **Antigravity CLI**: seu plano Google, com a mesma lista de modelos do IDE Antigravity, incluindo os modelos Claude.

**Com uma chave de API:** OpenRouter (centenas de modelos com uma só chave), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek e Ollama Cloud.

**Outros caminhos:** Ollama na sua própria máquina (grátis), qualquer endpoint que fale o formato da OpenAI ou da Anthropic, e o Muse da Meta via Muse Gateway (um caminho não oficial que usa um cookie colado).

Todo cérebro pode usar suas conexões, ler e gravar no seu cérebro, rodar habilidades, pôr tarefas na fila e criar agentes, fluxos, loops e lembretes. Os cérebros por API ganham um terminal de verdade e busca na web pelas ferramentas próprias do NAOTA. Os cérebros CLI somam o terminal nativo, as ferramentas web e subagentes em paralelo, e conseguem retomar uma sessão anterior.

> ⚠️ **Antes de deixar uma assinatura trabalhando o dia todo.** A Anthropic vende o Claude Pro e o Max para uso pessoal normal. Trabalho de fundo sem parar (loops, lembretes, filas de tarefas, chatbots), rodar numa VPS ou várias pessoas numa mesma conta vão além disso. A conta pode ser bloqueada, embora até agora nenhum usuário do NAOTA tenha relatado isso. Se acontecer com você, conte para nós em [Issues](https://github.com/vuongtex/naota/issues/new/choose). O NAOTA não lê seu token de login; ele roda o programa `claude` de verdade. Mesmo assim, isso não torna permitido o uso 24/7. Para ficar tranquilo, mude o Claude Code para uma **chave de API** na página Models, ou mande o trabalho de fundo para outro provedor. O mesmo cuidado vale para o plano da xAI. Veja `server/claude_auth.py`.

## O que ele faz

![Um grafo de conhecimento vai se enchendo: notas e links aparecem um a um enquanto o Second Brain passa de poucas notas para mais de mil](../../assets/diagrams/second-brain-grows.svg)

**Converse com ele**

- Fale e ele responde em voz alta, sem usar as mãos. O Edge TTS é grátis e vem ligado; vozes da OpenAI e da ElevenLabs também funcionam.
- As conversas ficam salvas, podem ser reabertas e buscadas palavra por palavra. Conversas longas viram resumo em vez de serem cortadas.
- Fale com o mesmo NAOTA pelo painel web, Telegram, Slack, WhatsApp, Zalo ou um terminal ([configurar Slack e WhatsApp](../../en/29-slack-whatsapp.md)).
- Ele responde no idioma em que você escreve. As telas vêm em inglês e vietnamita.

**Lembra das coisas**

- Seu cérebro é uma pasta markdown com memória de longo prazo, uma Wiki e fontes brutas (Sources). O Obsidian consegue abri-la.
- Um grafo de conhecimento mostra como suas notas se ligam por `[[wikilink]]`. Funciona offline.
- Depois de cada conversa, o NAOTA anota o que vale guardar: memórias, páginas de wiki, habilidades. Cada rodada é um commit git, então um toque desfaz.
- Faça backup de cada cérebro num repositório privado do GitHub, nos dois sentidos.

**Trabalha enquanto você não está**

- **Tasks**: descreva um objetivo com palavras simples. A IA organiza, escolhe quem faz, roda em segundo plano e só chama você quando algo dá errado.
- **Loops e lembretes**: tarefas com intervalo, num horário fixo ou numa agenda cron. Cada uma confere o próprio resultado.
- **Agentes e fluxos de trabalho**: ajudantes com memória própria, encadeados em passos que conferem uns aos outros.
- **Chatbots**: coloque um agente na frente dos seus clientes no Telegram, Slack, WhatsApp, Lark ou Zalo. As conversas chegam numa única caixa de entrada e você pode assumir a qualquer momento.

**Conecte suas ferramentas**

- Uma loja de conexões. Um serviço pode ter várias contas, cada uma com seu nível de permissão, e o NAOTA bloqueia o que passar desse nível.
- Adicione conhecimento como habilidade (skill) ou uma ferramenta Python real como plugin. Todo cérebro pode usar os dois.
- Crie imagens com o plano ChatGPT em que você está logado.
- Veja tokens e custo por dia e por provedor, com suas próprias conversas separadas do trabalho de fundo.

![Um quadro de tarefas à noite: os cartões passam sozinhos de Queued para Running, Review e Done, e de manhã chega um relatório no Telegram](../../assets/diagrams/background-work.svg)

**Como as peças se encaixam**

```mermaid
flowchart TB
    In["Você: painel, voz, Telegram, Zalo, CLI"] --> Core["Servidor NAOTA (FastAPI)"]
    Jobs["Tarefas, loops, lembretes"] --> Core
    Core --> Pick{"Qual cérebro?"}
    Pick --> Plans["CLIs de plano: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Cérebros por API: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: uma caixa de ferramentas para todos os cérebros"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: memória, wiki, fontes")]
    Hub --> Apps["Seus serviços: vendas, anúncios, agenda, e-mail"]
```

O servidor fica em `server/`. O painel é HTML, CSS e JavaScript simples em `dashboard/`, sem etapa de build, então continua leve numa VPS pequena. Os textos das telas ficam em `dashboard/i18n/`. Cada cérebro é uma pasta em `brains/<brain name>/`.

## Outras formas de instalar

> 🔒 O cérebro de IA tem **todos os direitos** na máquina onde roda. Por isso, quando o NAOTA fica acessível pela internet (Docker, VPS, Hostinger), ele **sempre pede login**. A primeira tela pede para você criar uma conta ou entrar.

### Hostinger Docker Manager: seu próprio domínio e HTTPS em um clique

> 🛒 **Ainda não tem VPS?** [Pegue uma VPS da Hostinger aqui](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Ela vem com o Docker Manager, então o NAOTA entra em um clique.

Na VPS, abra **Docker Manager → Compose → URL**, cole este link e aperte **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

A caixa **Environment** precisa de três campos: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` e `NAOTA_ADMIN_PASSWORD`. Você pode somar `NAOTA_AUTO_UPDATE=true` se quiser que o NAOTA se atualize sozinho todo dia.

O `DOMAIN_NAME` deixa o Traefik da Hostinger dar HTTPS para você:

- **Endereço grátis:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. O hostname fica em hPanel → VPS, por exemplo `naota.srv1234567.hstgr.cloud`.
- **Seu próprio domínio:** `DOMAIN_NAME=example.com`, depois aponte um registro A para o IP da VPS.

Espere de um a três minutos pelo certificado e abra `https://<DOMAIN_NAME>`. Uma VPS Ubuntu limpa, sem Traefik, pode usar o mesmo link: o `naota-gateway` incluído (Caddy) pega o certificado sozinho quando as portas 80 e 443 estão livres.

Faça estas três coisas uma vez:

1. **Deixe a imagem pública:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Crie o administrador:** preencha `NAOTA_ADMIN_USER` e `NAOTA_ADMIN_PASSWORD`, ou abra o app logo depois do deploy e crie um. Enquanto não houver administrador, quem abrir o link primeiro pode criá-lo. Depois ative o 2FA ([Segurança e contas](../../en/14-security-and-accounts.md)).
3. **Conecte um cérebro:** abra a página **Models** e faça login.

Mais ajuda: [DEPLOY.en.md](../../../DEPLOY.en.md).


### Docker em qualquer VPS, sem clonar nada

> 🛒 **Precisa de uma VPS?** Uma [VPS da Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) também serve para isto.

```bash
# Precisa de Docker. Ainda não tem?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # opcional: entre no Claude uma vez
docker compose up -d                                          # baixa a imagem e inicia
```

Abra `http://<vps-ip>:7777` e defina logo o nome e a senha do administrador (8 caracteres ou mais). Você também pode definir `NAOTA_ADMIN_USER` e `NAOTA_ADMIN_PASSWORD` antes. Depois ative o 2FA.

Sem domínio, mas quer acessar de fora? Rode `docker compose --profile tunnel up -d` e depois `docker compose logs tunnel | grep trycloudflare` mostra um link HTTPS.


### Linux ou macOS sem Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

O script instala Python, Node e os cérebros CLI, cria um venv, faz o NAOTA iniciar junto com a máquina e mostra o endereço para abrir.

🍎 **No Mac, abra como um app:** dê dois cliques em `NAOTA.app` (ou `Start NAOTA.command`). O `./install.sh` também faz o NAOTA iniciar quando você entra na sessão e abrir o painel. Para desligar isso: `./bin/naota-autostart.sh uninstall`. Mais em [bin/README.md](../../../bin/README.md).


### Windows, no seu próprio PC

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

O `install.ps1` faz tudo de uma vez: Python, o venv e as bibliotecas, os quatro cérebros de plano (`claude`, `codex`, `agy`, `grok`), o arquivo `.env`, liberar a porta 7777 e iniciar o servidor. No fim mostra uma tabela com os cérebros prontos. Se o seu PC não tem `winget`, instale você mesmo o Python 3.12 (marque "Add python.exe to PATH") e o Node.js LTS, e rode de novo.

```
Start with a window and a live log:  setup.bat
Start quietly after that:            start-naota.vbs   (log in server\naota.log)
Stop:                                stop-naota.bat
Dashboard:                           http://localhost:7777
```

🪟 **Abra como um app:** depois da primeira vez, dê dois cliques em **`NAOTA.bat`**. O servidor inicia sem aparecer e o painel abre em **sua própria janela**, com seu próprio botão na barra de tarefas. O instalador também faz o NAOTA iniciar quando você entra na sessão. Para desligar, rode `naota-autostart.bat uninstall` ou use o botão em Settings (Configurações).


### Mais de um NAOTA na mesma VPS

Cada cópia guarda seus próprios cérebros, configurações e contas. Só três valores mudam de uma cópia para outra: `NAOTA_NAME`, `NAOTA_HOST_PORT` e `DOMAIN_NAME`.

- **Hostinger:** faça o deploy do `docker-compose.hostinger.yml` de novo como um stack novo e preencha esses três.
- **Sua própria VPS:** inicie o proxy compartilhado `docker-compose.proxy.yml` uma vez para a máquina toda. Depois dê a cada cópia sua própria pasta com `docker-compose.multi.yml`. O proxy encontra as cópias novas e pega o SSL delas sozinho.
- **Sem Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

O passo a passo completo está em [DEPLOY.en.md](../../../DEPLOY.en.md).


## Primeiros passos depois de instalar

Na primeira vez que você abre o NAOTA, um guia curto leva você por quatro passos, no idioma do seu navegador:

1. **Conta de administrador.** Obrigatória num servidor público, para manter estranhos de fora.
2. **Escolha um cérebro.** Entre uma vez com um plano, ou cole uma chave de API. O cartão do Claude Code tem uma chave **Powered by** (Roda com): seu plano logado, ou uma chave de API da Anthropic.
3. **Escolha um modelo.** Você pode trocar de provedor depois e manter todas as funções.
4. **Adicione conexões** se quiser. Abra **Connections**, escolha um serviço e cole uma chave ou leia um QR code. A partir daí o NAOTA reporta números reais desse serviço.

## Como se localizar

As páginas mais usadas ficam no topo, no lado esquerdo da tela; abaixo vêm **6 grupos**. As menos usadas (Saved logins, Shared links) ficam em **Advanced**, no fim. Para organizar do seu jeito, clique em **Arrange menu** lá embaixo: arraste para mudar a ordem e use o ícone de olho para esconder ou mostrar.

| Grupo | Páginas | Para ler mais |
|---|---|---|
| Do dia a dia (no topo) | Brain map, Chat, Chatbots, Tasks | [Chat e voz](../../en/02-chat-and-voice.md) · [Grafo de conhecimento](../../en/03-knowledge-graph.md) · [Sessões](../../en/04-sessions.md) · [Chatbots](../../en/25-chatbots.md) · [Conversas com clientes](../../en/28-customer-conversations.md) · [Tarefas](../../en/21-kanban-work.md) · [Tarefas recorrentes e lembretes](../../en/08-recurring-jobs.md) |
| **Your team** | Assistants, Team chats, Know-how, Office | [Agentes e fluxos](../../en/07-agents-and-workflows.md) · [Habilidades](../../en/06-skills.md) |
| **Knowledge** | Documents, Memory | [Arquivos](../../en/05-file-manager.md) · [Autoaprendizado](../../en/22-self-learning.md) |
| **Connections** | Connections, My channels, Naota Store, Plugins, Integrations | [Conexões e dados do negócio](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) · [Plugins](../../en/20-plugins.md) |
| **Tools** | Web browser, Command line | [Navegador](../../en/38-browser.md) · [Terminal](../../en/27-code-terminal.md) |
| **Setup** | Models, Preferences, My account | [Modelos e motores](../../en/10-models-and-engines.md) · [Primeiros passos](../../en/01-getting-started.md) · [Segurança e contas](../../en/14-security-and-accounts.md) · [Uso e custo](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |
| **Advanced** | Saved logins, Shared links | [Cofre de logins](../../en/33-login-vault.md) |

Também vale ver: [Second Brain: memória, Wiki e INGEST](../../en/13-second-brain.md) · [Backup no GitHub](../../en/18-github-backup.md) · [Tarefas e Dataview nas notas](../../en/19-tasks-and-dataview.md) · [Marca e domínio próprio](../../en/15-branding-and-domains.md) · [Solução de problemas](../../en/17-troubleshooting.md)

Coisas para testar no primeiro dia:

- **Pergunte por números:** *"Como estão as vendas hoje em relação a ontem?"* O NAOTA consulta a conexão certa e responde com números reais e uma ou duas sugestões.
- **Entregue um arquivo:** solte um documento ou uma nota. O NAOTA resume, tira os pontos principais, coloca na Wiki e sugere os próximos passos.
- **Passe um trabalho:** em **Tasks**, aperte **Give Naota a task** (Dar uma tarefa ao Naota) e escreva algo como *"resuma as vendas desta semana, ache o estoque parado e escreva três posts para girar esse estoque"*. Ele planeja, executa e traz o resultado.
- **Crie um lembrete:** *"todo dia útil às 8:30, me lembre de conferir a verba de anúncios"*. Diga no chat; ele aparece na lista de tarefas recorrentes da página Tasks.
- **Use a voz:** aperte o microfone, ou ligue o modo mãos livres, e fale.

## Configurações no .env

O NAOTA roda com todas as linhas vazias. Copie `env.example` para `.env` e adicione só o que precisar. Cada variável está explicada em [docs/en/16-env-configuration.md](../../en/16-env-configuration.md).

| Variável | O que faz | Padrão |
|---|---|---|
| `NAOTA_HOST` | Endereço onde escuta. `127.0.0.1` = só esta máquina, `0.0.0.0` = aberto para a rede | `127.0.0.1` |
| `NAOTA_PORT` | Porta | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` ou `0` para forçar o login ligado ou desligado (por padrão fica ligado quando o servidor é público) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Cria o administrador no deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Nomes de host extras aceitos (protege contra CSRF e DNS rebinding) | localhost + seu domínio |
| `NAOTA_STATE_DIR` | Onde ficam configurações, sessões e a chave de criptografia | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | A pasta que guarda todos os cérebros | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` desliga os plugins que você mesmo adicionou (eles rodam Python de verdade no servidor) | *(ligado)* |
| `TTS_VOICE` / `TTS_RATE` | Qual voz do Edge TTS fala, e em que velocidade | `en-US-EmmaMultilingualNeural` / `+5%` |

## Segurança

- Num servidor público, nada funciona antes do login, porque o cérebro tem todos os direitos na máquina.
- 2FA com app autenticador, limite de tentativas erradas, senhas de 8 caracteres ou mais, cookies `Secure` com HTTPS e sessões que expiram em 30 dias.
- Pedidos de gravação vindos de uma origem desconhecida são recusados (proteção contra CSRF e DNS rebinding).
- Chaves de API, tokens OAuth e tokens de bots no `settings.json` são criptografados com uma chave única de cada máquina.
- Os plugins que você adiciona carregam por padrão, mas cada um fica desligado até você ligar no app. `NAOTA_ENABLE_USER_PLUGINS=false` desliga todos.
- Os níveis de permissão das conexões são aplicados pelo próprio NAOTA, não deixados para o modelo. Uma conta só de leitura não pode enviar, pagar nem publicar.

Achou uma falha de segurança? Siga o [SECURITY.md](../../../SECURITY.md) em vez de abrir uma issue pública.

## Atualizações

No app, aperte o número da versão no canto inferior esquerdo para abrir **Releases** e depois aperte **Update right away**. Aparece uma barra de progresso, e você pode voltar atrás se a versão nova der problema. Numa VPS: `cd naota && ./update.sh` baixa a imagem nova e reinicia. Seus dados nos volumes ficam.

## Quando algo dá errado

| O que você vê | O que fazer |
|---|---|
| A página Models diz que falta um CLI, mas você instalou | **Reinicie o NAOTA.** O programa em execução ainda tem o PATH antigo. |
| A porta 7777 está ocupada e a versão nova não sobe | Pare a antiga primeiro (`stop-naota.bat`, ou encerre o processo) e inicie de novo. |
| A Hostinger não consegue baixar a imagem | Deixe o pacote do GHCR como **Public** e espere o build no GitHub terminar. |
| Um cérebro diz que não está logado | Vá em **Models**, abra o cartão desse provedor e faça login. |

Mais soluções em [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md).

## O que tem neste repositório

```
naota/
├── server/          # O backend: cérebros, conexões, tarefas de fundo, canais, memória
├── dashboard/       # As telas (JavaScript simples, sem build)
│   └── i18n/        # Textos das telas, um arquivo JSON por idioma
├── brains/          # Todos os Second Brains (o primeiro é brains/Brain Default)
├── system/          # Vem com o app: plugins embutidos, habilidades do sistema, lista de conexões
├── docs/            # Guias: inglês em docs/en/, traduções em docs/i18n/
├── tests/           # Testes em Python e JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # scripts de instalação e atualização
├── Dockerfile, docker-compose*.yml      # a configuração dos contêineres
└── CLAUDE.md        # O prompt de sistema com que o NAOTA roda
```

## Idiomas

| Parte | Idiomas |
|---|---|
| **Respostas do NAOTA** | Qualquer idioma. Ele responde no idioma em que você escreve, ou no que você fixar em Preferences |
| **Telas e mensagens do servidor** | 🇬🇧 English · 🇻🇳 Tiếng Việt, escolhido por dispositivo até você escolher um |
| **Lista de conexões, plugins, arquivos iniciais de um cérebro novo** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Esta página e o guia rápido** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Guias completos** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Um idioma novo precisa de dados, não de código: uma entrada em `server/lang_registry.py` e um `dashboard/i18n/<code>.json`, mais `system/mcp-catalog.<code>.json` se quiser. O que ainda não foi traduzido aparece em inglês. Quer ajudar? Veja o [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations).

## Como ajudar

Relatos de bugs, ideias, traduções e pull requests são bem-vindos, em inglês ou vietnamita.

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): monte uma cópia de desenvolvimento, rode os testes (`python tests/run.py`) e siga o estilo do código.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): como as peças se ligam, com um mapa dos módulos do servidor.
- [Formulários de issue](https://github.com/vuongtex/naota/issues/new/choose): relate um bug, peça uma função, ofereça uma tradução.

Siga o [Código de Conduta](../../../CODE_OF_CONDUCT.md) e relate problemas de segurança em particular, como explica o [SECURITY.md](../../../SECURITY.md).

Se o NAOTA ajuda você, uma ⭐ no repositório ajuda outras pessoas a encontrá-lo.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Licença

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Todos os direitos reservados. Membros da comunidade NAOTA podem baixar, instalar e usar o NAOTA de graça. Veja [LICENSE](../../../LICENSE).

O NAOTA conversa com cérebros e ferramentas feitos por outros: [Claude Code](https://claude.com/claude-code) e o [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) da Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) da OpenAI, [Grok Build](https://x.ai) da xAI, [Antigravity](https://antigravity.google) do Google, e as APIs de [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) e [Ollama](https://ollama.com). Todas as conexões rodam sobre o [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Feito com ☕ no Vietnã por <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
