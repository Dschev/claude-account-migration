# Prepare, and prove the mechanics (Gate 0)

Nothing real is loaded into the destination account until the mechanics below have been tried on a throwaway project. The whole method rests on screen behavior and tool behavior that change between releases. An hour here saves a night of failed batches.

## Contents
1. The hub folder
2. Where the plan lives
3. Know your tools
4. Owner checklists
5. Gate 0 tests
6. The rehearsal
7. The pilot
8. After the tests

## 1. The hub folder

One folder on the owner's computer, connected to the lead session. The raw export in it contains the owner's whole history and usually some secrets, so:
- keep it out of shared company storage;
- put it on storage that does not sync if you can. If it sits in a folder that syncs to a cloud drive, tell the owner that the export goes wherever that folder syncs.

```
<Hub>/
  START HERE.md                 what this folder is and how to resume (template in assets/templates/)
  Export <date> first/          the first export's zips. Never touched again
  Export <date> final/          the export the restore is built from
  Export destination <date>/    the verification export (before the desktop switch if it arrives in time)
  work/
    tools/                      the files from this skill's scripts folder
    samples/                    the files from this skill's assets/samples folder
    inventory.md                what the export holds (inventory.py)
    mapping/
      pages/                    one JSON file per project page, and the scheduled tasks page
      chat_to_project.json      which chat goes to which project (build_map.py)
      new_projects.json         the projects created in the destination account (newproj.py)
    restore/                    part files per project, control.csv, run-log.md, the procedure files
    packages/                   one folder per project: instructions, files, loader packs, memory files
    session_capture/            worklist.csv and one folder per captured Cowork session
    memory_restore/             mem_plan.csv
    gate0/                      made-up files for the mechanics tests (gate0_kit.py)
  handoff/                      folder checklist, scheduled-task setup pack, transfer guides
```

Keep the hub's own path short. Part file names carry the date, the title and a code, and Windows limits a full path to about 260 characters.

**First shell call.** Find out what you are working with before anything else:

```
pwd; ls ~; python3 -V || python -V || py -V
```

- The commands in these files are written for a bash-type shell. In the tested run the shell on the owner's Windows computer was bash, every call started fresh, and the hub appeared under `$HOME/mnt/<hub folder name>`.
- Write the hub's path in both forms (as the shell sees it, and as the owner sees it in their file manager) at the top of the runbook.
- If none of `python3`, `python` or `py` starts Python 3.8 or later, stop. Installing Python is the owner's action.

**Copy three things into the hub.** Either you write them there with a file tool of your session (test G0 finds out whether you have one), or the owner does it: they download the skill file, unzip it, and copy the three folders named below into place. The second way needs no tool at all.
1. the files in the skill's `scripts/` folder, into `work/tools/`;
2. the files in `references/procedures/`, into `work/restore/`. Sub-agents read their procedure from disk, and you will add lessons to those copies during the run. That is expected: the copies are the living version for this migration;
3. the files in `assets/samples/`, into `work/samples/`. Sub-agents use them as patterns.

Then run `python3 -I work/tools/selftest.py`. It runs every script on a made-up export in a temporary folder and must end with `SELFTEST PASSED` before real data is touched. It is also the proof that the copies arrived intact.

