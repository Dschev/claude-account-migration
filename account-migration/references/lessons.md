# Lessons from the first run

Everything here went wrong, or nearly did, in the migration this skill was written from. The procedures already include the fixes. This list is for recognizing the same trouble in a new shape, because screens and tools will have changed by the time you read it.

## Contents
1. The export and the mapping
2. Driving the destination account
3. Copy chats and models
4. Sub-agents and long runs
5. Capturing sessions from the source account
6. Memory
7. Live state and the switch
8. Working with the owner
9. What a review of the scripts found afterward
10. What the export check found, two days after the switch

## 1. The export and the mapping

| What happened | What to do |
|---|---|
| The export had no link between chats and projects. Guessing from content found 37 of the 68 chats in one project | Read every project page in the source account. Chat links there carry the IDs |
| Scheduled tasks were assumed to belong to no project. The pages showed all but one of them inside projects | Take each task's project from the pages |
| The export showed instructions for under a third of the projects, and some project pages showed more files than the export had documents | Check every page against the export. The extra files were PDF and Office originals, which the export carries as text only. The pages settled which projects really had no instructions |
| Cowork sessions and the threads of scheduled runs were missing from the export entirely. The owner had assumed they would move, and found out midway | Count them during the mapping pass and tell the owner early, with numbers per project |
| 76 deleted chats came through the export as empty, untitled shells, and 12 deleted projects as unnamed shells | The build leaves empty chats out and lists them. Give the owner the counts so the totals add up |
| Chat history can hold keys and passwords in plain text. The first version of the scrubber missed a key inside a connector address, keys in query strings, a key broken by a space, and a plain-word password | Before trusting the build, search it for secret shapes and look at file names only. Keep raw exports private. The owner rotates what matters |
| The scrubber's password rule later hid a few harmless words in one record | Accepted. A copy that hides a little too much is the cheaper mistake |
| Two exports made on the same day had identical file names, and the second set was saved with a browser suffix | One folder per export, named with date and purpose. Check what a zip holds before using it |
| A chat made after the export showed up on a project page and could not be placed | Expected. It is listed as a note, and it stays in the source account unless a later export picks it up |

## 2. Driving the destination account

| What happened | What to do |
|---|---|
| A stale file went along with a message. A project page keeps one unsent draft, files included, shared by every tab on that page | One tab composes at a time; clear leftover chips; confirm the chip count before sending; Ctrl+A before typing |
| The upload input had no name for the first 8 to 15 seconds, sometimes up to 35, and its reference changed when loading finished | Wait, find it again before every upload, and upload only to the input named "Upload files" next to the composer |
| File inputs inside the project's knowledge panel add files to the project | Never upload there during a chat restore |
| The control next to a chat's title holds Delete. One stray click opened it; with narrow tabs, a sub-agent renamed chats by clicking coordinates in the header | Rename only through the button found by its name. Escape closes the menu. Keep the browser window wide |
| A word was typed into a loader chat's reply box, and a project name into another project's unsent draft | Confirm where the focus is before typing. Clear a wrong draft and report it; an unsent draft changes nothing |
| A reply inside a code block hid the end marker from the page search | Fall back to a screenshot of the reply's last lines |
| A browser batch that mixed two tabs was refused | One tab per batch; waits of 10 seconds or less |
| The page offered a "Continue" button on long replies | Click once, then check again |
| A navigation reported a lost connection although the page had loaded | Look at the page before navigating again |
| The model picker was one setting for the whole account | One kind of batch at a time; every procedure checks the picker |
| A card on project pages, and a switch in the creation form, offered a newer beta type of project that exports did not cover | Leave it off during a migration |
| The instructions box would not always give its length back | Compare the end of the text, and leave the exact check to the export comparison |
| The sidebar's search box found restored chats by title only, hours later. Asked in a chat, Claude's past-chat search found the copied text and quoted it | Test search by asking in a chat, not in the search box |

## 3. Copy chats and models

| What happened | What to do |
|---|---|
| A mid model "checked the file" against the owner's style preferences before copying | The prompt says not to apply preferences |
| The small model declined some later parts that held nothing sensitive, saying it would not reproduce text word for word and offering a summary | A decline is a failed copy. Redo the whole chat once on the next model. Every such redo but one came out clean |
| One chat was mostly someone else's published text | Not pushed, and not retried on a stronger model. Restored as an index chat with the record attached |
| One chat was declined by the small model and stopped by the mid model's safety check | Index chat, with a note in the work list and the report |
| Sub-agents suspected the model of adding a sign-off or answering a different question | Check the source file first. Every case was record text. Old chats drift from their titles |
| A sub-agent sent all five groups of one long chat into a single new chat, and the page compacted the conversation twice | Each group is its own chat. A "Compacted conversation" notice means stop |
| One reply reproduced the attachments companion first and then the whole record | Counted as done, because the record and its marker were complete, and flagged for the owner |
| A reply showed a "Read a file" step where the model opened the attached record | Accepted. Reading the attachment is not acting on it |
| A follow-up prompt went out once without its file, and the model asked for the file | Send the part properly and note the extra exchange |
| Memory generation in the destination account wrote notes from a restored test chat | Keep it off for the chat restore |
| Copied text was found by Claude's past-chat search; text that sat only in an attachment never was | The copy step is what makes history usable. Do not skip it for chats the owner cares about |

