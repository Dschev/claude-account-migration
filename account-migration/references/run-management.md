# Running the migration: batches, sub-agents, stop and resume, reports

The restore is thousands of small browser actions spread over days. It survives only if the lead keeps its own context for judgment, hands the repetitive work to sub-agents in batches, and treats the work list on disk as the only record of progress.

## Contents
1. Lead and sub-agents
2. Models and the model picker
3. Staging files
4. A restore batch from start to finish
5. Batch prompt templates
6. What the lead checks after every batch
7. Failures and redo passes
8. Stop and resume
9. Check-ins
10. Memory import batches
11. Session capture and restore batches
12. The run log and reports

## 1. Lead and sub-agents

- **The lead** plans, stages files, starts one batch at a time, checks each result against the work list, decides about failures, talks to the owner and writes the log.
- **A sub-agent** does one batch by following one procedure file exactly, then reports. It starts with no memory of the migration, so its prompt must name everything it needs: the procedure file to read first, the account and how to recognize it (the account mark written down at Gate 0, normally the email address), tabs, project URL, paths, model, and the batch's special cases.
- **One driver per browser.** Never run two sub-agents against Chrome at once: the page keeps one shared unsent draft and they will cross files. A capture sub-agent in the source account's built-in pane can run at the same time as a restore sub-agent in Chrome, because they use different browsers. Capture sub-agents only read, so several may share the pane, one tab each (section 11).
- **One writer of the work list.** `ctl.py` and `cowork_build.py` wait their turn when two calls arrive together, so no update is lost. The lead still does not reset rows, add session rows (`cowork_build.py`) or rebuild anything in `work/restore` while a restore sub-agent is alive: the sub-agent has already read the list it is working from. Do those between batches.
- **Batch size.** About 25 short chats, or about 20 long parts, per sub-agent. `ctl.py next --n` counts chats, so for a stretch of long chats ask for fewer. Larger batches run the sub-agent out of context before it can report.
- **Who builds a project.** Either. In the tested run the lead created the first project itself during the pilot; after that, sub-agents built each project (create it, restore its chats, load its files and instructions) with `procedures/project-setup.md`.
- Tell every sub-agent the two things that are easiest to get wrong: it must never use the other browser, and it must not retry or work around a refused tool call.

If sub-agents are not available, the lead can run the procedures itself in smaller batches, writing to the work list after every part. That was not tested beyond the first parts of the pilot. It is slower and the lead's context fills, so expect more restarts.

## 2. Models and the model picker

| Job | Model in the tested run (December 2026) |
|---|---|
| Planning the migration and writing the runbook | The largest model available |
| Lead during the run | Opus 5.5 |
| Sub-agents | Sonnet 5.5 was enough for browser steps |
| Copy chats in the destination account | Haiku 5.5 for 1,542 of the 1,560 copied parts. See "Choosing the copy model" below |
| Redo of a declined or failed copy, and the redo after the export check | Sonnet 5.5 |
| Loader chats and memory import | Opus 5.5 |

In the tested run the destination account's model picker was a single setting that stuck across new chats. So only one kind of batch can run at a time, and every procedure checks the picker before sending. The picker changes only on the lead's word: the lead sets it in Chrome itself between batches, or a batch message tells a sub-agent which model text to set and which to leave it on (a redo batch, a project build with loader chats, a memory batch). A plain restore batch never changes it. Record in the run log which model it is on whenever it changes, and give sub-agents the exact text the picker shows (recorded at Gate 0). When the migration ends, the owner sets it back to their normal model, or asks you to.

**Choosing the copy model.** The tested run used the small model for speed. The export check two days after the switch showed what that cost. Of the 1,542 parts the small model had copied, 96 percent held the record word for word. About 3 percent had single words or signs changed: typos corrected, a word dropped or swapped, a slash dropped from a price, a time stamp in a turn heading off by a minute or a day, and once a status line reworded into something else. Five parts had lost 300 to 1,100 words each and still ended with their marker. The 18 parts the mid model had copied were all word for word. The mid model is not perfect either: when ten chats were copied again with it, it once left out a line and repeated the block with a note of its own, and a safety check stopped one part that the small model had copied. Speed did not separate the two in this run: at the mechanics test a full-size record took the small model about 2 minutes and the mid model about 2.5, and in the redo one sub-agent on the mid model finished a part about every two minutes. How much more of the plan's allowance the mid model uses was not measured. So do not settle this by habit. Copy the pilot's ten chats on the small model, run the export check on them (`prepare-and-gate0.md`, "The pilot"), read the `EDITS`, and let the owner choose. If the pilot shows more than the odd corrected typo, use the mid model for everything.

