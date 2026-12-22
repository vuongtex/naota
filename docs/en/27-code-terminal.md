# The Command line page

*[Tiếng Việt](../27-tab-code-terminal.md) · **English***

The **Command line** page gives you a real command line on the machine that runs Naota, inside the browser. You no longer need a separate SSH window. It sits in the **Advanced** group of the left rail. There is no Code group any more: any chat can be given a folder and write code in it.

## What it is

This is a **genuine pseudo-terminal from the operating system**, not a text box pretending to be one. In practice:

- Anything you would type over SSH runs here: `git pull`, `ls`, `tail -f`, `pip install`, `agy`, `claude auth login`...
- Programs that take over the whole screen work too: `htop`, `vim`, `nano`, `less`.
- You get colours, Tab completion and command history on the up and down arrows. `Ctrl+C` stops the current command, not the whole session.
- When you resize the window, the shell learns the new size at once, so lines do not wrap in strange places.

Writing code does not need its own page. Give any chat a folder and Naota reads, changes and runs what is inside it.

## Opening it

1. Open the Naota dashboard (port 7777 unless you changed it).
2. In the left rail, open the **Advanced** group and click **Command line**.
3. The terminal connects by itself. Click inside the black area and type as you would in any terminal.

The shell starts in the **HOME folder of the user that runs Naota**, the same place an ordinary terminal on that machine would start. That fits what this page is mostly for: installing CLIs and signing in to them (`agy`, `codex login`...). To reach the brain, type `cd "$NAOTA_BRAIN"`. That variable always holds the root folder of the brain you have selected.

## Tabs: one shell each

Above the black area is a row of tabs, much like in a browser:

- **+** opens a new tab. Every tab is its own shell, fully separate from the others. You can follow a log with `tail -f` in one tab and type commands in another.
- Click a tab's name to show it. Tabs you are not looking at keep running: commands carry on and their output is kept.
- The **x** on a tab ends that session for good and kills its shell. If you close the last tab, Naota opens a fresh one in its place.
- You can have **4 tabs** at most. That is the server's session limit, counted over all browser windows together. When you reach it, the **+** button is disabled.
- After pressing F5, or leaving and coming back, all your tabs return, and the one you were looking at is still in front.

## The bar above the terminal

| Element | What it tells you or does |
|---|---|
| Dot and status text | Status of the tab you are looking at. Green: running. Red: connection lost, Naota is reconnecting. Grey: the shell has exited. |
| Path | The folder where the shell started. Hidden on narrow screens so the buttons fit. |
| **Wipe** | Wipes the screen of the current tab, like the `clear` command. |
| **Start again** | Ends the current tab's session completely, killing the shell, and opens a new one in the same tab. Handy when the shell is stuck or you want a clean slate. |

## Leaving the page does not stop anything

This matters most in everyday use: **moving to another page or reloading does NOT end the shell.**

- Say `npm install` is halfway done and you go to the Chat page. It keeps going, and so does everything in ALL your tabs, not only the visible one. When you return to Command line, every tab is there, each as far along as it got.
- If the network drops, the laptop lid closes or you press F5, Naota reconnects to the same sessions.
- Sessions are closed only after **30 minutes** with nobody coming back, so a forgotten process cannot run forever.
- To end a session right away, press the tab's **x**, press **Start again**, or type `exit`.

Up to **4 sessions** may be open at the same time, over all browser windows. At that limit Naota tells you clearly instead of quietly opening another.

## Simple mode on Windows

On Windows, Python has no pseudo-terminal. The Command line page therefore runs in **Basic mode** there, and a warning line above the black area says so:

- Type a full line and press Enter. The command runs and its output streams back. Backspace works for editing, and `Ctrl+C` stops a running command.
- Tab completion and arrow-key history are **not** available, and full-screen programs (`vim`, `htop`) do **not** work.

Linux, macOS and all Docker builds get the full mode.

## Who is allowed in

The terminal can run any command on the server. Nothing in the dashboard carries more power. For that reason:

- It opens only in a **browser that is signed in**. API tokens (the `nts_...` ones that scripts and the CLI use) **cannot** open it, even with `full` scope.
- When Naota is public (VPS, Docker), signing in is required, so the terminal is behind that same lock. See [Security and accounts](14-security-and-accounts.md).
- The shell gets the server's environment variables, the keys from `.env` among them. It is the same as the machine owner's own terminal, but keep it in mind before sharing your screen.
- To take the feature away completely, set `NAOTA_TERMINAL=0` and restart Naota. The page then says the terminal is off rather than showing an empty box.

## Environment variables

| Variable | Effect | Default |
|---|---|---|
| `NAOTA_TERMINAL` | `0`/`off`/`false`/`no` removes the terminal completely | On |
| `NAOTA_TERMINAL_SHELL` | Path of the shell program to start | `$SHELL`, then `bash`/`sh`. On Windows: `powershell.exe`, then `cmd.exe` |
| `NAOTA_TERMINAL_CWD` | Folder the shell starts in | HOME of the user running Naota |
| `NAOTA_TERMINAL_REMOTE` | Tells CLIs that the user sits at a different machine (`SSH_CONNECTION`). A Google or Anthropic sign-in then asks where to paste the code, instead of waiting for a browser on this machine | Automatic: on for servers with no screen (VPS, Docker), off on native Windows/macOS and on Linux with a display |

Setting variables is explained in [.env configuration](16-env-configuration.md).

## Problems and fixes

**The page says "The terminal is switched off on this machine.".** The server runs with `NAOTA_TERMINAL=0`. Take that line out of `.env` and restart Naota.

**You get "4 terminal sessions are already open".** The limit of 4 covers every browser window. Close a tab with its **x** in the window that has it, or wait 30 minutes and Naota closes sessions nobody is watching.

**Lines wrap badly and table borders do not line up.** Click inside the terminal and resize the browser window once so it measures again. If it still looks wrong, type `clear`.

**Tab does not complete anything.** This is Basic mode on Windows. The operating system is the limit; nothing is misconfigured.

**The shell closes as soon as it opens.** Make sure `NAOTA_TERMINAL_SHELL` points at a program that exists, and that the folder named in `NAOTA_TERMINAL_CWD` is real.

**`agy` (Antigravity) prints a link and then waits with no place to paste the code.** `agy` expects the code on a loopback port of the machine it runs on. Your browser is on another machine, so it can never reach that port. Because the terminal reports itself as a remote session, `agy` asks where to paste. Sign in to Google, then copy the whole `http://localhost:...` address that your browser could not open and paste it into the terminal. With an older `agy` that never asks, open a second terminal tab and run `curl "<the address you copied>"`.

## See also

- [05 - File manager](05-file-manager.md) - the same folders, browsed and edited with buttons instead of commands.
- [24 - The Naota CLI (terminal)](24-cli.md) - the other way round: typing `naota "..."` in the terminal of your own computer.
- [14 - Security and accounts](14-security-and-accounts.md) - the sign-in lock that also guards the Terminal.
- [16 - .env configuration](16-env-configuration.md) - the full list of environment variables.
