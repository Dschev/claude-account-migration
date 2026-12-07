# Prompts the owner pastes

These go into chats the owner starts themselves, in one account or the other. Replace the words in CAPITALS before handing a prompt over. HUB stands for the hub folder's path: write it the way the receiving chat will meet it, with backslashes where the owner's own Windows path is meant and forward slashes inside shell commands. Give the owner one prompt at a time, say exactly which account, which project and whether it must be the desktop app, and tell them what will come back.

If the owner has writing preferences (for example a spelling convention), add them as a last line to every prompt, because the chat that receives the prompt may not know them.

## Contents
Source account:
- A0. Start prompt for the run
- A1. Handoff note from a session that will not be captured
- A2. Originals of project files
- A3. Folder list
- A4. Transfer guide for work that lives outside Claude
- A5. Guided redo of a custom connector

Destination account:
- A6. Scheduled-task kickoff
- A7. Starting a guide in the destination account
- A8. Verification, run from the destination account

Prompts the owner pastes into the source account are the owner's own additions there. They do not change anything that already exists (A1 adds one new file to a project, at the owner's request).

---

## A0. Start prompt for the run

Source account, desktop app, a new chat in the migration project, on a large model. Adjust the stops to what the owner wants to review.

```
Run the migration. Read the runbook in full and the plan's summary, then follow the runbook's start section.

Facts:
- The final export (N zips, made at TIME today) is in HUB\Export DATE final. If any zip is missing, tell me.
- Cleanup in the source account is finished.
- In the destination account, memory generation is OFF and chat search is ON. No connectors are attached.
- Chrome is signed in to the destination account. The desktop app's browser pane is signed in to the source account.

Stop for me at four points and wait for my go:
1. Before the pilot. Show me the plan for the first project's shell and its first 10 chats.
2. After the pilot. Tell me it is done so I can read my usage meters, then give me what the 10 chats cost and your projection for the rest.
3. When the first project is complete (every chat, files, instructions), with a summary I can check.
4. When the second project is complete, same summary.
After my fourth go, run through the night in the runbook's order with hourly check-ins. Stop on any of the runbook's stop conditions. Leave me a morning report: done, failed, left.
The runbook's other gates still apply and still need my go: session capture, the memory import, the desktop app switch, each scheduled job changing hands, and cleanup.

Use sub-agents as the runbook says.
```

## A1. Handoff note from a session that will not be captured

Source account, pasted into a Cowork session whose content the owner wants carried over when session capture is not being done. Run it before the final export, so the note is among the project's files in that export. If it is run later, carry the note over with the other files that changed after the export (`live-state-handoff.md`, section 9).

```
HANDOFF NOTE. I am moving to a new Claude account and this session will not come with me. Write a handoff note so a new session with no memory of this one can pick up the work.

Include, in this order:
1. Purpose of this session in two lines.
2. Current state: what is done, what is in progress, what is next.
3. Every file this session reads or writes: full path or storage location, what it is, and which one is the current master.
4. The exact steps of any repeatable process this session runs, written so they can be followed cold.
5. Decisions and rules I gave you here that are not written in a project file.
6. Known problems, workarounds and things that failed.
7. Open questions waiting on me or on someone else.

Rules: facts from this session only. If you are not sure of something, say so.
Save it to this project's files as "claude/handoff - SESSION TITLE - DATE.md" and tell me the path. If this session has no project, give me the note as a file instead.
```

## A2. Originals of project files

Source account, a chat inside a project whose files include PDF or Office documents. The export has only their text.

```
MIGRATION CHECK. Read-only for this project. Do not change, rename or delete anything.

1. Show me the project instructions word for word, and also send them to me as a text file named instructions.txt. Then list every doc and every uploaded file with its size.
2. For each uploaded file that is not plain text (PDF, Word, Excel, images), read the original file and send it to me as a file in this chat, keeping its exact file name.
3. Give me the totals: number of docs, number of uploaded files, and anything you could not read and why.
```

