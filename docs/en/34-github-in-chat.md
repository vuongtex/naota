# Working on GitHub repos from a chat

*[Tiếng Việt](../34-github-trong-chat.md) · **English***

Link one or more GitHub repos to a conversation and describe the job in plain words. Naota handles the rest: it edits on a branch of its own, checks the result, pushes, opens a PR, follows CI, repairs a red run and merges once everything is green. A small icon beside the conversation tells you how far it has got.

## Step 1. Connect GitHub (one time)

Go to **Connections**. The **GitHub** card is always at the top. It ships inside Naota, so there is nothing to install from the store.

**Naota needs git.** Repos are downloaded with git, so the **Link** button first looks for git on the machine. If git is missing, Naota installs it and then moves on to the sign-in step. This usually takes 1 to 3 minutes:

- **Windows:** through winget, or the official Git for Windows installer if winget is not there. Either way git is installed for the current user only, without admin rights.
- **Mac:** through Homebrew if the machine has it. Otherwise Apple shows its developer tools window; press **Install**, and Naota continues once that finishes.
- **Linux/VPS:** through the package manager (apt, dnf, yum, apk, pacman, zypper), when Naota runs as root or may use sudo without a password. The official Docker image already contains git.

If installing fails, the window shows the exact command to run yourself, plus **Retry** and **Skip it and connect**. Git that you install by hand while Naota is running is noticed straight away, with no restart. A card that is already connected on a machine without git shows its own **Set up git** button.

Then make a token:

1. On github.com go to **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Choose the repos Naota may touch. Give **Contents**, **Pull requests**, **Workflows** and **Actions** the Read and write level, and **Checks**, **Commit statuses** and **Metadata** the Read level. Actions has to be Read and write so that Naota can both read the log of a failed CI run and start the job again when you ask. With Read only, Naota can still read the log but cannot rerun anything.
3. Paste the token into the GitHub card and press **Link**.

Do you already [back the brain up to GitHub](18-github-backup.md)? Then press **Use the token from brain backup** to reuse that token. Naota checks its permissions before accepting it. A classic `ghp_...` token must have the `repo` and `workflow` scopes.

The token is stored encrypted and never travels back to the browser. Naota gives it to git only inside the environment of the single command that needs it. A model running commands in the repo folder therefore cannot push anything by itself.

## Step 2. Link repos to a conversation

In a chat, press **plus → GitHub repo**, tick the repos you want and press **Attach**. A chip with each repo's name appears beside the message box.

- The repo is downloaded to this machine but kept **outside** the brain folder, at `<state folder>/repos/<brain>/<owner>/<repo>`. Code therefore never lands in the brain backup or in brain search.
- Every conversation gets **a branch and a folder of its own** (`naota/...`). Two chats changing the same repo can never overwrite each other.
- Attaching does not run any script or install anything. That only happens later, if a check needs it.

## Step 3. What happens after each turn that changes code

Without being asked, Naota does the following:

1. **Checks on this machine.** It runs the repo's own CI commands, taken from `.github/workflows`, minus the steps that install things on the machine, need secrets or deploy. It scans the diff for secrets. It also looks for ways of faking a green CI: tests skipped or deleted, workflows edited, coverage rules relaxed. If any command fails, **nothing is pushed** and Naota starts a repair turn with the error in hand.
2. **Commit, push and a draft PR**, all under your GitHub account.
3. **CI is followed on the exact commit that was pushed.** A new commit never borrows the green result of an earlier one.
4. **If CI goes red**, Naota starts a repair turn in the same conversation and gives it the logs. It tries **3 rounds** at most, then tells you it is stuck and why. If the base branch is red as well, the failure is not caused by this job, and Naota does not stretch the job to fix it.
   - **A job that never started, or a broken runner:** Naota reruns it once by itself. A red job with no log on GitHub (a private repo that ran out of Actions minutes, or hit a spending limit) is treated the same way. The repair turn is told why there is no log, so the model does not search the code for a bug that is not there.
   - **You want one more try:** say "rerun the CI". Naota restarts the PR's red jobs and keeps watching them. This needs the token's Actions permission at Read and write.
5. **Peer review, only if you want it (off by default).** A model reads the diff and reports only bugs for which it can show how things would actually fail. Naota does not review on its own unless you ask.
   - **Switch it on for one repo:** on the GitHub card, open the repo's "..." menu, choose **Peer review** and turn on **Review first, then merge**. From then on, each commit whose CI is green gets reviewed before it is merged.
   - **Ask for a review whenever you like:** press the GitHub icon beside the conversation, choose a model and press **Review it now**. You can also just write "review this PR" or "review it with DeepSeek". The PR is not merged until the review has finished.
   - **Who reviews:** unless you choose otherwise, **the model you are chatting with**. It does not have to come from another company. To use a different model, pick it under **Review model**, either per repo or each time you press Review it now. It runs with the model and reasoning level set on its card on the Models page.
   - **When it finds something:** Naota stops, does not merge, and lists the findings with two buttons. **Fix these** sends each finding to the model that wrote the code to check and fix. **Merge without review** goes ahead anyway. You can also answer in the chat; when the merge switch is off, the repo has no CI or a flagged change needs a person, saying "skip" only drops the findings and you press the merge button yourself. Once a new commit is pushed, the old findings no longer apply.
   - **Who cannot review:** the ChatGPT, Grok Build and Antigravity plans work through a CLI that keeps its file tools, so they never see a repo's diff. If you chat on one of those, Naota hands the review to the next card on the Models page (Claude, or a provider with an API key). A reviewer that fails is named in the chat with the reason and then left out for that commit.
6. **Merge.** When CI is green, Naota **merges by itself**, using a merge method the repo allows. It holds back when the repo's switch is off, when a flagged change needs a person, when the repo has no CI at all, or when the repo still demands a review.

On the Connections page, the GitHub card lets you edit each repo's local check commands (**Check commands**). The **Merge by itself once CI is green** switch is there as well, and it starts on. **Peer review** is in the repo's "..." menu and starts off.

## Step 4. The four icons beside a conversation

| Icon | What it means |
|---|---|
| Branch that pulses, maybe with a number | Working or waiting for CI. The number counts the jobs running side by side |
| Green branch with a tick | The PR is ready to merge |
| Purple merge icon | Merged. A warning mark is added if the checks run after the merge failed |
| Warning triangle | Your attention is needed: a conflict, a merge that failed, or a job that is stuck |

Press the icon for the details: branch, link to the PR, each CI check, why things are stuck, flagged changes, queued follow-up jobs, and a **Merge it** button once the PR is ready.

## Step 5. Follow-up jobs

You can hand over several jobs at once ("when this is done, do that"). Naota queues the next job and **starts it only after the current PR is merged and the checks on the base branch have passed after the merge**. A green CI never starts work you did not ask for.

## Step 6. Lessons and numbers

- Whenever CI or a local check failed and was then fixed, Naota writes one line about it for that repo into `Naota/learned/repos/` in the brain, and passes it in on the next turn.
- The **Numbers** button on the GitHub card shows, for each engine and model, how many jobs were green on the first push, how many repair rounds they needed on average, and how many problems the cross review caught. Choose your model from real numbers.

## Step 7. Taking a repo away

- **Unlink it from a conversation** by unticking it under plus → GitHub repo. The downloaded copy is kept.
- **Remove it from the brain** on the GitHub card of the Connections page. This deletes only the copy on this machine; the repo on GitHub is untouched. Naota refuses while there are unsaved edits, commits not yet pushed, or a job still running.
- Deleting a conversation removes its working folders that are clean and keeps any folder that still holds unfinished work.