## 3. Staging files

The browser's upload tool has to be able to read every file it attaches. How that works depends on your tools (`prepare-and-gate0.md`, "Know your tools"). In the tested run:

- Files were staged from the owner's computer with `mcp__remote-devices__device_stage_files`, at most 50 paths per call, each path written as the shell sees it, for example `~/mnt/<hub>/work/restore/<file column of the work list>`.
- The copies appeared under `/mnt/user-data/uploads/<hub folder name>/work/...`, with the same sub-folders. So the **upload root** for part files was `/mnt/user-data/uploads/<hub folder name>/work/restore`, and the path to upload was that root plus the `file` column. Package files (`root/` files, loader packs, memory files) sit under `work/packages`, so they have a second root: the staged `work/packages`. Give a sub-agent the root that fits its batch.
- Staged copies survived restarts of the session. They are one more copy of the owner's history, and they are not on the owner's computer: that path is the lead session's own storage in Anthropic's cloud, which the owner cannot open or empty. Part files have the recognized secret shapes replaced; package files are unchanged copies. Tell the owner before staging, list the staged folders in the runbook, and say at the end that those copies last as long as that session's storage does (how long was not checked).

Stage a whole project's part files, companions, `root/` files and loader packs before its first batch. Staging one batch at a time left the browser idle between batches. Get the list from `ctl.py next --project "<name>" --n 500` (the `file:` and `companion:` fields) and from the package folder.

If your upload tool reads the computer's files directly, nothing is staged and the upload roots are the paths of `work/restore` and `work/packages` themselves. That layout was not tested.

## 4. A restore batch from start to finish

1. `python3 -I work/tools/ctl.py work/restore/control.csv summary` and `next --project "<name>" --n 25`.
2. Make sure the batch's files are staged (section 3).
3. Open three tabs in Chrome on the project page (or the new-chat page for chats outside projects) and note their IDs. They sit there with empty composers; the procedure has the sub-agent load the page again in a tab right before it starts a chat there.
4. Start the sub-agent with the template in section 5, in the background.
5. While it runs, do lead work that touches neither Chrome nor the work list: stage the next files, build later inputs, answer the owner.
6. When it reports, run the checks in section 6, deal with any failed chat (section 7), add a line to the run log, start the next batch.

## 5. Batch prompt templates

Fill in the capitals. Keep the bullets that apply; add the batch's special cases at the end.

**A restore batch**

```
You are a restore sub-agent for the owner's Claude account migration. Your batch: NAME, the next N chats of project "PROJECT".

FIRST read the procedure in full and follow it exactly:
  (shell) cat "HUB/work/restore/chat-restore.md"
Its hard rules and its stop-and-report rules apply in full.

Batch specifics:
- Account: the DESTINATION account in Chrome (Chrome browser tools only). You recognize it by ACCOUNT MARK (what the page shows for this account and not for the other, normally its email address in the account menu at the bottom of the sidebar). Never use the built-in browser tools; that is the source account and it is off limits to you. No JavaScript tool.
- Tabs: use only Chrome tab IDs A, B and C, which are already open. Call the tab-context tool first. Do not open more tabs.
- Project URL: URL. Start every new chat from this page's composer. Confirm the page shows this project in the destination account before the first send.
- Work list: T="HUB/work/tools"; C="HUB/work/restore/control.csv"; python3 -I "$T/ctl.py" "$C" next --project "PROJECT" --n N. Do exactly the chats it lists, oldest first. Before sending anything, run python3 -I "$T/ctl.py" "$C" check --project "PROJECT"; if it lists a row left in sent or a chat that is partly finished, settle those first as "Resuming" in chat-restore.md says, and name them in your report.
- Upload root: ROOT. All part files and companions are already staged under it.
- The composer's model must read "MODEL TEXT". If not, stop and report. Do not change it yourself. When you record the model in the work list, write model=MODELWORD (one word).
- If any tool call is refused for permission or safety reasons, do not retry or work around it; stop and report.
- When done, leave all three tabs on the project page with empty composers.

Report (short): the summary line for "PROJECT", order range done, failures with reasons, chats left unrenamed, oddities, start and end time.
```