## A3. Folder list

Source account, desktop app, a new chat in a project whose linked folders are incomplete on the checklist.

```
List every folder linked to this project, with the full path exactly as you see it. Do not open, read or change anything in them.
```

## A4. Transfer guide for work that lives outside Claude

Source account, desktop app (so the chat can reach the project's linked folders), a new chat on a large model, in each project that runs something outside Claude: a dashboard, agents, automations, anything with API keys. Run it before the desktop app is switched.

```
TRANSFER GUIDE. This project is moving to my new Claude account. Chats, files, instructions, memory and skills are already copied, and the connectors are added. What did not move is the live working state: linked folders, connector settings, external systems and their IDs, API keys and work in progress. Assume I have not done this before. Claude in the new account will lead me through taking this work over, so write the complete guide that Claude will follow, one small step at a time.

Rules for you now:
- Read only. Change nothing: no file edits except the guide, no commits, deploys, publishes, cloud or console changes, emails, test runs or scheduled-task changes.
- No secret values, ever. Do not call any tool that returns secret or variable VALUES (for example a hosting platform's variable listing, storage credentials, key vault secret reads, connection strings). Take NAMES from the project's docs (environment notes, config notes, build log and similar). If a value appears, do not copy it; write [REDACTED, lives in WHERE].
- Connectors: read-only listing of names and IDs only. If one is not available here, say so and use the docs.
- Sources: this project's instructions, files and memory; past chats here (search them); the linked folders (read the build log or runbook first). Give the source for each fact. Write UNKNOWN for anything you cannot confirm; do not guess.

The guide has two parts.

Part 1, reference for Claude (short):
1. What this work is, what is live, what is in progress, the last thing done and the next thing planned.
2. Inventory, names and IDs only, each marked "tied to the claude.ai login: yes / no / unknown": linked folders and key files (full paths); skills, connectors and the tools used (with their permission setting if known); scheduled tasks; external systems (code repository, hosting, storage, DNS and access control, developer console organization and workspace, agents with their IDs and versions, automations and their schedules, secret NAMES, mail connections).
3. Every place an API key is used: system, environment, variable or secret name, the key's name in the developer console if known, models called.
4. Open work, known issues, approval gates and things that must not break.

Part 2, the walkthrough (Claude leads, I click):
- One step at a time: Claude tells me exactly where to go and what to click or type, waits for me to say done, and checks the result before the next step. Every step says who does it: Claude (and with which tool) or me. Settings, sign-ins, secrets, approvals and permission toggles are mine.
- Steps, in order: (a) confirm the new project has its folders linked and its connectors answer, with read-only checks; (b) confirm the inventory still matches what is live; (c) the API key switch, written for both cases, and Claude asks me which case first. Case A, same developer organization with a new key: test environment before live, a check after each step, how to roll back, and when the old key can be disabled. Case B, a new developer organization: recreate each agent and environment from its definition (give the file paths), update every place that references an old ID or key, and test each one. (d) Anything else the new account must take over (for example scheduled tasks, or browser sign-ins that Claude needs). (e) What to do when a step fails.
- Include what went wrong before in this project and how it was fixed.

End with a short kickoff message I paste into a new chat in the matching project in the new account, with this guide attached. It tells that Claude to read the guide and lead me through Part 2 from step (a), one step at a time, changing nothing without my OK.

Save it as "Transfer guide - PROJECT NAME - DATE.md" in HUB\handoff\Transfer guides (request access to that folder). If you cannot write there, give it to me as a downloadable file. Then tell me in three lines: the file path, the number of UNKNOWN items, and what I need to have ready before starting.
```

## A5. Guided redo of a custom connector

Source account, desktop app, a new chat in the project where the connector was built.

```
CONNECTOR NAME: REDO IN MY NEW ACCOUNT. We have to set up the CONNECTOR NAME connector again, from the beginning, in my new Claude account, together with the scheduled tasks that use it. Assume I have not done this before. Claude in the new account will walk me through it, so write the complete guide that Claude will follow to lead me, one small step at a time. You know how this connector was built, where everything lives, what each setting is for and what went wrong before. The new account does not. Put all of it in the guide.

How the guide must work:
- It is written for the new account's Claude to follow. Claude leads; I click and type. One step at a time: Claude tells me exactly where to go and what to click or type, waits for me to say done, and checks the result before the next step.
- Every step says who does it: Claude (and with which tool), or me. Only I can do things in Claude's Settings or Customize pages, type the secret, sign in, answer approval prompts and set permission toggles. Claude does everything else it can, including the checks.
- Start from zero: what the connector is and does, in two sentences; what I should have open before starting; then every step through to the first real run.
- Cover: where the connector's address comes from; the authentication setting and the header name; where I find the secret value myself (which service and which variable to open) and how to copy it straight into the connector form without pasting it into any chat; filling in the add-connector form; which of its tools the old account had set to always allowed so that scheduled runs work unattended, for me to decide on again; the harmless test calls Claude then runs and what a good result looks like for each; recreating the scheduled tasks that use it; the night of the switch (pause the old account's tasks before the new ones run, so the two accounts never run the same job on the same night); and what to do when a step fails.
- The exact old task prompts and schedules are in HUB\handoff\Scheduled task setup pack.md. Point the guide to that file instead of retyping them, and note any change the new account needs.
- Include what went wrong before, from this project's history, and how each was fixed.

Rules for you now:
- Read only. The only connector tool you may call is its harmless status or ping tool, once. No real runs, and no changes to tasks, files or settings.
- Never write the secret value or any key, token or password, even if you see one in a chat, file or tool result. Name where it is kept instead. If a value appears, write [REDACTED, lives in WHERE].
- Sources: this project's files, memory and past chats, and the connector's tool descriptions. Write UNKNOWN for anything you cannot confirm; do not guess.

End the guide with a short kickoff message for me to paste into a new chat in the matching project in the new account, with the guide attached. It tells that Claude to read the guide, check whether the connector is already added, and then lead me through it from step 1, one step at a time.

Save the guide as "CONNECTOR NAME setup guide - new account.md" in HUB\handoff\Transfer guides (request access to that folder). If you cannot write there, give it to me as a downloadable file. Then tell me in three lines: the file path, the number of UNKNOWN items, and what I need to have ready before starting.
```

## A6. Scheduled-task kickoff

Destination account, a new chat inside the project, with `Scheduled task setup pack.md` attached. `build_task_pack.py` writes one of these per project at the top of the pack, with the project and the task names filled in. The self-test checks that the text below is the one the script writes.

```
SCHEDULED TASKS: PROJECT. I'm moving this project's scheduled tasks from my old Claude account. The setup pack is attached (Scheduled task setup pack.md); it has each task's exact prompt and schedule. Recreate these tasks in THIS project, one at a time, with me: TASK NAMES.
For each task:
1. Show me its name, schedule and any change the pack says it needs, and wait for my go.
2. Check that the connectors and skill it uses answer in this project (read-only checks only).
3. Create it in this project with the exact prompt and schedule from the pack, plus only the changes listed there. Do not run it.
4. Confirm it shows on this project's page under Scheduled. If you cannot create it from this chat, say so and walk me through creating it on the project page.
When all are created, list each one with its first run time, and remind me that each old task has to be paused in my old account before that time. Then ask me, task by task, whether it should run without approval prompts and which connector tools it may always use; I will set those myself to match what the old task had, and not wider. Tell me that a task left on approval will wait for me at every run. Change nothing else.
```

Tasks that belong to no project get a kickoff message of their own in the pack, under "Tasks in no project", for a new chat outside any project. It is the same message with "attached to no project" in place of "in THIS project". Hand it over with the others: no project page lists those tasks, and the tested run forgot its only one.

## A7. Starting a guide in the destination account

Destination account, after the desktop switch and after the project's folders are linked: a new chat in the matching project, the guide attached, and the kickoff message from the end of that guide pasted in.

When a project has both a transfer guide and scheduled tasks, use two chats: one for the tasks with the setup pack, one for the guide. If the guide also wants to recreate tasks, tell that chat which tasks already exist and that task prompts come from the setup pack, which has them word for word.

## A8. Verification, run from the destination account

For the case where the desktop app has already been switched before the export comparison was run. (If it has not, the lead runs the same checks itself; see `verify-and-close.md`.) Destination account, desktop app, a new chat. Before pasting it, the owner downloads a data export of the destination account and moves its zips into a new folder in the hub, `Export destination DATE`.

```
VERIFICATION. I moved my Claude account here from an old one. Check this account's data export against what was sent.

Request access to HUB. The zips of this account's data export are in "HUB/Export destination DATE". If that folder is missing or empty, stop and tell me; do not look for export files anywhere else unless I say so.

Then read "HUB/After the switch.md".

1. Unpack into a new scratch folder outside HUB: python3 -I "HUB/work/tools/unpack_export.py" "HUB/Export destination DATE" SCRATCH
2. Before comparing anything, find the account's email address in the export's user information and confirm it is NEW ACCOUNT EMAIL. If it shows any other address, stop and tell me.
3. Chats: python3 -I "HUB/work/tools/verify_restore.py" SCRATCH/conversations/conversations.json "HUB/work/restore" --report "HUB/work/verify-report.csv"
4. Project files and instructions: python3 -I "HUB/work/tools/verify_docs.py" "HUB/work/packages" SCRATCH/projects/projects --projects "HUB/work/mapping/new_projects.json" --report "HUB/work/verify-docs.csv"
5. Memory: python3 -I "HUB/work/tools/verify_memory.py" "HUB/work/packages" SCRATCH/memories/memories "HUB/work/mapping/new_projects.json" --report "HUB/work/verify-memory.csv"
6. Scheduled tasks. Unpack the old account's last export into a second scratch folder: python3 -I "HUB/work/tools/unpack_export.py" "HUB/SOURCE EXPORT FOLDER" SCRATCH2. Then: python3 -I "HUB/work/tools/verify_tasks.py" SCRATCH2/claude_code_cloud/claude_code_cloud/routines.json SCRATCH/claude_code_cloud/claude_code_cloud/routines.json --report "HUB/work/verify-tasks.csv". If I have told you the scheduled tasks are not recreated yet, skip this step and say that it is still open.
7. Tell me, in numbers: chat parts checked, passed, with small edits, with gaps, failed and missing, with the reason for each that did not pass and every small edit that changes a meaning; parts that were never copied word for word (index only), listed apart; chats that hold copied parts but are not in the work list; rows of the work list whose recorded chat is named ZZ; project files identical, same text, different, missing or moved; memory files identical, same text, different or missing, and for each different file which lines are gone; scheduled tasks same, differing, not compared, switched off or missing, by name, and any possible doubles; and anything listed as NOT PLANNED. If a script says NOTHING CHECKED, that check did not run: say so. If a whole category fails, read two examples by hand before concluding anything, and tell me what you found. Do not quote a password, key or token from any file: name the place instead.

Read-only: change nothing in my account or my files except writing the report files. Delete nothing. When you are done, tell me where the scratch folders are so I can remove them.
```

Write HUB the way that chat's shell will see it, or tell the owner to let the chat work the path out from the folder it is given. SOURCE EXPORT FOLDER is the hub folder with the zips of the source account's final export, the one the setup pack was built from. Before handing this prompt over, check that `HUB/work/tools` holds this skill's current scripts and not the ones the run used: in the tested run the checking chat ran older scripts and its report missed every small edit.
