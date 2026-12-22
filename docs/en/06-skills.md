# Skills

*[Tiếng Việt](../06-skills.md) · **English***

A skill is a ready-made ability you give Naota. It is a written set of instructions that makes the AI do one type of job the way you want it done: writing sales emails, building a sales page, doing deep research. When what you ask matches the skill's description, Naota brings those instructions in by itself, so you never have to paste the procedure again.

This page shows how to manage skills in the dashboard: sorting them into groups, searching, switching them on and off, adding, editing, deleting, exporting and importing, calling one yourself from the command menu, and asking Naota to write one for you.

## What a skill is made of

In Naota a skill is a folder with a `SKILL.md` file, at `skills/<slug>/SKILL.md` inside the selected brain. (Naota also copies it to `.claude/skills` so Claude Code can load it the native way. Older brains that kept skills in `.claude/skills` are moved into `skills/` automatically.) The file has three frontmatter fields that matter:

- `name`: the name shown for the skill.
- `description`: a short summary. It is also the **trigger** that decides WHEN the skill comes into play. This field has its own rules, so read the next section before you fill it in.
- `group`: a group name that lets the dashboard keep skills together (Marketing, Sales, Content...). It is required; if you leave it empty, the skill ends up in "Chung" (General).

Everything after the frontmatter is the detailed instruction the AI follows when the skill runs.

The real copy is `skills/<slug>/SKILL.md`. That is what the dashboard shows and what Naota loads through its router. Naota also keeps a **mirror** at `.claude/skills/<slug>` so Claude Code can load it natively. The mirror is the same in every way but one: a `description` longer than 150 characters is cut to 150 in the mirror, with an ellipsis, while the copy in `skills/` keeps your full text. The reason is that Claude Code lists every mirrored skill and its description at the start of each session, so that copy has to stay short. Naota itself always reads the full description from `skills/`.

## Rules for `description` (read this before making a skill)

People often get stuck here without knowing why. When you press **💾 Save changes**, the server checks `description` and **will not save** the skill if either rule is broken:

**1. No more than 1,024 characters** (the Agent Skills standard; the limit used to be 150). Naota reads the whole description when looking for a skill, so only text past the limit is ignored. Skills from Anthropic or another store that follow this standard work without changes.

**2. No empty opening phrases.** Openings such as "Activate when...", "Use this skill when...", "This skill is used for..." and the Vietnamese versions are blocked. Every skill would start the same way, so the phrase uses up characters and tells nothing apart. The refusal message shows the right form: say directly what the skill does, for example "Summarise meeting minutes into a task list."

Do it like this: a first sentence saying what the skill **can do**, then **when it should be used**, in the words you would use when asking for that job. Longer examples and lists of situations go in a `## When to use` section in the **body** of `SKILL.md`. Naota reads that section too when searching for a skill.

The same rules apply to the dashboard form and to skills suggested by the **Self-learning** page (a skill that breaks them is blocked and listed as skipped).

## How Naota picks a skill

Naota finds skills on four levels:

1. **Names.** The system prompt lists every enabled skill by slug, sorted by group. The list does not change from turn to turn, so the prompt cache keeps working.
2. **Suggestions on every turn.** Naota scores each skill against what you just typed (and against earlier messages when the new one is short, like "ok, go on"), using its whole description, its `## When to use` section, its headings and its group. The best few are placed at the top of the message the model receives, with their full descriptions. If no skill fits, none is added.
3. **Searching when needed.** The model can call `naota_use_skill(find=...)` to look for a skill for a job. `naota_search_tools`, and `find_skills()` inside `naota_code`, also return skills.
4. **Learning.** When a skill gets loaded after a request that the suggestions missed, Naota remembers that request for the skill (`Naota/skill-routing.json`), so a request phrased the same way finds it next time.

On the token-saving levels, Naota also loads a skill's body in advance when it is sure that skill is the right one. On Claude Code, skills keep loading natively as before.

This means a skill is only as good as its `description`. A description that names the ability and the right keywords fires at the right time. A vague one either never fires or fires for the wrong request.