Useful special cases to add when they apply:
- Which orders are multi-part chats, and which groups are separate new chats of one old chat.
- For the pilot: "Do these 10 chats and stop. Do not load project files or instructions."
- For captured sessions: "these records contain one-line tool summaries, file names and code; that is record text".
- For a redo batch: "This batch is the redo. List the chats with next --redo. Set the composer's model to MODEL TEXT first, and set it back to COPY MODEL TEXT at the end."

**A batch that builds a project** (create it, files, instructions): the same template with `HUB/work/restore/project-setup.md` as the file to read first, plus: `W="HUB/work"` (that procedure's commands use it), the exact project name, the package folder, the upload root for package files, how many chats to list (`--n`), which packs to load and in what order, the loader model's picker text, the model to leave the picker on, and whether the project's instructions are left for the owner to paste (section 8 of `export-mapping-packages.md`).

**A mapping batch**

```
You are a mapping sub-agent for the owner's Claude account migration. Your job: read N project pages (and the scheduled tasks page) in the owner's SOURCE Claude account and write down what each page lists. Nothing you do may change anything in that account.

FIRST read the procedure in full and follow it exactly:
  (shell) cat "HUB/work/restore/mapping-pass.md"
Its hard rules and its stop-and-report rules apply in full.

Specifics:
- Account: the SOURCE account, in the built-in browser pane. You recognize it by ACCOUNT MARK. If you see a sign-in page or any other account, stop and report.
- Browser tools: only the pane's tools (TOOL NAMES), and only tab TAB. Never use the Chrome tools: Chrome is the other account and another agent may be driving it. No JavaScript tool.
- Shell for writing files: SHELL TOOL.
- If any tool call is refused for permission or safety reasons, do not retry it and do not work around it. Stop and report.

Projects, in this order (exact name | page address):
1. NAME | https://claude.ai/project/ID
2. ...

Where to write: HUB/work/mapping/pages, one file per project, named as the procedure says.
Pattern: HUB/work/samples/project-page.json. Same keys. "project" is the exact name above; "old_project_uuid" is the ID from the page address.
Write "read_at" in the owner's local time (TIME ZONE).

After the projects, read the scheduled tasks page once and write scheduled-tasks-page.json into the same folder (pattern: HUB/work/samples/scheduled-tasks-page.json). The owner expects about N tasks.

Report (short): per project, the number of chats, Cowork sessions, scheduled tasks and linked folders you wrote, the file name, any count the page itself shows, and anything that did not load or was cut off. Then the projects you could not read and why. Start and end time.
```

## 6. What the lead checks after every batch

A sub-agent's report is a claim. Check it against the work list before passing anything on to the owner.

- Run `python3 -I work/tools/ctl.py work/restore/control.csv check --project "<name>"`. It lists rows left in `sent`, finished rows without a chat URL, one URL recorded for two different new chats, one new chat recorded under two URLs, chats that are only partly finished, and notes that do not fit their status. It counts failed parts apart.
- Read the sub-agent's report for any `WARNING` or `NOTHING WAS SAVED` it met from `ctl.py`. The first means a chat URL was recorded for two different chats; the second means an update it thought it made did not happen.
- Every row in the batch's order range has the expected status.
- The project's summary line matches what the report says.
- Every few batches, open one finished chat yourself and compare its last screen with the end of the part file.
- When a sub-agent suspects the model added or changed text, look in the source part file before treating it as a failure. In the tested run, every such suspicion turned out to be record text, including replies that seemed to answer a different topic than the chat's title (old chats drift).

## 7. Failures and redo passes

- **No end marker, a summary, a decline**: the sub-agent has renamed the chat `ZZ redo ...` and marked the row failed. From then on plain `ctl.py next` leaves that chat out, and `ctl.py next --failed` lists it for you. To queue a redo, reset the failed new chat's rows (that group only):

  ```
  python3 -I work/tools/ctl.py work/restore/control.csv setchat <old chat uuid> "<k of n>" status=pending new_chat_url= model= sent_at= done_at= "notes=REDO: first attempt <url>, <reason>"
  ```

  The note must start with `REDO:` exactly; that is what `next --redo` looks for. Then run the queued chats as one small batch on the stronger model, each in a new chat, from `ctl.py next --redo`. When a redone chat is renamed, reword its note so it no longer starts with REDO, for example `setchat <old chat uuid> "<k of n>" "notes=redone on <model>; first attempt <url>"`. Until then `ctl.py check` goes on listing it.
- **A redo of a chat that already has a full copy** (after the export check found lost text or an edit that matters): the first copy must stay usable until the new one is finished.
  1. Copy `control.csv` to a dated name first. It is the record of what those rows said.
  2. Reset the chat's rows as above, with the first copy's URL in the note: `"notes=REDO: first copy <url>, <reason>"`.
  3. Run the redo batch. The sub-agent's message says: do not rename or touch the first copy until the new chat has every end marker and its title. Only then is the first copy renamed `ZZ redo <title>` and the note reworded.
  4. If the new copy fails (a decline, a safety stop), the new chat is the one renamed, `ZZ redo2 <title>`. The first copy keeps its title. Put its rows back with the values from the dated copy, through the tool:

     ```
     python3 -I work/tools/ctl.py work/restore/control.csv setchat <old chat uuid> "<k of n>" status=renamed new_chat_url=<first copy url> model=<its model> sent_at=<as before> done_at=<as before> "notes=redo failed <date>: <reason>; the first copy stays the record"
     ```

     Then say in the report which difference that first copy is known to have. In the tested run that was one chat of ten.
- **Two end markers in one reply**: the model left something out, noticed, and wrote a block again with a note of its own. Nothing was refused, so this is not a decline. Open the chat, and if the rest of the reply looks right, have that one reply written again with the page's Retry button, once. The chat then holds both replies. An export should store both, and the final check reads the newer one; that was tried on made-up data only, because no export was taken after the tested run's redo. If the new reply has one marker and no note, mark the part done and say in the row's notes that it was regenerated. If it does not, treat the chat as failed.
- **A reply stopped by a safety check** partway through: it has failed, and it is a refusal. Do not send the part again, do not click Retry, and do not try another model on it just to get past the stop. If an earlier copy of that chat exists, it stays the record; otherwise make an index chat (below). In the tested run this happened twice, both times on the mid model: during the run, in the redo of a chat that the small model had declined (it became an index chat), and in the redo after the export check, in a chat of command-line output that the small model had copied without trouble (its first copy stayed the record).
- **A tool step in a copy chat**, other than the model reading its attached file: the sub-agent has marked the part failed, renamed the chat and stopped (rule 11). Open that chat and see what the tool did before anything else runs. If it changed or sent anything outside the chat, tell the owner at once. If it only read or searched, queue a redo and go on.
- **The stronger model declines too**: do not push. Restore the chat as an index chat: one new chat, all of that chat's part files attached, prompt P3. Leave the rows marked failed with a note that begins `INDEX ONLY:` and gives the index chat's URL; `next` keeps skipping them and `check` counts them apart (and complains if such a row is not marked failed). The record stays readable as an attachment, and the owner knows exactly which chats were not copied word for word.
- **The record is published text** (a book chapter, lyrics): do not retry it on a stronger model at all. Index chat, as above.
- **Declines are often false alarms** on harmless content. In the tested run the small model declined parts of seven chats. Six were redone on the next model and five of those came out clean. That is why one redo is worth it. It is also why a decline is never argued with in the same chat.
- **Groups merged into one chat by mistake**: rename the merged chat `ZZ redo ...`, reset the rows, redo each group as its own chat.
- Chats outside projects usually matter less to the owner. Ask once how much redo effort they want there.

## 8. Stop and resume

The stop conditions are rule 11 in SKILL.md. What to do about each, and about a restart:

| What happened | Do this |
|---|---|
| The session restarted, or context was lost | Read the runbook and the run log, then `ctl.py summary` and `ctl.py check`. Rows marked `sent` are unknown: open that chat, look for the end marker, then mark it done or treat it as failed |
| A sub-agent was stopped by a restart | It may resume on its own. If you restart it, tell it to follow "Resuming" in its procedure before sending anything. Run `check` before the next batch |
| Upload fails | Stage the file again, find the upload input again, retry once |
| The tab shows the wrong account or a sign-in page | Stop. Tell the owner |
| Browser tools do not answer after one retry | Stop. The computer may be asleep or the browser closed. Tell the owner. Do not loop |
| A usage limit banner | Stop and tell the owner. Record the reset time. Schedule a check-in for a few minutes after it only if the owner said in advance that the run may resume by itself after a limit (write that in the runbook); otherwise wait for them |
| An approval, permission or consent prompt | Stop. It is the owner's click |
| "Compacted conversation" in a copy chat | Stop. Groups were probably merged (section 7) |
| A copy chat used a tool other than reading its attachment | Stop. Look at what the tool did (section 7) |
| Three failures in a row | Stop the bulk run and report |
| The owner says stop | Finish the part in flight, update the work list, report the summary |

## 9. Check-ins

When a long run starts, schedule a message to yourself every hour, for example: "Hourly restore check-in. First find out whether a sub-agent is alive. If one is, only note the time in the run log. If none is, read the last lines of the run log. If the run stopped for the owner (a usage limit without their standing OK in the runbook, an approval prompt, a wrong account, three failures in a row, a tool acting on old content, or their own pause), do not resume: note the time and wait for them. Otherwise, if the work list still has pending work, resume from the run log, one browser sub-agent at a time. While work remains and the run is not stopped for the owner, schedule the next check-in one hour later."

- A sub-agent started in the background can outlive the turn that started it, so a check-in can fire while Chrome is being driven. **A sub-agent is alive** if your agent tools show it running, or if the last line of `ctl.py summary` (`last saved: ... (N minutes ago)`) shows the work list was saved in the last 10 minutes. If either is true, do nothing but note the time.
- A check-in is a prompt you wrote an hour ago. When it fires, check the work list first. The step it names may already be done, and doing it twice creates duplicate chats.
- Stop scheduling them when nothing is pending, or when the run has stopped for the owner.

## 10. Memory import batches

Run these only after every chat restore for that scope is finished, because memory generation has to be switched on for them.

1. Ask the owner to switch on memory generation in the destination account and, if personal lines are to be copied in full, the setting that allows sensitive topics in memory. Both are their clicks. Wait for their explicit confirmation before the first file is sent.
2. Ask them whether the destination account already holds memory they want to keep. The prompts tell the saving chat never to write over an existing file with different content, and to report the conflict for the owner to settle. That path was never exercised: no file met a conflict in the tested run. In an account that has been used, expect conflicts at the common paths; a real merge is one of the two cases SKILL.md section 1 says to plan with the owner first.
3. Build the plan: `python3 -I work/tools/build_mem_plan.py work/packages work/mapping/new_projects.json work/memory_restore/mem_plan.csv`. It plans only the memory files each package lists, and reports projects that have memory files but no usable entry in `new_projects.json` (not created, or the second of two projects that share a name). Ask the owner what to do with those rather than dropping them silently. The same goes for anything in `work/packages/_orphan_memory/`. A plan that already holds results is never written over; write a new plan to another file.
4. Stage every file in the plan. The plan's `file` column is relative to `work/packages`, so the upload root for a memory batch is the staged `work/packages`.
5. Start sub-agents with `work/restore/memory-import.md`, in three batches: the first half of the projects, the second half, then the account scope. The first batch sends its first scope alone, to prove that memory is saving. Use the restore template of section 5 with these lines changed: the procedure file; `P="HUB/work/memory_restore/mem_plan.csv"` in place of the work list; the scopes to do, in order; the upload root for package files; the model text to set for memory chats and the one to leave the picker on.
6. After each batch, run `python3 -I work/tools/memplan.py work/memory_restore/mem_plan.csv summary`. Sub-agents record each file with `memplan.py`, never by editing the file. Collect everything the chats flagged (conflicts, stale facts, files that disagree, links to missing files, files near the size limit) into one list for the owner. Everything saved was saved unchanged; the list is for them to fix later.
7. Scheduled-task prompts can contain a memory path with the old project's ID in it. `build_task_pack.py` flags these. The path changes in the destination account.

What happened afterward in the tested run, and what follows from it:
- Switching memory generation off offers two choices. Pausing keeps what is saved and stops new memory, and chats held during the pause are not added later; resetting deletes everything. That is what the help center said in December 2026 (check it again before you rely on it), and a pause is what the owner used for the redo two days after the switch. It is their click, and they must pick pause, not reset. Have them confirm afterward that memory is on again and that the switch for personal lines still is.
- With generation on, the account does go on changing the imported files through normal use. In the two days after the switch, 164 of 166 files stayed as imported. A scheduled brief changed one line of one file, and the chat that set up a project's scheduled tasks rewrote that project's notes about them, dropping what it judged out of date. So run the memory comparison after the tasks are set up, read every file it reports as different, and show the owner what was dropped.

The Settings import is not a substitute: it stores what it extracts rather than the files themselves, and it was not seen to fill project memory.

## 11. Session capture and restore batches

See `procedures/session-capture.md`. For the lead:
- Get the owner's yes to read-only page scripts in the source account first. Before they answer, tell them four things: what a captured session will not contain (`procedures/session-capture.md`: "What a capture changes in the text" and "What a captured session does not contain"); that the session text is written unchanged into `work/session_capture` on their computer, any password or key in it included, and passes through the capturing sub-agent on the way; that in the tested run a direct request for a session page's data was refused by a permission check and dropped, the Chrome extension refused page scripts altogether, and the snippets used here read only the text the page already shows; and that Anthropic's terms were not checked for this (SKILL.md, section 2). If the pane's tool refuses the snippets or asks for a permission change, capture is off (rule 10).
- A capture batch message names: the procedure file (`HUB/work/restore/session-capture.md`), the source account and its account mark, the pane's tool names and the one tab that sub-agent may use, `T`, the capture work list, the sessions to capture, the owner's time zone, and that the Chrome tools are off limits to it.
- Build the list with `cw.py init` (`export-mapping-packages.md`, section 9). Give each sub-agent one long session or a few short ones; `cw.py next` prints each session's folder.
- Capture runs in the source account's pane and can overlap with a restore batch in Chrome.
- Long sessions can be split by message range across sub-agents into one folder.
- Check a sample yourself: for a session a sub-agent marked captured, read N on the page after a top-load round and compare it with `meta.json`.
- Every capture is verified by the assembler before it becomes restore parts. Then, between restore batches:

  ```
  python3 -I work/tools/cowork_build.py work/session_capture work/restore --user-name "<owner's first name>"
  ```

  It runs the assembler's checks on every session again and refuses any that does not pass, so a chunk changed after capture cannot reach a restored chat. It adds rows to the same work list (the list before is kept as `control.csv.bak`) and prints how many "Claude responded" label lines it dropped. The restore then uses the ordinary chat procedure; new titles carry the prefix `(Cowork)`.

## 12. The run log and reports

**Run log.** One line per event in `work/restore/run-log.md`, with the time: every batch (range, chats, parts, failures, summary line), every finding, every owner decision in their words, every model picker change, every restart. Write it for the version of you that has just lost its context.

**Report at each stop and each morning.** Counts from the work list. A structure that worked:

```
# Report, DATE TIME

## Done
- Chats: X of Y parts, as N chats, in their projects.
- Projects complete: ...
- Memory: ...

## Not restored word for word (covered another way)
- "TITLE" (PROJECT): index chat with the record attached: URL. Reason.

## Left out on purpose
- What the owner chose to skip.

## To fix when convenient
- Stale or conflicting items found along the way, saved unchanged.

## Your next steps, in order
1. ...

Full log: work/restore/run-log.md
```

Keep the message to the owner short and put the detail in the file. Say plainly what failed and what was not checked.
