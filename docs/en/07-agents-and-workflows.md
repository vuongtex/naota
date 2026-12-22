# Agents and Workflows

*[Tiếng Việt](../07-agents-va-workflows.md) · **English***

This page is about building AI helpers that each have one speciality (Agents) and linking them into pipelines that run by themselves (Workflows). A typical case: one agent researches, one writes, one reviews, and a workflow runs "research > write > check" to give you a finished result in a single run.

## Agents and Workflows in short

- **An Agent** is like an AI staff member with a set job. Every agent has a name, a description of its role, detailed working instructions (the system prompt), the skills it is allowed to use, a **model it runs on**, and a **memory of its own** that grows over time. The model can come from **any provider you have connected** on the Models page: Claude (Claude Code), ChatGPT (Codex), Grok Build CLI, Antigravity CLI, OpenRouter, Anthropic API, OpenAI, Google Gemini, Groq. The list is built from the providers you have connected, so each new connection adds more choices. Every provider can read and write vault files and use MCP; Claude Code and Codex can also run shell commands and browse the web. If the chosen provider fails while running, Naota switches to another brain instead of leaving the agent without an answer. (Ollama cannot run agents yet, so it is not in the list.) The model you give an agent IS the one used when the workflow runs.
  - Safety note: when a workflow runs **by itself in the background** (the Kanban dispatcher, in the restricted file-tool mode), the agent runs on Claude Code so that the safe tool limits hold, even if you chose another provider. The model you chose is used when you message the agent on the **Assistants** page.
  - The one exception is an agent set to **ChatGPT**: its restricted background step really does run on ChatGPT (Codex). It can only call the tools that step allows, through Naota Hub and at the job's permission level; shell commands, the web, sub-agents and apps outside the Hub are switched off, and file writes go through the Hub. If Codex is not installed or the restricted setup cannot be built, that step runs on Claude Code as before.
  - An agent set to **Ollama** (local or Ollama Cloud) works the same way: its restricted background step runs on Ollama with only the tools the step allows and no shell. If Ollama is not set up or cannot be reached, the step fails with a clear error instead of quietly moving to Claude Code.
- **A Workflow** is a chain of steps, and each step gives one task to one agent. A step's result can be passed on to the next. You can add a **checking step**: a second agent acting as reviewer, which starts by assuming the result is wrong until shown otherwise; if the check fails, the workflow tries again a few times.
- Each agent and workflow is saved as an **.md file in the vault** (the selected brain). You can read it, change it by hand, and Naota can make one for you from chat.

See also: choosing an agent's model in [Models and engines](10-models-and-engines.md), and making and switching on skills to give agents in [Skills](06-skills.md).

## Where to find it

In the dashboard sidebar (port 7777 unless you changed it), open **Your team > Assistants**. The page has two tabs, **Assistants | Processes**. Know-how stays in the Your team group; Plugins are in the Advanced group.

- On the left: pick a tab, search or filter by tag (on the Processes tab, by group), then choose an assistant. The ones you used recently come first.
- In the middle: chat with the assistant you chose.
- On the right: the agent's settings and conversations, or the workflow's progress and run history.

On a narrow screen, the list and details buttons open the side drawers. Switching brains also switches the lists and conversations.

## Talking to an agent

1. Choose **Assistants** and pick an agent in the left column.
2. Send a message in the middle. The reply follows the agent's role, instructions and private memory.
3. Change its name, role, instructions, skills or model on the right and press **Save edits** (or Ctrl+S). The save bar stays at the bottom of the form: it shows "Changes not saved yet" with a yellow dot while something is not saved yet, and "All saved" afterwards.
4. The new conversation button starts a separate chat with the same agent. An agent can have several conversations; open a recent one on the right to carry on.

Assistant conversations are kept apart from Naota's main chat history. Going back to an assistant opens its latest conversation.

**The model Naota Core uses**: unless you change it, Naota Core uses the main model, so changing the main model changes Core as well. Choosing another model in the model bar of any Naota Core chat fixes it for **all of Naota Core**: every Core chat, new reports included, uses it until you change it again. Choose **Same model as the main chat** in the list to undo that.

