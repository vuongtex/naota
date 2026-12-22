<!-- translated-from: QUICKSTART.en.md sha256:b8c936522aba -->
# NAOTA - क्विक स्टार्ट

*[English](../../../QUICKSTART.en.md) · [Tiếng Việt](../../../QUICKSTART.md) · [简体中文](../zh/QUICKSTART.md) · [Español](../es/QUICKSTART.md) · [日本語](../ja/QUICKSTART.md) · **हिन्दी** · [Português](../pt-BR/QUICKSTART.md) · [한국어](../ko/QUICKSTART.md) · [Русский](../ru/QUICKSTART.md) · [Deutsch](../de/QUICKSTART.md) · [Français](../fr/QUICKSTART.md) · [Bahasa Indonesia](../id/QUICKSTART.md)*

> यह पेज अंग्रेज़ी quick start का अपने-आप तैयार किया गया (automatic) अनुवाद है।

यह पेज आपको कुछ ही मिनटों में शून्य से एक चालू NAOTA तक ले जाता है। हर फ़ीचर की अपनी guide [docs/en/](../../en/README.md) में है।

## निजी कंप्यूटर (Windows, macOS) - installer डाउनलोड कीजिए

रोज़ इस्तेमाल होने वाले कंप्यूटर पर NAOTA किसी आम app की तरह इंस्टॉल होता है। आप एक फ़ाइल चलाते हैं, और उसके बाद NAOTA का icon ही उसे खोलता है। Installer देखता है कि मशीन में पहले से क्या है (Git, Python, Node, AI ब्रेन) और सिर्फ़ वही जोड़ता है जो कम है।

- **Windows 10/11:** [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe) लीजिए, उस पर double-click कीजिए और Next दबाते जाइए। इंस्टॉल का हर चरण Setup window के अंदर ही दिखता है, कोई अलग काली window नहीं खुलती, और पूरा काम कुछ मिनटों में हो जाता है। आख़िर में Desktop और Start menu में NAOTA का icon आ जाता है।
- **macOS 11 या नया:** **Terminal** खोलिए (Launchpad में Terminal टाइप कीजिए), नीचे की लाइन paste कीजिए और Enter दबाइए। इस तरह इंस्टॉल किए गए app पर macOS कोई चेतावनी नहीं दिखाता:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  यह script NAOTA डाउनलोड करता है, **NAOTA** को **Applications** में रखता है और उसी Terminal window में इंस्टॉल पूरा कर देता है। यह एक बार NAOTA admin account और आपके Mac का password पूछ सकता है। फिर NAOTA को Launchpad से शुरू कीजिए।

  आप फ़ाइल से भी इंस्टॉल कर सकते हैं: [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg) लीजिए, उसे खोलिए, **NAOTA** को **Applications** में खींचकर डालिए और Launchpad से शुरू कीजिए। App पर अभी Apple Developer ID का signature नहीं है, इसलिए macOS पहली बार खोलने से मना करता है; उसे आगे जाने देने के लिए नीचे "blocked" वाले notes देखिए।

Icon NAOTA को उसकी अपनी window में खोलता है, बिना address bar के। कंप्यूटर शुरू होने पर NAOTA भी अपने-आप शुरू हो जाता है, और app के अंदर का **Update** बटन बाकी किसी भी install की तरह काम करता है। आपका data आपके user फ़ोल्डर के अंदर `Naota` फ़ोल्डर में रहता है, और app हटाने पर भी वह फ़ोल्डर बना रहता है।

**Windows: बिना चेतावनी screen वाला तरीका (सुझाया गया)।** Windows installer पर अभी code signature नहीं है, इसलिए पहली बार डाउनलोड करने पर browser उसे रोक देता है। एक लाइन की command वही installer, NAOTA logo समेत, बिना रुकावट ले आती है। Start दबाइए, `PowerShell` टाइप कीजिए, उसे खोलिए, यह लाइन paste कीजिए और Enter दबाइए:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

