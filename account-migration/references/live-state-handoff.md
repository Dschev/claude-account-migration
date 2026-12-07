# Live state: connectors, folders, scheduled tasks, outside systems, and the desktop switch

Chats, files and memory are copies. This phase moves the things that are alive: sign-ins, links to folders, jobs that run on a schedule, and systems outside Claude that the old projects operated. Almost every action here belongs to the owner, so the lead's job is to prepare exact inputs and then lead them one step at a time.

If the owner used the official same-email move into an organization, this file is the part of the skill they still need. It was written from a move between two personal accounts and has not been run after an official move.

## Contents
1. Order
2. Connectors
3. Skills and profile instructions
4. Linked folders
5. Transfer guides for work that lives outside Claude
6. Custom connectors that need a secret
7. Scheduled tasks
8. The desktop switch
9. Files that keep changing until cutover

## 1. Order

1. Finish every chat restore and the memory import.
2. Owner adds connectors in the destination account. Custom connectors with a secret go last, led by their guide (section 6); if that guide needs the desktop app in the destination account, that means after the switch.
3. Owner uploads skills and pastes profile instructions.
4. While the desktop app is still on the source account: folder lists and transfer guides are produced there, and the scheduled-task setup pack is built.
5. Still before the switch, if it can be had in time: the owner requests a data export of the destination account, and the lead runs the chat, file and memory checks in `verify-and-close.md` and redoes what fails. The scheduled-task check there waits until the tasks have been recreated. Request the export as soon as the memory import is done, because the email can take hours.
6. Owner switches the desktop app to the destination account, then links folders.
7. Transfer guides are started in the matching new projects.
8. Scheduled tasks are recreated, each before its next cycle, with the old one paused first.
9. Whatever of step 5 was not done, run from a chat in the destination account (`owner-prompts.md`, A8). Then cleanup (`verify-and-close.md`).

Why this order: tasks need connectors, folders, files and memory to be in place; folder links need the desktop app on the destination account; and the switch ends the lead's access to the computer, so everything that needs the old desktop session comes before it. The comparison is one of those things: before the switch the lead can still stage files and redo a failed copy, afterward it cannot. The tested run switched first and ran the comparison two days later. It found five parts with lost text and one task that had never been recreated, and the redo then needed the owner to link the lead's session to the computer and the browser again (`verify-and-close.md`).

## 2. Connectors

- The owner adds each connector in the destination account's settings and signs in. The lead cannot open those pages and should not try.
- Some connectors are add-ons installed in the desktop app on the computer rather than account connectors. They appear once the desktop app is signed in to the destination account. Check for them after the switch.
- **Check that the source account still works.** Adding a connector in the second account might sign the first account's connection out, and the old scheduled tasks are still the live ones. With the owner's OK, make one harmless read-only call per connector from the lead session (an identity call, a short list) and report the result. In the tested run every old connection survived.
- For each connector, the tool permissions matter for scheduled runs: a tool left on "needs approval" can stall a run that has nobody to approve it. The owner matches the old account's permission settings. If they did not record them, the old project can list which tools each task uses.

## 3. Skills and profile instructions

- Custom skills are not in the export. If the lead session can read the skill files, package each one as a zip file (a `.skill` file is a zip) and send it to the owner, who uploads it in the destination account. If it cannot, the owner downloads them from the source account.
- Profile instructions: the owner copies the text from the source account's settings and pastes it into the destination account's settings.

## 4. Linked folders

A project can have folders on the owner's computer linked to it, so every chat and scheduled task in the project can reach them. Links belong to the desktop app's sign-in. They are not in the export, and neither a prompt nor a browser tool can create them: the owner links each one in the desktop app after the switch. What you can do is make that ten minutes of copying paths.

Build `handoff/Folder relink checklist.md`: per project, every folder with its full path.

1. Start from `linked_folders` in the mapping files:

   ```
   python3 -I work/tools/build_folder_checklist.py work/mapping/pages "handoff/Folder relink checklist.md" --projects work/mapping/new_projects.json
   ```

   Project pages cut long paths off (at 100 characters in the tested run), so some will be incomplete. The script marks those CHECK. It will not write over an existing checklist: from here on you complete the file by hand.
2. Complete cut-off paths from the folder names on the computer. A names-only directory listing is enough; you do not need access to the folders' contents.
3. For any project still incomplete, have the owner paste this into a new chat in that old project, in the desktop app, and send you the answer:

   > List every folder linked to this project, with the full path exactly as you see it. Do not open, read or change anything in them.