### Naota Core decides which notices ring

Naota Core chooses which notices make a sound (red dot on the bell, a push on your phone, your Telegram).

- Each notice is in a **group** (Nudges, Ideas from the assistant, Waiting on your answer, Chatbot with customers, Linking and logging in, Problems, Finished jobs, Agents checking in, Work groups, Spending, New versions, Everything else) and has a **level**: normal, important or urgent.
- **To begin with, only urgent notices ring**: reminders, questions waiting for you, a customer asking for a real person, a chatbot that is failing, Naota not being usable, a change on a page you are watching. The **Ideas from the assistant** group rings from important upwards to begin with (see Auto below). Other notices wait in the bell, under **Filtered out (N)** at the bottom of the list. A job you handed over in a chat still reports back into that chat.
- The bell's **Filter alerts** tab: set each group to **All of it**, **Notable and above**, **Only urgent** or **Silent**; see the kinds that have their own rule; see recent changes and **Take back** them.
- Each notice has two buttons, **Worth it** and **Skip these**. To react with an emoji, press **Open in Naota Core**: the notice becomes a message in the Naota Core chat, and you add a Resonance emoji (👍 ❤️ 😂 😮 😢 😡) as you would on any answer, with "It should have spoken up" or "Better quiet (it butted in)" if you want. Naota Core adjusts itself from this: Skip these filters that kind out; Worth it on a filtered notice makes that kind always ring; a group with many bad reactions moves down one step. Every time, Naota Core says so in its chat.
- A kind that rings for the 3rd time within 6 hours is filtered out as "repeated" for the rest of those 6 hours.
- Naota Core **never hides an urgent notice on its own**. Only you can, with Off or Not needed.
- You can also say it in the Naota Core chat, for example "turn off Zalo sign-in notices" or "tell me everything". Naota Core uses the `naota_notify` tool and gives you a code you can use to undo it.

### Auto: assistants that suggest and remind by themselves

Switching **Auto** on for an assistant gives it **full access**. Naota asks you once when you switch it on.

