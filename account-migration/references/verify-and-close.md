# Verify and close

An end marker shows that a reply reached its last line. It does not show that everything before that line is there: in the tested run all five parts that had lost text carried their marker. And it says nothing about files, memory or scheduled tasks. The exact check is an export of the destination account compared with what was sent. Do it before the desktop app switch if you can, before anything is cleaned up, and long before the source account is closed. If the same check was run on the pilot's chats (`prepare-and-gate0.md`, "The pilot"), you already know what the copy model tends to change.

## Contents
1. Who runs this
2. The verification export
3. Acceptance questions for the projects that matter most
4. Cleanup
5. Winding down the source account

## 1. Who runs this

**Best: the lead, before the desktop switch.** Chats, files and memory are all finished before the switch, so nothing stands in the way except the wait for the export email. The lead still has its shell, can stage files and can redo a failed copy with the same procedures. Section 2 is written for this case.

**Otherwise: a chat in the destination account, after the switch.** That is where the tested run ended up, two days after its switch. The session that led the migration can then no longer reach the owner's computer, so the check runs from a new chat in the destination account, in the desktop app, that asks for the hub folder. The prompt for that chat is in `owner-prompts.md` (A8). Give it `After the switch.md` as well. Before the switch, leave the hub complete (work list, packages, `new_projects.json`, the scripts, and copies of this file and `owner-prompts.md` in `handoff/`). Two things went wrong with this route in the tested run. The checking chat was handed an older prompt and ran the scripts that were lying in the hub from the run, not the ones in this folder, so its report missed every small edit: make sure `work/tools` holds this folder's scripts before the switch. And a chat that only checks cannot redo a failed copy: see step 8.

## 2. The verification export

1. The owner requests a data export of the **destination** account. The same rules apply as for the first export: the link arrives by email, stops working a day after it is issued, may work only once, and opens only in a browser signed in to the account that asked. They download every zip in one sitting.
2. The zips go into `Export destination <date>/` in the hub. The downloads folder probably still holds the source account's zips under the same names, so take only the ones downloaded that day.
3. Unpack to a scratch folder:

   ```
   python3 -I work/tools/unpack_export.py "Export destination <date>" <scratch>/export_dest
   ```

