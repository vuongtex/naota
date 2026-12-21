<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA लोगो">

# NAOTA

### आपका अपना self-hosted AI agent, जिसका ब्रेन बदला जा सकता है, और साथ में एक Second Brain जो रोज़ थोड़ा और समझदार होता है।

इसे अपने laptop या किसी छोटे VPS पर चलाइए। इससे बोलकर बात कीजिए। Claude, ChatGPT, Grok, Gemini या 15 providers में से कोई भी लगाइए, provider बदलने पर भी आपके सारे tools साथ रहते हैं, और रात में जब आप सो रहे हों तब यह background में काम करता रहता है।

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<b>🌐 12 भाषाओं में उपलब्ध</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<a href="../vi/README.md"><img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt"></a>
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी">
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · 🇮🇳 **हिन्दी** · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 अनुवाद में मदद करें](../../../CONTRIBUTING.md#translations)

[क्विक स्टार्ट](#-क्विक-स्टार्ट) · [Naota क्यों](#-naota-क्यों) · [ब्रेन](#-15-ब्रेन-एक-toolkit) · [फ़ीचर्स](#-फ़ीचर्स) · [इंस्टॉल](#-इंस्टॉलेशन) · [Docs](../../en/README.md)


</div>

> 🌍 यह पेज अंग्रेज़ी README का अपने-आप तैयार किया गया (automatic) अनुवाद है। आप जिस भाषा में लिखेंगे, Naota उसी भाषा में जवाब देगा; इंटरफ़ेस अभी अंग्रेज़ी और वियतनामी में आता है। पूरा documentation अंग्रेज़ी में है ([docs/en](../../en/README.md))। अनुवाद में सुधार भेजना चाहें तो स्वागत है ([CONTRIBUTING](../../../CONTRIBUTING.md#translations))।

---

## ⚡ क्विक स्टार्ट

**सबसे आसान तरीका: इसे अपने ही AI से इंस्टॉल करवाइए।** इस repo का link अपनी मशीन पर Claude Code या Codex को दीजिए और कहिए *"मेरे लिए NAOTA इंस्टॉल कर दो"*। उसे बस एक command चलानी होती है:

| मशीन | एक command से सब कुछ इंस्टॉल |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

इसके बाद **http://localhost:7777** खोलिए। Installer Python, subscription वाले चारों CLI ब्रेन (`claude`, `codex`, `agy`, `grok`) और एक `.env` तैयार करता है, फिर server चालू कर देता है। हर ब्रेन में sign in आप **dashboard के Models पेज पर** करते हैं, अब commands टाइप करने की ज़रूरत नहीं।

> [!NOTE]
> Naota पहले से चल रहा था और आपने उसके **बाद** कोई नया CLI इंस्टॉल किया? तो **Naota को restart कीजिए।** चलता हुआ process वही PATH रखता है जो शुरू होते समय था, इसलिए बाद में इंस्टॉल हुआ CLI उसे दिखता नहीं।

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="चलता हुआ terminal: एक लाइन वाला installer Python, subscription वाले चारों CLI ब्रेन और एक .env तैयार करता है, फिर बताता है कि Naota http://localhost:7777 पर चल रहा है">
</p>

---

## 🤔 Naota क्यों?

NAOTA कोई chatbot **नहीं** है। यह एक **self-hosted agentic AI** है जो आपकी अपनी मशीन या VPS पर चलता है: फ़ाइलें पढ़ता और लिखता है, MCP के ज़रिए tools चलाता है, skills चलाता है, background में काम कतार में लगाता है और खुद के लिए schedule बनाता है। यह सब एक **आवाज़ से चलने वाले dashboard** के पीछे है, जिसके साथ एक **Second Brain** (memory + wiki) है जो समय के साथ ज्ञान जमा करता जाता है।

### वह lock-in जिसकी चेतावनी कोई नहीं देता

कोई एक AI app चुनिए और साल भर उसे रोज़ इस्तेमाल कीजिए। फिर देखिए उसके अंदर क्या-क्या जमा हो गया है:

- **सैकड़ों बातचीत**, जिनमें रास्ते में लिए गए फ़ैसले और समझा गया context दर्ज है।
- **Memory** कि आप कौन हैं, कैसे काम करते हैं और आपका business क्या बेचता है।
- **Custom instructions, assistants और projects**: ऐसी जानकारी जिसे ठीक करने में आपने घंटों लगाए।
- **Automations और agents** जो सिर्फ़ उसी एक platform पर चलते हैं।

यह सब vendor के servers पर है, vendor के ही format में। फिर किसी और जगह कोई बेहतर model आता है। आप उसे आज़मा सकते हैं, पर अपना काम साथ नहीं ले जा सकते: नया app आपके बारे में कुछ नहीं जानता, आपकी instructions वहाँ नहीं पहुँचतीं, और आपका इतिहास पीछे छूट जाता है। Export अगर मिलता भी है, तो आम तौर पर वह chat logs का ढेर होता है, ऐसी memory नहीं जिसे कोई दूसरा tool इस्तेमाल कर सके।

तो आप वहीं रुके रहते हैं। इसलिए नहीं कि पुराना model अब भी सबसे अच्छा है, बल्कि इसलिए कि छोड़ने का मतलब है शून्य से शुरू करना। और जब vendor दाम बढ़ाता है, limits कम करता है, किसी model को बंद करता है या आपका account lock करता है, तब आपके पास कोई plan B नहीं होता।

### Naota इसे उलट देता है: model किराए पर, ब्रेन आपका

Naota में model एक ऐसा पुर्ज़ा है जिसे बदला जा सकता है। आप जो कुछ भी बनाते हैं वह आपके पास रहता है, ऐसी फ़ाइलों के रूप में जिन्हें आप खोल सकते हैं:

| आप क्या बनाते हैं | वह कहाँ रहता है | Format |
|---|---|---|
| **बातचीत** | आपकी अपनी मशीन या VPS पर `conversations.db`, जवाब किसी भी ब्रेन ने दिया हो, सब एक ही जगह | SQLite, पूरे टेक्स्ट में खोज के साथ |
| **आपके बारे में memory** | आपके ब्रेन में `memory/`: `MEMORY.md` और हर तथ्य के लिए एक फ़ाइल | Markdown |
| **ज्ञान** | आपके ब्रेन के Wiki और Sources फ़ोल्डर | Markdown, Obsidian के साथ चलने वाला |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agents और workflows** | `agents/*.md`, `workflows/*.md` | Front matter वाला Markdown |
| **Loops और reminders** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

इससे आपको क्या मिलता है:

- **नया model आया? Models पेज पर बदलिए और काम जारी रखिए।** वह वही memory पढ़ता है, वही skills, agents और workflows चलाता है, और MCP Hub के ज़रिए वही connections इस्तेमाल करता है। न कुछ migrate करना, न कुछ दोबारा बनाना।
- **एक साथ कई ब्रेन चलाइए।** बातचीत के लिए एक तेज़ model, background काम के लिए एक सस्ता model, निजी notes के लिए मशीन पर चलने वाला Ollama model, और सब एक ही ब्रेन पर काम करते हैं।
- **Naota के बिना भी पढ़ा जा सकता है।** आपका ब्रेन markdown फ़ाइलों का एक फ़ोल्डर है। उसे Obsidian या किसी भी editor में खोलिए। अगर कल Naota न भी रहे, तो आपका ज्ञान सादे टेक्स्ट में वहीं मिलेगा।
- **Version के साथ और कहीं भी ले जाने लायक।** हर सीखने का दौर एक git commit है जिसे एक tap में वापस लिया जा सकता है, और पूरा ब्रेन आपके अपने private GitHub repo से sync हो सकता है, जिसे laptop और VPS दोनों इस्तेमाल करते हैं।
- **आपका data आपके hardware पर रहता है।** बीच में कोई Naota cloud नहीं है। Request सिर्फ़ उसी model provider के पास जाती है जिसे आपने उस काम के लिए चुना है, और मशीन पर चलने वाले Ollama model के साथ तो वह आपकी मशीन से बाहर ही नहीं जाती।

### Naota और एक आम chatbot की तुलना

| | एक आम chatbot | **NAOTA** |
|---|---|---|
| **ब्रेन** | एक ही model से बंधा, हर message पर एक stateless API call | **बदला जा सकता है**: 15 providers, हर एक के साथ पूरे tools, MCP, skills और sessions, Ollama के ज़रिए आपकी अपनी मशीन पर चलने वाले models समेत |
| **Memory** | हर session के बाद भूल जाता है | **एक जीता-जागता Second Brain** जो आपको याद रखता है और हर बातचीत के साथ और गहरा होता है |
| **Data** | गढ़ा हुआ, या है ही नहीं | आपके जोड़े गए connections (sales, ads, calendar, email, messaging) से **असली आँकड़े** |
| **काम** | जवाब देता है, फिर इंतज़ार करता है | **Background loops, reminders और AI से चलने वाली task queue**, जो आपको नतीजे बताती है |
| **Interface** | एक chat box | Dashboard + knowledge graph + **हाथ लगाए बिना आवाज़** + Telegram, Slack, WhatsApp, Zalo + एक CLI |
| **आपका काम** | vendor के servers पर, vendor के format में रह जाता है | **आपकी मशीन पर सादी फ़ाइलें**: history, memory, skills, agents और workflows किसी भी नए model के साथ चलते हैं |
| **Deployment** | किसी और का cloud | **Self-hosted**: एक click में [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX), Docker, या कोई भी VPS |

> 💡 **सोच यह है: क्षमता Naota में रहती है, model में नहीं।** हर ब्रेन को एक ही साझा connection hub (MCP Hub) के ज़रिए वही toolbox मिलता है। Claude से Gemini पर जाने में आपका कुछ नहीं जाता, सिवाय shell access के, जो सिर्फ़ CLI engines के पास होता है।

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="चलता हुआ diagram: एक chat message Naota में जाता है, जो काम पूरा करने वाला सबसे छोटा tool चुनता है, सीधे जवाब देने से लेकर task कतार में लगाने, agent, workflow, reminder या loop बनाने तक">
</p>

---

## 🧠 15 ब्रेन, एक toolkit

**Models** पेज पर ब्रेन चुनिए और जब चाहें बदल दीजिए। Naota आज **15 providers** को support करता है।

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="चलता हुआ diagram: बीच में Naota core और उसके चारों ओर उसका toolkit (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins), ब्रेन बारी-बारी से जुड़ते हैं और हर tool जलता रहता है">
</p>

| ब्रेन | भुगतान कैसे | Shell, web, sub-agents |
|---|---|---|
| **Claude Code** | आपका Claude plan, या Anthropic API key | ✅ |
| **ChatGPT** (Codex के ज़रिए) | आपका ChatGPT plan | ✅ |
| **Grok Build** | आपका SuperGrok या X Premium+ plan | ✅ |
| **Antigravity CLI** | आपका Google plan (Antigravity IDE वाले ही models, Claude समेत) | Shell ✅ |
| **OpenRouter** | API key (एक key के पीछे सैकड़ों models) | Naota tools के ज़रिए |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | Naota tools के ज़रिए |
| **Ollama Cloud** · **इसी मशीन पर Ollama** | API key, या अपने hardware पर मुफ़्त | Naota tools के ज़रिए |
| **कोई भी OpenAI-compatible या Anthropic-compatible endpoint** | वह endpoint या reseller जो माँगे | Naota tools के ज़रिए |
| **Muse** (Meta, Muse Gateway के ज़रिए) | आपके Muse accounts, paste की गई cookie से जुड़े (अनौपचारिक) | Naota tools के ज़रिए |

हर ब्रेन आपके जुड़े MCP servers चला सकता है, ब्रेन पढ़ और लिख सकता है, skills चला सकता है, Kanban काम कतार में लगा सकता है, और agents, workflows, loops और reminders बना सकता है। CLI engines इसके अलावा **shell commands** चलाते हैं, **web से पेज लाते और खोजते हैं**, और **एक साथ कई sub-agents** शुरू करते हैं।

> [!WARNING]
> **Subscription से background काम करवाने से पहले एक बात।** Anthropic, Claude Pro/Max को Claude Code के **आम निजी इस्तेमाल** तक सीमित रखता है। लगातार background में चलना (loops, reminders, Kanban jobs, chatbots), VPS पर चलाना, या कई लोगों का एक ही account बाँटना इस दायरे से बाहर है, इसलिए account **lock होने** का जोखिम है, हालाँकि Naota में अब तक ऐसा कोई मामला सामने नहीं आया। अगर आपके साथ ऐसा हो, तो कृपया [Issues](https://github.com/vuongtex/naota/issues/new/choose) के ज़रिए developer को बताइए। Naota आपका login token कभी नहीं पढ़ता: वह असली `claude` binary चलाता है, पर इससे चौबीसों घंटे background में चलाना जायज़ नहीं हो जाता। सुरक्षित रहने के लिए Models पेज पर Claude Code को **API key** पर चलाइए, या **background काम वाले model** को किसी दूसरे provider पर लगाइए। यही सावधानी xAI plan पर भी लागू है। देखें `server/claude_auth.py`।

---

## ✨ फ़ीचर्स

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="चलता हुआ knowledge graph: notes और links एक-एक करके दिखते हैं, और Second Brain कुछ notes से बढ़कर हज़ार से ज़्यादा notes तक पहुँचता है">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ इससे बात कीजिए
- **हाथ लगाए बिना आवाज़**: आप बोलिए, Naota सुनता है और बोलकर जवाब देता है (default में मुफ़्त Edge TTS, या OpenAI और ElevenLabs)।
- **Chat sessions** जिन्हें आप save कर सकते हैं, दोबारा खोल सकते हैं और पूरे टेक्स्ट में खोज सकते हैं। लंबे sessions काटे नहीं जाते, उन्हें छोटे सारांश में समेट दिया जाता है।
- **Telegram, Slack, WhatsApp, Zalo, एक CLI और एक web dashboard**, सब एक ही Naota से बात करते हैं ([Slack और WhatsApp का setup](../../en/29-slack-whatsapp.md))।
- **कोई भी भाषा**: आप जिस भाषा में लिखते हैं, Naota उसी में जवाब देता है। Interface अंग्रेज़ी और वियतनामी में आता है।

### 🧠 सब कुछ याद रखिए
- **Second Brain**: एक markdown vault (Obsidian के साथ चलने वाला), जिसमें लंबे समय की memory, एक Wiki और कच्चे Sources हैं।
- `[[wikilink]]` से जुड़े आपके notes का **knowledge graph**, एक हल्के canvas पर जो offline भी चलता है।
- **खुद सीखना**: हर बातचीत के बाद Naota उसमें से memories, wiki का ज्ञान और skills निकालता है। हर सीखने का दौर एक git commit है, इसलिए उसे **एक tap में वापस लिया जा सकता है**।
- **GitHub पर backup**: हर ब्रेन का एक private repo के साथ दोनों तरफ़ sync, जिसे laptop और VPS दोनों इस्तेमाल करते हैं।

</td>
<td width="50%" valign="top">

### ⚙️ आप सोइए, यह काम करेगा
- **Tasks (Kanban)**: सीधे शब्दों में एक लक्ष्य सौंप दीजिए। AI spec लिखता है, काम करने वाला चुनता है, उसे background में चलाता है और सिर्फ़ गड़बड़ होने पर आपको बुलाता है।
- **Loops और reminders**: तय अंतराल, घड़ी के किसी समय या cron expression पर चलने वाले background jobs, जो अपना काम खुद जाँचते हैं।
- **Agents और workflows**: अपनी memory वाले विशेषज्ञ assistants, जिन्हें जाँच के साथ कई चरणों वाले workflows में जोड़ा जा सकता है।
- **Chatbots**: किसी agent को उसके अपने Telegram, Slack, WhatsApp, Lark या Zalo bot पर अपने ग्राहकों के सामने रखिए, साथ में एक साझा inbox जिसमें आप बातचीत अपने हाथ में ले सकते हैं।

### 🔌 कुछ भी जोड़िए
- **MCP connection store**, हर service के लिए कई accounts और तीन permission levels के साथ, जिन्हें Naota **सख़्ती से लागू करता है**।
- **Skills और plugins**: एक फ़ोल्डर डालिए और हर engine के लिए नई जानकारी (skill) या एक native Python tool (plugin) जुड़ जाता है।
- **Image generation**, उसी ChatGPT plan पर जिसमें आप पहले से sign in हैं।
- **Usage tracking**: हर दिन और हर provider के हिसाब से tokens और खर्च, अलग-अलग दिखाकर कि क्या आपने टाइप किया और क्या अपने-आप चला।

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="रात में चलता हुआ Kanban board: tasks अपने-आप Queued से Running, Review और Done में जाते हैं, और सुबह Telegram पर एक report पहुँच जाती है">
</p>


## 🏗️ यह कैसे काम करता है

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

- **Backend:** `server/` में Python FastAPI: engines (`claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`), tools (`mcp_hub.py`, `mcp_store.py`, `plugins_host.py`), background काम (`tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`), भाषा और locale (`lang.py`, `lang_registry.py`, `localefmt.py`)।
- **Frontend:** `dashboard/` में सादा HTML/CSS/JS। न कोई framework, न build step, इसलिए छोटे VPS पर भी हल्का रहता है। Interface के strings `dashboard/i18n/` में हैं।
- **Second Brain:** `brains/<brain name>/` में एक markdown vault।

---

## 🚀 इंस्टॉलेशन

> [!IMPORTANT]
> Naota मशीन पर **पूरे अधिकारों** के साथ एक AI ब्रेन चलाता है। जब यह public तौर पर चलता है (Docker, VPS, Hostinger), तो Naota **खुद ही login ज़रूरी कर देता है**: app खोलते ही account बनाने या sign in करने की screen आती है, और password के बिना कोई इसे नहीं चला सकता।

<details open>
<summary><b>विकल्प 1: Hostinger Docker Manager (domain + HTTPS, एक click में)</b></summary>

> 🛒 **अभी VPS नहीं है?** [यहाँ से Hostinger VPS लीजिए](https://www.hostinger.com?REFERRALCODE=VUONGTEX)। उसमें Docker Manager पहले से होता है, इसलिए Naota एक click में इंस्टॉल हो जाता है। VPS तैयार होते ही नीचे के चरणों पर लौट आइए।

Hostinger VPS → **Docker Manager → Compose → URL** → Hostinger वाली फ़ाइल paste कीजिए और **Deploy** दबाइए:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** box में सिर्फ़ तीन fields चाहिए: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, और चाहें तो `NAOTA_AUTO_UPDATE` (इसे `true` रखने पर Naota रोज़ खुद को update करता है)।

`DOMAIN_NAME` भरिए ताकि Hostinger का Traefik HTTPS दे सके:
- **मुफ़्त link** (domain खरीदने की ज़रूरत नहीं): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud` (hostname hPanel → VPS में मिलता है, जैसे `naota.srv1234567.hstgr.cloud`)।
- **आपका अपना domain:** `DOMAIN_NAME=example.com` और एक A record को VPS के IP पर point कीजिए।

Certificate के लिए 1-3 मिनट रुकिए, फिर `https://<DOMAIN_NAME>` खोलिए। VPS पर Traefik नहीं है (सादी Ubuntu 26 image)? वही link इस्तेमाल कीजिए: साथ आने वाला `naota-gateway` (Caddy) ports 80/443 खाली होने पर खुद certificate ले लेता है।

**तीन काम, सिर्फ़ एक बार:**
1. **GHCR image को Public कीजिए:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**।
2. **Admin account बनाइए:** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` भरिए (सुझाया गया तरीका), या deploy के तुरंत बाद app खोलकर खुद बनाइए। जब तक कोई admin नहीं है, link सबसे पहले खोलने वाला उसे बना सकता है। फिर **2FA चालू कीजिए** ([सुरक्षा और accounts](../../en/14-security-and-accounts.md))।
3. **Models** पेज पर **किसी ब्रेन में sign in कीजिए**।

पूरी जानकारी और समस्याओं का हल: [DEPLOY.en.md](../../../DEPLOY.en.md)।

</details>

<details>
<summary><b>विकल्प 2: किसी भी VPS पर Docker (clone की ज़रूरत नहीं)</b></summary>

> 🛒 **VPS चाहिए?** यह विकल्प [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) पर भी चलता है।

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777` खोलिए और तुरंत admin का username और password सेट कीजिए (कम से कम 8 अक्षर), या environment में पहले से `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` रख दीजिए। फिर 2FA चालू कीजिए।

बिना domain के बाहर से पहुँच: `docker compose --profile tunnel up -d`, फिर `docker compose logs tunnel | grep trycloudflare` एक HTTPS link दिखाता है।

</details>

<details>
<summary><b>विकल्प 3: Linux या macOS, बिना Docker</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

यह script Python, Node और CLI ब्रेन इंस्टॉल करता है, एक venv बनाता है, boot पर शुरू होने वाली service register करता है और address दिखा देता है।

🍎 **macOS पर इसे app की तरह खोलिए:** `NAOTA.app` (या `Start NAOTA.command`) पर double-click कीजिए। `./install.sh` Naota को login पर शुरू होने और dashboard खोलने के लिए सेट कर देता है (बंद करने के लिए: `./bin/naota-autostart.sh uninstall`)। पूरी जानकारी: [bin/README.md](../../../bin/README.md)।

</details>

<details>
<summary><b>विकल्प 4: Windows (निजी मशीन)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` एक ही बार में सब कर देता है: Python, venv और libraries, subscription वाले चारों CLI ब्रेन (`claude`, `codex`, `agy`, `grok`), `.env`, port 7777 खाली करना और server चालू करना। आख़िर में एक table दिखाता है कि कौन से ब्रेन तैयार हैं। `winget` न हो तो पहले Python 3.12 ("Add python.exe to PATH" पर tick करके) और Node.js LTS हाथ से इंस्टॉल कीजिए, फिर इसे दोबारा चलाइए।

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **इसे app की तरह खोलिए:** पहली बार चलाने के बाद **`NAOTA.bat`** पर double-click कीजिए। Server background में शुरू होता है और dashboard **अपनी अलग window** में खुलता है, जिसकी taskbar में अपनी जगह होती है। Installer Naota को login पर शुरू होने और dashboard खोलने के लिए सेट कर देता है (बंद करने के लिए: `naota-autostart.bat uninstall` या Settings का बटन)।

</details>

<details>
<summary><b>एक VPS पर कई Naota instances</b></summary>

हर instance के ब्रेन, settings और accounts पूरी तरह अलग रहते हैं। उनके बीच सिर्फ़ तीन values बदलती हैं: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`।

- **Hostinger:** `docker-compose.hostinger.yml` को दूसरे stack के रूप में फिर से deploy कीजिए और ये तीन fields भरिए।
- **खुद संभाला गया VPS:** पूरी मशीन के लिए साझा proxy `docker-compose.proxy.yml` एक बार चलाइए, फिर हर instance को `docker-compose.multi.yml` के साथ उसका अपना फ़ोल्डर दीजिए। Proxy नए instances को खुद ढूँढ लेता है और SSL भी खुद माँग लेता है।
- **Native:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`।

चरण-दर-चरण: [DEPLOY.en.md](../../../DEPLOY.en.md)।

</details>

### 🎬 पहली बार चलाना

Naota खोलिए, setup wizard आपके browser की भाषा में आपको हर कदम पर ले चलता है:

1. **Admin account**: public तौर पर चलाते समय ज़रूरी, ताकि अनजान लोग अंदर न आ सकें।
2. **ब्रेन चुनिए**: subscription से एक बार sign in कीजिए, या एक API key paste कीजिए। Claude Code वाले card पर **"Runs on"** switch है, जो आपके sign in किए हुए plan और Anthropic API key के बीच चुनता है।
3. **Model चुनिए**: बाद में provider बदलने पर कोई फ़ीचर नहीं जाता (सिवाय shell commands के, जो सिर्फ़ CLI engines के पास हैं)।
4. **Connections जोड़िए** (वैकल्पिक): **Connections** खोलिए, कोई service चुनिए और key paste कीजिए या QR code scan कीजिए। उसके बाद Naota उसी के असली आँकड़ों पर report देता है।

---

## 📖 Naota का इस्तेमाल

बाईं पट्टी पेजों को **6 समूहों** में बाँटकर सब एक साथ दिखाती है; सिर्फ़ **Advanced** मुड़ा रहता है, उसे खोलने के लिए उसके नाम पर click कीजिए। हर पेज की guide [docs/en/](../../en/README.md) में है।

| समूह | पेज | Guides |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat और आवाज़](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [File manager](../../en/05-file-manager.md) · [खुद सीखना](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agents और workflows), Teams, Chatbot, Skills | [Agents और workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [ग्राहकों से बातचीत](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [बार-बार चलने वाले jobs और reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections और business data](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models और engines](../../en/10-models-and-engines.md) · [शुरुआत](../../en/01-getting-started.md) · [सुरक्षा और accounts](../../en/14-security-and-accounts.md) · [Usage और खर्च](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

और भी: [Second Brain: memory, Wiki और INGEST](../../en/13-second-brain.md) · [GitHub backup](../../en/18-github-backup.md) · [Notes में Tasks और Dataview](../../en/19-tasks-and-dataview.md) · [Branding और custom domains](../../en/15-branding-and-domains.md) · [समस्याओं का हल](../../en/17-troubleshooting.md)

### कुछ चीज़ें आज़माकर देखिए

- **आँकड़े पूछिए:** *"आज की कमाई कल के मुक़ाबले कैसी है?"* Naota सही connection से पूछता है और असली आँकड़ों के साथ सुझाव भी देता है।
- **ज्ञान पचाइए:** कोई फ़ाइल या note डाल दीजिए। Naota उसका सार निकालता है, काम की बातें चुनता है, उन्हें Wiki में लिखता है और tasks सुझाता है।
- **Background काम सौंपिए:** **Tasks** → **+ Assign goal** → *"इस हफ़्ते की बिक्री का सार दो, धीमे बिकने वाला माल ढूँढो, उसे बेचने के लिए तीन captions लिखो"*। AI उसका spec बनाता है, चलाता है और नतीजा बताता है।
- **कुछ schedule कीजिए:** *"हर कामकाजी दिन सुबह 8:30 बजे मुझे ads का budget देखने की याद दिलाना"*, chat में या **Scheduled** पेज पर।
- **अपनी आवाज़ इस्तेमाल कीजिए:** mic दबाइए (या हाथ लगाए बिना वाला mode चालू कीजिए), बोलिए, और Naota बोलकर जवाब देगा।


## ⚙️ Configuration (`.env`)

हर लाइन खाली रह सकती है और Naota फिर भी चलता है। `env.example` → `.env` कॉपी कीजिए और जो चाहिए वह जोड़िए। हर variable की व्याख्या के साथ पूरी सूची [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) में है।

| Variable | मतलब | Default |
|---|---|---|
| `NAOTA_HOST` | सुनने का address। `127.0.0.1` = सिर्फ़ यही मशीन, `0.0.0.0` = public | `127.0.0.1` |
| `NAOTA_PORT` | Port | `7777` |
| `NAOTA_REQUIRE_LOGIN` | login ज़बरदस्ती चालू या बंद करने के लिए `1`/`0` (default: public पर bind होने पर चालू) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | deploy के समय admin बनाइए | - |
| `NAOTA_ALLOWED_HOSTS` | allow-list में अतिरिक्त hostnames (CSRF और DNS-rebinding से बचाव) | localhost + आपका domain |
| `NAOTA_STATE_DIR` | settings, sessions और encryption key कहाँ रहते हैं | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | सारे ब्रेन रखने वाला parent फ़ोल्डर | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` आपके अपने plugins बंद कर देता है (वे server के अंदर असली Python चलाते हैं) | *(चालू)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS की आवाज़ और रफ़्तार | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 सुरक्षा

- Public server पर कोई भी फ़ीचर चलने से पहले **login ज़रूरी है**, क्योंकि ब्रेन मशीन पर पूरे अधिकारों के साथ चलता है।
- **2FA (TOTP)**, login की कोशिशों पर सीमा, कम से कम 8 अक्षरों के passwords, HTTPS पर `Secure` cookies, और 30 दिन बाद ख़त्म होने वाले sessions।
- **CSRF और DNS-rebinding से बचाव**: किसी अनजान origin से आई हर लिखने वाली request ठुकरा दी जाती है।
- **Secrets encrypted रहते हैं** `settings.json` में (API keys, OAuth tokens, bot tokens), हर मशीन की अपनी key से।
- **आपके अपने plugins default में load होते हैं, पर हर plugin तब तक बंद रहता है जब तक आप app में उसे चालू न करें**; सबको बंद करने के लिए `NAOTA_ENABLE_USER_PLUGINS=false` सेट कीजिए।
- **Connection की permissions hub लागू करता है**, model नहीं: read-only account से कुछ भेजा, भुगतान या publish नहीं किया जा सकता।

कोई कमज़ोरी (vulnerability) मिली? Public issue खोलने के बजाय कृपया [SECURITY.md](../../../SECURITY.md) के अनुसार बताइए।

---

## 🔄 अपडेट करना

App में: **Settings → Updates → Update now**, progress bar के साथ, और नया build बिगड़ जाए तो पीछे लौटने (rollback) का बटन भी। VPS पर: `cd naota && ./update.sh` (नई image खींचता है और restart करता है; volumes में रखा आपका data बना रहता है)।

---

## 🩺 समस्याओं का हल

| लक्षण | क्या करें |
|---|---|
| Models पेज कहता है कि कोई CLI इंस्टॉल नहीं है, जबकि वह है | **Naota को restart कीजिए**: चलता हुआ process वही PATH रखता है जो शुरू होते समय था। |
| Port 7777 पहले से इस्तेमाल में है और नया build शुरू नहीं होता | पहले पुराना process रोकिए (`stop-naota.bat`, या PID को kill कीजिए), फिर दोबारा शुरू कीजिए। |
| Hostinger image pull नहीं कर पाता | GHCR package को **Public** कीजिए और GitHub Action का build पूरा होने तक रुकिए। |
| कोई ब्रेन कहता है कि वह sign in नहीं है | **Models** → उस provider का card → sign in। |

और जानकारी [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) में।

---

## 📂 Repository का ढाँचा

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

## 🌍 भाषाएँ

| क्या | आज की भाषाएँ |
|---|---|
| **Naota के जवाब** | कोई भी भाषा: आप जिस भाषा में लिखते हैं उसी में, या Settings में तय की गई भाषा में |
| **Dashboard और server के संदेश** | 🇬🇧 English · 🇻🇳 Tiếng Việt, हर device के हिसाब से: जब तक आप कोई भाषा न चुनें, हर browser को उसकी अपनी भाषा मिलती है |
| **Connection store, plugins, नए ब्रेन की शुरुआती फ़ाइलें** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README और quick start** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **पूरा documentation** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

नई भाषा जोड़ना data का बदलाव है, code का नहीं: `server/lang_registry.py` में एक entry और एक `dashboard/i18n/<code>.json`, और चाहें तो `system/mcp-catalog.<code>.json`। जो अभी अनुवाद नहीं हुआ, वह अंग्रेज़ी में दिखता है। मदद करना चाहें तो [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) देखिए।

---

## 🤝 योगदान

Bug reports, सुझाव, अनुवाद और pull requests, सबका स्वागत है, अंग्रेज़ी या वियतनामी में।

| यहाँ से शुरू कीजिए | इससे आपको क्या मिलता है |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | Setup, tests चलाना (`python tests/run.py`), code के नियम |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | हिस्से आपस में कैसे जुड़ते हैं, और server modules का नक्शा |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | Bug report, feature request, अनुवाद की पेशकश |

कृपया [Code of Conduct](../../../CODE_OF_CONDUCT.md) का पालन कीजिए, और सुरक्षा से जुड़ी समस्याएँ [SECURITY.md](../../../SECURITY.md) में बताए तरीके से निजी तौर पर बताइए।

अगर Naota आपके काम आया, तो repo पर एक ⭐ दूसरों को इसे ढूँढने में मदद करता है।

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 आभार

- **ब्रेन:** [Claude Code](https://claude.com/claude-code) और [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), और साथ में [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) और [Ollama](https://ollama.com) की APIs।
- **Tool standard:** [Model Context Protocol](https://modelcontextprotocol.io)। Naota का पूरा connection store इसी पर चलता है।
- Second Brain और digital Bullet Journal के तरीके।

## 📄 License

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai))। सर्वाधिकार सुरक्षित। NAOTA community के सदस्य NAOTA को मुफ़्त में डाउनलोड, इंस्टॉल और इस्तेमाल कर सकते हैं। देखें [LICENSE](../../../LICENSE)।


<div align="center">
<br>
वियतनाम में ☕ के साथ बनाया <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b> ने
</div>
