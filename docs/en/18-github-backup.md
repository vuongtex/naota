# Keeping the brain in sync with GitHub (both directions)

*[Tiếng Việt](../18-sao-luu-github.md) · **English***

This feature keeps **EVERY brain inside the brains folder** (notes, Wiki, memories, agents and workflows, every brain at once) in step with a **private to you** GitHub repo that you own. It works in BOTH directions: what changed on this machine goes up, and what changed on other machines comes down. You get two things out of it. Nothing is lost if a computer breaks or a VPS vanishes. And **you can use several machines side by side** (say, your home machine and a VPS), with the repo carrying changes between them.

> Keep **every brain inside the brains folder**. Brains made with the ➕ button go there by themselves. Sync treats the brains folder as one block, so a brain that lives elsewhere (an outside folder added with the 📁 button) is NOT included. Move it into brains if you want it synced.

Where to find it: the **Memory** page (in the **Your brain** group of the left rail). Scroll down to **⇅ Sync NAOTA with GitHub (two-way)**.

## What it is good for

The brain holds everything Naota has learned about you and your work, and it lives on the disk of one computer or VPS. A single copy means a single accident can wipe it out. Syncing with GitHub gives you:

- A copy that lives somewhere else, so hardware failure does not hurt.
- The history of every change, so you can look back or return to an earlier state.
- Work across machines: change something at home and the VPS has it after the next sync, and the same the other way.
- A quick start on a new machine: paste the repo and token, sync once, and every brain is back.

## What you need

- **git** on the computer or VPS. If it is missing, the Sync section says "this machine lacks git (no git, no sync)". The official Docker image already includes git.
- A GitHub account.

## Setting it up in 3 steps

### Step 1 - Make a private GitHub repo

1. Go to https://github.com/new
2. Name it, for example `naota-brain-backup`.
3. Pick **Private**. This is NOT optional: a brain contains personal and business data and must never be Public.
4. **Leave "Add a README file" unticked.** An empty repo avoids a clash on the first push.
5. Press **Create repository** and copy its address, which looks like `https://github.com/<your-name>/naota-brain-backup`.

### Step 2 - Make a fine-grained token

1. Go to https://github.com/settings/tokens?type=beta (or Settings → Developer settings → **Fine-grained tokens** → Generate new token).
2. Give the token a name and an expiry date.
3. Under **Repository access**, choose Only select repositories and pick just the `naota-brain-backup` repo.
4. Under **Permissions** → Repository permissions → **Contents**, choose **Read and write**.
5. Press Generate and **copy the token** (it starts with `github_pat_...`). GitHub shows it only once, so copy it straight away.

### Step 3 - Give it to Naota

1. Open the **Memory** page and go to **⇅ Sync NAOTA with GitHub (two-way)**.
2. Fill in the **Repo address (https)** and the **GitHub token (fine-grained type, with Contents permission)**.
3. Look at the **Git branch** field. It says `main` unless you change it. If your repo's default branch has another name (`master`, for instance), correct it here; otherwise the push lands on the wrong branch.
4. Press **🔌 Try the connection**. It should answer "Connected: the token and the repo both work."
5. Press **⇅ Sync right now** for the first round.
6. To let it run by itself, switch **Auto sync** on, choose **Sync on its own every (hours)** (6 by default) and press **💾 Save these settings**.

With several machines, repeat these 3 steps on EACH of them: the same repo and branch, with either the same token or one token per machine. Turn Automatic on everywhere, and the machines catch up with each other on every cycle.

## The fields and buttons at a glance

| Field / button | Purpose |
|---|---|
| **Repo address (https)** | The private GitHub repo that receives the backup, in the form `https://github.com/<you>/<repo>`. |
| **GitHub token (fine-grained type, with Contents permission)** | Used for pushing and pulling. Kept encrypted in the local `settings.json` and never sent to the repo. |
| **Git branch** | Which branch to push to, `main` by default. Saved as the `backup.branch` key in `settings.json`. |
| **Sync on its own every (hours)** | How often the automatic run happens, 6 hours by default. |
| **Auto sync** | Turns the regular runs on or off. Shows **○ Off** while off. |
| **🔌 Try the connection** | Tries the repo and token without pushing anything. |
| **⇅ Sync right now** | Starts one complete sync right away. |
| **💾 Save these settings** | Stores all the fields above, including the Auto sync switch and the hour count. |

## What a sync does

Every sync goes through 4 stages in this order:

1. **Takes a snapshot** of the brains folder as a clean copy (sensitive files and each brain's own git folder are left out) and records what this machine changed.
2. **Pulls** the newest state from GitHub and **merges** it. Changes to different files are simply combined. When two machines changed THE SAME file, **the newer edit wins**, and the other version is kept next to it as `.conflict-<local|remote>-<timestamp>` so you can decide. When one side edited a file and the other deleted it, the edit wins, so nothing disappears without a trace.
3. **Writes the result** back into this machine's brains folder. If you were editing a file by hand during the sync itself, your copy is not overwritten; the machine keeps it and the next round merges it.
4. **Pushes** to GitHub with a normal push, NEVER a force push. If some other machine pushed in the meantime, Naota pulls, merges again and pushes again.

How the mechanism keeps you safe:

- The token is **not** stored in the brain and never reaches the repo. It stays in the local `settings.json`, which git ignores. Error messages hide the token as well.
- **Only TEXT files are synced.** Pictures, video, audio, PDFs and all other binary files stay out of the repo; the section [Sync INFORMATION only, not media](#sync-information-only-not-media) below explains why.
- Some text files are kept out too, because they are sensitive: raw conversations (`memory/conversations`), loop and learning logs (`Naota/loop-log`, `Naota/learn-log`, `Naota/learn-staging`), skill usage counts (`Naota/skill-usage.json`), lock files, `.tmp` files and each brain's own `.git`. These stay on the machine that made them.
- The brain trash (`brain-trash` in the state folder) is OUTSIDE the synced area, so it never gets to the repo.
- A machine whose brains folder is **empty** (a fresh machine, a new volume) is treated as a RESTORE. It only takes data in and never pushes an "empty" state that would erase the backup.
- Deleting a file or a brain on one machine deletes it on the others at the next sync; that is simply what syncing means. Since the repo is git, everything is still in the commit history and can be brought back if needed.

## Sync INFORMATION only, not media

This part catches people off guard, so read it once carefully.

**Only text files go to GitHub.** That covers notes, Wiki, memories, skills, recurring-job settings and scripts: `.md`, `.txt`, `.html`, `.csv`, `.json`, `.yaml`, `.canvas`, `.py`, `.svg` and a handful of other text extensions. The complete list is `TEXT_EXTS` in `server/git_brain.py`.

**Pictures, video, audio, PDFs and every other binary file do NOT go.** They stay on the machine and work as usual. They are just not part of git history, so they do not reach other machines by this route.

### Why leave them out instead of pushing everything just in case

Git is built to **remember for ever**. That is what sets it apart from a plain disk or Google Drive.

On each commit, git hashes the content of each file and stores that content as a compressed object (a *blob*) in `.git/objects`. When a later commit deletes the file, git only notes "this file is gone from now on"; the blob has to stay, or you could never go back to the older commit. `git gc` cannot remove it either, because something still refers to it. Put simply: **deleting a file from git gives you no space back.**

For text this is a good thing. Git compresses text very well and keeps only the differences between versions, so an `.md` file edited a hundred times costs far less than you might expect.

For media it is the reverse. An `.mp4` or `.jpg` is already compressed by its codec, so git cannot shrink it further. Two renders of the same clip look to git like two unrelated files, not one file with a small change. Each new export adds one more whole object to the store, for good. A brain with a few hundred MB of media, plus the habit of re-editing each clip a few times, grows the repo to several GB within months, and every new machine that clones it must download even the renders you threw away last year.

Fixing that afterwards means **rewriting the whole history** (`git filter-repo` or BFG). Every commit then gets a new hash, so every copy on every other machine stops matching and has to be downloaded again from zero. For a Naota that syncs both ways between machines, that is a disaster, not routine upkeep. The sensible choice is to keep media out from day one.

### Where to back up media instead

Use storage that keeps the **current state**: Google Drive, OneDrive, an external disk, a NAS. There, deleting truly deletes and frees the space, which is exactly what you want for pictures and video. The two kinds of tool split the job between them rather than competing: git keeps knowledge with its full history, and Drive keeps the heavy files as they are now.

After each **⇅ Sync right now**, if any media was skipped, Naota says so just below the status line, with the number of files and their total size in MB. Skipping quietly would let you believe one day that your pictures were safe, and you would only find out otherwise once the machine was gone.

### If you want pictures to travel too: the "Include images too" switch

Some people really do need the pictures in their brain (screenshots, product photos of a few hundred KB) to follow the knowledge to the other machine. The sync section has an extra switch, **Include images too**, which starts off. Turning it on means:

- **jpg / png / gif / webp** files up to **10 MB** each (adjust with the `NAOTA_SYNC_ANH_MAX_MB` environment variable) go to the repo too, and sync both ways like text. Video, audio, PDFs and pictures above the size limit still never go, and neither does `inbox/`, which only holds files passing through a single chat.
- On that machine Naota **no longer clears `attachments/`** (it still clears `inbox/`). If pictures that are backed up were removed by the age rule, the deletion would spread to every machine and the backup copies would vanish too, so these two settings have to go hand in hand.

Three points to think about BEFORE you turn it on:

1. **Git never forgets.** Pictures you push stay in the repo history for good, and switching off later does not give the space back. A private GitHub repo copes well with a few hundred MB: enough for work pictures, not for a family photo collection.
2. **If machines share a repo, turn it on on ALL of them.** A machine with the switch off treats pictures as outside its scope: it neither pushes nor receives them, and it also never deletes pictures that another machine uploaded. A mismatch therefore loses nothing; that machine simply does not see the pictures.
3. **Video and large files are still best kept elsewhere**: Drive, an external disk, a NAS.

### Media in the brain still expires as before

While "Include images too" is OFF, Naota treats `attachments/` and `inbox/` as a cache. Every 6 hours it deletes files older than **30 days**, and if the folder grows past **300 MB** it deletes the oldest files first until it is under that again. This rule is separate from syncing, but it explains why old pictures disappear from the machine. To keep something for the long run, copy what matters into an `.md` note, move the file to another folder of the brain, or relax or switch off the clean-up rule (the `media` key in `settings.json`). How to switch it off is in [Troubleshooting and FAQ](17-troubleshooting.md).

## Getting the brain back on a new machine

You do not need to touch git yourself. Install Naota, go to **Memory → ⇅ Sync NAOTA with GitHub (two-way)**, fill in the repo, the token and the right branch, press **⇅ Sync right now**, and every brain returns. (Running `git clone` straight into the brains folder, the old way, still works too.)

## Dealing with .conflict-* files

If two machines change the same file between syncs, a second file appears next to the original, named like `file-name.conflict-local-20260702-101530.md`:

- The original file is the version that WON (the more recent edit).
- The `.conflict-*` file is the version that LOST, kept exactly as it was so you can compare and merge by hand if you want.
- Once you have looked at it, delete the `.conflict-*` file. It syncs between machines like any other file.

## Staying safe

- **Use a Private repo, always.** A brain can contain business numbers, customer names, even a key you once pasted into a chat, and, as explained above, files you send in chat get synced too.
- Give the token an expiry date and only the **Contents** permission on that single repo. Nothing more.
- Use one repo for ONE set of brains. Do not point two Naota systems with completely different purposes at the same repo, or sync will blend their data together, which is precisely its job.

## Common problems

| What you see | Why, and what to do |
|---|---|
| "this machine lacks git (no git, no sync)" | Go to **Connections** and press **Link** (or **Set up git**) on the GitHub card, and Naota installs git for you. You can also install it yourself on the machine or VPS. The official Docker image already has it. |
| Test connection gives a 403 | The token does not have Contents: Read and write, or the repo was not selected for it. |
| The push works, but GitHub shows nothing on the branch you expected | The **Git branch** field does not match the repo's default branch (Naota assumes `main`). Change the Git branch field, press Save these settings and sync again. |
| "the push keeps being overtaken" | Several machines are syncing at the same moment, over and over. Try again in a few minutes; the merge step will settle it. |
| "applying the sync locally failed for N files" | Some files on the machine are locked or cannot be written (open in another program, for example). Nothing is pushed in this round, which keeps things safe. Close the program holding the file and sync again. |
| Lots of `.conflict-*` files show up | Two machines often edit the same file between syncs. Make the Automatic cycle shorter, or divide the work so each machine has its own area. Deal with the conflict files as described above. |
| The backup repo grows very quickly | Usually "Include images too" is on in a brain full of pictures. Space already used in history cannot be recovered. From now on, add fewer new pictures or switch it off (old pictures stay in history). |
| "Include images too" is on, yet another machine has no pictures | That machine has the switch off and so receives no pictures. Turn it on for every machine that shares the repo. |
| You want the automatic runs to stop | Switch Auto sync off and press Save these settings. "Sync right now" still works whenever you press it. |

---

See also: [08 - Recurring jobs and reminders](08-recurring-jobs.md) · [13 - Second Brain: memory, Wiki](13-second-brain.md) · [22 - Self-learning](22-self-learning.md) · [17 - Troubleshooting](17-troubleshooting.md)