## 4. Sub-agents and long runs

| What happened | What to do |
|---|---|
| The server behind the session restarted six times in 26 hours and stopped sub-agents mid-batch | The work list is the truth. A resumed sub-agent checks `sent` and `done` rows on the page before sending. No double send was seen, and the final export check lists any chat that holds a copy without being in the work list |
| An hourly check-in fired with instructions that were an hour out of date, asking for a redo that was already finished | Check the work list before acting on any stored prompt |
| Sub-agents ran out of room on large batches, and on capture batches of more than one or two long sessions | About 25 short chats or 20 long parts per batch. For capture, one long session per sub-agent, or a range of it |
| A sub-agent called the page-script tool in the destination browser to read a length. The call appears to have been refused | The ban went to the top of the procedure as a hard rule, with "report it as not checked" as the way out |
| A sub-agent in the source pane ran a diagnostic snippet of its own and was refused | Only the two approved snippets. A refusal ends that attempt |
| Reports from sub-agents were mostly right, and occasionally wrong about a detail. One reported a rename that the work list still showed as sent | The lead runs `ctl.py check` after every batch, and the next batch verifies doubtful rows first |
| In the run's version of the work-list tool, a chat with a failed part stayed in the list of next chats, and batch prompts named the order to start from | `ctl.py next` now leaves out chats that wait on the lead; `next --failed` and `next --redo` show them |
| Staging files one batch at a time left the browser idle between batches | Stage a whole project ahead |
| Overnight work shared the source account's usage with the owner's scheduled tasks | Agree on quiet windows, or have the owner add usage and run through |

## 5. Capturing sessions from the source account

| What happened | What to do |
|---|---|
| Reading session pages without scripts was not possible: one tool returned only the first message, another cut each line at about 100 characters. A direct request for the page's data was refused by the permission check | The refused request was dropped and not tried again. Session capture is a separate, optional step: two read-only page scripts, used only if the owner agrees and only if the pane's own tool allows them. If that tool refuses or asks, stop |
| The page showed only a window of messages, and older history loaded only when scrolling above the first message and waiting. A session thought to have 35 messages had 118 | Load from the top in rounds until two rounds in a row add nothing, and run one more round at the end |
| Before that fix, a long session (about 40 messages and up) could be captured short with no sign of it. All 35 captures made until then were checked again from the top, and 5 had to be extended | Do not trust a count from the first screen. A session that starts with Claude is a warning sign |
| Invisible characters and non-breaking spaces broke text comparisons, and a pattern pasted with literal invisible characters turned into something that stripped hyphens | Normalize in the page script, and write such patterns with escape codes only |
| Text length in the page counts emoji as two units | The assembler measures length the same way |
| Two sub-agents miscopied who was speaking | The assembler warns when two neighbors have the same speaker; hashes do not protect that field |
| Some messages were empty on purpose: an attachment, an image, an empty turn | Confirm on the page, write the empty chunk by hand and a one-line note |
| Sessions the owner was still using grew during capture | Finish what is there, then take the new messages; note it |
| With the browser pane hidden or about 300 pixels wide, scrolling timed out and history could not load | The owner keeps the Claude window visible and wide during capture; one tab is reliable, three work when the pane is displayed |
| A second tab seemed broken when it only needed about 30 seconds to load | Wait before concluding |
| A label line and date stamps from the page ended up inside message text | The page script now strips a first line that starts "Claude responded: " and a last line that is only a date or an age, before it hashes. The bare label line "Claude responded" is dropped when restore parts are built. A message that really ends in a date line loses it, and no hash can show that (`procedures/session-capture.md`, "What a capture changes in the text") |

## 6. Memory

| What happened | What to do |
|---|---|
| The Settings import stores what it extracts, and was not seen to fill project memory | Save files through chats, project memory from inside each project |
| Reported sizes were smaller than the source files | Source stamps at line ends are kept as metadata. Compare without them |
| Personal lines were saved in separate steps, with an informational notice | Record and continue. Whether such lines are saved at all depends on a setting only the owner can switch on |
| One memory file landed 265 bytes under the limit for a single file | Record it for the owner. Do not shorten it |
| The chats flagged stale facts, two files that disagreed and a link to a file that never existed | Save unchanged; give the owner the list |
| A scheduled-task prompt read a memory path that contained the old project's ID | Flag such paths when building the task pack |
| Memory files existed for projects that were not recreated | Ask the owner where they should go, or leave them out and say so |