Skills work on **every engine**. Claude Code loads them natively. ChatGPT/Codex, OpenRouter and the OpenAI/Anthropic/Google Gemini APIs use them through the router (Naota puts the skill list into the system prompt) together with the `naota_use_skill` tool. The differences per engine are in [Models & engines](10-models-and-engines.md).

## Calling a skill yourself: the "/" menu

You do not have to wait for a skill to fire on its own. Type **`/`** in the chat and a menu opens just above the input box:

- At the top are three session commands: **`/new` New conversation**, **`/reset` Reset session**, **`/stop` Stop**.
- Under them comes the selected brain's skill list. Each row shows `/slug`, the skill's name and its description.

Keep typing to narrow the list (slug matches come first, then names). Move with the **up and down arrows**, confirm with **Enter** or **Tab**, close with **Esc**. Clicking a row also works.

Choosing a skill puts `/slug ` in the chat box and leaves the cursor there; type what you want and press Enter. Naota turns that into the prompt: "Use the skill `<slug>` for this request: ... If no skill by that name exists, just handle my request normally." Choosing a session command runs it at once, without Enter.

On Telegram, sending `/<slug>` (followed by your request if needed) does the same. The one exception: while the engine is OpenRouter, Naota answers that skills need the Claude CLI engine and asks you to send /cli first.

## The router shows at most 20 skills

The list of skills Naota puts into the system prompt and into the description of the `naota_use_skill` tool **stops at 20 skills**. The rest is folded into one line: "…(+N more skills, see `Naota/index.md`)".

What that means: if more than 20 skills are enabled in your brain, number 21 onwards are **not in the router**, so on engines that rely on the router (ChatGPT/Codex, OpenRouter, the OpenAI/Anthropic/Google Gemini APIs) they will not fire by themselves. They are not broken and can still be loaded: calling `/slug` yourself works as usual, because `naota_use_skill` accepts any enabled slug, not only the 20 listed.

What to do: switch off the skills you do not use, so the 20 places in the router go to the ones you actually want Naota to pick up by itself.

## System skills and your own skills

Naota has two kinds of skill:

- **System skills** (cards marked "Built-in"): the standard NAOTA abilities, seven at the moment:

  | Slug | What it does |
  |---|---|
  | `naota-builder` | Makes or changes a Naota ability: an agent, skill, workflow, loop or plugin |
  | `ingest-source` | Takes a raw source into the Second Brain and boils it down into wiki knowledge |
  | `query-wiki` | Looks things up in the Second Brain and answers with citations |
  | `lint-wiki` | Checks the wiki for problems and lists what it finds |
  | `notes` | Saves the current message word for word into `sources/` (pictures too), and adds it to the wiki when it is worth it |
  | `html-to-webcake` | Converts an HTML page into a `.pke` file you can open in the Webcake page builder |
  | `security-audit` | Reviews source code for security: findings backed by evidence, each re-checked by a second agent, with a report of fixes |

  The originals sit in the app's installation folder, not in the brain. So they **exist in every brain** and **are updated whenever you update NAOTA**. You cannot delete them from the dashboard (deleting the files by hand just makes them come back at the next start). To stop using one, **switch it off** like any other skill; that choice survives every update.
- **Your own skills**: made with + Skill, through chat, imported from a `.zip`, or suggested by the Self-learning page. They are part of the brain's data, so a different brain means a different set of skills, and app updates never touch them.

You can still **Change** a system skill. Once you do, the copy in the brain is yours: Naota keeps your changes and no longer updates over them. To go back to the standard version with automatic updates, delete that skill's folder from the brain's `skills/` (on the Files page) and restart; the latest system version is installed fresh.

## Skill or Plugin?

The two are easy to mix up, because both are abilities you add to Naota.

| | Skill | Plugin |
|---|---|---|
| What it is | **KNOW-HOW**: an instruction file the AI reads and follows | **Real Python CODE** that runs inside the server process |
| What you get | A procedure, a template, a set of rules | A new **tool** every engine can call, and/or a **hook** that runs around each tool call |
| Where it is kept | `skills/<slug>/SKILL.md` in the brain | The `plugins/<slug>/` folder (`plugin.yaml` + `plugin.py`) |
| How to switch it on | Tick the box on its card | Also tick the box on its card. On a machine with `NAOTA_ENABLE_USER_PLUGINS=false`, plugins you install do not run |

