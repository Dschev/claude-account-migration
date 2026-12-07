# From export to work list: intake, mapping and build

This file covers phases 1, 3 and 4: taking in an export, learning from the source account's pages what the export leaves out, and running the scripts that turn both into the work list, the part files and one package per project.

## Contents
1. Conventions for commands
2. Take in an export
3. Read the inventory with the owner
4. First export, final export
5. The mapping pass
6. Build the work list and the part files
7. Build the project packages
8. Checks before the pilot
9. The session list
10. What the scripts expect the export to look like

## 1. Conventions for commands

The examples use three shell variables. Set them at the start of every shell call, because each call may start fresh:

```
T="<Hub>/work/tools"        # a copy of this skill's whole scripts folder (the files load each other)
W="<Hub>/work"              # the work folder inside the hub
X="<scratch>/export_final"  # the unpacked export, outside the hub
```

Run every script with `python3 -I` (or `python -I`, or `py -I`, whichever starts Python 3.8 or later on the owner's computer). `-I` keeps Python from importing anything from the folder it is run in. Exports and old chats are data from outside; a stray file among them should never get to run.

Run `python3 -I "$T/selftest.py"` once before anything else. It runs every script on a small made-up export in a temporary folder and ends with `SELFTEST PASSED`. If it fails on the owner's computer, fix that before real data is touched.

Every script prints its usage with `-h`, and prints in UTF-8 whatever the computer's own settings are.

What happens when a script is run a second time:
- Nothing that records progress is ever written over: a work list with a row past `pending`, a memory plan with a result in it, a session list with a captured or skipped session. Build into another folder or file instead.
- `build_restore.py`, `build_project_packages.py`, `build_mem_plan.py` and `cw.py init` refuse to write over an earlier build in which nothing is recorded yet, unless you pass `--force`. With `--force`, `build_restore.py` moves the earlier files into a `_replaced_<time>` folder and `build_project_packages.py` renames the whole earlier folder, so nothing stale is left behind and nothing is deleted.
- `unpack_export.py` stops when the target already holds an unpacked export. `build_task_pack.py`, `build_folder_checklist.py` and `gate0_kit.py` do not write over their earlier output at all: give a new name.
- `inventory.py`, `compare_exports.py`, `build_map.py` and the four verify scripts write reports, and rewrite them each time. Do not hand-edit a report you may build again.

The lists (`control.csv`, `mem_plan.csv`, the session `worklist.csv`) are for the scripts. Change them only with `ctl.py`, `memplan.py` and `cw.py`, which check every update and keep the copy before it as `<name>.bak`. Do not open them in a spreadsheet program: saving from one changes the file so the scripts can no longer read it (they then stop and say so), and a chat title that starts with `=` would be read as a formula there.

## 2. Take in an export

1. The owner requests the export in the source account's settings and saves all of its zips into one dated folder in the hub (`Export <date> first/`), one folder per export. Help-center facts in December 2026: the download link arrives by email, stops working a day after it is issued, may work only once, and opens only in a browser signed in to the account that asked for it. So the owner downloads everything in one sitting, on the computer, in a browser where the **source** account is signed in. Once Chrome is on the destination account, that means another browser, another profile or a private window. The email can take a while to arrive; the tested export came as nine zips.
2. Count the zips. If a name carries a browser suffix such as ` (1)`, check what else is in the downloads folder: two exports made on the same day have identical file names.
3. Unpack into a scratch folder outside the hub (the unpacked export is large and does not need to sync anywhere):

   ```
   python3 -I "$T/unpack_export.py" "<Hub>/Export <date> first" "<scratch>/export_first"
   ```

   Each zip goes to a folder named after its category. The script checks everything before it writes anything, and stops if the folder holds two downloads of the same zip, if the target already holds an export, or if two zips of one category carry a file of the same name (a layout the tested export did not have; read those zips by hand). Use `--only conversations,projects,memories,claude_code_cloud` to skip the large categories the restore does not read.
4. Count what is there:

   ```
   python3 -I "$T/inventory.py" "<scratch>/export_first" --out "$W/inventory.md"
   ```

## 3. Read the inventory with the owner

The inventory is the first honest picture of the job. Go through it with the owner before any decision:

- **Chats, and the estimate of messages to send.** This drives time and usage.
- **Chats with no text.** Deleted chats can export with no text at all. They are left out automatically and listed in `skipped_empty.json` at build time.
- **Warnings about chats without links between their messages, or with a broken final branch.** The first means the export no longer says which message follows which; every stored message is then restored in stored order. The second means a message in the middle of a chat is missing from the export, so earlier turns may be lost. Either one in more than a handful of chats means the export format has changed: stop and compare a chat with the source account.
- **Files referenced by name only.** Uploads and files Claude made in chats are not in the export. If any matter, the owner downloads them from the source account while it is open.
- **Projects table.** A project shown with zero characters of instructions is checked on its page during the mapping pass. The last column counts PDF and Office files, which the export carries as text only; the owner re-adds the originals.
- **Projects that share a name.** The scripts tell projects apart by name, so only one of two same-named projects can be moved as it is. The clean fix is the owner's: rename one of them in the source account before the final export (their click, not yours), or decide that one stays behind. If neither happens, the second one's files and memory are not moved, and the scripts say so at each step rather than mix the two. Its chats are another matter: with no page file of its own they are restored outside projects, so put their IDs (from its page) in a `--skip` file if they are to stay behind. Never write two page files with one project name; `build_map.py` reports that as a problem, and the map it writes then holds both projects' chats under the one name.
- **Unnamed projects** get a placeholder name (`untitled <first 8 characters of the ID>`). They are usually deleted projects whose pages no longer open.
- **Memory.** Files per project, and any memory that belongs to a project the export no longer lists.
- **Scheduled tasks.** Every enabled task with its schedule.
- **What the export does not say**: which project a chat or a task belongs to, and anything about Cowork sessions, connectors, skills and linked folders.

Then ask for the decisions that belong here (`what-moves.md`, section 5, says which are asked when). Also ask what name the owner's turns should carry in the restored records (their first name, or leave it as "User").

## 4. First export, final export

A first export is for planning and for the mechanics tests. The restore is built from a **final** export, requested after the owner's cleanup and after their last work of the day in the source account.

Unpack the final export into its own scratch folder and compare:

```
python3 -I "$T/unpack_export.py" "<Hub>/Export <date> final" "$X"
python3 -I "$T/compare_exports.py" "<scratch>/export_first" "$X" "$W/mapping/export-diff.md"
```

Run `inventory.py` again on the final export, into `$W/inventory-final.md`. The mapping pass takes its project list from that one.

The report lists chats removed since the first export (not restored unless the owner says so), new and continued chats, project and file changes, task changes and memory changes. If the owner does want a removed chat back, build it from the first export into its own folder and mark the rows they do not want as `skipped`. The same script is used again near the end to pick up project files that scheduled tasks kept writing after the final export (`live-state-handoff.md`, section 9).

## 5. The mapping pass

The export does not say which project a chat belongs to, and guessing from content is wrong too often to use. In the tested run, content signals placed 37 chats in a project whose page listed 68. The source account's project pages do say: every item on a project page is a link that carries its ID.

1. Give the procedure in `procedures/mapping-pass.md` to one sub-agent at a time, about 8 projects per sub-agent. The project list with page addresses is in the inventory of the final export, under the heading "Project pages for the mapping pass". A prompt template is in `run-management.md`. The sub-agent works in the source account's browser pane and only clicks controls that expand a view.
2. It writes one JSON file per project into `work/mapping/pages/`, in the shape of `project-page.json` in `work/samples/` (copied from the skill's `assets/samples/`), plus one file for the scheduled tasks page in the shape of `scheduled-tasks-page.json`.
3. Merge and check:

   ```
   python3 -I "$T/build_map.py" "$W/mapping/pages" "$X/conversations/conversations.json" "$W/mapping/chat_to_project.json" --projects "$X/projects/projects"
   ```

   With `--projects`, each page file's project name and ID are also checked against the export, so a mistyped name is caught here and not as a project that no package matches. Projects in the export that have no page file are listed as notes.

   - **Notes** list chats that are on a page but not in the export. They were made after the export. A few are normal; many mean the export is stale and a fresh one is worth taking.
   - **Problems** must be resolved before the map is used: an ID that is not a chat ID (a truncated link), a chat listed under two projects, two page files for one project, a project name or ID that is not in the export, a page file that cannot be read or has no `chats` list. The map file is written even when there are problems, so the exit code and the printed list are what tell you.
   - Chats in the export that are on no project page become `(no project)`.
4. Compare each page with the export:
   - **Files.** A page can show more files than the export has documents. In the tested run the extra ones were PDF and Office originals. List their names for the owner.
   - **Instructions.** The page shows whether a project has instructions (an Add or an Edit button). If a page shows instructions and the export has none for that project, do not open the editor in the source account. Have the owner run the prompt "Originals of project files" (A2) from `owner-prompts.md` in a chat in that old project, which returns the instructions word for word and as a file. After the packages are built (section 7), put that text in the package's `instructions.txt`.
5. Write `work/mapping/for-owner.md`: per project, the linked folders to link again, the files to re-add, the Cowork sessions (count and titles), the scheduled tasks, and what the page showed for pinned items, default model and permission mode (the owner sets those again by hand if they care). Give the owner the counts before they decide about session capture.

Read every project in the export, including ones the owner thinks are empty. Empty projects can still hold chats and memory. Projects the export lists without a name are usually deleted ones: their pages will not open, and the procedure tells the sub-agent to note that and move on.

## 6. Build the work list and the part files

```
python3 -I "$T/build_restore.py" "$X/conversations/conversations.json" "$W/restore" \
    --map "$W/mapping/chat_to_project.json" \
    --priority "<most important project>,<next>,<next>" \
    --skip-projects "<the migration's own project>" \
    --user-name "<owner's first name>"
python3 -I "$T/ctl.py" "$W/restore/control.csv" summary
```

Project names are spelled exactly as in the page files, including any curly apostrophe. A name in `--priority`, `--skip-projects` or `--only-project` that matches no project stops the build and lists the names in the map, so a typo cannot quietly restore a project the owner is holding back. `--priority` and `--skip-projects` take a comma-separated list and may be repeated; a name that itself contains a comma goes in an option of its own (`--skip-projects "Taxes, 2025" --skip-projects "Archive"`). A project with no chats is not in the map and cannot be named.

What it does, and why:

- **One transcript per chat, from the final branch only.** Edited and retried turns that were abandoned are left out. Thinking text and tool detail are left out; a tool step becomes one line naming the tools.
- **Secret shapes are replaced** in every transcript and attachment file: the key and token shapes of common services, private key blocks, bearer and basic authorization headers, keys and passwords inside addresses, and values after words like "password", "token", "secret" and "api key" (in prose, in settings files and in JSON). It is a fixed list of shapes. It will miss others, for example a short password, a password that is an ordinary word, a card number or a recovery code, and now and then it hides a harmless word. The summary gives a count per project, and `manifest.json` a count per chat. Use those counts to tell the owner which chats held secrets, so they can rotate what matters. Do not quote a value anywhere. The raw export is not changed. The shapes the first migration ran with and the ones added afterward are marked apart in `build_restore.py`.
- **Parts of at most 36,000 characters**, each ending with a line `ENDMARK-<code>-<k>of<n>`. In the tested run a small model retyped parts of that size in one reply. The end marker is how a finished copy is recognized without reading it.
- **Chats over 150,000 characters become several new chats** titled `... (1 of N)`, so that no restored chat outgrows what one conversation can hold. In the tested run, a chat that was sent five of these groups by mistake was compacted by the page.
- **Attachment text** goes into a companion file `... attachments.md` when it is under 80,000 characters per chat. It is attached next to part 1 for reference and is not copied into the reply. Above that limit the text is not carried: the row gets a note, the summary counts those chats and their characters, and the owner should be told (pasted text counts as an attachment, so this can be something they wrote).
- **`control.csv`** has one row per part, in restore order: priority projects first, then other projects by name, then chats outside projects, each oldest first. That order keeps the destination sidebar close to the original order.
- **File names are plain ASCII** on purpose. The full title, in any language, is in `control.csv` and becomes the new chat's title.

Options you will use:

| Option | Use |
|---|---|
| `--skip file.json` | Leave out chats by ID: chats of this migration that sit outside its project (for example a chat where the owner pasted one of the prompts), or anything the owner names. A JSON list, or `{"label": [ids]}`, as in `work/samples/skip.json`. May repeat |
| `--skip-projects "A,B"` | Hold back whole projects: the migration's own project, and any the owner is not moving yet |
| `--only-project NAME` | Build one project, for a rehearsal |
| `--keep-empty` | Also restore chats with no text at all |
| `--part-max`, `--chat-max`, `--att-max` | Change the limits, if the mechanics tests showed different ones |
| `--force` | Build again over a work list in which nothing has been sent yet. The earlier files are moved into `_replaced_<time>` inside the folder. A work list that records progress is never written over, with or without `--force`: build into a new folder instead |

Read the summary the script prints (it is also saved as `build_summary.txt` next to the work list). Check the total against the inventory, and read the line that says what was left out and why. Read every line that starts with WARNING. If it warns that many turns have no text, or that chats have no links between their messages, the export format has probably changed: stop and compare one part file with the same chat in the source account.

Holding a project back and adding it later: build it into its own folder with `--only-project`, or rebuild everything into a new folder and carry the finished statuses across. Do not rebuild over the live work list.

## 7. Build the project packages

```
python3 -I "$T/build_project_packages.py" "$X/projects/projects" "$X/memories/memories" "$W/packages"
```

Each project gets a folder with everything the setup procedure needs:

| In the package | What it is for |
|---|---|
| `instructions.txt` | Pasted into the project's instructions box. Empty when the export has none |
| `root/` | Files at the top level of the project. Uploaded through the project page. A file whose path holds a folder other than `claude/` also lands here with its folders; an upload through the page would flatten it, so stop and plan those with the owner (the tested export had none) |
| `claude/` and `claude_pack_N.zip` | Files that tools wrote under `claude/`. A loader chat writes them back at their exact paths from the zip, which carries a manifest with sizes and SHA-256 hashes. Exact paths matter because scheduled-task prompts point at these files |
| `memory/*.restore.md` | The project's memory files, each wrapped with its target path. Used in phase 8 |
| `memory_legacy_summary.md` | An older one-page project summary, if the export has one. If the owner wants it kept, upload it as a project file; it is not a memory file |
| `package.json` | Every file with its real path (`path`), where its copy sits in the package (`disk`), size, hash and notes. `renamed` is true when the name on disk had to differ from the real name |

Read the printed table and `packages.csv`:

- **re-add**: files whose original was a PDF or Office file. The package holds their text as `<name>.txt`. Tell the owner which originals to add back. Every other file keeps its own name, whatever its ending.
- **large**: `claude/` files of 400 KB or more. A loader chat may refuse these, because it has to read a file in full before writing it. The setup procedure has the fallback.
- **Projects that share a name** get a warning, and the second one's folder carries its project ID. See section 3: only one of them can be recorded and checked.
- `--only "Name,Name"` builds some projects only; a name that matches no project stops the script before it writes anything. `--force` builds again where packages exist: the earlier folder is renamed to `packages.replaced-<time>` first, and anything edited by hand in it (an `instructions.txt` filled in from a project page) has to be copied across.
- `_account_memory/` holds the account-level memory files, and `_legacy_account_summary.md` if the export has an older account summary. Give that one to the owner as a file; it is not imported.
- `_orphan_memory/` holds memory files of projects that are no longer in the export. Ask the owner whether they should go anywhere.

Record each destination project as it is created (`newproj.py`, see `procedures/project-setup.md`). The memory plan, the task pack, the folder checklist and the final checks all read that record.

## 8. Checks before the pilot

- Open three part files of different kinds next to the same chats in the source account: a short chat, a long one with attachments, and one with other branches (the inventory gives only their number; they are the entries of `manifest.json` in the restore folder whose `msgs_stored` is larger than `msgs_branch`). Speaker order, wording and dates should match, and the branched one should be the version the owner thinks of as that chat.
- Search the part files for secret shapes and look at file names only:

  ```
  grep -rlE 'sk-ant-|sk-proj-|sk_live_|ghp_|github_pat_|AKIA|xox[baprs]-|BEGIN [A-Z ]*PRIVATE KEY' "$W/restore" --include='*.md'
  ```

  It should list nothing. Passwords inside addresses are left out of this search on purpose: the build replaces them, and what it leaves, such as `user:password@host` in an example, it has judged to be a placeholder. If a file is listed, do not print the matching line: tell the owner which file, and let them look. If the owner knows of one particular secret in their history, they check for it themselves; you do not ask for its value.
- Run the same kind of search over the packages, which are copied unchanged by design:

  ```
  grep -rlE 'sk-ant-|sk-proj-|sk_live_|ghp_|github_pat_|AKIA|xox[baprs]-|BEGIN [A-Z ]*PRIVATE KEY|://[^/ :@]+:[^/ @]+@' "$W/packages"
  ```

  A file listed here is not a fault of the build. It tells you which project files, instructions or memory files hold something shaped like a secret (or an example address, which this search cannot tell from a real one). Give the owner the file names and let them decide: replace the secret at its source first, leave the file out, or let it go across as it is. If a project's `instructions.txt` is listed, the owner pastes that project's instructions themselves, and the batch message for that project says so.
- Compare the chats per project in `build_summary.txt` with the counts on the project pages.
- Stage one project's files and run the rehearsal in the throwaway project (`prepare-and-gate0.md`, "The rehearsal").

## 9. The session list

If the owner wants Cowork sessions carried over, build their work list from the same page files:

```
python3 -I "$T/cw.py" "$W/session_capture/worklist.csv" init "$W/mapping/pages"
python3 -I "$T/cw.py" "$W/session_capture/worklist.csv" summary
```

A session that belongs to no project is on no project page. If the owner has some they care about, add each by hand (its ID is the `cse_...` part of the session's address):

```
python3 -I "$T/cw.py" "$W/session_capture/worklist.csv" add cse_... --project "(no project)" --title "<its title>"
```

That case was not part of the tested run.

Sessions that are the run thread of a scheduled task are marked `task-thread?`. They are usually not worth capturing: a recreated task reads files, connectors and memory, not its old thread. Read the task prompts to confirm that before telling the owner, then mark those rows `skipped`. Capture itself is in `procedures/session-capture.md`.

## 10. What the scripts expect the export to look like

Tested layout, December 2026, each zip unpacked into its own folder:

| Path | Shape |
|---|---|
| `conversations/conversations.json` | A list of chats: `uuid`, `name`, `created_at`, `updated_at`, `chat_messages`. Each message: `uuid`, `parent_message_uuid`, `sender` (`human` or not), `text`, `content` (items with `type`: `text` or `tool_use`), `created_at`, `files` (names only), `attachments` (`file_name`, `extracted_content`) |
| `projects/projects/<id>.json` | One project per file: `uuid`, `name`, `description`, `prompt_template` (the instructions), `docs` (`uuid`, `filename`, `content`, `created_at`) |
| `memories/memories/<id>.json` | `memory_files` (`path`, `content`, `updated_at`; project memory paths start with `/projects/<project id>/`), `project_memories` (older summaries by project ID), `conversations_memory` (older account summary) |
| `claude_code_cloud/claude_code_cloud/routines.json` | Scheduled tasks: `routine_id`, `name`, `prompt`, `prompt_withheld`, `enabled`, `schedule` (`cron` or `run_once_at`), `ended_at` |

The doubled folder names come from unpacking each zip into a folder of the same name.

The tested export had five more categories that the restore does not read: `frames` (the content of artifacts, by far the largest), `artifact_data`, `design_chats`, `personal_finance` and `light_metadata` (the account's user information and login history, which is where to confirm whose export it is).

If a script stops with UNEXPECTED EXPORT SHAPE, or warns that many turns have no text, do not patch around it. Read the export by hand, work out what changed, and fix the reader in `exportlib.py` or the script on purpose. A reader that guesses will drop chats without saying so.
