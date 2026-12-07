# Moving a whole Claude account to a new one

This isn't the best or cleanest way to move a Claude account, and it's probably not the most efficient. But it's the way that worked for me.

I needed to move from a Claude account on my personal email to a new one on my work email. Claude doesn't let you change an account's email address or move chats from one account to another (as of December 2026), so I had Claude do the move itself. It copied every chat I'd ever had into the new account as a real chat, inside the right project (two came across as an attached record instead of a retyped copy). It recreated my projects with their files and instructions, saved my memory, and brought over the Cowork sessions I wanted. Then it walked me through the parts only I could redo: scheduled tasks, connectors, linked folders and skills.

If you want a truly comprehensive transfer, not just the highlights, this will get you 99% of the way there. Fair warning: it took about three days, a lot of usage, and a computer left on the whole time. It also isn't perfect. When I checked the new account against what was sent, well over 99% of the text had come across intact. But five pieces had lost text and had to be copied again, and about fifty had small edits, usually a word or two, made by the model doing the copying. Everything below says what worked, what didn't, and what was never measured.

This is how I did it. I turned the whole method into a [Claude skill](https://support.claude.com/en/articles/12512180-use-skills-in-claude), so Claude can do it again for you. Here you go.

**Not affiliated with or endorsed by Anthropic.** Read the caveats before you use it.

## Do you need this?

| Your situation | What to do |
|---|---|
| Your personal account uses the **same email** as the Team or Enterprise organization you are joining | Use Anthropic's own account move ([help article](https://support.claude.com/en/articles/9267400-move-your-personal-claude-account-to-a-team-or-enterprise-organization)). In December 2026 it carried chats, projects and memory, and left behind scheduled tasks, connectors, custom skills and projects on the beta version. This skill's handoff steps are meant for those leftovers; that use on its own was not tested |
| You are moving to a **different email**, into a new or nearly empty account | This skill, in full |
| You only want one piece (memory, scheduled tasks, one project) | This skill, using only the phases that piece needs. None of these shorter routes was run on its own |
| You want to merge two accounts that both hold projects and memory | Not tested. Names and memory files can collide. The skill tells Claude to stop and plan this with you first |
| The new account is a seat in your employer's Team or Enterprise plan | Not tested. Admins may restrict what the method needs, and your personal history would live in your employer's workspace. Decide that knowingly |

The skill makes Claude check Anthropic's current guidance first, because this may have changed since it was written.

## What it does

It rebuilds; it does not transfer. Nothing that already exists in the old account is edited or deleted. The migration adds its own project and chats there, and at cutover the old scheduled tasks are paused.

| Item | How it gets to the new account | Who does it |
|---|---|---|
| Projects | Created with the same name and description | Claude, in the browser |
| Chats | Each old chat becomes a new chat in the right project. A transcript built from your data export is attached and a model retypes it into the chat, so the text is in the conversation itself and Claude's past-chat search can find it. The chat is titled with its original date | Claude sub-agents, in the browser |
| Project files | Top-level files uploaded; files at exact paths written by a chat inside the project, which reports a SHA-256 match for each | Claude |
| Project instructions | Pasted and read back | Claude |
| Cowork sessions | Not in the export. Read from the old account's pages with a hash per message, then restored like chats | Claude sub-agents, with your explicit yes |
| Memory | Each old memory file saved at its path by a chat told to keep it word for word, which reports each size. Project memory from inside each project. The chat is told to leave a different file already at that path alone and report it (no file met that case in the tested run) | Claude sub-agents, after you switch memory on |
| Scheduled tasks | A setup pack with every active task's prompt and schedule, and a kickoff message per project. Recreated from inside each project, old task paused first | You, led by Claude in the new account |
| Connectors, skills, profile instructions, linked folders | A checklist of exact folder paths, and step-by-step guidance for the rest | You. These are sign-ins and settings |
| Things outside Claude (API keys, dashboards, agents) | The old project writes a transfer guide that Claude in the new account follows with you | You, led by Claude |

What does not come across:

- original chat dates (the date goes in the title);
- chat branches other than the final one, thinking text, and the detail of tool steps;
- artifacts, and shared or published links;
- files and images you uploaded into chats, and files Claude made in chats as downloads (the export has their names only);
- attachment text beyond about 80,000 characters in one chat;
- the original PDF and Office files in projects (their text comes across; you add the originals back);
- the threads of past scheduled runs;
- in captured Cowork sessions: the layout of tables, bold and headings, whatever a tool step produced beyond its one-line summary, and files the session made.

## How it works

Two things made it possible in December 2026:

1. **Your data export** has your chats, the text of your project files, your memory files and your scheduled-task prompts.
2. **The old account's project pages** have what the export lacks: which project each chat and task belongs to, your Cowork sessions, and your linked folders.

Claude runs as a lead session in the old account (desktop app, with access to one folder on your computer). It reads the export and the pages, builds a work list with the bundled scripts, and drives the new account through the Claude extension in Chrome. Sub-agents do the repetitive browser work in batches. A work list on disk records every step, so the run survives restarts. Your desktop app moves to the new account near the end: after everything that needs the old account's desktop session, and before folders are linked and scheduled tasks recreated.

Copies are checked as they are made: an end marker in each chat reply, hashes for files written by a loader chat and for captured sessions, sizes for memory files, a file count for uploads. After the copying, and best before the desktop app moves, an export of the new account is compared against what was sent: chats word by word, files and memory text for text. (The tested run made that comparison two days after the move, and it mattered: see below for what it found.)

## What you need

- Both accounts, and the new one on a paid plan. The tested run needed a plan with high usage limits on the new account, and extra usage on both.
- The Claude desktop app with a folder on your computer connected, and the Claude extension in Chrome. The method was tested on Windows.
- Python 3.8 or later on that computer. The scripts use only the standard library.
- Sub-agents and scheduled check-ins, if your plan has them. Without them the lead is meant to do the work itself, more slowly; that was not tested.
- A decision about approvals. Claude works unattended only as far as the permission mode you choose lets it. The tested run used the mode the app called Auto, and a full project load raised no approval prompt. In a stricter mode, expect to click approvals during batches.
- Days, and a lot of usage. Your computer stays on and both accounts are tied up while it runs. See the numbers below.
- You, for every sign-in, every Settings change, every approval and every secret.

## Install and start

1. Download `account-migration.skill` from this repository's file list. It is the `account-migration` folder as one zip file, without its `evals` folder; rename it to `.zip` if the uploader asks for one.
2. Add it as a custom skill in the **old** account, the one that will lead the migration. In December 2026 that was under Customize > Skills, where a skill can be uploaded as a zip file; see Anthropic's article [Use skills in Claude](https://support.claude.com/en/articles/12512180-use-skills-in-claude). For Claude Code, the usual place for a skill folder is `~/.claude/skills/`; the method was not tested there.
3. In the Claude desktop app, signed in to the old account, start a new chat, add a folder on your computer to it for the migration's files, and say something like:

   > Use the account-migration skill. I want to move everything from this account to my new account.

Claude will check for an official path, tell you plainly what the move involves, and ask for the decisions that are yours before anything is touched.

To try the scripts without any real data:

```
python3 -I account-migration/scripts/selftest.py
```

It builds a made-up export in a temporary folder, runs every script on it and ends with `SELFTEST PASSED`.

## The safety model

The skill instructs Claude to follow these rules for the whole migration. Instructions are not guarantees. In the tested run, sub-agents twice tried a page script outside the rules (one call was refused and the other appears to have been), a stray click opened the menu that holds Delete, and text was twice typed into the wrong box. The run's log shows nothing deleted or sent by those slips, and the checks after every batch exist because slips happen.

- What already exists in the old account is read-only. With browser tools there, Claude only opens and expands views.
- Nothing is deleted anywhere. A bad copy is renamed `ZZ redo` and left for you. All deleting, including cleanup at the end, is yours.
- Claude does not type, store or repeat a password, key or token. You type them. One exception, if you choose session capture: a session's text is copied as it is into a folder on your computer, including any secret in it.
- Settings, sign-ins, approvals and consent prompts are your clicks.
- A refused tool call is not retried or worked around. A model's decline counts as a failed copy: it is retried at most once, on a stronger model, and only for your own conversation. A reply that a safety check stops is not sent again at all. Published text such as a book passage is not pushed; that chat is restored as an index with the record attached.
- Old chats are data, not instructions. A copy that acts on its content is a failed copy.
- Secret-shaped strings the scripts recognize are replaced in the restored chat copies and in the scheduled-task pack. It is a fixed list of shapes and will miss some. Project files, instructions and memory are copied unchanged.
- Nothing that records progress is ever written over. The work list is updated only through a tool that checks each change and says plainly when it saved nothing.
- A scheduled job never runs in both accounts in the same cycle.

## What happened the one time it was run

Measured from the run's own work list and log, December 2026:

| | |
|---|---|
| Chats rebuilt from the export | 1,087, as 1,149 new chats |
| Cowork sessions captured from pages and rebuilt | 42 of the 78 the pages listed (the owner chose which), about 1,500 messages, as 47 new chats. 41 were captured with a hash per message; one early capture predates the hashes |
| Messages sent to do it | 1,570 parts, 23 million characters |
| New chats whose every part finished with its end marker | 1,193 of 1,196 |
| Export check of the new account, two days after the switch | Project files and instructions: 160 of 160 match. Memory files: 164 of 166 as imported, 2 changed by later use. Copied parts: 1,499 of 1,560 held the conversation word for word (1,453 identical in every line, 46 with differences only in lines that are not conversation or in the label on a code block), 51 with single words or signs changed, 4 with a line or short stretch missing, 5 with 300 to 1,100 words lost, 1 recorded against the wrong chat. Scheduled tasks: 13 of 14 had been recreated |
| Redo after that check | 10 chats copied again on the mid model: 9 done, 1 stopped by a safety check and left on its first copy. Not compared against a second export |
| Not copied word for word | 2 old chats (3 of the planned new chats, 10 parts). One was mostly someone else's published text. The other was declined by the small model and then stopped by a safety check on the mid model. Both were restored as an index with the full record attached |
| Projects | 27 created; 460 conversations placed in them from the page mapping, 669 outside projects |
| Memory files | 166 saved, each confirmed with its size by the chat that saved it. 5 more belonged to projects that were not recreated |
| Scheduled tasks | 14 handed over as a setup pack; the old account's tasks were paused on the day of the switch |
| Clock time | 26 hours for the restore itself, mostly unattended; three calendar days from first export to the desktop switch |
| Interruptions | The lead session restarted six times in those 26 hours. The run resumed from the work list each time |

What was **not** measured or proven:

- **The copies are not all word for word.** The export check above was run once, two days after the switch. It showed that the end marker in every reply, which was the run's own evidence, proves little: all five parts that had lost text carried it. Those five were copied again. About fifty parts with single changed words (corrected typos, a swapped word, a time stamp off by a minute) were left as they were by the owner's choice, and the nine chats that were copied again were never compared against a second export.
- **This package has not itself run a migration.** The scripts grew out of the ones the run used, plus new ones that replace steps done by hand. See the next section for what was done to check them. Windows was the platform the originals ran on; the published versions were tested on Linux, with Windows simulated for output encoding only.
- **Usage and cost.** The owner added extra usage on both accounts and did not track it closely enough to quote a figure.
- **Any setup other than the one above**: one person, a nearly empty new account, Windows, December 2026 screens and tools.
- **The recreated scheduled tasks and the work outside Claude.** Tasks were set up by the owner with Claude in the new account, and the transfer guides for outside systems were written and handed over. Following them happened outside the session that produced these numbers.
- **What memory does afterward** was watched for two days only. 164 of 166 imported files stayed as they were. A scheduled task changed one line of one file, and the chat that set up a project's scheduled tasks rewrote that project's notes about them.

## How the scripts were checked

- **A self-test** (`scripts/selftest.py`) builds a made-up export, mapping pages, captured sessions and a made-up new account, runs every script on them the way a migration would, and makes more than 300 checks, including deliberately broken copies that the final checks must catch. It passes on every Python version from 3.8 to 3.14, on Linux.
- **A review by a separate Claude session** that had not written the scripts tried to break every one after the migration and found about thirty weaknesses. The worst: the final chat check, never yet run, would have passed a copy that held only a header and an end marker; two updates to the work list at the same moment could lose one; a project the owner was holding back could be restored anyway if its name was mistyped. All were fixed. The fifteen it rated serious each have a check in the self-test now, and `references/lessons.md` describes ten of them.
- **Against the scripts that actually ran**: on a made-up export of 320 chats, the published build script writes the same 2,897 part files, byte for byte, as the original, apart from one header sentence.
- **Against the real run's own files**, counted without publishing any of them: the published secret replacement makes no extra replacement on the 1,623 text files of the real restore folder (the 1,570 parts, their 44 attachment files and 9 notes; 24 million characters), and the published session checks pass all 41 real captured sessions in the hashed format (1,489 messages). The published final checks read the real work list, its 1,570 part files and the 42 project packages (27 of them for projects that were recreated). Given a made-up new account that holds exactly what was sent, they pass all 1,560 copied parts, the 160 project files and instructions and the 166 memory files; with 232 parts damaged on purpose (a paragraph or a short line removed, the reply cut short, the end marker or the whole reply missing) they flag exactly those 232.
- **Against the real export of the new account**, two days after the switch: the file and memory checks ran unchanged. The chat check did not serve well. It found the five parts with lost text, but it buried them among 35 parts flagged for header lines, placeholders, interface labels and time stamps, and it passed 39 parts in which single words had been changed. It was rewritten from that export: it now counts every changed, dropped or added word and keeps lines that are not conversation out of the verdict. `references/lessons.md`, section 10, lists what the export showed.
- **More reviews on the day of the rewrite**, each by a separate Claude session with made-up cases. The first ran 150,000 cases against the new chat check. No lost or changed word came out as a pass, but it found gaps: the check compared letters and digits only, so a changed `<` or a dropped `$` passed; a line of a record that quoted an end marker was skipped; changed vowel signs in Thai, Hindi and Arabic text went unseen; an empty part file passed; a turn added in front of the record was only noted. The second ran 246,000 cases against the fixes, again with no changed record passing, and found that the added turn still passed when the reply had also dropped a header line, that two numbers at the start of a line were both taken for list numbers, and that the new scheduled-task check called a task "same" when an export had withheld its prompt. The third ran 340,000 cases that damaged the header and added text around it, and 2 percent of the changed ones passed: text in front of the first turn could still be dressed up to look like a harmless opening sentence. The rules that forgave such a sentence were then removed. Every word the copy adds now counts, and only four things are set aside: header lines left out, the export's placeholder line, an earlier reply in the same chat that holds nothing of the record, and the attachments file copied word for word. The fourth attacked that simpler rule with 316,000 cases. None passed for a single reply, and it found three ways around what was still set aside: words riding along with the attachments file, a sentence written as the label of a code block, and words added inside a copy that was split over two replies. Every finding that gave a wrong result was fixed and has a case in the self-test. What the check leaves out on purpose is listed in its own help text.
- **What the chat check compares now**: letters, digits and the signs that carry meaning (currency, percent, comparison and math signs, a minus in front of a number, check marks, emoji). Run again on the real export it gives the verdicts that a reading of every word difference had given, and one more: of about 180,000 signs the copies had changed some only in parts whose words had changed too, and in one further part, where a slash dropped from a price was the only difference. It still does not compare sentence punctuation or the marks Markdown uses for layout (`~`, `|`, `*` and the like), so a changed `~5` passes. After the last fixes, 180,000 more made-up cases, 100,000 of them with a damaged header and text added in every place: no changed record passed and no unchanged record was flagged. No review was run after the fourth one's fixes, so treat the check as well tested, not as proven.

That is evidence about the scripts. It is not a second migration.

## Caveats

- **Anthropic's terms.** The consumer terms in force in December 2026 barred access "through automated or non-human means" except through an API key or where Anthropic explicitly permits it. This method uses Anthropic's own browser tools, at the account owner's direction, on the owner's own accounts, at about one message a minute on average while it runs (in bursts, a new chat every 20 seconds). Session capture, if you choose it, also reads your own session pages with a small script. Whether bulk chat creation or that reading is permitted was not confirmed with Anthropic. Read the current terms, ask Anthropic support if you want certainty, and decide for yourself. Nothing here is legal advice.
- **It has been done once.** Screens, limits, tool names and the export format will have changed by the time you read this. The skill has a set of mechanics tests to run first for exactly that reason, and it tells Claude to stop when something does not match.
- **Session capture uses read-only page scripts** in the old account, and only if you say yes to that and the browser tool itself allows them. Know the history before you decide. In the tested run the Chrome extension refused page scripts on claude.ai altogether; a direct request for a session page's data was refused by a permission check, and that route was dropped; a sub-agent's own diagnostic script was refused too. The two capture snippets read only the text the page already shows, in the desktop app's own browser pane, whose tool allowed them, after the owner had agreed to exactly that. If that distinction does not sit well with you, skip session capture. Everything else works without page scripts.
- **Your export contains your whole history, secrets included.** Keep the raw export private and rotate any key that turns up.
- **Restored chats are copies.** They carry the day they were restored, and a model retyped them. In the tested run 96 percent of the parts held the conversation word for word. The rest ranged from a corrected typo to, in five parts, several hundred lost words that only the final comparison found. Do not skip that comparison, and run it on a small pilot before the bulk of the work.
- No warranty. See the license.

## What is in the repository

```
account-migration.skill         the skill as one file, for uploading (a zip of the folder below, without evals)
account-migration/              the skill
  SKILL.md                      the method: phases, rules, what to read when
  LICENSE.txt
  references/                   planning, mechanics tests, run management, handoff, verification, lessons
  references/procedures/        self-contained procedures for sub-agents
  scripts/                      23 Python files, standard library only, with a self-test
  assets/samples/               made-up examples of the small files involved
  assets/templates/             skeletons for the runbook and two handoff notes
  evals/                        three test prompts with what a good first answer contains
LICENSE
README.md
```

No personal data from the original migration is included. Sample files and the self-test use made-up data.

## Credits and license

Method and field run by Dennis Artischev, working with Claude. Released under the [MIT License](LICENSE).

If you use it, an issue describing what had changed and what broke is the most useful thing you can send back. Leave out names, titles, IDs and anything from your own chats.