How to decide: when you need **instructions** for using tools that already exist, write a Skill. When you need **one specific Python action** that nothing else provides (a calculation, reshaping data, a simple API call), write a Plugin. And when the thing is an outside data source that already has a server, connect it as an MCP on the Connections page instead of writing a plugin. More in [Plugins](20-plugins.md) and [Connections & business data](09-connections-and-business-data.md).

## How to get there

Open the dashboard (port 7777 by default). In the left rail, open the **Your team** group and click **Know-how**.

The page title is **Know-how**, with a status line like "3/5 enabled · source `skills/`". It tells you how many skills are switched on out of the total, and reminds you that they come from the current brain's `skills/` folder.

To the right of the title are two buttons: **Bring in a pack** (bring in a skill package from outside) and **+ Make a skill** (make a new one).

If the brain has no skills yet, the page says "This brain has no skills yet. Press + Skill to make your first; it saves into skills/ and lands in a group by itself.".

## How the Know-how page is laid out

Once there are skills, the page has two parts:

- **Groups (left column):** first **Show all**, then every group in alphabetical order, each with the number of skills in it. Click a group to show only its skills.
- **Skill list (right):** at the top, the current group's title, how many skills are shown, and a **Search skills…** box. Below that, the skill cards.

Each card shows:

1. A tick box at the start for switching it on or off.
2. The skill name (with a 🧩 icon). System skills also have a **Built-in** badge.
3. The `description` line.
4. A last line: 📂 group name · slug. Skills that come from the `.agents` folder add a ".agents" note. Usage information ends the line (see below).

Switched-off skills look faded. Pointing at a card shows its buttons on the right: **Change**, **⤓ Save as .zip**, **Remove**. **Built-in** skills only have **Change** (they cannot be exported or deleted). On screens narrower than 860px, the buttons always show at the bottom of the card, because a phone cannot hover.

### "used N times" and "no usage seen"

At the end of the group · slug line, Naota shows one of two labels:

- **"used N times, last on <date>"** once the skill has been loaded at least once.
- **"no usage seen"** (faded, in italics) when 30 days have gone by without any sign of use.

Read this as a **signal that only counts in one direction**, so you do not judge a skill unfairly. Naota can only count loads that go through the `naota_use_skill` tool. When Claude Code loads a skill natively from `.claude/skills`, the counter does **not** see it. So "used N times" is definitely true, but "no usage seen" only means there is no proof of use, **not** that the skill is useless. Pointing at the label shows this explanation. Nothing is switched off or deleted because of the label; that is your decision.

The numbers are kept in `Naota/skill-usage.json` in the brain, apart from `SKILL.md`, so using a skill does not fill the brain's git history with small changes.

## Searching for a skill

Type in the **Search skills…** box above the list. The list filters as you type, matching your words against the name, description and slug. The search works inside the group you have selected: with a particular group open, it only searches that group. Click **Show all** first to search everything.

## Switching one skill on or off

1. Open the **Know-how** page.
2. Find the skill.
3. Click the tick box at the start of its card. Ticked means on, empty means off.

Switching a skill off moves its folder into a separate place called `.disabled` (the path becomes `skills/.disabled/<slug>`) and removes the mirror in `.claude/skills`. It is **truly** off: no engine loads a skill from `.disabled`, so Naota stops using it. Switching it on moves the folder back to `skills/<slug>` and mirrors it again for Claude's native loading.

Switching on and off never deletes anything. You can turn a skill off for a while and back on whenever you like without losing what you wrote.

If something goes wrong, Naota tells you the state could not be changed and why.

## Adding a skill, step by step

1. On the **Know-how** page, press **+ Make a skill**.
2. Fill in the form:
   - **What the skill is called**: something easy to remember, such as "Write sales emails".
   - **By group**: type a group name, such as "Marketing". The box suggests groups you already use; click one to stay consistent. Do not leave it empty, or the skill goes to "Chung".
   - **About**: one sentence saying what the skill does, **no longer than 1,024 characters**, and not starting with "Activate when..." (see the rules for `description` above). If you break the rules, the server refuses and nothing is saved.
   - **Guide text**: write the detailed instructions the AI should follow (steps, templates, rules). This is also where the `## When to use` section with full trigger examples belongs. If you leave it empty, Naota writes a minimal body from the name and description.
