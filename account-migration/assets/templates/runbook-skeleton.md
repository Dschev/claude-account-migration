# Runbook: moving OWNER's Claude setup from SOURCE ACCOUNT to DESTINATION ACCOUNT

Version N, written DATE. A new chat with no memory of the planning must be able to run this.
Fill in every CAPITAL placeholder. Delete what does not apply. Keep it short: the procedures live in the skill.

## 0. Read this first

**Goal.** One paragraph: what is being rebuilt, in what order, what is left out on the owner's decision.

**Rules that never bend.** Copy the twelve rules from the skill's SKILL.md, then add this owner's own (for example a writing preference, quiet hours, projects that are off limits).

## 1. Starting or resuming a run

The run starts in a new chat in the migration project, in the desktop app signed in to the source account. First actions, in order:
1. Read this runbook in full and the plan's summary.
2. Ask for the hub folder: HUB PATH. Confirm `work/tools` is there. Run the self-test if this is a new computer.
3. Chrome: confirm it shows the DESTINATION account. Source browser pane: confirm it shows the SOURCE account. Use the account marks in section 2. If either is wrong, stop and ask the owner.
4. Read the last lines of `work/restore/run-log.md`, then run `ctl.py summary` and `ctl.py check`.
5. Create the task list, then continue from the state notes below.

State at handoff, DATE TIME:
- What is built and tested.
- What is loaded in the destination account so far.
- Which model the destination account's picker is on.
- Memory generation in the destination account: ON or OFF.

## 2. Where everything is

| Thing | Location |
|---|---|
| Source account | SIGN-IN, which browser shows it, and its account mark (what the page shows for this account only, normally the email address) |
| Destination account | SIGN-IN, plan, which browser shows it, and its account mark |
| Permission mode of the lead's session | AS CHOSEN BY THE OWNER, and what it means for approvals during a batch |
| Hub folder | HUB PATH (and its path as the shell sees it) |
| First export | FOLDER, unpacked at SCRATCH PATH |
| Final export | FOLDER, unpacked at SCRATCH PATH |
| Scripts | `work/tools/` |
| Where staged files appear for the upload tool | UPLOAD ROOT FOR work/restore, AND FOR work/packages (and whose storage that is) |
| Throwaway test project | `ZZ Migration Test (safe to delete)` |

## 3. Verified facts (mechanics tests, DATE)

One row per test from the skill's Gate 0 table, with what was found on this date. Do not test these again unless something behaves differently.

| Fact | Result |
|---|---|
| Model picker | |
| Copy speed for a full-size part | |
| Upload limit per call | |
| Rename control | |
| Loader chat writes files at exact paths | |
| Memory file saved at an exact path | |
| Scheduled task created from a chat in a project | |
| Past-chat search finds copied text | |
| Sub-agent can drive the browser | |
| Project pages list every item with its link | |

## 4. The owner's checklist before the run

Copy from the skill's `prepare-and-gate0.md`, section 4 (owner checklists), and tick off with the time each was confirmed.

## 5. Order of work

| Step | What | Procedure | Status |
|---|---|---|---|
| A | Take in the final export, compare with the first | `export-mapping-packages.md` | |
| B | Mapping pass | `procedures/mapping-pass.md` | |
| C | Build the work list and the packages | `export-mapping-packages.md` | |
| D | Pilot: first project shell and 10 chats | `procedures/project-setup.md`, `procedures/chat-restore.md` | |
| E | Bulk restore, in this order: PROJECT ORDER, then chats outside projects | `run-management.md` | |
| F | Session capture and restore, for: PROJECTS | `procedures/session-capture.md` | |
| G | Memory import | `procedures/memory-import.md` | |
| H | Before the desktop switch: connectors, skills, profile instructions, folder lists, transfer guides written, scheduled-task pack built | `live-state-handoff.md` | |
| I | Export of the destination account and the chat, file and memory checks, before the switch if the export arrives in time | `verify-and-close.md` | |
| J | Desktop switch | `live-state-handoff.md` | |
| K | After the switch, in the destination account: folders linked, guides followed, scheduled tasks recreated with each old one paused first | `live-state-handoff.md` | |
| L | Whatever of step I is left, the scheduled-task check once every task is recreated, then cleanup and winding down | `verify-and-close.md` | |

Gates where the lead stops for the owner's go: LIST.

## 6. This migration's own settings

- Models: copy chats MODEL, redo MODEL, loader and memory chats MODEL, sub-agents MODEL.
- Priority order of projects: LIST.
- Skipped on the owner's decision: LIST (projects, chats, sessions), with the date of the decision.
- Quiet hours or usage limits to respect: LIST.
- After a usage limit, may the run resume by itself at the reset time? YES OR NO, in the owner's words.
- Who pauses each old scheduled task, and with what: LEAD'S TOOL ON THE OWNER'S GO, OR THE OWNER ON THE SCHEDULED PAGE.
- Scheduled tasks that keep running in the source account during the run, and when: LIST.

## 7. Stop, resume, failures

Copy the failure rules and the stop-and-resume table from the skill's `run-management.md`, sections 7 and 8, and add anything learned in this run.

## 8. Only the owner can do these

Copy from the skill's SKILL.md, section 2, and add what is specific here (for example which secret lives where, by name only).

## 9. Decisions log

| When | Decision, in the owner's words |
|---|---|
| | |
