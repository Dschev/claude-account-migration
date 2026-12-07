#!/usr/bin/env python3
"""Count what a Claude data export holds and point out what a migration will have to get elsewhere.

Usage: python3 inventory.py EXPORT_ROOT [--out inventory.md] [--part-max 36000]

EXPORT_ROOT  the folder made by unpack_export.py (one sub-folder per category)

Read-only. Prints a short report and, with --out, writes it as a Markdown file for the plan.
Run it on the first export, before any decision is made, and show the owner the numbers.
"""
import argparse
import collections
import importlib.util
import math
import os
import sys

def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def folder_sizes(root):
    out = []
    for name in sorted(os.listdir(root)):
        p = os.path.join(root, name)
        if not os.path.isdir(p):
            continue
        n = size = 0
        for dp, _, fn in os.walk(p):
            for f in fn:
                n += 1
                try:
                    size += os.path.getsize(os.path.join(dp, f))
                except OSError:
                    pass
        out.append((name, n, size))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('root')
    ap.add_argument('--out', default='')
    ap.add_argument('--part-max', type=int, default=36000)
    a = ap.parse_args()
    X = lib()
    parts = X.find_parts(a.root)
    if not any(parts.values()):
        sys.exit("no export found under %s: no conversations.json, projects, memories or routines.json. "
                 "Give the folder made by unpack_export.py." % a.root)
    L = []

    def p(s=''):
        L.append(s)

    p('# Export inventory')
    p()
    p(f'Export folder: {os.path.abspath(a.root)}')
    p()
    p('## Categories found')
    p()
    p('| Folder | Files | Size |')
    p('|---|---|---|')
    for name, n, size in folder_sizes(a.root):
        p(f'| {name} | {n} | {size / 1e6:.1f} MB |')
    p()
    missing = [k for k, v in parts.items() if v is None]
    if missing:
        p('**Not found in this export:** ' + ', '.join(missing) + '. Check that every zip was downloaded and unpacked.')
        p()

    # ---- chats
    if parts['conversations']:
        convs = X.load_conversations(parts['conversations'])
        with_msgs = [c for c in convs if c.get('chat_messages')]
        types = collections.Counter()
        stored = branch = chars = est_parts = branched = 0
        att_text = att_chars = file_refs = tools = no_text_turns = empty_chats = 0
        odd = collections.Counter()
        for c in with_msgs:
            msgs, branch_note = X.active_branch(c['chat_messages'])
            if branch_note:
                odd[branch_note] += 1
            stored += len(c['chat_messages'])
            branch += len(msgs)
            if len(c['chat_messages']) > len(msgs):
                branched += 1
            c_chars = 0
            had_any = False
            for m in msgs:
                t = 0
                for it in X.dicts(m.get('content')):
                    types[str(it.get('type') or '(none)')] += 1
                    if it.get('type') == 'text' and isinstance(it.get('text'), str):
                        t += len(it['text'].strip())
                    elif it.get('type') == 'tool_use':
                        tools += 1
                        had_any = True
                if not t and isinstance(m.get('text'), str):
                    t = len(m['text'].strip())
                if not t:
                    no_text_turns += 1
                else:
                    had_any = True
                c_chars += t
                for at in X.dicts(m.get('attachments')):
                    had_any = True
                    if isinstance(at.get('extracted_content'), str) and at['extracted_content'].strip():
                        att_text += 1
                        att_chars += len(at['extracted_content'])
                refs = [f for f in X.dicts(m.get('files')) if f.get('file_name')]
                file_refs += len(refs)
                had_any = had_any or bool(refs)
            if not had_any:
                empty_chats += 1
            else:
                chars += c_chars
                est_parts += max(1, math.ceil(c_chars / max(1, a.part_max - 700)))
        dates = sorted(x for x in (X.day(c.get('created_at')) for c in convs) if x)
        last = sorted(x for x in (X.day(c.get('updated_at')) for c in convs) if x)
        p('## Chats')
        p()
        p(f'- Chats: {len(convs)}' + (f' (first started {dates[0]}, last updated {last[-1]})' if dates and last else ''))
        p(f'- Without any message: {len(convs) - len(with_msgs)}. With messages but no text, attachment or file name: {empty_chats}. '
          'Deleted chats often export this way; build_restore.py leaves them out.')
        p(f'- Untitled: {sum(1 for c in convs if not str(c.get("name") or "").strip())}')
        p(f'- Messages stored: {stored}. On the final branches: {branch}. Chats with other branches: {branched} '
          '(only the final branch is restored).')
        p(f'- Text on the final branches: about {chars:,} characters, which is roughly {est_parts:,} messages to send '
          f'at {a.part_max:,} characters each. build_restore.py gives the exact number.')
        p(f'- Attachments with their text in the export: {att_text} ({att_chars:,} characters). '
          f'Files referenced by name only (content NOT in the export): {file_refs}.')
        p(f'- Tool steps on the final branches: {tools} (restored as one line naming the tools).')
        p(f'- Turns with no text: {no_text_turns} of {branch}. Content kinds seen: '
          + (', '.join(f'{k} {v}' for k, v in types.most_common(8)) or '(none)'))
        if branch and no_text_turns / branch > 0.3:
            p('- **WARNING:** many turns have no text. The export format may have changed; compare one chat with the source account by hand.')
        if odd['no parent links']:
            p(f"- **WARNING:** {odd['no parent links']} chats have no links between their messages. Every stored message of such a chat is "
              'restored, in stored order. If that is most chats, the export format has changed; compare one chat with the source account.')
        if odd['broken chain']:
            p(f"- **WARNING:** {odd['broken chain']} chats have a final branch that stops at a message whose predecessor is not in the export. "
              'Earlier turns of those chats may be missing from a restore; build_restore.py lists them.')
        p('- **The export does not say which project a chat belongs to.** That comes from the project pages (mapping pass).')
        p()

    # ---- projects
    projects = X.load_projects(parts['projects'])
    names = X.project_names(projects)
    if parts['projects']:
        p('## Projects')
        p()
        dup = [n for n, k in collections.Counter(names.values()).items() if k > 1]
        unnamed = [pj for pj in projects if not (pj.get('name') or '').strip()]
        p(f'- Projects: {len(projects)}. With instructions in the export: {sum(1 for pj in projects if (pj.get("prompt_template") or "").strip())}. '
          f'Unnamed: {len(unnamed)}.')
        if dup:
            p(f'- **Same name used by more than one project:** {", ".join(sorted(dup))}. The scripts tell projects apart by name, so only '
              'one of them can be moved as it is. Ask the owner to rename one in the source account before the final export, or to leave one behind.')
        p('- Check each project page against this table during the mapping pass: whether instructions exist, and how many files the page shows.')
        p()
        p('| Project | Instructions (chars) | Files | of which under claude/ | PDF and Office files (text only in the export; re-add originals) |')
        p('|---|---|---|---|---|')
        for pj in sorted(projects, key=lambda x: (-len(X.dicts(x.get('docs'))), names[x['uuid']].lower())):
            docs = X.dicts(pj.get('docs'))
            cl = sum(1 for d in docs if str(d.get('filename') or '').startswith('claude/'))
            nontext = sum(1 for d in docs if os.path.splitext(str(d.get('filename') or ''))[1].lower() in X.CONVERTED_EXT)
            p(f"| {names[pj['uuid']]} | {len(str(pj.get('prompt_template') or ''))} | {len(docs)} | {cl} | {nontext} |")
        p()
        p('### Project pages for the mapping pass')
        p()
        for pj in sorted(projects, key=lambda x: names[x['uuid']].lower()):
            p(f"- {names[pj['uuid']]} | https://claude.ai/project/{pj['uuid']}")
        p()

    # ---- memory
    if parts['memories']:
        mem = X.load_memories(parts['memories'])
        acc = [m for m in mem['memory_files'] if not m['path'].startswith('/projects/')]
        per = collections.Counter()
        for m in mem['memory_files']:
            if m['path'].startswith('/projects/'):
                per[m['path'].split('/')[2]] += 1
        p('## Memory')
        p()
        p(f'- Memory files: {len(mem["memory_files"])}. Account level: {len(acc)}. Inside projects: {sum(per.values())} across {len(per)} projects.')
        p(f'- Older one-page project summaries: {sum(1 for v in mem["project_memories"].values() if (v or "").strip())}. '
          f'Older account summary: {"yes" if mem["conversations_memory"].strip() else "no"}.')
        orphan = [u for u in per if u not in names]
        if orphan:
            p(f'- Memory files for {len(orphan)} project(s) that are not in the projects part: {", ".join(sorted(orphan))}')
        big = [m for m in mem['memory_files'] if len((m.get('content') or '').encode('utf-8')) > 40000]
        if big:
            p(f'- Files over 40,000 bytes (close to the size limit of one memory file): {len(big)}')
        if per:
            p()
            p('| Project | Memory files |')
            p('|---|---|')
            for u, n in per.most_common():
                p(f'| {names.get(u, u)} | {n} |')
        p()

    # ---- scheduled tasks
    if parts['routines']:
        rts = X.load_routines(parts['routines'])
        on = [r for r in rts if X.is_enabled(r)]
        p('## Scheduled tasks')
        p()
        p(f'- In the export: {len(rts)}. Enabled: {len(on)}. Ended or paused: {len(rts) - len(on)}. '
          f'Prompts withheld: {sum(1 for r in rts if r.get("prompt_withheld"))}.')
        for r in on:
            p(f"- {r.get('name') or '(unnamed)'} | {X.schedule_text(r.get('schedule')) or '(no schedule: runs by hand)'}")
        p('- **The export does not say which project a task belongs to.** That comes from the pages (mapping pass).')
        p()

    p('## Not in the export when this script was written (December 2026). Check each for this export')
    p()
    p('- Which project each chat and each scheduled task belongs to')
    p('- Cowork sessions and the threads of scheduled runs')
    p('- Original PDF, Word, Excel and image files (project files come as text; chat uploads as names only)')
    p('- Custom skills, connectors and their sign-ins, linked folders, profile instructions')
    text = '\n'.join(L) + '\n'
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    sys.stdout.write(text)
    if a.out:
        print(f'written to {a.out}')


if __name__ == '__main__':
    main()