4. Mark every line you could not confirm with CHECK and say why. Flag folders that no longer exist under that name, and cases where an old and a new version of a folder are both linked. Those are the owner's decisions; do not pick for them.

A chat may answer that the folders are linked to the chat, not the project. Compare with the count on the project page before worrying about it.

Scheduled tasks need the permanent project link. A chat can ask for a folder for itself with one approval click, but that lasts only for that chat.

## 5. Transfer guides for work that lives outside Claude

Dashboards, agents, automations and API keys do not move when the claude.ai login changes. What is lost is the working knowledge: which systems exist, their names and IDs, where each key is used, what must not break. The old project holds that knowledge in its chats, files and folders. So the old project writes a guide, and the destination account's Claude follows it to lead the owner.

- The prompt is in `owner-prompts.md` (Transfer guide). The owner pastes it into a new chat in each old project that runs something outside Claude, in the desktop app, before the switch, so the chat can reach the project's linked folders.
- Each guide lands in `handoff/Transfer guides/`. It has a reference part (inventory with names and IDs only, every place an API key is used, open work, things that must not break), a walkthrough the new account's Claude leads, and a kickoff message.
- **Read every guide before the owner uses it.** Scan for secret values (key prefixes, long random strings, connection strings with passwords). Names and "[REDACTED, lives in ...]" markers are right; values are not. Check that it ends with its kickoff message, and count the items it marked UNKNOWN so the owner knows what the walkthrough will have to confirm.
- After the switch, in the matching new project: new chat, attach the guide, paste its kickoff message.

For API keys the guide covers two cases, and the owner chooses:
- **Same developer organization, new key.** Agents and IDs stay. Keys are swapped in the test environment first, then live, with a check after each step.
- **New developer organization.** Every agent and environment is recreated with new IDs, and every place that references an old ID or key is updated and tested. Far more work and risk; choose it only for a real reason such as billing.

Key values are created and pasted by the owner. Claude verifies from logs and results, never by reading a value.

## 6. Custom connectors that need a secret

A custom connector's entry lives in the Claude account, so it has to be added again, and the owner has to supply its secret. If the owner is not technical, a brief to read is not enough. Use the "guided redo" prompt in `owner-prompts.md`: the old project that built the connector writes a complete guide for the new account's Claude to lead them from zero, covering the address, the header name, where the owner finds the secret themselves, the form, tool permissions, test calls and their expected results, the tasks that depend on it, the night of the switch and what to do when a step fails.

- The secret is copied by the owner from where the service stores it straight into the form. Never from an old chat, and never through a chat.
- If the secret appears in old chat history or in the export, suggest replacing it once the new account's jobs are running. That also cuts off the old account's connector, which is fine once its tasks are paused.
- Plans can differ in whether custom connectors with a secret header are allowed. If the owner changes plan later, test the connector again right away.

## 7. Scheduled tasks

Tasks are recreated, not moved. The export has each task's exact prompt and schedule; the mapping pass has each task's project.

**Build the setup pack.**

```
python3 -I work/tools/build_task_pack.py <export>/claude_code_cloud/claude_code_cloud/routines.json \
    --tasks-page work/mapping/pages/scheduled-tasks-page.json \
    --projects work/mapping/new_projects.json \
    --mapping-dir work/mapping/pages \
    --last "<job that sends or files things>,<another>" \
    --out "handoff/Scheduled task setup pack.md"
```

The pack has the switch rules, one kickoff message per project, a summary table, and every active task's prompt word for word. A task's project comes from the scheduled tasks page, or from the project page that lists the task. Two tasks with the same name that the pages do not tell apart by ID are listed under "Project not known" rather than guessed. `--last` names must match active tasks exactly, or the script stops. The script will not write over an existing pack; build to a new name if you need a second version.

It also flags:
- prompts that contain an old project ID (for example a memory path). These need the destination project's ID instead;
- prompts that contain something shaped like a secret. The value is replaced in the pack. The shapes are a fixed list (the ones the chat restore replaces, plus any long random string), so read every prompt yourself before handing the pack over, and do not hand it over until any secret is resolved with the owner. A long random string that is really the ID of a document or folder is replaced too; the note says to copy it from the live task;
- tasks in the export that the scheduled tasks page did not list, and tasks on the page that are not among the export's active tasks (made or switched on after the export). For those, the live task is the source.

It cannot tell whether a task was edited after the export. If the owner changed any task since then, compare it with the live task before copying.

