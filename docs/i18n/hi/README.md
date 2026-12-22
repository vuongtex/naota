<!-- translated-from: README.en.md sha256:127f6018f46f -->
<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="NAOTA लोगो">

# NAOTA

### एक AI जो आपकी अपनी मशीन पर आपके लिए काम करता है। दिमाग आप चुनते हैं। आपके नोट्स और यादें आपकी ही रहती हैं।

बनाया **[Hoàng Ngọc Vương](https://vuong.ai)** ने · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 12 भाषाओं में उपलब्ध</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<a href="../vi/README.md" title="Tiếng Việt"><img src="../../assets/flags/vn.svg" alt="Tiếng Việt" width="30"></a>
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<img src="../../assets/flags/in.svg" alt="हिन्दी" title="हिन्दी" width="30">
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · [🇻🇳 Tiếng Việt](../vi/README.md) · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · 🇮🇳 **हिन्दी** · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 अनुवाद में मदद करें](../../../CONTRIBUTING.md#translations)

</div>

## इंस्टॉल करें

अपनी मशीन वाली लाइन चुनें और उसे टर्मिनल में पेस्ट करें। यही एक लाइन पूरा काम कर देती है।

| आपकी मशीन | यह पेस्ट करें |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux या macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

खुद टाइप नहीं करना? Claude Code या Codex खोलें, उसे इस repo का लिंक दें और कहें *"मेरे लिए NAOTA इंस्टॉल करो"*। वह यही लाइन चलाएगा।

काम पूरा होने पर **http://localhost:7777** खोलें। इंस्टॉलर Python, एक `.env` फ़ाइल और चार ऐसे दिमाग लगाता है जो उन प्लान पर चलते हैं जिनका आप शायद पहले से भुगतान करते हैं: `claude`, `codex`, `agy` और `grok`। हर एक में आप **Models** पेज पर साइन इन करते हैं। अब कोई कमांड नहीं।

सामान्य ऐप आइकन चाहिए? Windows और macOS के डेस्कटॉप इंस्टॉलर [QUICKSTART.md](QUICKSTART.md) में हैं।

> **जानने लायक:** NAOTA चलते समय कोई नया CLI जोड़ा? **Naota को रीस्टार्ट करें।** चलता हुआ प्रोग्राम सिर्फ़ वही PATH जानता है जिसके साथ वह शुरू हुआ था, इसलिए दोबारा शुरू होने तक उसे नया CLI नहीं मिलेगा।

![टर्मिनल में एक लाइन का इंस्टॉल: Python, चार सब्सक्रिप्शन दिमाग और .env लगते हैं, फिर NAOTA बताता है कि वह http://localhost:7777 पर चालू है](../../assets/diagrams/install-terminal.svg)

## NAOTA क्या है

NAOTA सिर्फ़ चैट बॉक्स नहीं है। यह एक AI है जो काम पूरा करता है। यह फ़ाइलें पढ़ता और लिखता है। यह आपकी जोड़ी गई सेवाओं को बुलाता है। यह स्किल चलाता है। यह बैकग्राउंड में चलने वाले काम लेता है, और चीज़ों को शेड्यूल पर भी रख सकता है।

आप इसे एक डैशबोर्ड से चलाते हैं। टाइप करें या बोलें। इसके पीछे एक **Second Brain** है: नोट्स, यादों और wiki पेजों का एक फ़ोल्डर, जो हर इस्तेमाल के साथ बढ़ता है।

तीन बातें हर चीज़ में दिखती हैं:

- **दिमाग आप चुनते हैं, और किसी भी दिन बदल सकते हैं।** अपना मौजूदा Claude, ChatGPT, Grok या Google प्लान इस्तेमाल करें, या सिर्फ़ एक API key।
- **हुनर NAOTA का है, मॉडल का नहीं।** हर दिमाग को वही टूल मिलते हैं। बदलने में आपका कुछ नहीं जाता।
- **सिर्फ़ असली आंकड़े।** अपना सेल्स ऐप, विज्ञापन, कैलेंडर या ईमेल जोड़ें, और NAOTA उन्हीं से रिपोर्ट देता है। अगर कोई स्रोत जुड़ा नहीं है, तो वह अंदाज़ा लगाने के बजाय साफ़ बता देता है।

![एक चैट संदेश NAOTA में आता है, और वह काम खत्म करने का सबसे हल्का तरीका चुनता है: सीधा जवाब, कतार में काम, नया agent, workflow, रिमाइंडर या loop](../../assets/diagrams/chat-to-action.svg)

## आपका काम आपका ही रहता है

ज़्यादातर AI ऐप आपकी बनाई चीज़ें अपने अंदर रखते हैं। आपकी चैट, आपके बारे में याद, आपके कस्टम निर्देश और ऑटोमेशन सब उनके सर्वर पर रहते हैं। कहीं और बेहतर मॉडल आए, तो आपको शून्य से शुरू करना पड़ता है। दाम बढ़ें या मॉडल बंद हो जाए, तो आपके पास कोई रास्ता नहीं बचता।

NAOTA इसे उलट देता है। मॉडल आप किराए पर लेते हैं। दिमाग आपका अपना है। आपकी बनाई हर चीज़ आपकी अपनी डिस्क पर एक फ़ाइल है:

| आप क्या जमा करते हैं | कहाँ रखा जाता है | फ़ाइल का प्रकार |
|---|---|---|
| चैट इतिहास | आपकी मशीन या VPS पर `conversations.db`, हर दिमाग के लिए एक ही | पूरे टेक्स्ट में खोज वाला SQLite |
| आपके बारे में याद | आपके दिमाग में `memory/`: `MEMORY.md` और हर तथ्य की एक फ़ाइल | Markdown |
| ज्ञान | आपके दिमाग के Wiki और Sources फ़ोल्डर | Obsidian में खुलने वाला Markdown |
| स्किल | `skills/<name>/SKILL.md` | Markdown |
| Agents और workflows | `agents/*.md` और `workflows/*.md` | front matter वाला Markdown |
| Loops और रिमाइंडर | `Naota/loops/*.md` और `Naota/reminders.json` | Markdown और JSON |

इससे आपको मिलता है:

- **नया मॉडल आया? Models पेज पर बदलें और काम जारी रखें।** नया दिमाग वही यादें पढ़ता है और वही स्किल, agents और workflows चलाता है।
- **दिमाग मिलाकर चलाएँ।** चैट के लिए ताकतवर मॉडल, बैकग्राउंड कामों के लिए सस्ता, निजी नोट्स के लिए लोकल Ollama मॉडल। सब एक ही दिमाग पर काम करते हैं।
- **NAOTA के बिना भी पढ़ सकते हैं।** यह सादा markdown है। अगर NAOTA कल गायब हो जाए, तो भी आपके नोट्स वहीं रहेंगे।
- **हर बदलाव वापस लिया जा सकता है।** हर सीखने का दौर एक git commit है। पूरा दिमाग आपके अपने प्राइवेट GitHub repo से सिंक हो सकता है, ताकि लैपटॉप और VPS एक ही दिमाग इस्तेमाल करें।
- **बीच में कोई NAOTA क्लाउड नहीं।** हर अनुरोध सिर्फ़ उसी मॉडल प्रदाता को जाता है जिसे आपने चुना। लोकल Ollama मॉडल के साथ कुछ भी आपकी मशीन से बाहर नहीं जाता।

## जोड़े जा सकने वाले दिमाग

NAOTA आज **15 providers** के साथ काम करता है। आप **Models** पेज पर चुनते हैं।

![NAOTA का केंद्र बीच में है और उसके चारों ओर टूल हैं: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins। दिमाग एक के बाद एक जुड़ते हैं और हर टूल चालू रहता है](../../assets/diagrams/swappable-brain.svg)

**उस प्लान पर जिसका आप पहले से भुगतान करते हैं** (अलग API key खरीदनी नहीं पड़ती):

- **Claude Code**: आपका Claude प्लान, या चाहें तो Anthropic API key।
- **Codex के ज़रिए ChatGPT**: आपका ChatGPT प्लान।
- **Grok Build**: आपका SuperGrok या X Premium+ प्लान।
- **Antigravity CLI**: आपका Google प्लान, Antigravity IDE वाली ही मॉडल सूची के साथ, Claude मॉडल भी शामिल।

**API key के साथ:** OpenRouter (एक key के पीछे सैकड़ों मॉडल), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek और Ollama Cloud।

**और रास्ते:** आपकी अपनी मशीन पर Ollama (मुफ़्त), OpenAI या Anthropic फ़ॉर्मेट बोलने वाला कोई भी endpoint, और Muse Gateway के ज़रिए Meta का Muse (एक अनौपचारिक रास्ता जो पेस्ट की गई cookie इस्तेमाल करता है)।

हर दिमाग आपके कनेक्शन इस्तेमाल कर सकता है, आपका दिमाग पढ़-लिख सकता है, स्किल चला सकता है, काम कतार में डाल सकता है, और agents, workflows, loops और रिमाइंडर बना सकता है। API दिमागों को NAOTA के अपने टूल से असली shell और वेब खोज मिलती है। CLI दिमागों के पास अपना shell, वेब टूल और साथ-साथ चलने वाले sub-agents भी हैं, और वे पुराना सेशन आगे बढ़ा सकते हैं।

> ⚠️ **सब्सक्रिप्शन से दिन भर काम चलवाने से पहले।** Anthropic, Claude Pro और Max को सामान्य निजी इस्तेमाल के लिए बेचता है। लगातार बैकग्राउंड काम (loops, रिमाइंडर, काम की कतारें, चैटबॉट), VPS पर चलाना, या एक खाते पर कई लोग, ये सब उस दायरे से बाहर हैं। खाता लॉक हो सकता है, हालाँकि अब तक किसी NAOTA उपयोगकर्ता ने ऐसा नहीं बताया। अगर आपके साथ हो, तो कृपया [Issues](https://github.com/vuongtex/naota/issues/new/choose) के ज़रिए हमें बताएँ। NAOTA आपका लॉगिन token नहीं पढ़ता; वह असली `claude` प्रोग्राम चलाता है। फिर भी इससे 24/7 इस्तेमाल जायज़ नहीं हो जाता। निश्चिंत रहने के लिए Models पेज पर Claude Code को **API key** पर कर दें, या बैकग्राउंड काम किसी दूसरे प्रदाता को भेजें। xAI प्लान पर भी यही सावधानी लागू है। देखें `server/claude_auth.py`।

## यह क्या करता है

![एक ज्ञान ग्राफ़ भरता जाता है: Second Brain के कुछ नोट्स से हज़ार से ज़्यादा तक बढ़ने के साथ नोट्स और लिंक एक-एक कर दिखते हैं](../../assets/diagrams/second-brain-grows.svg)

**इससे बात करें**

- बोलिए, और यह बिना हाथ लगाए ज़ोर से जवाब देता है। Edge TTS मुफ़्त है और पहले से चालू है; OpenAI और ElevenLabs की आवाज़ें भी चलती हैं।
- चैट सेव होती हैं, फिर से खोली जा सकती हैं, और शब्द-शब्द खोजी जा सकती हैं। लंबी चैट काटी नहीं जातीं, उनका सार बना दिया जाता है।
- वेब डैशबोर्ड, Telegram, Slack, WhatsApp, Zalo या टर्मिनल, हर जगह से वही NAOTA मिलता है ([Slack और WhatsApp सेटअप](../../en/29-slack-whatsapp.md))।
- आप जिस भाषा में लिखें, यह उसी में जवाब देता है। स्क्रीन अंग्रेज़ी और वियतनामी में हैं।

**चीज़ें याद रखें**

- आपका दिमाग एक markdown फ़ोल्डर है जिसमें लंबी याद, एक Wiki और कच्चे Sources हैं। Obsidian इसे खोल सकता है।
- ज्ञान ग्राफ़ दिखाता है कि आपके नोट्स `[[wikilink]]` से कैसे जुड़े हैं। यह ऑफ़लाइन भी चलता है।
- हर चैट के बाद NAOTA वह लिख लेता है जो रखने लायक है: यादें, wiki पेज, स्किल। हर दौर एक git commit है, इसलिए एक टैप में वापस हो जाता है।
- हर दिमाग का प्राइवेट GitHub repo में दोनों तरफ़ बैकअप।

**आप न हों तब भी काम**

- **Tasks**: अपना लक्ष्य सीधी भाषा में बताएँ। AI उसे लिखता है, तय करता है कि कौन करेगा, बैकग्राउंड में चलाता है और सिर्फ़ गड़बड़ होने पर आपसे पूछता है।
- **Loops और रिमाइंडर**: टाइमर पर, तय समय पर, या cron शेड्यूल पर चलने वाले काम। हर एक अपना नतीजा खुद जाँचता है।
- **Agents और workflows**: अपनी याद वाले सहायक, जो एक-दूसरे को जाँचने वाले कदमों में जुड़ते हैं।
- **चैटबॉट**: Telegram, Slack, WhatsApp, Lark या Zalo पर अपने ग्राहकों के सामने एक agent रखें। उनकी चैट एक इनबॉक्स में आती हैं, और आप कभी भी बात संभाल सकते हैं।

**अपने टूल जोड़ें**

- कनेक्शन की एक दुकान। एक सेवा में कई खाते हो सकते हैं, हर एक का अपना अनुमति स्तर, और NAOTA उस स्तर से ऊपर की हर चीज़ रोक देता है।
- जानकारी को स्किल के रूप में, या असली Python टूल को प्लगइन के रूप में जोड़ें। हर दिमाग दोनों इस्तेमाल कर सकता है।
- जिस ChatGPT प्लान में आप साइन इन हैं, उससे तस्वीरें बनाएँ।
- हर दिन और हर प्रदाता के हिसाब से token और खर्च देखें, आपकी अपनी चैट बैकग्राउंड काम से अलग रहती है।

![रात में एक काम का बोर्ड: कार्ड अपने-आप Queued से Running, Review और Done तक जाते हैं, और सुबह तक रिपोर्ट Telegram पर पहुँच जाती है](../../assets/diagrams/background-work.svg)

**हिस्से कैसे जुड़ते हैं**

```mermaid
flowchart TB
    In["आप: डैशबोर्ड, आवाज़, Telegram, Zalo, CLI"] --> Core["NAOTA सर्वर (FastAPI)"]
    Jobs["Tasks, loops, रिमाइंडर"] --> Core
    Core --> Pick{"कौन सा दिमाग?"}
    Pick --> Plans["प्लान CLI: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["API दिमाग: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: हर दिमाग के लिए एक टूलबॉक्स"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: याद, wiki, sources")]
    Hub --> Apps["आपकी सेवाएँ: सेल्स, विज्ञापन, कैलेंडर, ईमेल"]
```

सर्वर `server/` में है। डैशबोर्ड `dashboard/` में सादा HTML, CSS और JavaScript है, बिना build step के, इसलिए छोटे VPS पर भी हल्का रहता है। स्क्रीन का टेक्स्ट `dashboard/i18n/` में है। हर दिमाग `brains/<brain name>/` में एक फ़ोल्डर है।

## इंस्टॉल करने के दूसरे तरीके

> 🔒 AI दिमाग के पास उस मशीन पर **पूरे अधिकार** होते हैं जिस पर वह चलता है। इसलिए जब NAOTA इंटरनेट से पहुँच में हो (Docker, VPS, Hostinger), तो वह **हमेशा लॉगिन माँगता है**। पहली स्क्रीन पर खाता बनाने या साइन इन करने को कहा जाता है।

### Hostinger Docker Manager: एक क्लिक में अपना डोमेन और HTTPS

> 🛒 **अभी VPS नहीं है?** [यहाँ Hostinger VPS लें](https://www.hostinger.com?REFERRALCODE=VUONGTEX)। इसमें Docker Manager पहले से है, इसलिए NAOTA एक क्लिक में लग जाता है।

VPS पर **Docker Manager → Compose → URL** खोलें, यह लिंक पेस्ट करें और **Deploy** दबाएँ:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

**Environment** बॉक्स में तीन फ़ील्ड चाहिए: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` और `NAOTA_ADMIN_PASSWORD`। अगर आप चाहते हैं कि NAOTA हर दिन खुद अपडेट हो, तो `NAOTA_AUTO_UPDATE=true` भी जोड़ सकते हैं।

`DOMAIN_NAME` से Hostinger का Traefik आपको HTTPS देता है:

- **मुफ़्त पता:** `DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud`। hostname आपको hPanel → VPS में मिलेगा, जैसे `naota.srv1234567.hstgr.cloud`।
- **आपका अपना डोमेन:** `DOMAIN_NAME=example.com`, फिर एक A record को VPS के IP पर पॉइंट करें।

सर्टिफ़िकेट के लिए एक से तीन मिनट दें, फिर `https://<DOMAIN_NAME>` खोलें। बिना Traefik वाला सादा Ubuntu VPS भी यही लिंक इस्तेमाल कर सकता है: पोर्ट 80 और 443 खाली हों तो साथ आया `naota-gateway` (Caddy) खुद सर्टिफ़िकेट ले लेता है।

ये तीन काम एक बार करें:

1. **इमेज को पब्लिक करें:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**।
2. **एडमिन बनाएँ:** `NAOTA_ADMIN_USER` और `NAOTA_ADMIN_PASSWORD` भरें, या deploy के तुरंत बाद ऐप खोलकर एक बना लें। जब तक एडमिन नहीं है, जो पहले लिंक खोलेगा वही उसे बना सकता है। फिर 2FA चालू करें ([सुरक्षा और खाते](../../en/14-security-and-accounts.md))।
3. **एक दिमाग जोड़ें:** **Models** पेज खोलें और साइन इन करें।

और मदद: [DEPLOY.en.md](../../../DEPLOY.en.md)।


### किसी भी VPS पर Docker, clone की ज़रूरत नहीं

> 🛒 **VPS चाहिए?** इसके लिए भी [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) चलता है।

```bash
# Docker चाहिए। अभी नहीं है?  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # वैकल्पिक: Claude में एक बार साइन इन
docker compose up -d                                          # इमेज खींचें और शुरू करें
```

`http://<vps-ip>:7777` खोलें और तुरंत एडमिन का नाम और पासवर्ड सेट करें (8 या ज़्यादा अक्षर)। आप `NAOTA_ADMIN_USER` और `NAOTA_ADMIN_PASSWORD` पहले से भी सेट कर सकते हैं। फिर 2FA चालू करें।

डोमेन नहीं है पर बाहर से पहुँचना है? `docker compose --profile tunnel up -d` चलाएँ, फिर `docker compose logs tunnel | grep trycloudflare` एक HTTPS लिंक दिखाता है।


### बिना Docker के Linux या macOS

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

स्क्रिप्ट Python, Node और CLI दिमाग लगाती है, एक venv बनाती है, NAOTA को मशीन के साथ शुरू होने पर सेट करती है, और खोलने का पता दिखाती है।

🍎 **Mac पर ऐप की तरह खोलें:** `NAOTA.app` (या `Start NAOTA.command`) पर डबल-क्लिक करें। `./install.sh` NAOTA को लॉगिन पर शुरू होने और डैशबोर्ड खोलने पर भी सेट करता है। इसे बंद करने के लिए: `./bin/naota-autostart.sh uninstall`। ज़्यादा जानकारी [bin/README.md](../../../bin/README.md) में।


### Windows, आपके अपने PC पर

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` सब कुछ एक बार में करता है: Python, venv और लाइब्रेरी, चार प्लान वाले दिमाग (`claude`, `codex`, `agy`, `grok`), `.env` फ़ाइल, पोर्ट 7777 खाली करना और सर्वर शुरू करना। आख़िर में यह एक तालिका दिखाता है कि कौन से दिमाग तैयार हैं। अगर आपके PC में `winget` नहीं है, तो पहले खुद Python 3.12 ("Add python.exe to PATH" पर टिक करें) और Node.js LTS लगाएँ, फिर इसे दोबारा चलाएँ।

```
विंडो और लाइव लॉग के साथ शुरू:  setup.bat
उसके बाद चुपचाप शुरू:           start-naota.vbs   (लॉग server\naota.log में)
रोकें:                          stop-naota.bat
डैशबोर्ड:                       http://localhost:7777
```

🪟 **ऐप की तरह खोलें:** पहली बार चलाने के बाद **`NAOTA.bat`** पर डबल-क्लिक करें। सर्वर नज़र से दूर शुरू होता है और डैशबोर्ड **अपनी अलग विंडो** में खुलता है, जिसका taskbar पर अपना बटन होता है। इंस्टॉलर NAOTA को लॉगिन पर शुरू होने के लिए भी सेट करता है। इसे बंद करने के लिए `naota-autostart.bat uninstall` चलाएँ या Settings का बटन इस्तेमाल करें।


### एक ही VPS पर एक से ज़्यादा NAOTA

हर कॉपी के अपने दिमाग, सेटिंग और खाते होते हैं। एक कॉपी से दूसरी में सिर्फ़ तीन मान बदलते हैं: `NAOTA_NAME`, `NAOTA_HOST_PORT` और `DOMAIN_NAME`।

- **Hostinger:** `docker-compose.hostinger.yml` को नए stack के रूप में फिर से deploy करें और ये तीनों भरें।
- **आपका अपना VPS:** पूरी मशीन के लिए साझा प्रॉक्सी `docker-compose.proxy.yml` एक बार शुरू करें। फिर हर कॉपी को `docker-compose.multi.yml` के साथ उसका अपना फ़ोल्डर दें। प्रॉक्सी नई कॉपियाँ खुद ढूँढ लेता है और उनका SSL खुद लेता है।
- **बिना Docker के:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`।

पूरा तरीका [DEPLOY.en.md](../../../DEPLOY.en.md) में है।


## इंस्टॉल के बाद पहले कदम

पहली बार NAOTA खोलने पर एक छोटी सेटअप गाइड आपके ब्राउज़र की भाषा में चार कदम पूरे कराती है:

1. **एडमिन खाता।** पब्लिक सर्वर पर ज़रूरी है, ताकि अजनबी बाहर रहें।
2. **एक दिमाग चुनें।** किसी प्लान से एक बार साइन इन करें, या एक API key पेस्ट करें। Claude Code कार्ड पर **Powered by** स्विच है: आपका साइन-इन किया हुआ प्लान, या Anthropic API key।
3. **एक मॉडल चुनें।** आप बाद में प्रदाता बदल सकते हैं और हर फ़ीचर बना रहता है।
4. **कनेक्शन जोड़ें**, अगर चाहें। **Connections** खोलें, एक सेवा चुनें, फिर एक key पेस्ट करें या QR कोड स्कैन करें। तब से NAOTA उसी के असली आंकड़ों से रिपोर्ट देता है।

## रास्ता पहचानना

पेज स्क्रीन के बाईं ओर **6 समूहों** में बँटे हैं। कम इस्तेमाल होने वाले पेज (Command line, Plugins, Integrations, Saved logins, Shared links) नीचे खाते के मेनू में **Advanced** के अंदर रहते हैं। हर पेज की गाइड [docs/en/](../../en/README.md) में है।

| समूह | इसमें पेज | और पढ़ें |
|---|---|---|
| **Your brain** | Brain map, Chat, Documents, Memory | [चैट और आवाज़](../../en/02-chat-and-voice.md) · [ज्ञान ग्राफ़](../../en/03-knowledge-graph.md) · [सेशन](../../en/04-sessions.md) · [फ़ाइलें](../../en/05-file-manager.md) · [खुद सीखना](../../en/22-self-learning.md) |
| **Your team** | Assistants, Team chats, Chatbots, Know-how, Web browser | [Agents और workflows](../../en/07-agents-and-workflows.md) · [चैटबॉट](../../en/25-chatbots.md) · [ग्राहक बातचीत](../../en/28-customer-conversations.md) · [स्किल](../../en/06-skills.md) · [ब्राउज़र](../../en/38-browser.md) |
| **Jobs** | Tasks, Office | [Tasks](../../en/21-kanban-work.md) · [बार-बार के काम और रिमाइंडर](../../en/08-recurring-jobs.md) |
| **Connections** | Connections, Naota Store, My channels | [कनेक्शन और कारोबारी आंकड़े](../../en/09-connections-and-business-data.md) · [Telegram](../../en/11-telegram.md) · [Zalo](../../en/12-zalo-agent-mcp.md) |
| **Advanced** | Command line, Plugins, Integrations, Saved logins, Shared links | [टर्मिनल](../../en/27-code-terminal.md) · [प्लगइन](../../en/20-plugins.md) · [लॉगिन तिजोरी](../../en/33-login-vault.md) |
| **Setup** | Models, Preferences, My account | [मॉडल और इंजन](../../en/10-models-and-engines.md) · [शुरुआत](../../en/01-getting-started.md) · [सुरक्षा और खाते](../../en/14-security-and-accounts.md) · [इस्तेमाल और खर्च](../../en/23-usage-and-cost.md) · [NAOTA CLI](../../en/24-cli.md) |

यह भी देखें: [Second Brain: याद, Wiki और INGEST](../../en/13-second-brain.md) · [GitHub बैकअप](../../en/18-github-backup.md) · [नोट्स में Tasks और Dataview](../../en/19-tasks-and-dataview.md) · [ब्रांडिंग और आपका अपना डोमेन](../../en/15-branding-and-domains.md) · [समस्या सुलझाना](../../en/17-troubleshooting.md)

पहले दिन आज़माने लायक कुछ चीज़ें:

- **आंकड़े पूछें:** *"आज की बिक्री कल के मुकाबले कैसी है?"* NAOTA सही कनेक्शन से पूछता है और असली आंकड़ों के साथ एक-दो सुझाव देता है।
- **एक फ़ाइल दें:** कोई दस्तावेज़ या नोट डालें। NAOTA उसका सार बनाता है, मुख्य बातें निकालता है, उन्हें Wiki में जोड़ता है और अगले कदम सुझाता है।
- **एक काम सौंपें:** **Tasks** पर **Give Naota a task** दबाएँ और कुछ ऐसा लिखें *"इस हफ़्ते की बिक्री का सार दो, धीमा बिकने वाला माल ढूँढो, उसे बेचने के लिए तीन पोस्ट लिखो"*। यह काम की योजना बनाता है, चलाता है और रिपोर्ट देता है।
- **एक रिमाइंडर लगाएँ:** *"हर कामकाजी दिन 8:30 बजे मुझे विज्ञापन बजट जाँचने की याद दिलाओ"*। चैट में कहें; यह Tasks पेज की बार-बार वाली सूची में मिलेगा।
- **अपनी आवाज़ इस्तेमाल करें:** माइक दबाएँ, या hands-free चालू करें, और बस बोलें।

## .env में सेटिंग

हर लाइन खाली छोड़ने पर भी NAOTA चलता है। `env.example` को `.env` में कॉपी करें और सिर्फ़ ज़रूरी चीज़ें जोड़ें। हर वेरिएबल [docs/en/16-env-configuration.md](../../en/16-env-configuration.md) में समझाया गया है।

| वेरिएबल | क्या करता है | डिफ़ॉल्ट |
|---|---|---|
| `NAOTA_HOST` | सुनने का पता। `127.0.0.1` = सिर्फ़ यह मशीन, `0.0.0.0` = नेटवर्क के लिए खुला | `127.0.0.1` |
| `NAOTA_PORT` | पोर्ट | `7777` |
| `NAOTA_REQUIRE_LOGIN` | लॉगिन को ज़बरदस्ती चालू या बंद करने के लिए `1` या `0` (डिफ़ॉल्ट रूप से सर्वर पब्लिक होने पर चालू) | *(अपने-आप)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | deploy करते समय एडमिन बनाएँ | - |
| `NAOTA_ALLOWED_HOSTS` | स्वीकार किए जाने वाले अतिरिक्त host नाम (CSRF और DNS rebinding से बचाव) | localhost + आपका डोमेन |
| `NAOTA_STATE_DIR` | सेटिंग, सेशन और एन्क्रिप्शन key कहाँ रखी जाती हैं | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | वह फ़ोल्डर जिसमें हर दिमाग रहता है | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` आपके खुद जोड़े प्लगइन बंद करता है (वे सर्वर में असली Python चलाते हैं) | *(चालू)* |
| `TTS_VOICE` / `TTS_RATE` | कौन सी Edge TTS आवाज़ बोलती है, और कितनी तेज़ | `en-US-EmmaMultilingualNeural` / `+5%` |

## सुरक्षित रखना

- पब्लिक सर्वर पर लॉगिन किए बिना कुछ नहीं चलता, क्योंकि दिमाग के पास मशीन पर पूरे अधिकार हैं।
- authenticator ऐप वाला 2FA, गलत लॉगिन की सीमा, 8 या ज़्यादा अक्षरों के पासवर्ड, HTTPS पर `Secure` cookies, और 30 दिन बाद ख़त्म होने वाले सेशन।
- अनजान स्रोत से आए लिखने वाले अनुरोध ठुकरा दिए जाते हैं (CSRF और DNS rebinding से बचाव)।
- `settings.json` में API keys, OAuth tokens और bot tokens मशीन की अपनी अनोखी key से एन्क्रिप्ट रहते हैं।
- आपके जोड़े प्लगइन डिफ़ॉल्ट रूप से लोड होते हैं, लेकिन हर एक तब तक बंद रहता है जब तक आप उसे ऐप में चालू न करें। `NAOTA_ENABLE_USER_PLUGINS=false` सबको बंद कर देता है।
- कनेक्शन के अनुमति स्तर NAOTA खुद लागू करता है, मॉडल पर नहीं छोड़ता। सिर्फ़ पढ़ने वाला खाता कुछ भेज, भुगतान या पोस्ट नहीं कर सकता।

कोई सुरक्षा छेद मिला? कृपया पब्लिक issue खोलने के बजाय [SECURITY.md](../../../SECURITY.md) का पालन करें।

## अपडेट

ऐप में, **Releases** खोलने के लिए बाईं ओर नीचे वर्शन नंबर दबाएँ, फिर **Update right away** दबाएँ। आपको प्रोग्रेस बार दिखता है, और नए वर्शन में दिक्कत हो तो आप वापस जा सकते हैं। VPS पर: `cd naota && ./update.sh` नई इमेज खींचता है और रीस्टार्ट करता है। volumes में आपका डेटा बना रहता है।

## जब कुछ गड़बड़ हो

| आपको क्या दिखता है | क्या करें |
|---|---|
| Models पेज कहता है कि CLI नहीं है, पर आपने लगाया है | **NAOTA रीस्टार्ट करें।** चलते प्रोग्राम के पास अभी भी पुराना PATH है। |
| पोर्ट 7777 व्यस्त है और नया वर्शन शुरू नहीं होता | पहले पुराना रोकें (`stop-naota.bat`, या उसकी प्रोसेस ख़त्म करें), फिर दोबारा शुरू करें। |
| Hostinger इमेज नहीं खींच पाता | GHCR पैकेज को **Public** करें और GitHub build पूरा होने दें। |
| कोई दिमाग कहता है कि वह साइन इन नहीं है | **Models** पर जाएँ, उस प्रदाता का कार्ड खोलें और साइन इन करें। |

और समाधान [docs/en/17-troubleshooting.md](../../en/17-troubleshooting.md) में।

## इस repo में क्या है

```
naota/
├── server/          # बैकएंड: दिमाग, कनेक्शन, बैकग्राउंड काम, चैनल, याद
├── dashboard/       # स्क्रीन (सादा JavaScript, कोई build step नहीं)
│   └── i18n/        # स्क्रीन का टेक्स्ट, हर भाषा की एक JSON फ़ाइल
├── brains/          # हर Second Brain (पहला है brains/Brain Default)
├── system/          # ऐप के साथ आता है: बिल्ट-इन प्लगइन, सिस्टम स्किल, कनेक्शन सूची
├── docs/            # गाइड: अंग्रेज़ी docs/en/ में, अनुवाद docs/i18n/ में
├── tests/           # Python और JavaScript टेस्ट (python tests/run.py)
├── install.sh, install.ps1, update.sh   # इंस्टॉल और अपडेट स्क्रिप्ट
├── Dockerfile, docker-compose*.yml      # कंटेनर सेटअप
└── CLAUDE.md        # वह system prompt जिस पर NAOTA चलता है
```

## भाषाएँ

| हिस्सा | भाषाएँ |
|---|---|
| **NAOTA के जवाब** | कोई भी भाषा। आप जिस भाषा में लिखें उसी में, या Preferences में तय की गई भाषा में |
| **स्क्रीन और सर्वर संदेश** | 🇬🇧 English · 🇻🇳 Tiếng Việt, हर डिवाइस के हिसाब से, जब तक आप खुद न चुनें |
| **कनेक्शन सूची, प्लगइन, नए दिमाग की शुरुआती फ़ाइलें** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **यह पेज और क्विक स्टार्ट** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **पूरी गाइड** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

नई भाषा के लिए डेटा चाहिए, कोड नहीं: `server/lang_registry.py` में एक प्रविष्टि और एक `dashboard/i18n/<code>.json`, और चाहें तो `system/mcp-catalog.<code>.json`। जो अभी अनुवादित नहीं है, वह अंग्रेज़ी में दिखता है। मदद करना चाहते हैं? [CONTRIBUTING.md](../../../CONTRIBUTING.md#translations) देखें।

## हाथ बँटाना

बग रिपोर्ट, सुझाव, अनुवाद और pull requests का स्वागत है, अंग्रेज़ी या वियतनामी में।

- [CONTRIBUTING.md](../../../CONTRIBUTING.md): डेवलपमेंट कॉपी सेट करें, टेस्ट चलाएँ (`python tests/run.py`), कोड शैली का पालन करें।
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): हिस्से कैसे जुड़ते हैं, सर्वर मॉड्यूल के नक्शे के साथ।
- [Issue फ़ॉर्म](https://github.com/vuongtex/naota/issues/new/choose): बग बताएँ, फ़ीचर माँगें, अनुवाद की पेशकश करें।

कृपया [आचार संहिता](../../../CODE_OF_CONDUCT.md) का पालन करें, और सुरक्षा समस्याएँ [SECURITY.md](../../../SECURITY.md) के बताए तरीके से निजी तौर पर रिपोर्ट करें।

अगर NAOTA आपके काम आता है, तो repo पर एक ⭐ दूसरों को इसे ढूँढने में मदद करता है।

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## लाइसेंस

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai))। सर्वाधिकार सुरक्षित। NAOTA समुदाय के सदस्य NAOTA को मुफ़्त में डाउनलोड, इंस्टॉल और इस्तेमाल कर सकते हैं। देखें [LICENSE](../../../LICENSE)।

NAOTA दूसरों के बनाए दिमागों और टूल से बात करता है: Anthropic के [Claude Code](https://claude.com/claude-code) और [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview), OpenAI का [Codex CLI](https://developers.openai.com/codex/cli), xAI का [Grok Build](https://x.ai), Google का [Antigravity](https://antigravity.google), और [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) और [Ollama](https://ollama.com) के API। हर कनेक्शन [Model Context Protocol](https://modelcontextprotocol.io) पर चलता है।

<p align="center">वियतनाम में ☕ के साथ बनाया <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b> ने</p>