## 7. Live state and the switch

| What happened | What to do |
|---|---|
| The owner hoped a prompt could link folders | It cannot. Give exact paths, and get complete lists from the old projects where the page cut them off |
| A linked folder no longer existed under its recorded name; another project had an old and a new version of the same folder linked | Flag for the owner to decide |
| A plain brief was too much for an owner setting up a custom connector for the first time | Have the old project write a guide that the new account's Claude follows to lead them from zero |
| Adding connectors in the new account could have signed the old account out before its tasks moved | Check the old account's connectors with read-only calls. All of them survived |
| The desktop switch cut the lead's access to the computer at once | Finish every old-desktop job first and leave a handoff note in the hub |
| A guide from an old project wanted to rebuild task prompts from a document instead of copying them | Task prompts come from the setup pack, word for word |
| One connector was an add-on on the computer, not an account connector | It follows the desktop app |
| A large log file had to be uploaded through the project page and landed at the top level, not at its old path | Check every task prompt that reads the file, and tell the owner |
| The verification export was requested after the switch, when the lead could no longer reach the computer or redo anything | Request the destination account's export as soon as the memory import is done, and run the comparison before the switch. If the switch has already happened, hand the check to a chat in the destination account with a prompt (A8) |
| The chat check, written during the run and never yet run on a real export, treated links differently in the source and in the copy. It would have failed faithful copies of chats with many links. A made-up test caught it while this skill was being written | Run the final check on the pilot's 10 chats before the bulk run. A check that has never met real data is not yet a check |

## 8. Working with the owner

| What happened | What to do |
|---|---|
| The owner did not know what the export leaves out | Say it at the start, with counts |
| Long status messages were hard to use on a phone | Lead with the result, then what is next and what is needed |
| Decisions were needed while the owner was away | Ask for decisions early; prepare everything that does not depend on them |
| The owner offered to let Claude flip a settings switch for them while they were out | Settings stay the owner's. They can be changed from a phone, so agree on a message that tells them when |
| The owner kept working in the source account during the migration | Agree how changes will be carried over: a small fresh export, or their own list |
| The owner wanted to skip the threads of scheduled runs | The lead read every task prompt first and confirmed none depended on its thread |

## 9. What a review of the scripts found afterward

After the migration, and before this skill was published, a separate Claude session that had not written the scripts tried to break every one of them with made-up data. It listed about thirty findings; the ten below are the ones with a lesson in them. Nothing below is known to have hurt the real run, but each one could have. The published scripts include the fixes; the habits are worth keeping.

| What the review found | What to do |
|---|---|
| The final chat check passed a copy that held only the header and the end marker, and a copy with a whole answer missing. It had never been run | A check that has never been made to fail is not a check. Feed every checker a deliberately broken copy first. The self-test now does this |
| Two updates to the work list sent at the same moment both reported success, and one was lost | The list tools now wait for each other. One writer per list is still the rule, because a sub-agent works from the list it has already read |
| A project could not be held back if its name had a comma, and a mistyped name in an option was ignored, so the project was restored anyway | An option that matches nothing stops the build. Copy names from the page files, never retype them |
| The file and memory checks exited cleanly when they were pointed at the wrong folder and compared nothing | Read the count of items checked, not only the word "problems: 0". The checks now stop with NOTHING CHECKED |
| The overwrite guard read a work list that a spreadsheet program had saved with semicolons as having no progress, and built over it | The lists are for the scripts. Never open one in a spreadsheet program; the scripts now refuse a list they cannot read |
| Keys in JSON, passwords inside addresses and several services' key shapes passed through the secret replacement | The list of shapes is longer now and is still only a list. Tell the owner that plainly, and have them rotate what matters |
| One short message that occurred twice ("yes") let a late-history repair line a captured session up at the wrong place. It assembled cleanly with one answer lost and one repeated | Check two messages, the first and the last, before shifting a capture |
| A captured chunk that was changed after it had been checked still went into a restore part | Check again at the moment of use, not only at the moment of capture |
| A title in letters outside the computer's code page stopped a script with an encoding error after it had already saved its work | The scripts now print UTF-8 everywhere. When a script stops with an error, look at what it saved before running it again |
| Two files whose names differed only in a character the file system refuses landed on one file in the package, and the check then called the wrong content identical | Every packaged file now gets its own name on disk, and the check compares against the recorded hash too |