4. Confirm whose export it is before comparing anything: find the account's email address in the export's user information. An export of the wrong account makes every check fail in a way that looks like data loss.
5. Chats:

   ```
   python3 -I work/tools/verify_restore.py <scratch>/export_dest/conversations/conversations.json work/restore --report work/verify-report.csv
   ```

   The script lines each part up with Claude's reply in the restored chat, line by line and then word by word, in both directions: words of the part that the reply lacks, and words of the reply that the part does not have. It compares every letter and digit, and the signs that carry meaning in numbers, code and tables: currency signs, `% / & @ !`, `< > = +` and the other math signs, a minus sign in front of a number, a point or comma inside a number, and symbols such as check marks, arrows and emoji. It does not compare what a model changes when it retypes text without changing what the text says: letter case, sentence punctuation, quote marks, dashes, the marks Markdown uses for layout (`* _ # ~ | ^`, backticks, backslashes), bullets and short list numbers, spacing and line breaks, and a short label on a code fence (`python`, `shell-session`). So a changed `<` or a dropped `$` shows, and a changed `~5` or `a | b` does not. Only one list number at the start of a line is layout, so a date such as `12. 5. 2026` is compared from its second number on. The script's help text has the full list; tell the owner about these limits if their chats hold much shell or code. Per part:

   | Result | Meaning | Do |
   |---|---|---|
   | `PASS` | End marker present, the record is in the reply word for word, and the reply added no word of its own | Nothing |
   | `EDITS` | Every line is there at least in part, but words or signs differ: changed, dropped or added by the copy model, fewer than 8 missing in a row. A sentence of the model's own in front of or behind its copy counts, and so does a reworded header line. The report lists each place as `[words of the part] -> [words of the reply]` | Read every place. Most are corrected typos, and some are only typography (an arrow typed as `->`, a web address put in angle brackets). But one changed word or sign can change a meaning. Show the owner the ones that do; they accept them or the chat is redone |
   | `GAPS` | The copy is nearly all there, but a whole line, a turn heading or a stretch of 8 or more words is missing. The report gives the first words of each missing stretch | Open the chat and look. Redo it unless the owner says the missing piece does not matter |
   | `FAIL` | No end marker, or less than 98 percent of the record found with 8 or more words missing | Redo |
   | `MISSING` | The chat is not in the destination export | Find out whether it was deleted or never made; redo |
   | `SOURCE MISSING` | The part file named in the work list is not in the restore folder, or it holds no text of the record | The folder was moved or is incomplete, or a part file was emptied. Point the script at the right folder before reading any other result |

   The exit code is 0 when every copied part is a `PASS`, 3 when nothing worse than `EDITS` was found, and 1 otherwise. Parts left in `sent` are listed apart and keep the exit code at 1 until each is settled in the work list, and so does a row whose status the script does not know. Parts that the work list marks failed, pending or skipped (index-only chats, for example) are reported in their own section and do not count against the result. Every word the reply holds and the part does not counts as added text, wherever it stands. Four things are compared but do not decide a result, because they are not part of the conversation or not part of this copy: header lines the reply left out (the lines above the record, down to its `---` line), the export's own placeholder line for a block it could not export, the words of an earlier reply in the same chat that holds nothing of this record (a first answer such as "I do not see the file", or the copy of another part that lost its end marker), and the part's attachments file when the reply copied it in front of the record word for word. What happened to them is in the report's `other` column, and such an earlier reply is always called out in the detail text: open the chat and read it. A copy split over two replies is one copy, and words added in either reply count. The detail text also says when a reply holds its end marker more than once, which is how a reply looks after the model wrote a block twice. The script also lists chats that hold copied parts without being recorded in the work list (`ZZ redo` chats belong there, and anything else is a leftover or a double send to show the owner before cleanup), and rows of the work list whose recorded chat is itself named `ZZ...`: fix those rows before any cleanup, because the work list is pointing at a copy that was set aside.

   Read counts, not percentages. In the first real run a part of 5,000 words with one changed word showed a coverage of 1.000, which is why the report now carries `words_missing` and `words_added` for every part. The two thresholds (`--min-coverage 0.98`, `--gap 8`) only separate `FAIL` and `GAPS` from `EDITS`; they do not hide anything. Do not raise a threshold to make a result look clean.
6. Project files and instructions:

   ```
   python3 -I work/tools/verify_docs.py work/packages <scratch>/export_dest/projects/projects --projects work/mapping/new_projects.json --report work/verify-docs.csv
   ```

   Every packaged file should come back `identical` or `same text`. `MOVED TO ROOT` marks a file that had to be uploaded through the project page and now sits at the top level: check that nothing still reads it by its old path. It is recognized only for a file directly under `claude/`; a file from a deeper folder that was uploaded flat is reported `MISSING`, and so is a top-level file whose path held a folder of its own (the tested export had neither). `original re-added` marks a PDF or Office file the owner added back; its note says whether the text matches. Anything `DIFFERENT` or `MISSING` is loaded again. A packaged project with no entry in `new_projects.json` is listed as `not planned` and named in a NOT PLANNED line: confirm with the owner that each of those was meant to stay behind. Each project's instructions are checked in the same run; this is the first exact check of them, because the browser could not always read lengths back during the run.