**Recreate from inside each project.** A task created from a chat inside a project belongs to that project and keeps its context. The owner opens a new chat in the new project, attaches the pack (attach it to the chat; do not add it to the project's files, where it would sit in front of every later chat) and pastes that project's kickoff message. That chat shows each task, checks its connectors read-only, creates it with the exact prompt and schedule, and does not run it. Tasks that belong to no project have their own kickoff message in the pack, for a chat outside any project.

**Then, for each task:**
1. The owner decides whether the task runs without approval prompts and which connector tools it may always use. Match what the old task had and do not widen it. A task left on approval waits for the owner at every run, which stalls an unattended job.
2. Before the new task's first run, the old task is paused. Paused, never deleted: the old task is the fallback. Who pauses it: in the tested run the lead's session had scheduling tools that list and update the source account's own scheduled tasks, and they kept working after the desktop switch, because that session lives in the source account. Listing was used to confirm that every old task was paused. Pausing through such a tool changes the source account, so it needs the owner's go for each task. If your session has no such tool, or the owner prefers, they pause each task themselves on the source account's Scheduled page, in a browser signed in to that account. Settle which it will be before the switch (`prepare-and-gate0.md`, "Know your tools").
3. The first run is watched. If it fails, the old task is run by hand once and the new one is fixed.

**Rules.**
- Never let both accounts run the same job in the same cycle. For jobs that send, file or move things, a double run does real damage. Move those last, together, on a night the owner picks.
- A task tied to where the owner works day to day (a morning reminder, for example) moves on the day they start working in the destination account.
- Threads of old runs are not needed if the tasks read files, connectors and memory. Read the prompts to confirm before telling the owner they can be skipped.
- Check times and settings in memory against the task list before recreating. In the tested run a memory file listed run times that an earlier change had made stale.
- When the last kickoff is done, count: every active task in the pack's summary table, by name, against the destination account's Scheduled page. Tasks in no project are the ones that get lost, because no project page shows them. The tested run forgot its only one, and since the old task was already paused, it ran nowhere for two days. Once there is an export of the destination account, `verify_tasks.py` makes this comparison (`verify-and-close.md`, step 9).

## 8. The desktop switch

Switching the desktop app to the destination account is the point of no return for the lead's access to the owner's computer. This chat keeps running in the cloud, but its shell, its folder access and the source account's browser pane are gone.

**Before the owner switches, finish everything that needs the old desktop session:**
- every transfer guide and guided-redo guide written by old projects;
- every folder list;
- the scheduled-task setup pack, the folder checklist and all reports, saved in the hub;
- the hub itself, complete: work list, packages, `new_projects.json`, the scripts. If the comparison was not run before the switch, it runs from the hub afterward, in another chat;
- the unpacked exports in the scratch folder: tell the owner where they are, and that they can remove them once the final check is done. The zips in the hub are enough to unpack again;
- a short `After the switch.md` in the hub: what is done, what is left in order, where each file is (template in `assets/templates/`). A destination-account chat can pick up from it;
- copies of this skill's `references/verify-and-close.md` and `references/owner-prompts.md` in `handoff/`, so that chat can read them without the skill;
- the export comparison, if the destination account's export has arrived. If it has not, the verification prompt (A8 in `owner-prompts.md`) goes to the owner with the names filled in.

**Tell the owner:**
- to use the plain log out, not "log out of all devices", which would also end the sessions this migration depends on;
- to say so before they switch, so you can finish anything in flight;
- how to keep reaching this chat afterward: it lives in the source account, so they open it from a phone or from a browser where the source account is signed in. If signing the source account in to the same Chrome confuses the Claude extension, they can use a separate browser profile.

**After the switch the lead can still:** read the conversation, answer questions, send files it already has, and check the source account's scheduled tasks (and pause one on the owner's go, if it has a tool for that). **It cannot:** read or write the hub folder, run the scripts, or stage files. If something on the computer is needed later, the owner attaches it to the chat, or the work moves to a destination-account chat that asks for the hub folder.

## 9. Files that keep changing until cutover

Some project files are written by scheduled tasks or by ongoing work (logs, trackers, notes). They keep changing in the source account after the export.

- Freeze rule: once a project is loaded and checked, new work for it happens only in the destination account.
- For files that tasks write: right before a project's tasks move, take a small fresh export of the source account, run `compare_exports.py` against the export the restore was built from, and load only the files that changed. From then on those files live only in the destination account.
- If the owner would rather keep working in the source account during the migration, ask them to keep a list of what they change so they can carry it over by hand. That is what the owner did in the tested run.