Unpack exports with `unpack_export.py` into a scratch folder outside the hub (the shell's home worked). Unpacked exports are large and do not need to sync anywhere. Write the scratch path in the runbook: it holds a full copy of the history and has to be accounted for at the end.

## 2. Where the plan lives

Create a project in the **source** account for the migration itself and keep three documents in it: an inventory of the first export, the plan (what moves, order, decisions, risks), and the runbook (the exact steps, rules and prompts for this owner's accounts). `assets/templates/runbook-skeleton.md` is a starting point. Write the runbook so that a new chat with no memory of the planning can run it: sessions die, context fills, and the run will be resumed more than once.

This project and its chats are the migration's own. Hold them back at the build (`--skip-projects`), so the migration does not try to restore itself.

Phases 0 to 2 can run in the chat where the owner first asked. Once the final export is in the hub, the owner starts the run in a new chat in that project, from the desktop app, with the start prompt in `owner-prompts.md` (A0).

Keep `work/restore/run-log.md` as you go: one line per batch, finding and decision, with the time. After a restart, the log and the work list together tell you where you are. Put `START HERE.md` in the hub (template in `assets/templates/`).

## 3. Know your tools

This is test G0, and it comes before every other test. Tool names differ between kinds of session and change over time. Write your own into the runbook next to the tested ones:

| Need | In the tested run | Check |
|---|---|---|
| A shell on the owner's computer | `mcp__remote-devices__device_bash`: bash, each call starts fresh | The first shell call above |
| Writing files from the session into the hub | `mcp__remote-devices__device_commit_files` | Write one small file into `work/`, then read it back with the shell |
| Getting files to the browser's upload tool | `mcp__remote-devices__device_stage_files`: at most 50 paths per call, given as the shell sees them (`~/mnt/<hub>/work/restore/...`). Copies appeared under `/mnt/user-data/uploads/<hub folder name>/...` with their sub-folders kept, and stayed there across restarts | Stage one small file, then upload it to a chat composer in the throwaway project. Write down the upload root |
| The source account's browser | The desktop app's built-in pane: `mcp__remote-devices__Claude_Browser__*` (navigate, find, computer, read_page, get_page_text, javascript_tool, browser_batch, and its tab tools) | G1 |
| The destination account's browser | Claude in Chrome: `mcp__claude-in-chrome__*` (tabs_context_mcp, tabs_create_mcp, navigate, find, computer, read_page, get_page_text, file_upload, form_input, browser_batch) | G1 |
| Sub-agents | A tool that starts a helper in the background, with a choice of model | G13 |
| Check-ins | A tool that delivers a message back into this session later | Schedule one for two minutes ahead and see it arrive |
| Seeing and pausing the source account's scheduled tasks | Scheduling tools of the session that list and update the account's own tasks | List only, and compare the count with the scheduled tasks page. Do not change a task as a test. If there is no such tool, the owner pauses tasks on the Scheduled page when the time comes |
| Loading tools that are not loaded yet | A tool search | |

If your session runs inside the desktop app itself, expect the pane's tools without the `remote-devices` prefix and no staging step: the upload tool may read the computer's files directly, and then the upload roots are simply the paths of `work/restore` and `work/packages`. That layout was not tested.

If a need has no tool in your session, stop and rethink with the owner before going further. The lead can do sub-agent work itself, more slowly (that was not tested). It cannot do without the shell, the two browsers and a way to upload.

## 4. Owner checklists

Lead the owner through these one at a time. All of them are theirs to do.

**Before Gate 0**
- The destination account exists, on the paid plan they intend to use. Loader chats, memory and scheduled tasks needed a paid plan in the tested run.
- Chat search is switched on there (named "Search and reference chats" then).
- No connectors are attached there yet. If a copy chat misbehaves, it then has nothing to reach.
- Chrome is signed in to the destination account on claude.ai, with the Claude extension. The desktop app and its built-in browser pane are signed in to the source account. In the tested run the extension itself was signed in with the source account, which is what let it answer to the lead's session, and the claude.ai site in the same Chrome profile was then signed in to the destination account. If the extension does not answer to your session, that sign-in is the first thing to have the owner look at.
- The two accounts can be told apart on a page. Ask the owner what the account menu at the bottom of the sidebar shows for each, normally the email address. If both show the same name and nothing else, they give one account a different display name for the length of the migration. Write the two marks in the runbook; every batch message quotes one.
- They have chosen the permission mode of the lead's session knowingly. In the tested run it was the mode the app called Auto, and a full project load raised no approval prompt. In a stricter mode every batch may stop for approvals, which only they can give. Do not ask for a wider mode; tell them what each choice means for an unattended night and let them pick.
- The computer is set never to sleep. Chrome and the desktop app stay open. The Claude window stays visible and wide: a narrow or covered browser pane made page reads time out.
- They know which browser still has the **source** account signed in on claude.ai, for downloading its exports. An export link opens only where the account that asked for it is signed in, and it may work only once. From now on Chrome is the destination account, so they open the source account's export emails in another browser, another Chrome profile or a private window, never in that Chrome.

**During Gate 0**
- Memory generation in the destination account is switched **on** only for tests G8 and G15 (named "Generate memory from chats" then), and switched off again afterward.
- If those tests left memory behind, the owner clears it, so the real files later land in an empty store. Do not delete memory yourself.

**Before the pilot**
- Tidy-up in the source account is finished: projects they do not want are archived or left alone. Nothing needs deleting.
- The final export was requested after their last work of the day in the source account, and every zip is saved into `Export <date> final/`. Count the zips.
- Memory generation in the destination account is **off** for the chat restore.
- They know the destination account's model picker will sit on the copy model for the whole run, so their own chats there would use it.
- They leave Claude's browser tabs alone during batches.
- They note the usage meters on both accounts, so the pilot's cost can be measured.
- If scheduled tasks in the source account must keep running during the migration, agree on quiet windows around them. The lead's session and those tasks share one account's usage.

**Where things were, December 2026.** You cannot open these pages, so use this only to point the owner in the right direction, and ask them to read you what they see when it differs:

| What | Where it was |
|---|---|
| Request a data export | Settings, then Privacy, then "Export data" |
| Usage meters | Settings, then Usage |
| Chat search switch | Settings: "Search and reference chats" |
| Memory switches | Settings: "Generate memory from chats". A second switch, for sensitive topics in memory, appeared once the first was on |
| Upload a skill | Customize, then Skills |

## 5. Gate 0 tests

Run these in the destination account on a project named `ZZ Migration Test (safe to delete)`, with the owner present at the start. Record each result with the date in the runbook under "Verified facts". The "then" column is what the tested run found.

Make the test files first. They are made-up text, so no real chat is needed yet:

```
python3 -I work/tools/gate0_kit.py work/gate0
```

It writes a record to copy (G9), a three-part record (G10), a loader pack with a file of about 520 KB (G5), a memory file (G8), and a `README.md` with the exact prompt for each test. The copy prompts P1 and P2 and the LOADER prompt are also in `procedures/chat-restore.md` and `procedures/project-setup.md`.

| # | Test | Pass means | Then | If it fails |
|---|---|---|---|---|
| G0 | Know your tools (section 3): write one file into the hub and read it back; stage one file and upload it; schedule a check-in two minutes ahead; list the source account's scheduled tasks | The file is there; the file chip appears in a composer; the check-in arrives; the list matches the page | See section 3 | Stop and rethink the layout with the owner |
| G1 | From the lead session, read `claude.ai/projects` in Chrome and in the built-in pane | Chrome shows the destination account, the pane shows the source account, and you have written down the mark that tells them apart | One Chrome profile was enough | Have the owner check which account the extension is signed in with; a second Chrome profile for one account; or stop and rethink with the owner |
| G2 | Create the throwaway project in Chrome | It has Instructions, Context and Scheduled panels (and Memory, when memory is on) | Passed. The creation form had a switch for a newer beta type of project and the page showed a card offering it; both were left alone, because beta projects were not covered by exports | Decide the project type with the owner before loading anything |
| G3 | Set instructions through the browser and read them back | Same text | Passed; the character count could not always be read back, so the end of the text was compared | Owner pastes instructions |
| G4 | Add a text file through the Context panel | File count goes up by one | Passed. 3.8 MB per upload call | Smaller files, or the owner drags them in |
| G5 | Loader chat: attach `gate0_pack.zip`; it writes both files at their exact paths | The reply's table shows both written with matching hashes | Passed for 574 KB. In the run itself two loader chats refused a 460 KB file, saying the tool only writes a file it has read in one go | Upload that file through the project page. It then sits at the top level and not at its old path, so check every task prompt that reads it |
| G6 | Create a scheduled task from a chat inside the project, with the prompt in the kit's README, to run once a few minutes ahead | It appears under the project, runs on time and reads the project file. The owner then pauses it | Passed | Create tasks on the Scheduled page and name the project in the prompt |
| G7 | Optional this early, because it attaches a connector before the restore. Custom connector with a secret, if the owner has one: owner adds it; call its harmless test tool | Works in a chat and in a scheduled run | Not run at Gate 0; done during the live-state phase | See `live-state-handoff.md` |
| G8 | Memory: with memory on for the test, attach `gate0_memory.restore.md` with the memory prompt in the kit's README | The reply lists the path with the right size, and a second chat can read the file back | Passed (1,638 bytes) | Keep a word-for-word copy as a project file |
| G9 | Copy test: attach `g9_record.md` to a new chat with prompt P1, on each model you might use | The reply ends with the end marker line, and its first line, last line and three lines you pick from the middle match the file. No tool step other than the model reading the attached file, although the record contains old requests | Small model about 2 minutes for 33,000 characters, mid model 2.5 minutes; the large model took 3.5 minutes for 16,000. The small model was used for copies | Smaller parts, another model |
| G10 | Three parts into one chat: `g10_part1.md` with P1, then parts 2 and 3 with P2 | Each reply ends on its own marker | Passed, about 40 seconds per 11,000 characters | One part per chat |
| G11 | Rename the chat from its header | Tab title changes | Passed, through the header button whose name ends in "rename session" | Leave titles and keep a title map |
| G12 | An hour or more later, in a new chat: ask Claude to search past chats for a phrase that exists only in the copied text (the kit's README names one) | Found | Copied text was found. Text that sat only in an attachment was never found. Chats under 30 minutes old were not indexed yet, and indexing was uneven in the first hour | Keep transcripts in an archive project as well |
| G13 | Start a sub-agent; have it run `ctl.py -h` through the shell and read a Chrome tab | It can do both, and sees the same tabs | Passed; each tool call cost the sub-agent real overhead, so batches were kept to about 25 chats | The lead drives the browser itself (not tested beyond the first parts of the pilot) |
| G14 | In the source pane, open one project page, click "Show more" until it is gone, read the page | Every chat link's ID is in the export | Passed | Without this the chats cannot be placed in projects; stop and rethink |
| G15 | With memory still on for the test, copy one record and ask the owner to look at the project's memory a few minutes later | Shows whether restored chats feed memory | They did, which is why memory generation is off during the bulk restore | |

Record the exact text the model picker shows for each model you will use (in the tested run the copy model read "Haiku 5.5 Medium"). Procedures compare against that text.

G9 is a smoke test, not a measure of accuracy. Five matching lines cannot show a changed word or a dropped passage in the middle of a reply, and that is what the tested run's export check later found in the small model's copies. The model is chosen on the pilot's export check (section 7), not here.

Also test, for every browser you might fall back on, that its tool can attach a file to a message. In the tested run the desktop app's built-in browser could open the destination account but had no way to attach a file, so it could not be used for a redo.

Two things to note without testing them:
- The Chrome extension refused page scripts on claude.ai. Do not ask the owner to loosen that. The method does not need them in the destination account.
- Claude's own Settings and Customize pages were closed to browser tools. Anything there is the owner's click.

## 6. The rehearsal

Before the pilot, run one real chat end to end in the throwaway project. It catches path and staging problems while they are cheap.

Build it apart from the real work list, so that no real row is ever marked finished for a chat that sits in the throwaway project:

```
python3 -I work/tools/build_restore.py <scratch>/export_final/conversations/conversations.json work/rehearsal \
    --map work/mapping/chat_to_project.json --only-project "<first project>" --user-name "<owner's first name>"
python3 -I work/tools/ctl.py work/rehearsal/control.csv next --n 1
```

Stage that part file, then follow `procedures/chat-restore.md` yourself against `work/rehearsal/control.csv`: attach, copy, check the marker, rename, record.

## 7. The pilot

The pilot is the first real project and its first 10 chats, with the owner watching. If the first project has fewer than 10 chats, take the rest from the next one.

1. Show the owner the plan for those 10 chats (`ctl.py next --project "<first project>" --n 10`) and wait for their go.
2. Ask them to read both usage meters.
3. Set the model picker in Chrome to the copy model yourself and note it in the run log. It must be set back at the end: in the tested run the picker was one setting for the whole account and it stuck across new chats.
4. Create the project (`procedures/project-setup.md`, section 1). In the tested run the lead did this first one itself and sent the first two parts before handing the rest to a sub-agent.
5. Run the batch (`run-management.md`). Time it.
6. Ask them to read both meters again. Give them the cost of 10 chats and the projected cost of the full work list, so they can decide about extra usage before an overnight run.
7. Open two finished chats yourself and compare the last screen with the source part file.

**The pilot passes when** all 10 chats are renamed, `ctl.py check` prints OK, every failure has an explanation, and the owner accepts the projection. The tested pilot: 10 chats, 37 parts, 1.1 million characters, 31 minutes, no failures. With three tabs busy that came to about one full-size part per minute of clock time; a single reply took two to three minutes.

**A first real check, before the bulk run.** The end marker proves a reply reached its end, not that the middle is right. This check is also how the copy model is chosen: it shows how often that model drops or changes words on this owner's own material. Do it now, while a redo costs 10 chats:

1. The owner requests a data export of the destination account and saves the zips into their own folder in the hub. The export email can take a while.
2. Unpack it and run `verify_restore.py` against `work/restore` (`verify-and-close.md` has the commands and explains PASS, EDITS, GAPS and FAIL). Expect most parts of the 10 pilot chats to pass. Every other row is still pending and is listed apart; that is normal here.
3. If a pilot part comes back GAPS or FAIL, open that chat and look at the place the report names before blaming either the copy or the script. Read every EDITS line: they show what the copy model changes as a habit (corrected typos, a swapped word, a time stamp). If the pilot's parts are not nearly all PASS, copy the same 10 chats again on the next model up (`run-management.md`, section 7, "A redo of a chat that already has a full copy"), have the owner take one more export, run the check on it, and let them choose between speed and exact copies with both results in front of them (`run-management.md`, section 2).

This was not done in the tested run, and it is the step that run most needed: the small model it used for all but a few chats turned out to lose text in 5 parts and to change words in about 50, which nobody knew until two days after the switch. If the owner would rather not wait for an export, say plainly what is being skipped and go on.

A few hours later, run the search check (G12) against one pilot chat, from inside a chat. In the tested run the sidebar's search box found restored chats by title only, even three hours on, while Claude's own past-chat search, asked in a chat in the project, found the copied text and quoted the right sentences.

Update the estimates in the runbook from the pilot's real numbers. A rule of thumb from the tested run for sizing a smaller job: parts came to about 1.4 times the number of chats, and about 64 parts went out per hour of sending.

## 8. After the tests

- The throwaway project and its chats stay until the end; the owner deletes them during cleanup.
- If tests left memory files in the destination account, list them for the owner before the memory import. Do not delete memory. If the owner wants test memory gone, they clear it.
- The owner pauses the test task from G6.