7. Memory:

   ```
   python3 -I work/tools/verify_memory.py work/packages <scratch>/export_dest/memories/memories work/mapping/new_projects.json --report work/verify-memory.csv
   ```

   Most files should come back `same text`: the destination account keeps the bracketed source stamps at the ends of lines as its own metadata. Personal lines appear only if the owner allowed them. For a file reported `DIFFERENT`, the number of differing lines tells a touched header line from real loss. Memory of a project without a destination is listed as NOT PLANNED, as above.

   When a script finds nothing to compare, it stops with NOTHING CHECKED or another plain error and a failing exit code (a wrong or empty packages folder, an empty work list, a restore folder without `control.csv`). A wrong folder for the destination's memory shows up as every file `MISSING`. A check that compared nothing has not passed.
8. Anything that fails is redone (chats on the stronger model, files through the loader, memory through a memory loader chat) and checked again with one more export. A chat redo copies every part of that new chat again, in a new chat; the old copy is renamed `ZZ redo ...` and kept until the next export shows which copy is better. Rename the old copy only after the new one has every end marker and its title. If the new copy fails instead (a decline, a safety stop), the new chat is the one set aside, the first copy keeps its title and stays the record, and its rows go back to what they were (`run-management.md`, section 7, has the commands). Before the switch the lead does this with the ordinary procedures. After the switch the lead can neither stage files nor drive the restore until the owner links its session to the computer and to the browser again. The tested run did exactly that two days after its switch, for ten chats of which nine came through, and the owner paused memory in the destination account first so that the old records would not feed it (`run-management.md`, section 10). For a handful of parts the owner's own hands work too: a new chat in the right project, the part file from `work/restore` attached, prompt P1 from `chat-restore.md` pasted, the chat renamed.
9. Scheduled tasks, once they have been recreated:

   ```
   python3 -I work/tools/verify_tasks.py <scratch>/export_source/claude_code_cloud/claude_code_cloud/routines.json <scratch>/export_dest/claude_code_cloud/claude_code_cloud/routines.json --report work/verify-tasks.csv
   ```

   The first file is the task list of the source export the setup pack was built from; unpack those zips again if the scratch copy is gone. Every task that was switched on in the source account comes back `same`, `DIFFERS`, `NOT COMPARED`, `OFF` or `MISSING`. `DIFFERS` is a list to read with both prompts side by side, not a verdict: a schedule that gained a time zone and a prompt that names the new project are meant. `NOT COMPARED` means an export withheld a prompt: compare that task by hand. `OFF` and `MISSING` need an answer from the owner, and so does a line that says POSSIBLE DOUBLES: two switched-on tasks of one name run the job twice. The script prints counts of differing prompt lines, never the lines, because a prompt can hold a key. In the tested run one task of fourteen, the only one that belonged to no project, had never been recreated, and nobody noticed for two days. That gap was found by hand; the script was written afterward and has only met made-up data.

Tell the owner the result in numbers: how many parts passed, which did not and why, which chats are index-only by design, and the same for files, memory and scheduled tasks.

**How far these checks have been proven.** They have been run once against a real destination export: the first migration's, two days after its switch. Files and instructions: 160 items, all matching. Memory: 166 files, 164 as imported and 2 changed by use of the new account since. Chats: 1,560 copied parts, about 3.9 million words and 180,000 signs. 1,499 parts held the record word for word with nothing added: 1,453 were identical in every line, and 46 more differed only in lines that are not conversation or in the label on a code fence. Five parts had lost 300 to 1,100 words each, fifty-one had single words or signs changed (one of them only in its title line), four had a line or a short stretch missing, and one row of the work list pointed at the wrong chat. Every part that had lost text carried its end marker. The chat check as first published did not serve well on that export: it reported the five losses, but it also flagged 35 parts for header lines, export placeholders, interface labels and time stamps, and it passed 39 parts whose words had been edited, because it looked for missing lines and rounded its score. The check in this folder was rewritten from that export. Four reviews with made-up cases followed on the same day. They showed that the rewrite still compared letters and digits only, so that a changed `<` or a dropped `$` passed, and that text added in front of the first turn could slip through the rules that were meant to forgive a sentence of the model's own. Signs were added to the comparison, and those rules were replaced by one: every word the reply adds counts. Run on the same export the check gives 1,499 `PASS`, 51 `EDITS`, 4 `GAPS`, 6 `FAIL`: the verdicts a reading of every word difference had given, and one more `EDITS`, a part in which a dropped slash was the only change. The signs had otherwise changed only in parts whose words had changed too. Ten chats were then copied again on the mid model. Nine came through with their end markers, one was stopped by a safety check and kept its first copy. The owner chose not to take a second export, so those nine copies were never compared word for word, and about fifty parts with single changed words were left as they were. The scheduled-task comparison was made by hand in that run. So: the checks have met one real export, from one account, copied almost entirely by one small model. Treat a clean result as strong evidence, and still open a few chats the owner knows well.

