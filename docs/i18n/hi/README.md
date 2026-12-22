<!-- translated-from: README.en.md sha256:f76df17e2c7c -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA का लोगो">

# NAOTA

### अपने सर्वर पर चलने वाला AI agent. इसका ब्रेन बदल सकते हैं, और इसका Second Brain हर दिन कुछ नया सीखता है।

इसे अपने laptop पर या किसी छोटे VPS पर चलाइए। आप इससे बोलकर भी बात कर सकते हैं। Claude, ChatGPT, Grok, Gemini या 15 providers में से कोई भी जोड़िए। Provider बदलें, तब भी हर tool वैसा ही बना रहता है। आप सोते रहें, यह पीछे से काम करता रहता है।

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

[जल्दी शुरू करें](#-जल्दी-शुरू-करें) · [Naota ही क्यों](#-naota-ही-क्यों) · [ब्रेन](#-15-ब्रेन-औज़ार-वही) · [खूबियाँ](#-खूबियाँ) · [इंस्टॉल](#-इंस्टॉल-करने-के-तरीके) · [Docs](../../en/README.md)


</div>

> 🌍 यह पेज अंग्रेज़ी README से मशीन द्वारा बनाया गया अनुवाद है। Naota हर भाषा समझता है और उसी भाषा में जवाब देता है जिसमें आप लिखें। इसका इंटरफ़ेस अभी अंग्रेज़ी और वियतनामी में है। पूरी guides अंग्रेज़ी में पढ़िए: [docs/en](../../en/README.md)। अनुवाद बेहतर करना हो तो [CONTRIBUTING](../../../CONTRIBUTING.md#translations) देखिए।

---

## ⚡ जल्दी शुरू करें

**सबसे सरल रास्ता: अपने AI से ही इंस्टॉल करवा लीजिए।** अपनी मशीन पर Claude Code या Codex खोलिए। उसे इस repo का link दीजिए और लिखिए *"मेरे लिए NAOTA इंस्टॉल करो"*। उसे सिर्फ़ एक command चलाना होगा:

| मशीन | एक ही command, सब कुछ तैयार |
|---|---|
| **Linux / macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

फिर **http://localhost:7777** खोलिए। Installer ये चीज़ें लगाता है: Python, subscription पर चलने वाले चार CLI ब्रेन (`claude`, `codex`, `agy`, `grok`) और एक `.env` फ़ाइल। इसके बाद वह server चला देता है। हर ब्रेन में sign in **dashboard के Models पेज पर** होता है। अब कोई command टाइप नहीं करनी पड़ती।

> [!NOTE]
> क्या Naota चालू होने के **बाद** आपने कोई और CLI लगाया? तब **Naota को restart करें।** चालू process में PATH वही रहता है जो शुरू में था। इसलिए बाद में लगाया गया CLI उसे नहीं मिलता।

<p align="center">
<img src="../../assets/diagrams/install-terminal.svg" width="100%" alt="चलती हुई terminal की तस्वीर: एक लाइन का installer Python, चार subscription CLI ब्रेन और .env लगाता है, फिर लिखता है कि Naota http://localhost:7777 पर चालू है">
</p>

---

## 🤔 Naota ही क्यों?

NAOTA सिर्फ़ बात करने वाला chatbot **नहीं** है। यह एक **agentic AI है जिसे आप खुद host करते हैं**। यह आपकी मशीन या आपके VPS पर चलता है। यह फ़ाइलें पढ़ता और लिखता है। MCP से tools इस्तेमाल करता है। Skills चलाता है। काम को background की कतार में डालता है और अपना समय खुद तय करता है। यह सब एक **dashboard** से होता है जिसे **आवाज़ से चला सकते हैं**। साथ में एक **Second Brain** (memory + wiki) है, जिसमें समय के साथ ज्ञान बढ़ता जाता है।

### फँसने का खतरा, जिसके बारे में कोई नहीं बताता

मान लीजिए आप कोई एक AI app पूरे एक साल तक रोज़ चलाते हैं। फिर देखिए उसमें क्या-क्या इकट्ठा हो गया:

- **सैकड़ों chats**. इनमें आपके फ़ैसले और पूरी पृष्ठभूमि लिखी है।
- **Memory**: आप कौन हैं, आप कैसे काम करते हैं, आपका business क्या बेचता है।
- **Custom instructions, assistants और projects**: वह हुनर जिसे सेट करने में आपके घंटों लगे।
- **Automations और agents**, जो सिर्फ़ उसी platform पर चलते हैं।

यह सारा माल कंपनी के servers पर पड़ा है, और कंपनी के अपने format में है। फिर किसी दूसरी कंपनी का बेहतर model आता है। आप उसे चला कर देख सकते हैं। पर अपना काम उसमें नहीं ले जा सकते। नया app आपको नहीं जानता। आपकी instructions वहाँ नहीं जातीं। आपका पुराना इतिहास पीछे रह जाता है। कहीं export का विकल्प हो भी, तो उसमें बस chats का ढेर मिलता है। उसे कोई दूसरा tool memory की तरह नहीं पढ़ सकता।

इसलिए आप वहीं टिके रहते हैं। पुराना model सबसे अच्छा है, इसलिए नहीं। छोड़ते ही सब कुछ शून्य से शुरू करना पड़ेगा, इसलिए। फिर कंपनी दाम बढ़ा दे, सीमा घटा दे, model हटा दे या आपका account बंद कर दे, तो आपके पास दूसरा रास्ता नहीं बचता।

### Naota यह उल्टा कर देता है: model किराए पर लीजिए, ब्रेन आपका रहे

Naota में model एक पुर्ज़े जैसा है जिसे आप बदल सकते हैं। आपने जो कुछ बनाया, वह आपके पास रहता है। सब कुछ ऐसी फ़ाइलों में है जिन्हें आप खुद खोल सकते हैं:

| आपने क्या बनाया | कहाँ रखा है | किस रूप में |
|---|---|---|
| **बातचीत** | आपकी मशीन या VPS पर `conversations.db`. किसी भी ब्रेन ने जवाब दिया हो, सब यहीं जमा | SQLite, पूरे text में खोज सकते हैं |
| **आपके बारे में memory** | ब्रेन के अंदर `memory/`: एक `MEMORY.md` और हर बात के लिए अलग फ़ाइल | Markdown |
| **ज्ञान** | ब्रेन के Wiki और Sources फ़ोल्डर | Markdown, Obsidian में खुलता है |
| **Skills** | `skills/<name>/SKILL.md` | Markdown |
| **Agents और workflows** | `agents/*.md`, `workflows/*.md` | Markdown, ऊपर front matter के साथ |
| **Loops और reminders** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

आपको इससे क्या फ़ायदा है:

- **नया model निकला? Models पेज पर उसे चुनिए और काम चलता रहेगा।** नया model भी वही memory पढ़ता है। वही skills, agents और workflows चलाता है। MCP Hub से वही connections इस्तेमाल करता है। कुछ भी उठाकर ले जाना या फिर से बनाना नहीं पड़ता।
- **एक साथ कई ब्रेन लगाइए।** बातचीत के लिए एक ताकतवर model रखिए। पीछे के काम के लिए एक सस्ता model। निजी notes के लिए अपनी मशीन पर चलने वाला Ollama model। ये सब एक ही ब्रेन पर काम करते हैं।
- **Naota के बिना भी पढ़ सकते हैं।** आपका ब्रेन markdown फ़ाइलों से भरा एक फ़ोल्डर है। उसे Obsidian या किसी भी editor में खोल लीजिए। कल को Naota न रहे, तब भी आपका ज्ञान सादे text में बचा रहेगा।
- **हर बदलाव दर्ज, और कहीं भी ले जाइए।** हर बार कुछ सीखने पर एक git commit बनता है। उसे एक tap में पलट सकते हैं। पूरा ब्रेन आपके अपने private GitHub repo से sync हो सकता है। इस तरह laptop और VPS दोनों पर एक ही ब्रेन रहता है।
- **आपका data आपकी मशीन पर रहता है।** बीच में Naota का कोई cloud नहीं है। हर request सिर्फ़ उस model provider तक जाती है जिसे आपने उस काम के लिए चुना। अपनी मशीन के Ollama model के साथ तो data मशीन से बाहर ही नहीं जाता।

### Naota और आम chatbot, आमने-सामने

| | आम chatbot | **NAOTA** |
|---|---|---|
| **ब्रेन** | एक ही model पर अटका। हर message अलग API call, पिछली बात याद नहीं | **बदल सकते हैं**: 15 providers. हर एक को सारे tools, MCP, skills और sessions मिलते हैं. Ollama से आपकी मशीन पर चलने वाले models भी |
| **Memory** | हर session के बाद सब भूल जाता है | **एक जीवित Second Brain**. यह आपको याद रखता है और हर बातचीत से और भरता जाता है |
| **Data** | अंदाज़े से बनाया हुआ, या कुछ नहीं | आपके जोड़े गए connections से **असली आँकड़े** (बिक्री, ads, calendar, email, messaging) |
| **काम** | जवाब दिया और रुक गया | **Background loops, reminders और AI की चलाई task queue**. नतीजे आपको खुद भेजता है |
| **Interface** | बस एक chat box | Dashboard + knowledge graph + **बिना हाथ लगाए आवाज़** + Telegram, Slack, WhatsApp, Zalo + एक CLI |
| **आपका काम** | कंपनी के servers पर, कंपनी के format में बंद | **आपकी मशीन पर सादी फ़ाइलें**: इतिहास, memory, skills, agents और workflows हर नए model में साथ आते हैं |
| **कहाँ चलता है** | किसी दूसरे का cloud | **आपका अपना server**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) पर एक click, Docker, या कोई भी VPS |

> 💡 **मूल बात: ताकत Naota में है, model में नहीं।** हर ब्रेन को एक ही साझा connection hub (MCP Hub) से वही औज़ार मिलते हैं। Claude छोड़कर Gemini पर जाएँ तो कुछ नहीं खोते। बस shell access जाता है, क्योंकि वह सिर्फ़ CLI engines में होता है।

<p align="center">
<img src="../../assets/diagrams/chat-to-action.svg" width="100%" alt="चलती तस्वीर: एक chat message Naota तक पहुँचता है. Naota वह सबसे छोटा tool चुनता है जिससे काम हो जाए, जैसे सीधा जवाब, कतार में task, नया agent, workflow, reminder या loop">
</p>

---

## 🧠 15 ब्रेन, औज़ार वही

ब्रेन **Models** पेज पर चुनिए। जब मन करे, बदल दीजिए। अभी Naota **15 providers** के साथ चलता है।

<p align="center">
<img src="../../assets/diagrams/swappable-brain.svg" width="100%" alt="चलती तस्वीर: बीच में Naota का core, चारों तरफ़ उसके औज़ार (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins). ब्रेन एक-एक करके जुड़ते हैं और हर औज़ार चालू रहता है">
</p>

| ब्रेन | पैसा कैसे लगता है | Shell, web, sub-agents |
|---|---|---|
| **Claude Code** | आपका Claude plan, या Anthropic की API key | ✅ |
| **ChatGPT** (Codex से) | आपका ChatGPT plan | ✅ |
| **Grok Build** | SuperGrok या X Premium+ वाला आपका plan | ✅ |
| **Antigravity CLI** | आपका Google plan (Antigravity IDE जैसे ही models, Claude भी शामिल) | Shell ✅ |
| **OpenRouter** | API key (एक ही key से सैकड़ों models) | Naota के tools से |
| **OpenAI API** · **Anthropic API** · **Google Gemini** · **Groq** · **DeepSeek** | API key | Naota के tools से |
| **Ollama Cloud** · **इस मशीन पर Ollama** | API key, या अपनी मशीन पर बिल्कुल मुफ़्त | Naota के tools से |
| **OpenAI या Anthropic जैसा कोई भी endpoint** | उस endpoint या reseller की जो शर्त हो | Naota के tools से |
| **Muse** (Meta, Muse Gateway से) | आपके Muse accounts, cookie paste करके जुड़ते हैं (आधिकारिक तरीका नहीं) | Naota के tools से |

हर ब्रेन ये काम कर सकता है: आपके जुड़े MCP servers को बुलाना, ब्रेन को पढ़ना और लिखना, skills चलाना, Kanban में काम डालना, और agents, workflows, loops और reminders बनाना। CLI engines कुछ और भी करते हैं: **shell commands** चलाते हैं, **web पर खोजते और पेज लाते हैं**, और **कई sub-agents साथ-साथ** चलाते हैं।

> [!WARNING]
> **Subscription से background काम करवाने से पहले यह पढ़ लें।** Anthropic के हिसाब से Claude Pro/Max, Claude Code के **सामान्य निजी इस्तेमाल** के लिए है। बिना रुके background में चलना (loops, reminders, Kanban jobs, chatbots), VPS पर चलाना, या कई लोगों का एक account साझा करना इस दायरे में नहीं आता। इसलिए account **बंद होने** का खतरा है। फिर भी अब तक Naota में ऐसा एक भी मामला नहीं आया। आपके साथ ऐसा हो जाए, तो [Issues](https://github.com/vuongtex/naota/issues/new/choose) पर developer को ज़रूर बताइए। Naota आपका login token कभी नहीं पढ़ता। वह असली `claude` binary चलाता है। पर इससे दिन-रात background में चलाना सही नहीं हो जाता। बेफ़िक्र रहना है तो Models पेज पर Claude Code को **API key** से चलाइए। या फिर **background-work model** को किसी दूसरे provider पर लगा दीजिए। xAI plan के लिए भी यही सावधानी रखिए। `server/claude_auth.py` देखें।

---

## ✨ खूबियाँ

<p align="center">
<img src="../../assets/diagrams/second-brain-grows.svg" width="100%" alt="चलता हुआ knowledge graph: notes और उनके links एक-एक करके उभरते हैं. Second Brain कुछ notes से बढ़कर हज़ार से ज़्यादा notes का हो जाता है">
</p>

<table>
<tr>
<td width="50%" valign="top">

### 🗣️ बोलकर बात कीजिए
- **बिना हाथ लगाए आवाज़**: आप बोलें, Naota सुने और बोलकर जवाब दे। शुरू में मुफ़्त Edge TTS लगा होता है। चाहें तो OpenAI या ElevenLabs लें।
- **Chat sessions**: इन्हें save कीजिए, फिर से खोलिए, और पूरे text में खोजिए। लंबे session बीच से कटते नहीं। उन्हें छोटे सारांश में बदल दिया जाता है।
- **Telegram, Slack, WhatsApp, Zalo, एक CLI और एक web dashboard**. ये सब एक ही Naota से जुड़े हैं ([Slack और WhatsApp कैसे जोड़ें](../../en/29-slack-whatsapp.md))।
- **हर भाषा**: आप जिस भाषा में लिखें, Naota उसी में जवाब देता है। इंटरफ़ेस अंग्रेज़ी और वियतनामी में मिलता है।

### 🧠 कुछ भी न भूले
- **Second Brain**: markdown फ़ाइलों का एक vault (Obsidian में खुलता है)। इसमें लंबी memory, एक Wiki और कच्चे Sources रहते हैं।
- **Knowledge graph**: `[[wikilink]]` से जुड़े आपके notes का नक्शा। यह हल्के canvas पर बनता है और internet के बिना भी चलता है।
- **खुद सीखता है**: हर बातचीत के बाद Naota उसमें से memories, wiki का ज्ञान और skills अलग करता है। हर बार की सीख एक git commit है। इसलिए उसे **एक tap में पलटा जा सकता है**।
- **GitHub पर backup**: हर ब्रेन एक private repo से दोनों दिशाओं में sync होता है। Laptop और VPS दोनों एक ही ब्रेन बाँटते हैं।

</td>
<td width="50%" valign="top">

### ⚙️ आप सोएँ, यह काम करे
- **Tasks (Kanban)**: अपना लक्ष्य आम भाषा में दे दीजिए। AI उसका पूरा खाका लिखता है, सही worker चुनता है, background में चलाता है। कोई अड़चन आए तभी आपको बुलाता है।
- **Loops और reminders**: background के काम जो तय अंतर पर, घड़ी के किसी समय पर या cron expression से चलते हैं। हर काम अपना नतीजा खुद जाँचता है।
- **Agents और workflows**: खास काम के assistants, जिनकी अपनी memory है। इन्हें जोड़कर कई कदम वाले workflows बनते हैं, हर कदम की जाँच के साथ।
- **Chatbots**: किसी agent को ग्राहकों से बात करने के लिए रखिए। उसका अपना Telegram, Slack, WhatsApp, Lark या Zalo bot होता है। सब बातचीत एक साझा inbox में आती है, जहाँ आप कभी भी बात अपने हाथ में ले सकते हैं।

### 🔌 हर चीज़ से जोड़िए
- **MCP connection store**: हर service के कई accounts, और अनुमति के तीन स्तर। Naota इन स्तरों को **सख्ती से लागू करता है**।
- **Skills और plugins**: एक फ़ोल्डर डालिए। हर engine को नया हुनर (skill) या Python का अपना tool (plugin) मिल जाता है।
- **तस्वीरें बनाना**: उसी ChatGPT plan से, जिसमें आप पहले से sign in हैं।
- **खर्च का हिसाब**: हर दिन और हर provider के tokens और खर्च। अलग दिखता है कि क्या आपने लिखा और क्या अपने-आप चला।

</td>
</tr>
</table>

<p align="center">
<img src="../../assets/diagrams/background-work.svg" width="100%" alt="रात का Kanban board: tasks खुद ही Queued से Running, फिर Review और Done में जाते हैं. सुबह Telegram पर एक report आ जाती है">
</p>


## 🏗️ अंदर से यह कैसे चलता है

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

- **Backend:** `server/` फ़ोल्डर में Python FastAPI है। Engines: `claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py`, `aux_engine.py`. Tools: `mcp_hub.py`, `mcp_store.py`, `plugins_host.py`. Background के काम: `tasks.py`, `self_improve.py`, `reminders.py`, `learn.py`. भाषा और locale: `lang.py`, `lang_registry.py`, `localefmt.py`.
- **Frontend:** `dashboard/` में सीधा-सादा HTML/CSS/JS. कोई framework नहीं, कोई build step नहीं। इसलिए छोटे VPS पर भी हल्का चलता है। इंटरफ़ेस के शब्द `dashboard/i18n/` में रखे हैं।
- **Second Brain:** `brains/<brain name>/` में रखा एक markdown vault.

---

## 🚀 इंस्टॉल करने के तरीके

> [!IMPORTANT]
> Naota मशीन पर एक AI ब्रेन चलाता है, और उसके पास **सारे अधिकार** होते हैं। सबके लिए खुली जगह पर (Docker, VPS, Hostinger) चलने पर Naota **अपने-आप login माँगता है**। App खोलते ही नया account बनाने या sign in का पन्ना आता है। Password के बिना कोई इसे चला नहीं सकता।

<details open>
<summary><b>तरीका 1: Hostinger Docker Manager (domain + HTTPS, बस एक click)</b></summary>

> 🛒 **VPS अभी नहीं है?** [Hostinger VPS यहाँ से लें](https://www.hostinger.com?REFERRALCODE=VUONGTEX)। इसमें Docker Manager पहले से लगा आता है। इसलिए Naota एक click में लग जाता है। VPS तैयार हो जाए, तो नीचे के कदमों पर वापस आइए।

Hostinger VPS → **Docker Manager → Compose → URL** → Hostinger वाली फ़ाइल का link paste करें और **Deploy** दबाएँ:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** box में बस तीन चीज़ें भरनी हैं: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`. चौथी `NAOTA_AUTO_UPDATE` ज़रूरी नहीं है। उसे `true` कर दें तो Naota हर दिन खुद को नया कर लेता है।

`DOMAIN_NAME` भरना ज़रूरी है, ताकि Hostinger का Traefik HTTPS दे सके:
- **मुफ़्त link** (domain खरीदना नहीं पड़ता): `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`. Hostname आपको hPanel → VPS में मिलेगा, जैसे `naota.srv1234567.hstgr.cloud`.
- **अपना domain:** `DOMAIN_NAME=example.com` लिखिए, और एक A record बनाकर उसे VPS के IP की तरफ़ कर दीजिए।

Certificate बनने में 1-3 मिनट लगते हैं। फिर `https://<DOMAIN_NAME>` खोलिए। आपके VPS पर Traefik नहीं है (जैसे सादी Ubuntu 26 image)? कोई बात नहीं, वही link चलाइए। साथ में आने वाला `naota-gateway` (Caddy) खुद certificate ले लेता है, बशर्ते ports 80/443 खाली हों।

**ये तीन काम सिर्फ़ एक बार करने हैं:**
1. **GHCR image को Public करें:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Admin account बनाएँ:** `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` भर दें (यही बेहतर है)। या deploy होते ही app खोलें और वहीं खुद बना लें। जब तक admin नहीं बना, जो भी पहले link खोलेगा वही उसे बना लेगा। इसके बाद **2FA चालू करें** ([सुरक्षा और accounts](../../en/14-security-and-accounts.md))।
3. **Models** पेज पर **किसी एक ब्रेन में sign in करें**।

पूरा तरीका और दिक्कतों का हल: [DEPLOY.en.md](../../../DEPLOY.en.md)।

</details>

<details>
<summary><b>तरीका 2: किसी भी VPS पर Docker (repo clone नहीं करना)</b></summary>

> 🛒 **VPS की ज़रूरत है?** [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) पर यह तरीका भी चलता है।

```bash
# Docker required (don't have it?  curl -fsSL https://get.docker.com | sh)
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # sign in to Claude once (optional)
docker compose up -d                                          # pull the image and run
```

`http://<vps-ip>:7777` खोलिए। वहीं तुरंत admin का username और password बना लीजिए (password कम से कम 8 अक्षर)। दूसरा तरीका: environment में पहले से `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` डाल दीजिए। इसके बाद 2FA चालू कीजिए।

Domain के बिना बाहर से खोलना हो तो `docker compose --profile tunnel up -d` चलाइए। फिर `docker compose logs tunnel | grep trycloudflare` आपको एक HTTPS link देगा।

</details>

<details>
<summary><b>तरीका 3: Linux या macOS, Docker के बिना</b></summary>

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

यह script Python, Node और CLI ब्रेन लगाती है। फिर एक venv बनाती है। एक service भी जोड़ती है जो मशीन चालू होते ही Naota चला देती है। आख़िर में खोलने का address दिखाती है।

🍎 **macOS पर app की तरह खोलें:** `NAOTA.app` (या `Start NAOTA.command`) पर double-click कीजिए। `./install.sh` ऐसा सेट कर देता है कि login करते ही Naota चल पड़े और dashboard खुल जाए (बंद करना हो तो: `./bin/naota-autostart.sh uninstall`)। ज़्यादा जानकारी: [bin/README.md](../../../bin/README.md)।

</details>

<details>
<summary><b>तरीका 4: Windows (अपना निजी कंप्यूटर)</b></summary>

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` एक बार में पूरा काम कर देता है: Python, venv और libraries, subscription वाले चार CLI ब्रेन (`claude`, `codex`, `agy`, `grok`), `.env`, port 7777 खाली करना और server चलाना। अंत में एक table आती है, जिसमें दिखता है कि कौन से ब्रेन तैयार हैं। `winget` नहीं है? तो पहले Python 3.12 खुद लगाइए ("Add python.exe to PATH" पर tick ज़रूर करें) और Node.js LTS भी। फिर script दोबारा चलाइए।

```
Run with a visible window (live log):  setup.bat
Run silently from then on:             start-naota.vbs   (log at server\naota.log)
Stop:                                  stop-naota.bat
Dashboard:                             http://localhost:7777
```

🪟 **app की तरह खोलें:** पहली बार चलाने के बाद **`NAOTA.bat`** पर double-click करें। Server पीछे चालू हो जाता है। Dashboard **अपनी अलग window** में खुलता है, और taskbar में उसका अपना निशान होता है। Installer ऐसा सेट करता है कि login करते ही Naota चले और dashboard खुले (बंद करना हो तो: `naota-autostart.bat uninstall` या Settings में दिया बटन)।

</details>

<details>
<summary><b>एक VPS पर कई Naota एक साथ</b></summary>

हर Naota के ब्रेन, settings और accounts बिल्कुल अलग रहते हैं। फ़र्क बस तीन values का होता है: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** `docker-compose.hostinger.yml` को दूसरे stack के तौर पर फिर deploy करें, और ये तीनों चीज़ें भरें।
- **अपना संभाला हुआ VPS:** पूरी मशीन के लिए साझा proxy `docker-compose.proxy.yml` एक बार चलाएँ। फिर हर Naota को `docker-compose.multi.yml` के साथ अलग फ़ोल्डर दें। Proxy नए Naota को खुद पहचान लेता है और SSL भी खुद माँग लेता है।
- **सीधे मशीन पर:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

हर कदम विस्तार से: [DEPLOY.en.md](../../../DEPLOY.en.md)।

</details>

### 🎬 पहली बार खोलने पर

Naota खोलते ही setup wizard आपको कदम-कदम पर रास्ता दिखाता है। यह आपके browser की भाषा में बात करता है:

1. **Admin account**: सबके लिए खुली जगह पर चलाएँ तो यह ज़रूरी है, ताकि अनजान लोग अंदर न घुसें।
2. **ब्रेन चुनें**: subscription से एक बार sign in करें, या API key paste करें। Claude Code वाले card पर **"Runs on"** नाम का switch है। उससे आप चुनते हैं कि वह sign in वाले plan पर चले या Anthropic API key पर।
3. **Model चुनें**: बाद में provider बदलें तो कोई सुविधा नहीं जाती। बस shell commands जाते हैं, जो सिर्फ़ CLI engines में हैं।
4. **Connections जोड़ें** (मन हो तो): **Connections** खोलें, कोई service चुनें, फिर key paste करें या QR code scan करें। इसके बाद Naota उसी के असली आँकड़ों से report बनाता है।

---

## 📖 Naota को कैसे इस्तेमाल करें

बाईं तरफ़ की पट्टी में सारे पेज **6 समूहों** में बँटे हैं और सब एक साथ दिखते हैं। सिर्फ़ **Advanced** बंद रहता है। उसे खोलने के लिए उसके नाम पर click करें। हर पेज की guide [docs/en/](../../en/README.md) में मिलेगी।

| समूह | पेज | Guides |
|---|---|---|
| **Brain** | Graph, Chat, Files, Self-learning | [Chat और आवाज़](../../en/02-chat-and-voice.md) · [Knowledge graph](../../en/03-knowledge-graph.md) · [Sessions](../../en/04-sessions.md) · [फ़ाइलें संभालना](../../en/05-file-manager.md) · [खुद सीखना](../../en/22-self-learning.md) |
| **Capabilities** | Partners (agents और workflows), Teams, Chatbot, Skills | [Agents और workflows](../../en/07-agents-and-workflows.md) · [Chatbots](../../en/25-chatbots.md) · [ग्राहकों की बातचीत](../../en/28-customer-conversations.md) · [Skills](../../en/06-skills.md) |
| **Work** | Tasks | [Tasks (Kanban)](../../en/21-kanban-work.md) · [दोहराए जाने वाले काम और reminders](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, Channels | [Connections और business के आँकड़े](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Terminal, Plugins, Webhooks, Cookies, Share links | [Terminal](../../en/27-code-terminal.md) · [Plugins](../../en/20-plugins.md) |
| **System** | Models, Settings, Account | [Models और engines](../../en/10-models-and-engines.md) · [पहले कदम](../../en/01-getting-started.md) · [सुरक्षा और accounts](../../en/14-security-and-accounts.md) · [इस्तेमाल और खर्च](../../en/23-usage-and-cost.md) · [Naota CLI](../../en/24-cli.md) |

इसके अलावा: [Second Brain: memory, Wiki और INGEST](../../en/13-second-brain.md) · [GitHub पर backup](../../en/18-github-backup.md) · [Notes के अंदर Tasks और Dataview](../../en/19-tasks-and-dataview.md) · [अपना brand और अपना domain](../../en/15-branding-and-domains.md) · [दिक्कतें और उनका हल](../../en/17-troubleshooting.md)

### ये चीज़ें आज़माइए

- **आँकड़े माँगिए:** *"आज की बिक्री कल से कितनी अलग है?"* Naota सही connection से data लाता है। फिर असली आँकड़ों और सलाह के साथ जवाब देता है।
- **ज्ञान जमा कीजिए:** कोई फ़ाइल या note डाल दीजिए। Naota उसका छोटा सार बनाता है और ज़रूरी बातें छाँटता है। उन्हें Wiki में लिखता है और आगे के tasks भी सुझाता है।
- **पीछे का काम सौंपिए:** **Tasks** → **+ Assign goal** → *"इस हफ़्ते की बिक्री का सार बनाओ, जो माल धीरे बिक रहा है उसे ढूँढो, और उसे बेचने के लिए तीन captions लिखो"*. AI काम का खाका बनाता है, उसे चलाता है और नतीजा भेजता है।
- **समय तय कीजिए:** *"सोमवार से शुक्रवार हर सुबह 8:30 बजे मुझे ads का बजट देखने को याद दिलाना"*. यह chat में लिखिए, या **Scheduled** पेज पर डालिए।
- **आवाज़ से चलाइए:** mic दबाइए (या बिना हाथ वाला mode चालू कीजिए), बोलिए, और Naota बोलकर जवाब देगा।


## ⚙️ सेटिंग्स (`.env`)

हर लाइन खाली छोड़ सकते हैं, Naota तब भी चलेगा। `env.example` → `.env` में कॉपी करें, फिर जो चाहिए वह भरें। हर variable का मतलब समझाती पूरी सूची [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) में है।

| Variable | क्या करता है | शुरुआती value |
|---|---|---|
| `NAOTA_HOST` | किस address पर सुने। `127.0.0.1` = सिर्फ़ यही मशीन, `0.0.0.0` = सबके लिए खुला | `127.0.0.1` |
| `NAOTA_PORT` | Port नंबर | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1`/`0` से login पक्का चालू या बंद करें (अपने-आप: सबके लिए खुला हो तो चालू) | *(auto)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Deploy करते समय ही admin बना दें | - |
| `NAOTA_ALLOWED_HOSTS` | Allow-list में और hostnames जोड़ें (CSRF और DNS-rebinding से रक्षा) | localhost + आपका domain |
| `NAOTA_STATE_DIR` | Settings, sessions और encryption key कहाँ रखी जाएँ | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | वह बड़ा फ़ोल्डर जिसमें सारे ब्रेन रहते हैं | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` करने पर आपके अपने plugins बंद (ये server में असली Python चलाते हैं) | *(चालू)* |
| `TTS_VOICE` / `TTS_RATE` | Edge TTS की आवाज़ और बोलने की गति | `en-US-EmmaMultilingualNeural` / `+5%` |

---

## 🔐 सुरक्षा के इंतज़ाम

- **सबके लिए खुले server पर login ज़रूरी है**, उससे पहले कोई सुविधा नहीं चलती। वजह: ब्रेन के पास मशीन के सारे अधिकार होते हैं।
- **2FA (TOTP)**, बार-बार गलत login पर रोक, password कम से कम 8 अक्षर, HTTPS पर `Secure` cookies, और 30 दिन बाद session अपने-आप ख़त्म।
- **CSRF और DNS-rebinding से रक्षा**: किसी अनजान origin से कुछ लिखने की request आए, तो वह मना कर दी जाती है।
- **गुप्त चीज़ें encrypt होकर रहती हैं** `settings.json` में (API keys, OAuth tokens, bot tokens). हर मशीन की अपनी अलग key होती है।
- **आपके अपने plugins पहले से load होते हैं, पर हर plugin बंद रहता है जब तक आप app में उसे चालू न करें।** सबको एक साथ बंद करना हो तो `NAOTA_ENABLE_USER_PLUGINS=false` रखें।
- **Connections की अनुमतियाँ hub लागू करता है**, model नहीं। जिस account को सिर्फ़ पढ़ने की अनुमति है, उससे भेजना, पैसे देना या publish करना नहीं हो सकता।

कोई सुरक्षा की कमी दिखी? उसे सबके सामने issue में न लिखें। [SECURITY.md](../../../SECURITY.md) में बताए तरीके से भेजें।

---

## 🔄 नया version लेना

App के अंदर: **Settings → Updates → Update now**. वहाँ progress bar दिखती है। नया build गड़बड़ करे तो पुराने पर लौटने (rollback) का बटन भी है। VPS पर: `cd naota && ./update.sh` (नई image लाता है और restart करता है। volumes में रखा आपका data सुरक्षित रहता है)।

---

## 🩺 दिक्कतें और उनका हल

| क्या दिख रहा है | क्या करें |
|---|---|
| Models पेज पर लिखा है कि CLI नहीं लगा, पर वह लगा हुआ है | **Naota को restart करें**: चालू process के पास वही PATH है जो शुरू होने के समय था। |
| Port 7777 पर कोई और बैठा है और नया build चालू नहीं होता | पहले पुराना process बंद करें (`stop-naota.bat`, या उसका PID kill करें)। फिर से चालू करें। |
| Hostinger image नहीं ला पा रहा | GHCR package को **Public** करें, और GitHub Action का build ख़त्म होने तक रुकें। |
| कोई ब्रेन कहता है कि sign in नहीं हुआ | **Models** → उस provider का card → sign in. |

बाकी हल [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) में हैं।

---

## 📂 Repo में क्या कहाँ है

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

## 🌍 किन भाषाओं में मिलता है

| किस चीज़ की | अभी कौन सी भाषाएँ |
|---|---|
| **Naota के जवाब** | कोई भी भाषा। जिसमें आप लिखें उसी में, या Settings में जो भाषा तय कर दें |
| **Dashboard और server के संदेश** | 🇬🇧 English · 🇻🇳 Tiếng Việt. हर device अलग: जब तक आप खुद न चुनें, हर browser अपनी भाषा पाता है |
| **Connection store, plugins, नए ब्रेन की पहली फ़ाइलें** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README और quick start** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **पूरी guides** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

नई भाषा जोड़ने के लिए code नहीं बदलना पड़ता, बस data जोड़ना होता है। `server/lang_registry.py` में एक entry और एक `dashboard/i18n/<code>.json` फ़ाइल चाहिए। चाहें तो `system/mcp-catalog.<code>.json` भी। जिसका अनुवाद अभी नहीं हुआ, वह अंग्रेज़ी में दिखता है। हाथ बँटाना हो तो [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) पढ़िए।

---

## 🤝 हाथ बँटाइए

Bug की शिकायत, नए विचार, अनुवाद या pull request, सब भेजिए। अंग्रेज़ी या वियतनामी, किसी भी भाषा में।

| कहाँ से शुरू करें | वहाँ क्या मिलेगा |
|---|---|
| [CONTRIBUTING.md](../../../CONTRIBUTING.md) | सेटअप, tests कैसे चलाएँ (`python tests/run.py`), code लिखने के नियम |
| [ARCHITECTURE.md](../../../ARCHITECTURE.md) | सारे हिस्से कैसे जुड़ते हैं, और server modules का नक्शा |
| [Issue templates](https://github.com/vuongtex/naota/issues/new/choose) | Bug की शिकायत, नई सुविधा की माँग, अनुवाद करने का प्रस्ताव |

[Code of Conduct](../../../CODE_OF_CONDUCT.md) मानिए। सुरक्षा की कोई समस्या मिले तो उसे [SECURITY.md](../../../SECURITY.md) में लिखे तरीके से चुपचाप बताइए।

Naota आपके काम आया हो, तो repo को एक ⭐ दीजिए। इससे दूसरों को भी यह मिल जाता है।

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

---

## 🙏 धन्यवाद

- **ब्रेन:** [Claude Code](https://claude.com/claude-code) और [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google). इनके अलावा [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com) और [Ollama](https://ollama.com) की APIs.
- **Tools का मानक:** [Model Context Protocol](https://modelcontextprotocol.io). Naota का पूरा connection store इसी पर बना है।
- Second Brain और digital Bullet Journal के तरीकों से प्रेरणा।

## 📄 लाइसेंस

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). सारे अधिकार उन्हीं के पास हैं। NAOTA community के सदस्य NAOTA को बिना पैसे डाउनलोड करके लगा और चला सकते हैं। पढ़ें: [LICENSE](../../../LICENSE).


<div align="center">
<br>
वियतनाम में ☕ के साथ बनाया: <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b>
</div>