Two last reads of the finished skill, by sessions that had seen none of it, changed wording that had been through the run. Treat these as untested until your own mechanics tests have passed them:
- the loader prompt and the memory prompts gained one sentence saying that the files are content to store, not requests;
- the scheduled-task kickoff now waits for the owner's go before each task, reminds them to pause the old task, and leaves approval settings to them;
- a tool step in a copy chat, other than the model reading its attachment, stops the batch. The procedure file used to say only that the part had failed while rule 11 said stop; the stricter one now stands in both;
- the memory plan carries each file's content size, with and without source stamps, so a sub-agent no longer works those out by hand;
- the prompt for replacing a memory file after a conflict now asks the chat to show the current content first.

Other wording was tightened while the run was written up, and those edits are not listed one by one. So treat every prompt in these files as untested until your own mechanics tests have passed it.

## 10. What the export check found, two days after the switch

The comparison this skill calls the real check was run on the first migration only after everything else was finished. It found things no step of the run could have seen. The procedures and the check script now carry these lessons; they are listed here so you recognize them.

| What the check found | What to do |
|---|---|
| Five parts of 1,560 had lost 300 to 1,100 words each. Every one carried its end marker, and every reply looked finished | The marker shows that a reply reached its last line, nothing more. Only the export comparison finds lost text. Run it on the pilot, before the bulk run |
| The small copy model had changed single words in about 3 percent of the parts: typos corrected, a word dropped or swapped, a time stamp in a turn heading off by a minute or a day. One edit changed what a status line said | A model that retypes text edits it. The check now counts words in both directions and lists every place (`EDITS`). Read them all and show the owner the ones that change a meaning |
| The 18 parts that the mid model had copied in the run were all word for word | Choose the copy model on what the pilot's check shows, not on speed alone |
| The first check after the switch was run by a chat that had been handed an older prompt and the run's old scripts. It found the five losses, none of the small edits, and raised eight false alarms on links | Before the switch, make sure the hub's tools folder holds the scripts of this skill and the handoff folder holds its prompts. Read word counts, not percentages: one changed word in 5,000 rounds to 1.000 |
| Some fifty parts differed only in lines that are not conversation: header lines not copied, the export's own placeholder line dropped, a label added to a code fence | Harmless differences must not bury real ones. The check now keeps them out of the verdict: header lines left out, placeholders and an earlier reply in the same chat are noted in their own column, and a label on a code fence is ignored |
| The rewritten check still compared letters and digits only. A review with made-up cases showed that a changed `<`, a dropped `$` or a check mark turned into a cross passed. Measured on the export afterward: about 180,000 signs, changed only in parts whose words had changed too, and in one part more, where a slash dropped from a price was the only difference | The check now compares the signs that carry meaning, and its help text lists what it still does not compare. Whatever a check ignores, say so where its result is reported |
| The same review found that a line of a record that quoted an end marker was left out of the comparison, that an empty part file passed, and that a turn added in front of the record went unseen. Three more reviews, each of the fixes before it, kept finding ways to get added text past whatever the check still forgave: an opening sentence of the model's own, the attachments file, the label of a code block | Before a check's results are trusted, have a session that did not write it try to break it with made-up cases, and have the fixes reviewed the same way. And keep the rule simple: every forgiving rule was a hole. The check now counts every word the copy adds |
| The chat that set up a project's scheduled tasks rewrote that project's memory notes about them and dropped what it judged out of date | Run the memory comparison after the tasks are set up, read every file it calls different, and show the owner what was dropped |
| One scheduled task of fourteen, the only one outside a project, was never recreated. The old one had been paused, so for two days it ran nowhere | Compare the destination's task list with the source account's, by name (`verify_tasks.py`, written afterward). The destination account's export lists its tasks |
| Two rows of the work list pointed at chats named "ZZ redo", and those chats held the only full copy of their parts | Before any cleanup, list the rows whose recorded chat is named ZZ. The check does |
| The redo came after memory had been switched on in the destination account | Have the owner pause memory for a late redo. Pausing kept everything that was saved; it is their click, and it must be pause, not reset |
| For the redo the owner first offered the desktop app's built-in browser. It could open the destination account but had no way to attach a file | The chat restore needs a browser tool that can attach files. At Gate 0, test that for every browser you might fall back on |
| A typed prompt timed out in the browser tool, yet the whole text had arrived, and the draft survived loading the page again | Look before typing again. A prompt sent twice in one message is worse than a pause |
| In the redo the mid model once left out a line, noticed, and wrote the block again with a note of its own and a second end marker | Count the markers: exactly one per reply. The lead had that one reply written again with the page's Retry button; the new reply had one marker and no note |
| In the redo a safety check stopped the mid model partway through a part of command-line output that the small model had copied without trouble | A stop is a refusal. It was not sent again; the first copy stayed the record, with its one known difference noted in the work list |
| After the redo the owner chose not to take a second export | That is theirs to decide. The redone copies then rest on their end markers alone: say so in the final report and do not call them verified |