## 3. Acceptance questions for the projects that matter most

For the few projects the owner depends on daily, a file comparison is not enough. Test that the new project behaves like the old one.

1. Draft ten questions whose answers are in the project's files and memory, and ask the owner for five more that only they would think to ask. Include a few where an old chat holds a number that was later corrected.
2. Ask them in the old project first. Those answers are the answer key.
3. Ask them in a new chat in the new project. Every fact should match, and the corrected numbers should win over the stale ones.
4. Ask one question that needs the wording of an old chat, to confirm that restored chats are found by past-chat search. Search indexing lagged by up to an hour in the tested run.
5. Watch one real cycle of each scheduled task.

## 4. Cleanup

Only after the verification export checks out. All deleting is done by the owner.

- Search the destination account for chats starting with `ZZ`: failed copies kept as `ZZ redo ...`, loader chats, memory loader chats, and the throwaway test project.
- Keep until last: any `ZZ redo` chat that holds content not present elsewhere, and the memory loader chats. It was not verified whether deleting a chat that saved memory affects that memory. Delete those only after an export confirms the memory files stand on their own.
- Give the owner the list of things found along the way and saved unchanged: stale memory lines, files that disagree, links to missing files, a memory file close to its size limit.
- The model picker and the test task from Gate 0: the owner sets the picker back to their normal model (or asks you to, while you can still reach Chrome) and deletes or keeps the paused test task as they like.

**Where copies of the owner's history ended up.** Tell the owner about each one, so they can decide what to keep. They do the removing.

| Copy | Where | Keep until |
|---|---|---|
| The export zips | The hub's `Export ...` folders | The owner decides. They are the only complete record of the source account once it is closed |
| Unpacked exports | The scratch folder named in the runbook | The final check is done. They can be unpacked again from the zips |
| Part files and companions | `work/restore` in the hub. Recognized secret shapes are replaced in these | The final check is done and the owner has what they want from them |
| Packages (project files, instructions, memory) and captured sessions | `work/packages` and `work/session_capture` in the hub. Unchanged text: any password or key that was in a file, a memory line or a session is still there | The same. Treat these two folders like the raw export |
| Staged copies for the upload tool | The upload root named in the runbook, if your tools staged files. In the tested run that was the lead session's own storage in Anthropic's cloud, not the owner's computer: the owner cannot open or empty it, and how long it is kept was not checked | They go with that session. Tell the owner they exist |
| The verification export | The hub and its own scratch folder | The owner decides |

What sub-agents read during the run stays in their own transcripts, like any chat.

## 5. Winding down the source account

- The source account's scheduled tasks stay paused, not deleted, until each new task has run cleanly at least once. Agree with the owner how long to keep both accounts; the tested plan was about 30 days.
- During that period the source account is opened only for reference. New work happens in the destination account.
- Before closing: one last export of the source account, saved privately in the hub. It catches chats made there after the final export.
- The owner rotates every secret that was found in chat history. The raw exports contain them in full, so the hub folder stays private, or the owner deletes the raw exports once they no longer need them.
- Subscription and account closure are the owner's actions. If API keys or a developer organization belong to the old login, finish the transfer guide's key steps before that login is removed.
