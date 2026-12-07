# What moves, how, and in what order

Use this file to plan the migration and to tell the owner what to expect. Counts in brackets are from the tested run, to give a sense of scale.

## Contents
1. What the export holds and what it lacks
2. Item by item
3. What does not move
4. Why the order is what it is
5. Decisions to get from the owner
6. Rough time

## 1. What the export holds and what it lacks

The owner requests a data export of the source account in Settings. It arrives as several zip files, one per category (the tested export had nine). `scripts/inventory.py` counts what a given export holds.

| In the export | Notes |
|---|---|
| Every chat, with message text | The final branch can be rebuilt as a transcript. Thinking and tool detail are dropped on purpose |
| Projects: name, description, instructions, text files | Files that were uploaded as PDF or Office documents come as text only |
| Memory: account memory and each project's memory files | Complete, with paths |
| Scheduled tasks: each task's prompt and schedule | Found with the cloud task data, not with the projects. The data has a field for a withheld prompt; none was withheld in the tested export, and `inventory.py` counts any that are |
| Artifact content | Present in the tested export, in its own category. Not used by the restore |

| Not in the export | Where it comes from instead |
|---|---|
| Which project a chat belongs to | The source account's project pages. Every chat link on a project page carries the chat's ID |
| Which project a scheduled task belongs to | The same pages, and the scheduled tasks page |
| Cowork sessions and the threads of scheduled runs | The source account's session pages (phase 7) |
| PDF, Word and Excel originals in project files | The owner re-adds them, or a chat in the old project hands them over (`owner-prompts.md`, A2) |
| Files Claude created inside chats as downloads, and images | Names only. Download anything that matters from the source account while it is open |
| Custom skills | Packaged from the lead's own session if their files are readable there; the owner uploads them as zip files (a `.skill` file is a zip) |
| Connectors, their sign-ins and tool permissions | The owner adds each one in the destination account |
| Linked folders | Read from the project pages; the owner links them again in the desktop app |
| Profile instructions | The owner copies them from Settings to Settings |

Guessing the project from a chat's content does not work. In the tested run, content signals placed 37 chats in a project whose page listed 68. Always use the pages.

## 2. Item by item

| Item | How it reaches the destination | Who | Check |
|---|---|---|---|
| Projects [27] | Created empty in the browser with the exact old name and description | Lead or a sub-agent, in Chrome | Name matches; URL recorded in `new_projects.json` |
| Chats [1,087, as 1,149 new chats in 1,484 parts] | Transcript attached to a new chat in the right project; the copy model retypes it into its reply; chat renamed `YYYY-MM-DD Original title` | Sub-agents, in Chrome | End marker in every reply during the run; export comparison afterward |
| Project files at the top level | Uploaded through the project's Context panel | Lead or a sub-agent, in Chrome | File count on the page; export comparison |
| Project files written by tools (for example under `claude/`) | A loader chat unzips a pack and writes each file at its exact path | Loader chat | Checksum table in the reply; export comparison |
| Project instructions | Pasted into the Instructions box in the browser and read back | Lead or a sub-agent, in Chrome | Read-back; export comparison |
| Cowork sessions [42 of the 78 the pages listed, about 1,500 messages, as 47 new chats in 86 parts] | Text captured from the session page with a hash per message, assembled, then restored like chats under the title `(Cowork) Original title` | Sub-agents, source pane then Chrome | Message count and hashes at capture (41 of the 42; one early capture predates the hashes); end markers at restore |
| Memory files [166 of 171; 5 belonged to projects that were not recreated] | Attached to a chat that saves each at its exact path, word for word. Project memory from a chat inside that project | Sub-agents, in Chrome | Sizes reported in the reply; export comparison |
| Scheduled tasks [14] | Recreated from a chat inside the task's project, from the exact old prompt and schedule | Owner with the destination account's Claude | First real run watched; old task paused |
| Connectors | Added in Settings | Owner | A read-only call in a new chat |
| Custom connectors with a secret | Added by the owner, led step by step by the destination account's Claude from a guide written by the old project | Owner | Connector's own test calls |
| Linked folders [about 25, across 11 projects] | Linked in the desktop app from a checklist of exact paths | Owner | Folder row on each project page |
| Custom skills | Uploaded as zip files | Owner | Skill appears in a new chat |
| Profile instructions | Copied and pasted | Owner | |
| Systems outside Claude (API keys, dashboards, agents, automations) | Nothing moves. The old project writes a transfer guide; the destination account's Claude leads the owner through it | Owner | Per guide |

Restored chats are copies. What that means in practice:
- Claude's past-chat tools can read and search them, because the text sits in the messages. Text that sits only in an attached file is invisible to those tools, which is why the copy step exists.
- The chat carries the date it was restored. The original date is in the title, and chats are restored oldest first so the sidebar keeps roughly the original order.
- A chat longer than the per-chat limit becomes several chats titled `... (1 of N)`.

## 3. What does not move

