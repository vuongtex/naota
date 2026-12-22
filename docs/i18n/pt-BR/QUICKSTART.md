<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - Início rápido

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · [हिन्दी](../hi/QUICKSTART.md) · **Português** · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> Este guia de início rápido foi traduzido automaticamente do original em inglês.

Esta página leva você do zero a um NAOTA funcionando em poucos minutos. Cada recurso tem um guia próprio em [docs/en/](../../../docs/en/README.md).

## Computador pessoal (Windows, macOS) - baixe o instalador

Num computador que você usa todo dia, o NAOTA se instala como um app comum. Você executa um arquivo e, dali em diante, um ícone do NAOTA abre o programa. O instalador verifica o que a máquina já tem (Git, Python, Node, os cérebros de IA) e acrescenta só o que falta.

- **Windows 10/11:** baixe o [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), dê dois cliques nele e vá clicando em Next. Cada etapa da instalação aparece dentro da própria janela do Setup, sem nenhuma janela preta extra, e o processo todo leva alguns minutos. No fim você tem um ícone do NAOTA na Área de Trabalho e no menu Iniciar.
- **macOS 11 ou mais recente:** abra o **Terminal** (no Launchpad, digite Terminal), cole a linha abaixo e aperte Enter. Instalado desse jeito, o app não gera nenhum aviso do macOS:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  O script baixa o NAOTA, coloca o **NAOTA** em **Applications** e conclui a instalação nessa mesma janela do Terminal. Ele pode pedir uma vez uma conta de admin do NAOTA e a senha do seu Mac. Depois, abra o NAOTA pelo Launchpad.

  Também dá para usar um arquivo: baixe o [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), abra, arraste o **NAOTA** para **Applications** e inicie pelo Launchpad. O app ainda não tem assinatura de Apple Developer ID, então o macOS recusa a primeira abertura; veja as dicas sobre "bloqueio" mais abaixo para liberar.

O ícone abre o NAOTA numa janela só dele, sem barra de endereço. O NAOTA também inicia sozinho quando o computador liga, e o botão **Update** dentro do app funciona como em qualquer outra instalação. Seus dados ficam na pasta `Naota` dentro da sua pasta de usuário, e remover o app não apaga essa pasta.

**Windows: o caminho sem tela de aviso (recomendado).** O instalador do Windows ainda não tem assinatura de código, então o navegador o bloqueia no primeiro download. Um comando de uma linha busca o mesmo instalador, com o logo do NAOTA, sem esse bloqueio. Aperte Iniciar, digite `PowerShell`, abra, cole esta linha e aperte Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

Quando o download pelo navegador foi bloqueado:
- O Edge ou o Chrome diz "Naota-Setup.exe isn't commonly downloaded" e não guarda nada: na lista de Downloads, passe o mouse sobre essa linha, clique nos três pontos, escolha **Keep**, depois **Show more** e **Keep anyway**.
- O Windows diz "Windows protected your PC": clique em **More info** e depois em **Run anyway**.
- O antivírus remove o arquivo, ou o Windows bloqueia e não oferece **Run anyway** (o Smart App Control está ligado): deixe o .exe de lado. Instale o [Git](https://git-scm.com/download/win), abra o PowerShell, cole esta linha e aperte Enter. Quando terminar, o NAOTA fica em http://localhost:7777 e inicia junto com o computador:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- O macOS se recusa a abrir o app: abra **System Settings → Privacy & Security**, role até o final, clique em **Open Anyway** e inicie o NAOTA de novo.

## Opção 1 - Uma VPS da Hostinger com Docker Manager (um clique)

> 🛒 **Ainda não tem VPS?** [Uma VPS da Hostinger está disponível aqui](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Ela vem com o Docker Manager, que instala o NAOTA com um clique. Quando a VPS estiver pronta, siga os passos abaixo.

1. No hPanel, vá em VPS → **Docker Manager** → **Compose** → **Compose from URL**.
2. Cole este endereço:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (Opcional, para um domínio com HTTPS) coloque isto na caixa **Environment**:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (O hostname aparece em hPanel → VPS, por exemplo `naota.srv1234567.hstgr.cloud`.)
4. Clique em **Deploy** e aguarde de 1 a 3 minutos. Depois o botão **Open** (ou `https://<DOMAIN_NAME>`) abre o app.
5. A primeira tela pede que você crie uma conta de admin. Em seguida, faça login no Claude Code uma vez pelo terminal do container: `claude auth login --claudeai`.

Numa VPS com **Ubuntu 26**, ou num sistema limpo sem o Traefik da Hostinger, cole o mesmo endereço e, se preferir, deixe `DOMAIN_NAME` vazio. O botão **Open** então leva você para `https://naota.srvXXXX.hstgr.cloud` ou `https://srvXXXX.hstgr.cloud`, e **Preferences → Domain** avisa quando esse endereço estiver no ar. O container `naota-gateway` da stack obtém um certificado HTTPS para o `DOMAIN_NAME` desde que as portas 80 e 443 estejam livres, então libere as duas no firewall.

Para atualizar: clique em **⬆ Update right away** na página Releases do app, ou em **Redeploy** no Docker Manager (a imagem é `:latest` com `pull_policy: always`). Nos dois casos, os dados do cérebro continuam no volume dele.

## Opção 2 - Docker em qualquer computador ou VPS

> 🛒 **Procurando uma VPS?** Esta opção também roda numa [VPS da Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

```
docker compose -f docker-compose.yml up -d
```
Depois abra http://localhost:7777. Acrescente `-f docker-compose.https.yml` ao comando para ter HTTPS via Caddy.

## Opção 3 - Direto no Windows, sem Docker

1. Instale o Python 3.12 e o Node 22.
2. Rode `setup.bat` uma vez na pasta do projeto. Ele cria o .venv, instala as dependências e também instala os dois motores CLI, Claude Code e Codex.
3. Rode `start-naota.bat` para iniciar o NAOTA em segundo plano e `stop-naota.bat` para parar.
4. Acesse http://localhost:7777 no navegador.

## Depois de iniciar

- **Escolha um motor e um modelo** na página **Models** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama).
- **Conecte seus dados** (PDV, anúncios, agenda, Zalo...) na página **Connections**, para que os relatórios usem números reais. Veja [docs/09](../../../docs/en/09-connections-and-business-data.md).
- **Faça backup do cérebro no GitHub** na página **Memory**, para não perder dados. Veja [docs/18](../../../docs/en/18-github-backup.md).
- **Acompanhe o consumo de tokens** na aba **Amount used** de **Preferences**. Veja [docs/23](../../../docs/en/23-usage-and-cost.md).

## Todos os guias

O [docs/en/README.md](../../../docs/en/README.md) lista um guia por recurso: chat e voz, grafo de conhecimento, skills, agentes, workflows, jobs recorrentes, Kanban, autoaprendizado, conexões, Telegram, Zalo, plugins, segurança, backup e mais. Os guias em vietnamita estão em [docs/README.md](../../../docs/README.md).

## Problemas frequentes

- **O botão Update não faz nada na Hostinger.** Ele depende do container `naota-watchtower`, que vem na stack. Se a stack mostrar "Partially running", leia o log desse container. Se não tiver conserto, atualize com **Redeploy** no Docker Manager.
- **O ChatGPT/Codex responde "model not supported".** Escolha um modelo do Codex na página Models, como `gpt-5.5`. `gpt-5-mini` e `gpt-4o` são modelos de API, e uma conta do Codex não consegue rodá-los.
- Qualquer outra coisa: [docs/17 - Solução de problemas](../../../docs/en/17-troubleshooting.md).
