#!/usr/bin/env python3
"""Merge the per-project page files into chat_to_project.json and check them against an export.

Usage: python3 build_map.py PAGES_DIR CONVERSATIONS_JSON OUT_JSON [--projects PROJECTS]

PAGES_DIR holds one JSON file per project as written by the mapping pass (see the mapping procedure):
  {"project": "<name>", "old_project_uuid": "...", "chats": [...], "cowork_sessions": [...],
   "scheduled_tasks": [...], "linked_folders": [...], ...}
"chats" may be a list of chat ids, of chat page addresses, or of {"id": ..., "title": ...}.
A file with no "project" key (for example the scheduled tasks page) is not a project page and is skipped.
--projects  the projects part of the same export (the folder projects/projects, or one JSON file). With it,
            every page file's project name and ID are checked against the export, so a mistyped name is caught
            here and not later as a project that no package matches.

OUT_JSON gets {"<chat uuid>": "<project name>"} for build_restore.py --map.
The script prints a table, then notes and problems. OUT_JSON is written either way.
Notes (expected, check the count):
  - a chat listed on a page but missing from the export. It was made after the export, so it cannot be restored
    from this export. If there are many, take a fresh export.
  - a project in the export that has no page file (with --projects)
Problems (exit code 1, resolve each one):
  - an id that is not a chat id (a typo, or a truncated link)
  - a chat listed under more than one project
  - two page files for the same project name
  - a page file that is not valid JSON, or a project page without a "chats" list
  - a page file whose project name or ID is not in the export, or whose name and ID belong to different
    projects (with --projects)
"""
import collections
import importlib.util
import json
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


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    args = sys.argv[1:]
    projects_path = None
    if '--projects' in args:
        i = args.index('--projects')
        if i + 1 >= len(args):
            sys.exit('--projects needs a path')
        projects_path = args[i + 1]
        del args[i:i + 2]
    if len(args) != 3:
        sys.exit(__doc__)
    X = lib()
    mdir, conv, out = args
    if not os.path.isdir(mdir):
        sys.exit("not a folder: %s" % mdir)
    ids = {c['uuid'] for c in X.load_conversations(conv)}
    names = X.project_names(X.load_projects(projects_path)) if projects_path else None
    if projects_path and not names:
        sys.exit("no projects found in %s" % projects_path)
    cmap, owner, problems, notes = {}, collections.defaultdict(list), [], []
    cow, tasks, folders = collections.Counter(), collections.Counter(), collections.Counter()
    seen_projects, seen_ids = {}, set()
    files = X.json_files(mdir)
    if not files:
        sys.exit("no page files found in %s" % mdir)
    for f in files:
        base = os.path.basename(f)
        if os.path.abspath(f) == os.path.abspath(out) or base == 'new_projects.json':
            continue
        d, why = X.try_json(f)
        if why:
            problems.append('%s: %s' % (base, why))
            continue
        if not isinstance(d, dict) or 'project' not in d:
            continue
        name = d['project']
        if not isinstance(name, str) or not name.strip():
            problems.append('%s: the "project" name is empty or not text' % base)
            continue
        if name != name.strip():
            problems.append('%s: the project name "%s" has a space at its start or end' % (base, name))
        if not isinstance(d.get('chats'), list):
            problems.append('%s: project page for "%s" has no "chats" list (write [] for a project without chats)' % (base, name))
            continue
        if name in seen_projects:
            problems.append('two page files for project "%s": %s and %s' % (name, seen_projects[name], base))
        seen_projects[name] = base
        if names is not None:
            old = str(d.get('old_project_uuid') or '')
            by_name = [u for u, n in names.items() if n == name]
            if not by_name:
                problems.append('%s: no project named "%s" in the export. Names are matched exactly' % (base, name))
            elif old and old not in names:
                problems.append('%s: old_project_uuid %s is not a project in the export' % (base, old))
            elif old and old not in by_name:
                problems.append('%s: the name "%s" and the ID %s belong to different projects in the export (the ID is "%s")'
                                % (base, name, old, names[old]))
            elif not old and len(by_name) > 1:
                problems.append('%s: %d projects in the export are named "%s" and the page file has no old_project_uuid to tell '
                                'which one it is' % (base, len(by_name), name))
            seen_ids.update([old] if old in names else by_name[:1])
        cow[name] += len(d.get('cowork_sessions') or []) if isinstance(d.get('cowork_sessions'), list) else 0
        tasks[name] += len(d.get('scheduled_tasks') or []) if isinstance(d.get('scheduled_tasks'), list) else 0
        folders[name] += len(d.get('linked_folders') or []) if isinstance(d.get('linked_folders'), list) else 0
        for c in d['chats']:
            u = c.get('id') if isinstance(c, dict) else c
            found = X.UUID.findall(u.strip().lower()) if isinstance(u, str) else []
            if len(found) != 1 or (found[0] != u.strip().lower() and '/chat/' not in u):
                problems.append('%s: malformed chat id %r' % (name, u))
                continue
            u = found[0]
            owner[u].append(name)
            if u not in ids:
                notes.append('%s: chat %s is on the page but not in the export (made after the export)' % (name, u))
            cmap[u] = name
    for u, ps in owner.items():
        if len(set(ps)) > 1:
            problems.append('chat %s listed under more than one project: %s' % (u, sorted(set(ps))))
    if names is not None:
        for u, n in sorted(names.items(), key=lambda x: x[1].lower()):
            if u not in seen_ids:
                notes.append('project "%s" (%s) is in the export but has no page file' % (n, u))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(cmap, f, indent=1)
    per = collections.Counter(cmap.values())
    print("%-36s %6s %8s %6s %7s" % ('project', 'chats', 'sessions', 'tasks', 'folders'))
    for k in sorted(seen_projects, key=lambda k: (-per[k], k.lower())):
        print("%-36s %6d %8d %6d %7d" % (k[:36], per[k], cow[k], tasks[k], folders[k]))
    in_export = len([u for u in cmap if u in ids])
    print("page files read: %d   mapped chats: %d   chats in export: %d   in no project: %d"
          % (len(seen_projects), len(cmap), len(ids), len(ids) - in_export))
    print("notes: %d" % len(notes))
    for p in notes:
        print('  -', p)
    print("problems: %d" % len(problems))
    for p in problems:
        print('  -', p)
    sys.exit(1 if problems else 0)


if __name__ == '__main__':
    main()