3. Press **💾 Save changes**. To give up, press **Cancel**.

When you save, Naota makes the **slug** from the name: lower case, Vietnamese accents removed, spaces turned into hyphens ("Viết email" becomes `viet-email`). A plain ASCII slug without accents makes loading the skill more reliable on every engine. The `skills/<slug>/SKILL.md` folder is created for you; you never make files by hand.

## Editing a skill

1. Point at the skill's card and press **Change**.
2. The form opens with what the skill holds now (name, group, description, SKILL.md content).
3. Change what you need.
4. Press **💾 Save changes**.

Editing keeps the slug and the folder and only rewrites `SKILL.md`. This is where you sharpen `description` so the skill fires more accurately, or add a step to its instructions.

If the skill was **switched off**, it stays off after you save; Naota does not switch it on for you.

## Moving a skill to another group

The easiest way is to press **Change**, change the **By group** box and press **💾 Save changes**. The group is just a label in the frontmatter. Changing it only moves the skill to another place in the group column; it does not change whether the skill gets loaded.

## Deleting a skill

1. Point at the skill's card and press **Remove**.
2. Naota asks you to confirm: `Delete the skill "<name>"? Its skills/<slug> folder will be deleted as well.`
3. Agree, and it is deleted.

This cannot be undone: the whole skill folder is removed from disk, with no recycle bin. If you only want to stop using it for a while, **switch it off** instead. System skills have no Remove button.

## Exporting and importing skills

- **⤓ Save as .zip** (on each skill card) downloads that skill as a `.zip` you can give to someone else. **Built-in** skills do not have it, since every brain already has them.
- **Bring in a pack** (at the top of the page, beside + Make a skill) lets you choose a file to bring into the selected brain. It takes a `.zip` (a Naota package), a single `.md`, or a Claude `.skill` package (Naota finds the `SKILL.md` inside and puts it in the right place). Naota first asks: "If an agent/skill/workflow with the SAME NAME exists, OVERWRITE it with the new one?" Press OK to overwrite, or Cancel to keep the existing ones and only add what is missing. Afterwards Naota lists what was imported and what was skipped.

A skill is a set of instructions the AI will follow, so only import packages from people you trust. How to package skills together with what they depend on is explained in [Agents & Workflows](07-agents-and-workflows.md).

## The Suggested tab in the Naota Store

The first tab of the **Naota Store** is **Suggested**. It holds skills copied **exactly as written** from the author's own GitHub repo (for example Remotion's official skills, or Lemo-Opuscar for short films made with code). Nothing is translated or changed, so you read exactly the author's words.

- Every card has an **Follows the author's updates** line that links to the GitHub repo and shows the date the newest version was taken.
- Once a day the store compares them with the original repo. When the author changes a skill, the pack gets a new version, Naota tells you through the bell, and you press **Update** (with the usual confirmation screen).
- Any skill you edited yourself is kept on update and never overwritten.
- When a skill comes with its own files (`scripts/`, `references/`...), Naota gives the model the skill's folder when it loads the skill, so it can find those files.

## Asking Naota to write a skill for you

You do not need the form. Open the chat and ask, for example: "Create me a skill for writing Facebook captions for a cosmetics shop, triggering when I ask for sales captions." Naota writes `SKILL.md` and saves it in `skills/`. The basics of chatting are in [Chat & voice](02-chat-and-voice.md).

When Naota makes a new skill, it is told to put it in the right group. It looks at your existing skills to see which groups you use and chooses the nearest one. Only if none fits does it start a new group with a short subject name (Marketing, Sales, Content, Operations, Finance, AI, Productivity, Personal). That keeps new skills from piling up in "Chung".

## Skills and Agents

On the **Assistants** page, when you create or edit an agent, there is a **Skills** section where you tick the skills that agent may use. Agents can only list skills once the brain has some in `skills/`. If it has none, the section says the vault has no skills yet and that you can create the agent now and give it skills later. More in [Agents & Workflows](07-agents-and-workflows.md).

