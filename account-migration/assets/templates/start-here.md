# START HERE

This folder is the hub of a Claude account migration: from SOURCE ACCOUNT (the account being left) to DESTINATION ACCOUNT (the account being built). It holds the data exports, the scripts' output and the logs. Keep it private: the exports contain the owner's whole chat history.

Nothing in this folder is sent anywhere by the scripts. Nothing here should be deleted until the migration is closed.

## If you are a Claude session picking this up

1. Read the runbook and the plan in the migration project (source account), or `After the switch.md` here if the desktop app has already moved to the destination account.
2. Read the last 30 lines of `work/restore/run-log.md`.
3. Run `python3 -I work/tools/ctl.py work/restore/control.csv summary` and `... check`. Rows marked `sent` are unknown until you have looked at the chat. The lists in `work/` are changed only with the scripts in `work/tools/`, never in a spreadsheet program.
4. Confirm which account each browser shows before anything that writes.
5. Only then continue, one browser driver at a time.

## What is where

| Folder | Holds |
|---|---|
| `Export DATE first/` | The first export's zips. Never changed |
| `Export DATE final/` | The export the restore was built from |
| `Export destination DATE/` | The verification export of the destination account |
| `work/tools/` | The scripts. `selftest.py` proves they run here |
| `work/mapping/` | What the source account's pages said: one file per project, the chat-to-project map, the projects created in the destination account |
| `work/restore/` | One file per message to send, the work list `control.csv`, the run log, the procedure files sub-agents follow |
| `work/packages/` | One folder per project: instructions, files, loader packs, memory files |
| `work/session_capture/` | Captured Cowork sessions and their work list |
| `work/memory_restore/` | The memory plan and its results |
| `handoff/` | For the owner: folder checklist, scheduled-task setup pack, transfer guides |

Unpacked exports live in a scratch folder outside this one: SCRATCH PATH.

## Decisions the owner has made
- DATE: DECISION, in their words.
