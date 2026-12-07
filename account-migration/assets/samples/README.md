# Sample files

Made-up examples of the small files this skill's procedures and scripts pass around. None of them holds real data. Use them to see the expected shape, and give `project-page.json` to a mapping sub-agent as its pattern.

| File | Written by | Read by |
|---|---|---|
| `project-page.json` | the mapping pass, one per project | `build_map.py`, `cw.py init`, `build_folder_checklist.py`, `build_task_pack.py --mapping-dir` |
| `scheduled-tasks-page.json` | the mapping pass, once | `build_task_pack.py --tasks-page` |
| `new_projects.json` | `newproj.py add`, as each destination project is created | `build_mem_plan.py`, `build_task_pack.py`, `build_folder_checklist.py`, `verify_docs.py`, `verify_memory.py` |
| `skip.json` | the lead | `build_restore.py --skip` |
| `control-sample.csv` | `build_restore.py` and `cowork_build.py`; updated with `ctl.py` | every restore batch, `verify_restore.py` |
| `session-worklist.csv` | `cw.py init`; updated with `cw.py set` | session capture batches, `cowork_build.py` |
| `session-meta.json` | a capture sub-agent, one per session folder | `cowork_assemble.py`, `cowork_build.py`, `cw_extend.py` |

In `control-sample.csv`, the rows show the statuses a work list passes through: a finished chat (`renamed`), a long chat in progress (`done`, then `sent`), a second new chat of the same old chat still `pending`, and a chat that was restored as an index only (`failed` with a note that starts with `INDEX ONLY:`).

These lists are for the scripts. Read and change the real ones only with `ctl.py`, `cw.py` and `memplan.py`, not in a spreadsheet program.

The memory plan (`mem_plan.csv`, written by `build_mem_plan.py`, updated with `memplan.py`) has the columns `msg, scope, url, file, bytes, content_bytes, plain_bytes, status, chat_url, notes`. The made-up files for the mechanics tests are written by `gate0_kit.py`, not kept here.
