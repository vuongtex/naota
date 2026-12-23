# Knowledge graph

*[Tiếng Việt](../03-do-thi-tri-thuc.md) · **English***

The knowledge graph draws the notes of a brain as a living web. A glowing dot stands for one Markdown file. A line between two dots is a `[[...]]` wikilink from one note to the other.

Drawing happens on a plain 2D canvas: no WebGL, and nothing is fetched from the internet. Notes without any link still appear. You can replay how the brain grew, and you can turn the whole graph off in Settings.

Where the notes come from is covered in [Second Brain: memory, Wiki, INGEST](13-second-brain.md).

## Reading the picture

- **A dot is a note** of the brain you have selected. The more links a note has, the bigger its dot.
- **A line is a `[[...]]` wikilink** joining two notes.
- **The colour of a dot** comes from the folder the file sits in directly.
- **Category labels** around the edge name the biggest folders, with how many notes each holds and what share of the vault that is.
- **The AGENTS · SKILLS · WORKFLOWS bar** along the bottom counts your capabilities. Click an entry to jump to the page where you manage it.

## Where to find it

1. Open the dashboard. Unless you changed it, the address is `http://<machine-address>:7777`.
2. In the rail on the left, choose **Brain map** at the top.
3. The graph fills the centre of the screen.

The graph stops moving while you are on another page or have the note editor open. It starts again when you come back or close the editor.

If the screen is narrower than 860px, Naota switches to its light layout and goes straight to the **Chat** page.

## Switching the graph off and on

1. Go to **System → Settings**.
2. Open the **Look & brain** section.
3. Look for the **Brain map** card.
4. Press **Hide the map** or **Show the map**.

With the graph off, Naota skips building it and opens on **Chat**. The setting is saved on the server, not in the browser.

## Picking a brain

Next to the NAOTA wordmark in the top bar is the brain picker. Changing the brain refreshes everything at once: graph, memory, the agent, skill and workflow counts, the file tree and the conversation panel.

Click it to open the **Pick a brain** panel, which has:

| Button | Purpose |
|---|---|
| **New brain** | Make a new brain inside the `brains` folder. |
| **Remove** (on each brain's row) | Remove that brain once you type its folder name to confirm. The default brain can never be removed. |
| **Open an outside folder** | Use any folder of notes on this machine as a source. |

Folders you add this way stay in the list for next time. Pressing **Take it off the list** on one of them only takes it off the menu; the files on disk are left alone.

## Moving around

- **Drag empty space** to pan.
- **Use the mouse wheel** to zoom.
- **Drag a dot** to pull it somewhere; let go and it drifts back into place.
- **Point at a dot** to see the note name. That dot and its neighbours light up and the rest fade.
- **Click a dot** to open the note in the editor.
- **Click a category label** to highlight that folder's group of notes. Click the label a second time, or click empty space, to show everything again.

When the motion settles, Naota zooms so the whole web fits on screen.

## Editing a note from the graph

1. Click its dot.
2. The note editor slides over the graph.
3. Read it, change it or download it.
4. Close with ✕ or the Esc key, and the graph comes back to life.

A `.md` file can be shown in **Edit** mode or **Source** mode. The toolbar holds:

| Button | Purpose |
|---|---|
| 💾 Save | Writes your changes to the file. `Ctrl+S` does the same. |
| ✎ | Gives the file a new name. |
| 🗑 | Deletes the note, after asking. |
| ↗ | Shows the raw file in a new tab. |
| ⤓ Download | Saves a copy to your computer. |
| ⛶ | Makes the editor bigger or smaller. |
| ✕ | Closes the editor. |

A click on a dot opens the file and nothing more; no question goes to the chat. If you want Naota to summarise or study the note, ask in the conversation panel.

## Hiding the extras

The eye button at the top right of the graph shows or hides:

- the category labels;
- the AGENTS · SKILLS · WORKFLOWS bar.

Your choice is kept in the browser and shared between open tabs.

## Replaying the brain's history

Below the eye sits a clock button. It plays back the life of the brain:

1. The graph is cleared.
2. Notes pop up in the order their files were created, about 0.16 seconds apart.
3. A line is drawn only when both of its notes are already on screen.
4. Press the clock again to stop and bring back the full graph.

## Folder colours

Colours come from a high-contrast palette and are handed out one by one to the folders that directly hold the notes. A number prefix like `07 - ` is ignored when names are compared, which makes `07 - Wiki` and `Wiki` the same category.

The "% of Vault" part of each category label uses that same colour. Light and dark themes have their own palettes, and each folder keeps its place in the colour order when you switch.

## The counter at the top left of the graph

You will see something like:

```text
42 nodes · 87 links
```

- **nodes**: the number of notes on screen, unlinked ones included.
- **links**: how many working wikilinks join those notes.

Instead of the counts you may see **Loading...**, **Error: ...**, or a notice that the graph library failed to load.

## Live updates

Naota keeps an eye on the brain. When a note or a link is added:

1. A new dot appears, a bit large at first, then shrinks to its normal size.
2. The counter blinks softly with the new numbers.

If that live connection breaks, Naota connects again by itself. A scan every so often picks up anything that slipped through.

## Voice and status effects

- While you talk or Naota reads an answer aloud, the dots grow a little with the loudness.
- When Naota enters **THINKING**, the web moves to a different beat.
- When nothing is happening, the dots breathe slowly, each slightly out of step with the others.

## How Naota builds the graph

1. It reads at most 2,000 `.md` files from the selected source.
2. Every file turns into a dot named after the file, without the extension.
3. It looks for `[[...]]` wikilinks. Each one that points at another file becomes a line.
4. Links written as `[[folder/Name|alias]]` work too; only the file name part is used to join the notes.
5. It counts the notes in each parent folder and turns the largest folders, 8 at most, into labels.

## When something looks wrong

- **Few dots, or none**: make sure the right brain is selected and that its source really holds `.md` files.
- **The graph library fails to load**: refresh the page. The library comes from the Naota server itself, so this nearly always means the page loaded only partly or the server is not handing out its static files.
- **The counter says "Error:"**: a folder you added may have been moved, or Naota can no longer read it.
- **Nothing moves**: you may be on another page, have the editor open, be on a narrow screen, or have turned the graph off in Settings.
- **Naota always opens on Chat**: either the screen is narrow or the graph is switched off.
- **A new note has no dot yet**: give the live connection a moment to come back, or switch to another brain and back to reload.

## See also

- [Second Brain: memory, Wiki, INGEST](13-second-brain.md), the notes this graph draws
- [File manager](05-file-manager.md) to open and edit those notes
- [Chat & voice](02-chat-and-voice.md) and [Skills](06-skills.md)
- [Agents & Workflows](07-agents-and-workflows.md)
- [Backing the brain up to GitHub](18-github-backup.md)
- [Troubleshooting & FAQ](17-troubleshooting.md)