| Item | Why | What to do |
|---|---|---|
| Original chat dates | A new chat is a new chat | Date prefix in the title |
| Chat branches other than the final one, thinking text, tool call detail | Kept out so the copy is readable and small | Nothing; the export keeps them |
| Attachment text over the attachment limit (80,000 characters in one chat), and every file that a chat names without holding its text | The first is too large to ride along; the second is not in the export | The build counts the first kind and names the chats: tell the owner. The owner downloads any file they still need from the source account |
| In captured sessions: icon glyphs, invisible marks (including the joiners inside some emoji and between letters in scripts such as Persian), a first line that starts "Claude responded: ", a last line that is only a date or an age, the layout of tables, bold and headings, the detail of tool steps, and files the session made | The page snippets remove the first four before hashing; the page's text has no table layout or bold; the page shows tool steps only as one-line summaries | Tell the owner before capture. A session whose point is its tool output is better kept as the files it produced |
| Published artifacts and shared links | Links belong to the old account | Rebuild the ones worth keeping from the export; anything shared gets a new link. Not part of the tested run |
| Threads of past scheduled runs | Not in the export | Usually safe to skip: recreated tasks read files and connectors, not their old threads. Read the task prompts to confirm before skipping |
| Usage, billing, subscription | Separate per account | Owner |
| API keys and Console organization | Not tied to the claude.ai login | Transfer guide, with the owner doing every key step |

## 4. Why the order is what it is

- **Chats before files in each project.** A copy chat that runs in an empty project is cheaper and has nothing in project knowledge to distract it. Captured sessions are the exception: they are restored later, into projects that by then hold their files and instructions, which is how the tested run did it.
- **Memory generation off in the destination account during the chat restore.** With it on, the account starts writing its own memory from the copied records before the real memory files arrive. Turn it on for the memory import.
- **Memory before scheduled tasks.** Task prompts often read memory files.
- **Connectors before scheduled tasks**, and each task only after its project's files and folders are in place.
- **Everything that needs the source account's desktop app before the desktop switch**: staging files, folder lists, transfer guides, any chat that must reach a linked folder.
- **The export comparison before the desktop switch, if the export can be had in time.** The lead can then run the checks itself and redo what fails. The tested run switched first. Its check ran two days later, found five parts with lost text and one scheduled task that had never been recreated, and the redo then needed the computer handed back to the lead for an afternoon.
- **Scheduled tasks before their next cycle**, one at a time, each with the old task paused first.
- **Important projects first, chats outside projects last.** If the owner stops the run, what matters most is already across.

## 5. Decisions to get from the owner

Ask each one once, at the moment it can be answered. Do not ask again later unless something changes.

| When | Decision |
|---|---|
| Before any work | Whether to go ahead at all, after the talk in SKILL.md section 2 |
| After the inventory | 1. Which projects move, and which are left behind or archived. Deleting is never required |
| | 2. Priority order of projects |
| | 3. Whether every chat is recreated, or only chats inside projects |
| | 4. How long both accounts stay open |
| After the mapping pass, with counts per project | 5. Whether Cowork sessions are captured, and for which projects. This needs their yes to read-only page scripts in the source account, after hearing what that involves (`run-management.md`, section 11) |
| After the pilot, with its export check in hand | 6. Which model copies the chats: the small fast one, or the next one up for more exact copies (`run-management.md`, section 2) |
| Before the memory import | 7. Whether personal lines in memory (health, money and the like) are copied in full. If yes, they switch on the setting that allows sensitive topics in memory |
| During the live-state phase | 8. When each scheduled job switches, and whether each new task may run without approval prompts |

The other models are not a question for the owner unless they have a view. State the defaults and go on: the next model up for a redo, the strongest for loader and memory chats.

## 6. Rough time

Measured in the tested run, with one sub-agent rotating three browser tabs and a small model doing the copying:

| Work | Pace |
|---|---|
| Short chats, one part each | 25 chats in 15 to 27 minutes |
| Full-size parts (about 35,000 characters) | A single reply took two to three minutes. With three tabs kept busy, that came to about one part per minute of clock time |
| The whole work list | 1,570 parts, 23 million characters, sent over 26 clock hours, with a median of 64 parts in an hour of sending |
| Session capture | 16 messages in 4 minutes; 67 messages in 11 minutes; a 208-message session took about half an hour to load its full history and then three capture passes of 11 to 16 minutes each |
| Memory files | 166 files in 50 minutes, in three batches |
| A project shell with files and instructions | 10 to 30 minutes |

Those 26 hours run from the pilot's first send to the last redo, and they include the memory import. Most of that time was unattended. Planning, the mechanics tests, the mapping pass and the live-state handoff spread the whole migration over three calendar days. The session behind the run restarted six times during the 26 hours, and each restart cost minutes, not data. Give the owner a range and update it from the work list.

For a smaller job, a rule of thumb from the same run: parts came to about 1.4 times the number of chats.

Usage was not measured well enough to quote. The owner added extra usage on both accounts before the bulk run and read one meter once, so run the pilot and measure before promising a cost.
