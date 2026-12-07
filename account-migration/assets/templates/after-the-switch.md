# After the desktop app switch (written DATE TIME)

The desktop app is moving to the destination account (NEW ACCOUNT EMAIL). The session that ran the migration lives in the source account and no longer reaches this computer after the switch. It can still answer questions in its own chat, and it can check the source account's scheduled tasks there (and pause one when the owner asks, if it has a tool for that; otherwise the owner pauses it on the Scheduled page of the source account).

A chat in the destination account can pick up from this note. Ask it for this folder, then read this file first.

## Done
- Chats: PARTS parts as CHATS chats, in their projects. Not copied word for word (index only): LIST, OR "none".
- Cowork sessions: COUNT captured and restored. Skipped by the owner's choice: COUNT.
- Project files and instructions: loaded for PROJECTS. Files that sit at a different path than before: LIST, OR "none".
- Memory: SAVED of TOTAL files saved. Left out: LIST, OR "none".
- Connectors added by the owner: LIST. Still to add: LIST.
- Skills and profile instructions: DONE OR NOT.
- Source account connectors last checked working: DATE TIME.
- Transfer guides written: LIST WITH FILE NAMES.
- Export comparison (chats, files, memory, scheduled tasks): RUN ON DATE WITH THESE RESULTS, OR "not run yet, see step 5".

## Left, in order
1. Link folders: handoff/Folder relink checklist.md. Decisions waiting on the owner: LIST.
2. Transfer guides: in each matching project, a new chat, the guide attached, its kickoff message pasted.
3. Scheduled tasks: handoff/Scheduled task setup pack.md, one kickoff per project. Tasks that must be in place before their next run: LIST WITH DATES. Pause each old task before its new copy's first run. Jobs that send or file things move last, together.
4. Anything tied to where daily work happens (a morning reminder, for example): move it on the day daily work moves.
5. Verification, if it was not run before the switch: export of the destination account, then the prompt "Verification" (A8) in a destination-account chat with this folder. Run it again once every scheduled task has been recreated, so the task comparison has something to compare. The prompt is in handoff/owner-prompts.md, and handoff/verify-and-close.md says what PASS, EDITS, GAPS and FAIL mean and how a failed copy is redone from here.
6. Cleanup, only after the verification checks out: chats named ZZ in the destination account. Keep until last: LIST (redo chats that hold content found nowhere else, memory loader chats). Source account tasks stay paused, not deleted.

## Where things are
- Full log: work/restore/run-log.md
- Chat restore work list: work/restore/control.csv
- Memory plan with results: work/memory_restore/mem_plan.csv (read it with work/tools/memplan.py)
- Session capture list: work/session_capture/worklist.csv
- Projects created in the destination account: work/mapping/new_projects.json
- Scripts: work/tools (run the self-test first if this is a different computer or Python)

## Things found along the way, saved unchanged, for the owner to fix when convenient
- LIST (stale memory lines, files that disagree, links to missing files, a memory file near its size limit)