अगर browser से डाउनलोड रुक गया हो:
- Edge या Chrome कहता है "Naota-Setup.exe isn't commonly downloaded" और कुछ नहीं रखता: Downloads सूची में उस लाइन पर pointer ले जाइए, तीन बिंदुओं वाला बटन दबाइए, **Keep** चुनिए, फिर **Show more** और **Keep anyway**।
- Windows कहता है "Windows protected your PC": **More info** दबाइए, फिर **Run anyway**।
- Antivirus फ़ाइल हटा देता है, या Windows उसे रोक देता है और **Run anyway** का विकल्प नहीं देता (Smart App Control चालू है): .exe को छोड़ दीजिए। [Git](https://git-scm.com/download/win) इंस्टॉल कीजिए, PowerShell खोलिए, यह लाइन paste कीजिए और Enter दबाइए। पूरा होने पर NAOTA http://localhost:7777 पर मिलेगा और कंप्यूटर के साथ शुरू होगा:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS app खोलने से मना करता है: **System Settings → Privacy & Security** खोलिए, सबसे नीचे तक scroll कीजिए, **Open Anyway** दबाइए, और NAOTA को फिर से शुरू कीजिए।

## विकल्प 1 - Docker Manager वाला Hostinger VPS (एक click में)

> 🛒 **अभी VPS नहीं है?** [Hostinger VPS यहाँ मिलता है](https://www.hostinger.com?REFERRALCODE=VUONGTEX)। उसके साथ Docker Manager आता है, जो NAOTA को एक click में इंस्टॉल कर देता है। VPS तैयार हो जाए तो नीचे के चरण अपनाइए।

1. hPanel में VPS → **Docker Manager** → **Compose** → **Compose from URL** पर जाइए।
2. यह address paste कीजिए:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. (वैकल्पिक, HTTPS वाले domain के लिए) **Environment** box में यह डालिए:
   ```
   DOMAIN_NAME=naota.<vps-hostname>.hstgr.cloud
   ```
   (Hostname hPanel → VPS में दिखता है, जैसे `naota.srv1234567.hstgr.cloud`।)
4. **Deploy** दबाइए और 1 से 3 मिनट दीजिए। फिर **Open** बटन (या `https://<DOMAIN_NAME>`) app खोल देता है।
5. पहली screen आपसे एक admin account बनाने को कहती है। उसके बाद container के terminal से Claude Code में एक बार sign in कीजिए: `claude auth login --claudeai`।

**Ubuntu 26** वाले VPS पर, या Hostinger के Traefik के बिना किसी सादे system पर, वही address paste कीजिए और चाहें तो `DOMAIN_NAME` खाली छोड़ दीजिए। तब **Open** आपको `https://naota.srvXXXX.hstgr.cloud` या `https://srvXXXX.hstgr.cloud` पर भेजता है, और **Preferences → Domain** बताता है कि वह address कब चालू हुआ। Stack का `naota-gateway` container `DOMAIN_NAME` के लिए HTTPS certificate तब तक ले लेता है जब तक ports 80 और 443 खाली हों, इसलिए firewall में दोनों खोल दीजिए।

Update करना: app के Releases पेज पर **⬆ Update right away** दबाइए, या Docker Manager में **Redeploy** (image `:latest` है, `pull_policy: always` के साथ)। दोनों ही तरीकों में ब्रेन का data उसके volume में बना रहता है।

## विकल्प 2 - किसी भी कंप्यूटर या VPS पर Docker

> 🛒 **VPS ढूँढ रहे हैं?** यह विकल्प [Hostinger VPS](https://www.hostinger.com?REFERRALCODE=VUONGTEX) पर भी चलता है।

```
docker compose -f docker-compose.yml up -d
```
फिर http://localhost:7777 खोलिए। Caddy के ज़रिए HTTPS के लिए command में `-f docker-compose.https.yml` जोड़िए।

## विकल्प 3 - सीधे Windows पर, बिना Docker

1. Python 3.12 और Node 22 इंस्टॉल कीजिए।
2. Project फ़ोल्डर में एक बार `setup.bat` चलाइए। यह .venv बनाता है, dependencies इंस्टॉल करता है और दो CLI engines, Claude Code और Codex, भी इंस्टॉल कर देता है।
3. NAOTA को background में शुरू करने के लिए `start-naota.bat` चलाइए, और रोकने के लिए `stop-naota.bat`।
4. Browser में http://localhost:7777 पर जाइए।

## शुरू होने के बाद

- **Models** पेज पर **engine और model चुनिए** (Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama)।
- **Connections** पेज पर **अपना data जोड़िए** (POS, ads, calendar, Zalo...), ताकि reports असली आँकड़ों पर बनें। देखें [docs/09](../../en/09-connections-and-business-data.md)।
- **Memory** पेज पर **ब्रेन का GitHub पर backup लीजिए**, ताकि कोई data न खोए। देखें [docs/18](../../en/18-github-backup.md)।
- **Preferences** के **Amount used** टैब में **tokens के इस्तेमाल पर नज़र रखिए**। देखें [docs/23](../../en/23-usage-and-cost.md)।

## सारी guides

[docs/en/README.md](../../en/README.md) में हर फ़ीचर की एक guide है: chat और आवाज़, knowledge graph, skills, agents, workflows, बार-बार चलने वाले jobs, Kanban, खुद सीखना, connections, Telegram, Zalo, plugins, सुरक्षा, backup और भी बहुत कुछ। वियतनामी guides [docs/README.md](../../README.md) में हैं।

## आम समस्याएँ

- **Hostinger पर Update बटन कुछ नहीं करता।** यह `naota-watchtower` container पर निर्भर है, जो stack के साथ आता है। अगर stack "Partially running" दिखाए, तो उस container का log पढ़िए। ठीक न हो सके तो Docker Manager में **Redeploy** से update कीजिए।
- **ChatGPT/Codex जवाब देता है "model not supported"।** Models पेज पर कोई Codex model चुनिए, जैसे `gpt-5.5`। `gpt-5-mini` और `gpt-4o` API models हैं, और Codex account उन्हें नहीं चला सकता।
- बाकी सब के लिए: [docs/17 - Troubleshooting](../../en/17-troubleshooting.md)।