- **It keeps an eye out.** In its private chat with you, whenever it wakes up by itself, the assistant uses every connected tool (email, calendar, sales, ads, web search...) that fits its role.
- **It acts** when the job is part of its role and you would clearly want it done. Whatever it did is always reported.
- **It plans when to look again.** When something has a date (a race, a meeting, a deadline), the assistant picks a time to check, such as the morning or the evening before. At that time it looks at the sources again and decides whether to message you. Planned checks appear under **Checking back later** in the assistant's Proactive pulse section; it cancels the ones that no longer matter.
- **It only messages you when it is worth it.** Something new, timely and that you can act on. Two short paragraphs at most, one concrete piece of advice, with real links to the sources.
- **Two kinds of message.** Reminders with a time go to **Nudges** (they always ring). Suggestions go to **Ideas from the assistant** (they ring by default; you can lower or switch this off in the bell's Filter alerts tab).
- **It learns from your reactions.** ❤️ or 👍 on a helpful message makes it look more often (up to once an hour); ignoring or disliking a message slows it down. Every look counts towards the assistant's daily limit of turns it starts itself.

Auto only works like this in the **private chat**. In a Team, permissions still follow the Team's **Full access**. A server admin can set `NAOTA_PULSE_TOOLS=0` to put every assistant back to the old, text-only way of waking up.

### Improving itself when you ask

Tell Naota or an assistant "improve yourself", "rework the email skill", "improve the whole system"... and it does it with the `naota_improve` tool:

- **Changes inside the brain, with a backup.** The assistant's own role, instructions, skills and model (`agents/<slug>.md`), other assistants, skills, workflows, loops, memory and the brain's `CLAUDE.md`. Each change gets an id and a few lines showing what changed.
- **Undo by asking.** "Undo #12" puts the file back as it was; a file it created is removed. The undo has its own id, so it can be undone too.
- **Naota's own code as well.** This needs the GitHub card connected with a token that can reach `vuongtex/naota`. The assistant attaches the repo to the chat and works on its own branch; after the turn Naota checks the change locally, opens a PR, follows CI and merges when it is green (see [GitHub in chat](34-github-in-chat.md)). The Release workflow gives the new version its number.
- **It updates itself.** Once the new version is out, say "update now": Naota waits for the chat turn to end, then runs exactly what the Update button runs, and goes back to the old version by itself if the new one does not start.

Only **you** can ask for this: in your own chat, or through a Kanban job or reminder you set up. Auto's own wake-ups and bots that talk to customers never change themselves; they only suggest. Plugins have their own path (`naota_plugin`, always off until you switch them on).

### Unread messages and muting

The assistant list behaves like a list of messages:

- An assistant with a new message (you wrote, the assistant replied, or a background job reported into its chat) **moves to the top**. Naota Core and **Pinned on top** assistants still stay first.
- An assistant card shows how many messages are **unread** in the bottom corner, next to the time. Opening that assistant's chat clears it, in every open tab.
- The **⋮** button on each card has **Silence alerts**, with **Next 1 hour**, **Next 4 hours**, **Till 8:00 AM** or **Until you turn it back on**. A muted card shows a crossed-out bell and a grey unread number. Messages still arrive in the chat and the bell, only without a sound or a push. Press **Turn alerts on** to switch them back on.

## Making, finding and Naota Store

Pick a tab and use the button at the bottom of the left column to make an agent or a workflow. **Naota Store** opens the matching catalogue of packages. Agents are sorted by **tags**, workflows by **group** (see below).

Search looks at names, slugs, roles, descriptions and tag names, and works without accents. Search and the tag filter (the group filter on the Processes tab) work together. Items you have not used come after the recently used ones, sorted by name.

### Agent tags

An agent can have **several tags** (for example Marketing, Writing, Engineering); an agent's old group has become one tag. Tags are only for sorting and finding agents:

- **Add or remove a tag:** the **...** button on an agent, then **Tag**. Click a tag to add or remove only that one; the **Add a tag…** box makes a new one and adds it. The other tags stay.
- **Filter:** the bar above the list chooses **Every agent**, **No tags** or a single tag. An agent with several tags shows under each of them but appears only once in the list.
- **Rename or delete a tag:** the **...** next to the tag in the filter bar. A new name applies to every agent with that tag; renaming to a name that already exists joins the two. Deleting only removes the label, never an agent, chat or goal.
- Tags are not part of the settings form: saving the form never changes them.

A tag is **not** a chat group: tagging an agent does not add it to any group chat. It also does not choose a reviewer, give any rights or switch on Resonance. Workflows still use **groups**.

## Making an Agent with the form

1. Open **Assistants > Assistants**.
2. Press the button at the bottom left to make an agent. An editor opens on the right.
3. Fill it in:

| Field | What it is | Tip |
|---|---|---|
| **Its name** | The name shown on the agent's card. Must be filled in. | e.g. "Email specialist" |
| **Role (a few words)** | One sentence saying what the agent does. | e.g. "Writes sales emails in a friendly voice" |
| **System prompt (the detailed way it works)** | The long instructions: how the agent works, its rules, the output you want. | e.g. writing rules, words to avoid, the format of the answer |
| **Skills** | The skills in the vault; tick those the agent may use. | Choose skills that suit the role |
| **Model** | A list with 8 choices; see the table below. | Sonnet for a balance, Opus for hard thinking, Haiku for quick and cheap |

4. Press **New agent** (for an agent that already exists the button reads **Save edits**). If the Name is empty, Naota says "A name is needed".
5. The new card appears in the list with a 🤖 icon, the model name and the skills it was given. With no skills, the card says "no skills yet".

About the Skills field: the list comes from the vault's skill folder. If the vault has no skills, the panel says so and explains that you can make the agent now and add skills later. Making skills is explained on the [Skills](06-skills.md) page.

### The assistant's picture

The editor opens with the assistant's picture. It starts as a Naota figure; change its shape, colour and eyes under **Pick a new avatar**. To use a picture of your own:

1. Press **Add a photo** and choose an image (PNG, JPG, WEBP or GIF).
2. The **Frame your picture** box opens. Drag the picture to move it. Zoom with the slider, the **-** and **+** buttons, the mouse wheel, or two fingers on a phone. Whatever is inside the circle becomes the avatar.
3. Press **Pick this photo** (**Cancel** keeps the old one), then **Save edits**.

**Seeing the whole picture:** click the avatar to open the full, uncropped picture, with zoom and download as for a picture in the chat. Naota keeps a large copy, at most 2048px on its longest side, without the place it was taken.

A picture uploaded before this feature only has its small 256px copy, so it opens small with a line explaining why. Upload it again to see it in full.

A Team's picture (in the team settings) works the same way: fit it when uploading, click it to see it whole. The mascot's own picture also goes through the fitting box when you upload it.

### Choices in the Model list

| Choice | Group | Runs on |
|---|---|---|
| **Default (per CLI)** | (no group) | See the explanation below the table |
| **Sonnet**, **Opus**, **Haiku**, **Fable** | Claude (Claude Code) | Claude Code |
| **GPT-5.5**, **GPT-5.4**, **GPT-5.3 Codex** | ChatGPT (Codex, needs a ChatGPT sign-in) | Codex CLI |

A note under the Model field explains that agents run through the provider's CLI: Claude means Claude Code, and ChatGPT means Codex (which needs you to be signed in to ChatGPT on the machine or VPS). Both read and write vault files and use MCP.

**What "Default (per CLI)" actually does:** when it is left empty, Naota first uses the **auxiliary model** set on the **Models** page (only if that auxiliary model is a Claude model); if there is no Claude auxiliary model, it uses the CLI's own default. If an agent should always use one particular model whatever the global settings say, choose that model instead of leaving it empty.

### An agent's own memory and run log

Apart from its `.md` file, every agent has two more things in the brain's `memory/agents/<slug>/` folder:

- **`MEMORY.md`, its own memory.** Each time the agent runs, Naota reads this file and adds it to the agent's system prompt under the heading `# Your memory:`. Long-term knowledge builds up here: in-house rules, a list of clients, mistakes it was corrected on. **Two people write** in this file: you, by hand, and the agent, **adding to it while it works**. At the end of a task, if it learned something it can use again, the agent suggests it and Naota writes it into the `## Lessons (self-learned)` section. Naota does the writing, not the model, so there are firm limits: repeated lessons are dropped, only the 15 newest lines are kept so the memory becomes richer rather than longer, and anything you wrote by hand outside that section is never touched. So the agent gets better each time you use it, with no big background job.
- **`runs/`, the run log.** After each workflow step (checking steps included), Naota adds an entry to `runs/<YYYY-MM-DD>.md` with the time, the task it was given and the result (shortened). Look here to find out "what did this agent do yesterday" without opening the run panel again. This raw log is not kept in the brain's git history.

Both are plain text files: open, read and change them in the [File manager](05-file-manager.md). To teach an agent something, write it directly into `memory/agents/<slug>/MEMORY.md`; it will know it on the next run.

To be clear: this memory belongs to **one agent**. Naota's shared memory about you and your business is in `memory/MEMORY.md` and `memory/facts/`; see [Second Brain: memory, Wiki, INGEST](13-second-brain.md).

### Changing or deleting an agent

- **Change it**: pick the agent, change its settings on the right and press **Save edits**.
- **⤓ Download**: packs the agent (with its skills) into a `.zip` you can share; see "Sharing" near the end of this page.
- **Remove**: press **Remove** and confirm in the "Delete the agent ...?" box. Note: if a workflow uses that agent, its step will point to an agent that no longer exists, so check those workflows afterwards. Deleting an agent does **not** delete `memory/agents/<slug>/`, so its old memory and log stay on disk.

## Making a Workflow with the form

Make at least one agent on the **Assistants** tab before making a workflow.

1. Open **Assistants > Processes**.
2. Press the button at the bottom left to make a workflow.
3. Fill in:
   - **Its name**: the workflow's name. Must be filled in.
   - **About**: one line on what it does (not required but a good idea; it shows on the workflow's card).
   - **By group**: a group name so it is filed in the left column; type a new one or pick one already used. If empty, it goes into "Chung".
4. Under **The steps (one agent per step · you can drop in {{input}} and {{prev}})**, each step is a block with:
   - A **Task** box: what this step has to do. Two special words can be used:
     - `{{input}}` = what you type when you run the workflow.
     - `{{prev}}` = the result of the step just before.
   - A **Verification** part (optional): choose an agent to review this step and how many retries it may have. Leave it on "- skip verification -" if you do not need it. Retries start at 1 and can be from 0 to 5.
5. Press **+ Add stage** to add another step.
6. Press **Save changes**. If the Name is empty, Naota says "A name is needed". A new workflow is saved as ready (active).

### The top row of a step

From left to right, each step's top row has:

| Part | What it is |
|---|---|
| Number | 1, 2, 3... in the order they run |
| Summary | "agent name · task", squeezed into one line |
| Agent picker | Changes which agent does this step |
| **↑** | Moves the step up (greyed on the first step) |
| **↓** | Moves the step down (greyed on the last step) |
| **✕** | Deletes this step (at the END of the row) |

**Folding steps:** click the top row (an empty part, not a button or picker) to fold or unfold that step. When you open an existing workflow to **edit** it, every step starts folded so you see the whole chain first; click a step to open it. A **new** workflow has just one step, so it starts unfolded.

Text you are typing is not lost when you fold, move or delete another step; Naota saves the contents of every step before redrawing.

### Example with 2 steps

- Step 1: agent **Researcher**, task: `Research this topic thoroughly: {{input}}. Find sources, summarise the key insights.`
- Step 2: agent **Writer**, task: `Write a complete article about '{{input}}' based on this research:` then a new line and `{{prev}}`. Under Verification, choose the **Verifier** agent with 2 retries.

### Changing, exporting or deleting a workflow

Pick a workflow in the left column. The right column shows its steps and the **Change**, **⤓ Download** and **Remove** buttons. Change opens the workflow editor; saving refreshes the list and the details.

## Running a workflow

1. Open **Assistants > Processes** and pick a workflow on the left.
2. Send a request in the chat. Every message starts one run, and its text becomes `{{input}}`.
3. Watch the steps move along on the right. A step with verification may try again, using the reviewer's comments, up to the retry limit you set.
4. If your approval is needed, read the request and use the approval button on the right to carry on. Errors and waiting states also show up in the chat.
5. The final result arrives in the chat. Your next message in the same conversation includes that result, so you can ask for changes, such as "Keep the main points but make it shorter".

**Run history** on the right lists recent runs. Pick one to see its details and to reopen its conversation when it has one. Workflows you ran recently move to the top of the list. In Naota's main chat you can also ask "How did the latest workflow run go?" to look up saved runs from Assistants and Kanban.

Each step still writes to its agent's log in `memory/agents/<slug>/runs/`. If the connection drops, look at the run history before sending the request again, so it does not run twice.

## Making agents and workflows by asking in chat

You do not have to use the form. In the chat with Naota (see [Chat and voice](02-chat-and-voice.md)) you can just ask, for example:

- "Create an agent that writes sales emails."
- "Create a workflow that researches then writes an article."
- "Add an editing step to workflow X."

Naota then writes the right .md file into the vault, gives it a slug without accents, tags the agent or files the workflow in a group (it reads the tags and groups the brain already uses and picks the closest), gives it suitable skills from those that exist, and if a workflow needs an agent that does not exist yet, makes that agent first. Then it tells you briefly which files it made or changed. Go back to the Assistants page and they are there; there is nothing else to do.

This is useful when you can say what you want but do not feel like filling in forms, or when you want to change several steps in one go.

## Where agents and workflows are kept

In the current brain layout, each agent is a file at `agents/<slug>.md` and each workflow is at `workflows/<slug>.md`. The `slug` is lowercase, with hyphens and without accents (so "viết email" becomes `viet-email`).

**Older brains that have not been moved over** keep those two folders at `Naota/agents/` and `Naota/workflows/`. Naota notices this: if the new folder exists, it uses it; if not, it uses the old place. So if the Files page shows no `agents/` folder at the top of the brain, look inside `Naota/`.

As they are text files, you can open them in the [File manager](05-file-manager.md) to read or change them by hand. What the files contain:

- Agent: the frontmatter holds the name, role, tags (`tags`, a list), skills and model; the body is the detailed system prompt. Its own memory and run log are outside this file, in `memory/agents/<slug>/`.
- Workflow: the frontmatter holds the name, status (active or off), group (`group`), description and the list of steps (each with an agent, a task, and if wanted a reviewing agent and a retry count).

You can change them by hand too. For an agent, write `tags: [Marketing, Writing]`; once `tags` is there (even `tags: []`), Naota reads only that. An old agent file with just `group: Marketing` is still read as a single Marketing tag; the first save adds `tags` and keeps `group` as the first tag so an older Naota can still read it. Workflows and skills use `group`; without it they go into "Chung".

Change a file and save it, and the Assistants page shows the new content the next time it loads.

## Useful habits

- **Give important work its own checking step.** Make the reviewer a different agent from the one doing the work, because it is pushed into the "assume the result is wrong" role. That cuts down on careless or made-up output.
- **One step, one job.** Do not pack "research and write and publish" into one step. Splitting them keeps you in control and lets you fix each part on its own.
- **Use `{{prev}}` to link the chain.** A later step that needs the earlier result must include `{{prev}}` in its task, or the agent never sees that result.
- **Move steps with ↑/↓ instead of deleting and starting again.** If the order is wrong, just move a step up or down; its content goes with it.
- **Do not set too many retries.** 1 or 2 is usually enough. A high number makes the workflow slow and costly when the result is hard to get right.
- **Choose the model to fit the job.** Steps that need a lot of thinking (analysis, checking) suit Opus; simple steps done many times suit Haiku for speed and cost. More in [Models and engines](10-models-and-engines.md).
- **Give skills where they fit.** An agent is only as good as the skills it has. A sales page agent should have the sales page skill. Skills are managed on the [Skills](06-skills.md) page.
- **Put things you repeat into the private memory.** Instructions you would otherwise repeat on every run belong in `memory/agents/<slug>/MEMORY.md`, not crammed into the system prompt.

## Sharing: Export and Import (agents, skills, workflows)

You can pack an agent, skill or workflow into **a single `.zip`** to give to someone else, and bring someone else's package into your brain.

- **Export:** every agent, skill and workflow card has a **⤓ Download** button that downloads a `.zip`. The package **brings along what it depends on** so the person receiving it can use it straight away: exporting a workflow includes its agents and their skills; exporting an agent includes its skills. **Built-in** skills are left out, because every brain already has them.
- **Safety:** when importing, Naota refuses odd paths inside the package (nothing may be written outside the agent, skill and workflow folders) and limits the size to protect against harmful files. Even so, only import packages from people you trust, because a skill's content is instructions the AI will follow.

Note: an exported package only holds the definition files. **An agent's memory and run log are not included**, so the person gets the role and the skills, not the memories.

## Sharing a whole Team

On the Team chats page, a team's **⋯** menu has **Share the team (get a file)**. It downloads one `.team.naota.zip` file with the team's assistants, their skills, the leader and the pinned messages (as shared instructions). The file contains **no** chat history, keys, passwords, models or Auto switches; text that looks like an API key, a bot token or a `password: ...` line is replaced with `[REDACTED]` before it is written.

Whoever receives it presses **Bring in a team** at the top of the team list, chooses the file, sees which assistants and how many skills will be added, and confirms. If the brain already has an assistant with the same name, the receiver's own version is kept; models and Auto are for the receiver to choose afterwards. An older Naota can still open the file with the Import button on the Assistants page (it then adds the assistants without building the team).

Every chat turn that makes, changes or removes a schedule, loop, assistant, workflow or skill also leaves a small line under the answer ("Created schedule: ..."). New items get an **Undo it** button: it cancels the schedule, or deletes the loop, assistant, workflow or skill that was just made.

## When a Team waits for your approval

In a job given to a Team, when a member needs you to decide (choose a plan, spend money, send or post something outside), that step **really stops**: the job moves to **Needs your approval**, frees the team's place for its other jobs, and the chat shows a **Needs your OK** card with what will be done, how far it goes, what it affects, the evidence and the exact calls that will run. Before, "@Owner please approve?" was taken as the result and the job closed itself.

- **OK**: the member carries on in a new step, and only the exact calls you approved run, each one once. A restart, or running the step again, never repeats an action that already happened.
- **Request edits**: write what should be different; the member comes back with a new proposal (on a new card).
- **Decline**: write why; the job stops there, and you change the job to give it a new direction, or cancel it.
- **Withdraw OK**: take back an approval that has not been used yet.

Changing or cancelling the job cancels its old cards. Words in the chat (yours or a member's) never count as pressing OK. Each click has its own key, so a retry on a shaky connection does not act twice, and another open tab is told the request was already decided.

**What the team may do** (Group tab, **Actions the team takes outside**):
- **Needs your OK** (the default, older teams included): members can read, search, write files in the brain and the team folder, and run commands that only read, all by themselves. Sending, posting, paying, ordering, deleting data or any other machine command is stopped BEFORE it runs and turned into an approval card.
- **The team goes ahead without asking**: the same rights as in your private chat with each member.

With Needs your OK, Claude Code, Codex (with its own sandbox) and the brains that use an API key all stop an action before it runs. The Docker image turns Codex's sandbox off (`NAOTA_CODEX_SANDBOX=off`), so there a member on ChatGPT is refused; how to turn the sandbox back on is in [.env configuration](16-env-configuration.md). Grok Build only does the part that needs no approval (an approved action cannot run on Grok). Antigravity cannot stop its own tools, so that step is refused with an explanation: move the member to another brain or switch on "The team acts without asking".

## A Team's department mandate

The Group tab has a **What the department aims for** section. Older teams have none, so nothing runs by itself until you set one up and press **Switch on**.

- **Outcome (what this team is there for)**: what the team is there to achieve. **What to measure by (one per line)**: one rule per line.
- **Sources it can see**, one per line: `folder:reports` (a folder in the brain), `kanban` (the brain's failed Kanban jobs), `mcp:<connection id>` (whether a connection is down), `test:<check command>` (runs at the Coding page's auto level, so it can run code such as `pytest` or `npm test`; only you can set it; a non-zero exit, or taking more than 2 minutes, counts as a failure).
- **Where it may work**, **Look again every (minutes)**, **How many looks a day**, **Max jobs it opens a day**, and **Stop opening new jobs at (jobs open)**.
- For each kind of opportunity (A document changed, A board job failed, A check command is failing, A connection is down), choose: **Just note it**, **Suggest it to me**, **Create a job, then wait for my OK** or **Open jobs on its own**.

Naota reads the sources with plain code, without a model. A source it cannot read is shown as **no source**, with the reason; it never invents a problem. A change becomes an **opportunity** with its source, the version of the data, a reason linked to the outcome, and the benefit. The same data never opens a job twice; an opportunity you **Pass** only comes back when the data changes; each source has a waiting period; and a proposal left alone for 48 hours expires. Once the day's job budget or the open-job limit is reached, it only proposes.

A job opened by the mandate carries its trail (mandate, version, observation, opportunity) in its request, and its outside actions still have to pass the approval step. **Put on hold** stops watching; **Withdraw** cancels the mandate's jobs that have not started and closes open proposals. Every change is saved as a new version with history.

## Checking a Team's finished work

On the Tasks tab, a job that is waiting or running has a **Sign-off** button where you set the conditions, one per line:

- `file: reports/week.md`: the file must exist.
- `contains: posts/a.md | 300 | price, contact`: at least 300 characters, and every phrase must be there.
- `json: data.json | revenue, orders`: valid JSON with those keys.
- `cmd: pytest -q`: a check command that must exit 0 (runs at the Coding page's auto level).
- `confirm: reports/week.md`: you confirm it yourself.

When a member hands in the result, Naota checks the work itself (the files) against each condition: **OK**, **Not OK** or **Not known**, with evidence (path, sha256 hash, size, time changed). A model's opinion never decides it.

- Everything passes: only then is the job **done**.
- A condition fails: the member gets a step to fix it, saying what failed. After the allowed rounds of fixing (2 unless changed), the job stops at **did not meet the criteria**; change the job to try again.
- A condition is unclear or needs your confirmation: the chat shows a **Result acceptance** card with **Good, close the job** or **Not there yet, send it back** (with a note). A file changed after the check cannot be accepted until it is checked again.

Changing the job cancels the old evidence. If a product file is changed after acceptance, the card shows "The product has changed since it was checked.". A member's learning score only goes up from a passed acceptance or from your confirmation, once per job.

## Handing a Team a job straight from chat

You do not need to open the Team chats page to give a Team a job. Tell Naota in the web chat, on Telegram or on Zalo, for example "have the Content team write 3 posts about fish sauce", and Naota picks the right Team in the open brain and gives it **one job**. The job runs exactly as if you had handed it over on the Teams page: the leader organises it, with the Team's queue, acceptance and history.

- **The result comes back to the chat you asked in**: when the job is finished, cancelled, blocked or waiting for your decision. One message for each of those, and always a copy in the inbox.
- **DONE does not mean PASSED**: the message says whether the job passed acceptance. If the Team has no acceptance check, Naota says plainly that no one confirmed it passed.
- **Approvals are still yours**: a job that needs your approval or acceptance still stops on its job card in Team chats. Naota only reports; it never approves for you.
- **No copies**: if Naota repeats the same request, there is still only one job. In the team chat, that message carries a "via Naota Core" label.
- Ask "how is that job going" and Naota reads you the job's state, result and acceptance.

Only the owner (or background work the owner set up) can hand a Team a job. Customer bots, a Team in a different brain, or a step of the Team's own job are refused before any job is made.

## Quick actions and fixing problems

- **Make one:** pick a tab and use the button at the bottom left, or open **Naota Store**.
- **＋ Start a conversation:** starts a separate session with the chosen assistant.
- **Change / ⤓ Download / Remove:** in the chosen assistant's right column.
- **The list is empty:** check which brain is chosen, the search and the tag (or group) filter, then make an assistant if you need one.
- **Settings or history are missing:** use the details button above the chat to open the right column, especially on a narrow screen.
- **A workflow's agent is missing:** make that agent first, then choose it in the step editor.
- **The connection dropped or a run failed:** read the chat message and the run history before sending the request again.
- **The page keeps loading:** check that the server on port 7777 is running and see [Troubleshooting and FAQ](17-troubleshooting.md).

## See also

- [Skills](06-skills.md) - making, switching on and giving skills to agents.
- [Plugins](20-plugins.md) - an item in the Advanced group, for tools that run real code.
- [Models and engines](10-models-and-engines.md) - choosing the main model, the auxiliary model and the providers.
- [Work (Kanban)](21-kanban-work.md) - where workflows run by themselves in the background, job by job.
- [Second Brain: memory, Wiki, INGEST](13-second-brain.md) - how an agent's private memory differs from Naota's shared memory.
- [File manager](05-file-manager.md) - opening and changing agent, workflow and memory files by hand.