## Buttons and states at a glance

| What you see | What it means or does |
|---|---|
| **Bring in a pack** | Brings a `.zip` / `.md` / `.skill` package into the selected brain |
| **+ Make a skill** | Opens the form for a new skill |
| Tick box on the card | Ticked = on; empty = off (moved into or out of `.disabled`) |
| **Change** | Opens the editing form |
| **⤓ Save as .zip** | Downloads the skill as a `.zip` to share (not on system skills) |
| **Remove** | Removes the whole skill folder (asks first; not on system skills) |
| **💾 Save changes** | Saves the skill (new or changed) |
| **Cancel** | Closes the form without saving |
| The **Search skills…** box | Filters by name, description and slug |
| The **By group** column / **Show all** | Shows only one group's skills, or all of them |
| The **Built-in** badge | A skill that comes with the app and is in every brain; it can be switched off but not deleted |
| A faded card | The skill is switched off |
| The "x/y enabled" line | x skills are on out of y |
| "used N times, last on …" | The skill was loaded through `naota_use_skill` N times |
| "no usage seen" | No sign of use for more than 30 days; a hint, not a verdict |

## Tips

- In `description`, say what the skill does in the first sentence and when to use it after that, in your own everyday words. Keep it to 1,024 characters or fewer.
- Put long examples and lists of situations in `## When to use` in the body. Naota reads that section too when looking for a skill.
- Make each skill do one clear job. A skill that tries to cover too much fires on the wrong requests; it is easier to split it and keep the parts in one group.
- Switch on as many skills as you like: the router names every one of them, and on each turn only the few that fit are sent with their full description.
- Keep group names consistent. In the **By group** box, pick a suggestion rather than inventing a new name, so the group column does not split into many small groups.
- When you are not sure about a skill, make it and **switch it off** when you are not using it, instead of deleting it and making it again.
- When you need to be sure a particular skill is used, call it yourself with `/slug` rather than hoping it fires.

## Common problems

- **You pressed 💾 Save changes but the skill is not in the list:** most likely `description` broke a rule (over 1,024 characters, or starting with "Activate when..."). The server refused to save, and the page just went back to the list without showing the error. Press **+ Skill** again, keep the description under 1,024 characters, drop the empty opening and save again.
- **You made a skill but Naota never uses it:** check three things in this order. First, is it **switched on** (the card is not faded and the box is ticked)? Second, does `description` clearly say what the skill does? Third, are more than 20 skills switched on in the brain? If so, yours may be outside the router; switch some others off, or call it yourself with `/slug`.
- **The list is empty although you made skills:** check that you are in the right brain. Skills come from the selected brain's `skills/`, so a different brain shows a different list.
- **Switching on or off says the state could not be changed:** usually a folder permission problem or a locked folder. See [Troubleshooting & FAQ](17-troubleshooting.md).
- **A skill says "no usage seen" although you know it is used:** that is expected. Naota only counts loads through `naota_use_skill`; Claude Code's native loading is not counted. Do not delete a skill because of that label.
- **A skill card has no Remove button:** it is a system skill. Switch it off if you do not want it.
- **You deleted a skill by mistake:** deleting is final and cannot be undone from the dashboard. Next time, switch a skill off instead of deleting it when you only want a break from it.
- **The skill landed in "Chung":** the By group box was empty when you saved. Press **Change** and fill it in.

## See also

- [Agents & Workflows](07-agents-and-workflows.md) - giving skills to agents, chaining steps, exporting and importing with what they depend on.
- [Plugins](20-plugins.md) - for when you need a tool that runs real code, not instructions.
- [Models & engines](10-models-and-engines.md) - skills work on every engine; native loading (Claude Code) compared with the router (`naota_use_skill`).
- [Chat & voice](02-chat-and-voice.md) - asking Naota to make a skill, and the "/" menu.
- [Self-learning](22-self-learning.md) - where Naota suggests new skills from earlier conversations.
- [Second Brain: memory, Wiki, INGEST](13-second-brain.md) - the brain where skills are kept.
