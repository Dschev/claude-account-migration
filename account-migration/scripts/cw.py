#!/usr/bin/env python3
"""Work list for capturing Cowork sessions from the source account's pages.

  python3 cw.py WORKLIST_CSV init PAGES_DIR [--force]                 build the list from the mapping page files
  python3 cw.py WORKLIST_CSV add SESSION_ID --project NAME [--title TEXT]   add one session by hand
  python3 cw.py WORKLIST_CSV next [--project P] [--n 8] [--kind working]
  python3 cw.py WORKLIST_CSV set SESSION_ID key=value [key=value ...]  status, notes, title or kind
  python3 cw.py WORKLIST_CSV summary

WORKLIST_CSV sits in the capture folder (for example work/session_capture/worklist.csv). Each session is captured
into <capture folder>/<project folder>/<session id>/, and `next` prints that folder for every session it lists.

Columns: project, session_id, title, kind, status, notes.
  kind    working       a session the owner worked in
          task-thread?  the thread of a scheduled task's runs (its id is named as a task's thread on a page,
                        or it carries the same title as a task of that project).
                        Usually not needed: recreated tasks read files and connectors, not their old threads.
  status  pending, captured, skipped

init reads "cowork_sessions" from every project page file. An entry may be a session id or {"id": ..., "title": ...}.
It stops, before writing anything, when PAGES_DIR holds no project page or a page file cannot be read. A list
that already records a captured or skipped session is never written over; --force rebuilds a list in which
every session is still pending.
add is for a session that sits on no project page (one that belongs to no project). Use the project name
"(no project)" for it.
A value with a space in it must be quoted as a whole: "notes=212 msgs, 14 min". When a command is rejected it
prints NOTHING WAS SAVED and why.
"""
import collections
import importlib.util
import os
import re
import sys

COLS = ['project', 'session_id', 'title', 'kind', 'status', 'notes']
STATUSES = ('pending', 'captured', 'skipped')
KINDS = ('working', 'task-thread?')
SESSION_ID = re.compile(r'^[A-Za-z0-9_-]{4,80}$')
USAGE = "usage: python3 cw.py WORKLIST_CSV init | add | next | set | summary   (python3 cw.py -h for details)"


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def reject(why):
    sys.exit("NOTHING WAS SAVED: " + why)


def opt(a, name, default=None):
    if name in a:
        i = a.index(name)
        if i + 1 >= len(a):
            sys.exit("%s needs a value" % name)
        v = a[i + 1]
        del a[i:i + 2]
        return v
    return default


def existing(X, p, force):
    """Stop unless the list at p may be replaced."""
    if not os.path.exists(p):
        return
    _, old = X.read_csv(p, COLS, 'session work list')
    done = [r for r in old if r['status'] != 'pending']
    if done:
        reject("%s already records %d captured or skipped session(s). It is never written over. "
               "Add missing sessions with the add command." % (p, len(done)))
    if not force:
        reject("%s exists. Every session in it is still pending; pass --force to build it again." % p)


def cmd_init(X, p, a):
    force = '--force' in a
    pos = [x for x in a if not x.startswith('--')]
    if len(pos) != 1:
        sys.exit('init needs one PAGES_DIR')
    if not os.path.isdir(pos[0]):
        reject("not a folder: %s" % pos[0])
    existing(X, p, force)
    pages, unreadable = [], []
    for f in X.json_files(pos[0]):
        d, why = X.try_json(f)
        if why:
            unreadable.append("%s (%s)" % (os.path.basename(f), why))
        elif isinstance(d, dict) and isinstance(d.get('project'), str) and d['project'].strip():
            pages.append(d)
    if unreadable:
        reject("page file(s) that cannot be read: %s. Fix or remove them, then run init again." % '; '.join(unreadable))
    if not pages:
        reject("no project page file (a JSON object with a \"project\" name) in %s" % pos[0])
    threads, task_names = set(), set()
    for d in pages:
        for t in X.dicts(d.get('scheduled_tasks')):
            if t.get('thread'):
                threads.add(t['thread'])
            if isinstance(t.get('name'), str) and t['name'].strip():
                task_names.add((d['project'], t['name'].strip().lower()))
    rows, seen, odd = [], set(), []
    for d in pages:
        for s in (d.get('cowork_sessions') if isinstance(d.get('cowork_sessions'), list) else []):
            sid = s.get('id') if isinstance(s, dict) else s
            title = X.one_line(s.get('title')) if isinstance(s, dict) else ''
            if not isinstance(sid, str) or not SESSION_ID.match(sid):
                odd.append("%s: %r" % (d['project'], sid))
                continue
            if sid in seen:
                continue
            seen.add(sid)
            is_thread = sid in threads or (title and (d['project'], title.lower()) in task_names)
            rows.append({'project': d['project'], 'session_id': sid, 'title': title,
                         'kind': 'task-thread?' if is_thread else 'working', 'status': 'pending', 'notes': ''})
    if odd:
        reject("session IDs that are not IDs (letters, digits, _ and - only): %s. Fix the page file(s), then run init again."
               % '; '.join(odd[:10]))
    X.write_csv(p, COLS, rows)
    c = collections.Counter(r['kind'] for r in rows)
    print("%d sessions from %d project pages: " % (len(rows), len(pages)) + ", ".join("%s %d" % kv for kv in sorted(c.items())))


def cmd_add(X, p, a):
    project, title = opt(a, '--project'), opt(a, '--title', '')
    if len(a) != 1 or not project:
        reject('add needs SESSION_ID and --project NAME (use "(no project)" for a session outside projects)')
    sid = a[0]
    if not SESSION_ID.match(sid):
        reject("not a session ID (letters, digits, _ and - only): %s" % sid)
    with X.locked(p):
        cols, rows = X.read_csv(p, COLS, 'session work list') if os.path.exists(p) else (COLS, [])
        if any(r['session_id'] == sid for r in rows):
            reject("session %s is already in the list" % sid)
        rows.append({'project': project.strip(), 'session_id': sid, 'title': X.one_line(title), 'kind': 'working',
                     'status': 'pending', 'notes': 'added by hand'})
        X.write_csv(p, cols, rows)
    print("added %s to project %s (%d sessions in the list)" % (sid, project.strip(), len(rows)))


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(USAGE)
    X = lib()
    p, cmd, a = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd not in ('init', 'add', 'next', 'set', 'summary'):
        sys.exit("unknown command: %s\n%s" % (cmd, USAGE))
    if cmd == 'init':
        return cmd_init(X, p, a)
    if cmd == 'add':
        return cmd_add(X, p, a)
    if not os.path.isfile(p):
        sys.exit("no session work list at %s. Build it with: cw.py WORKLIST_CSV init PAGES_DIR" % p)
    if cmd == 'set':
        if len(a) < 2:
            reject('set needs SESSION_ID and at least one key=value')
        sid, upd = a[0], {}
        for x in a[1:]:
            k, sep, v = x.partition('=')
            if not sep:
                reject("expected key=value, got: %s\nA value with a space in it must be quoted as a whole." % x)
            if k not in ('status', 'notes', 'title', 'kind'):
                reject("only status, notes, title and kind can be set (got %s)" % k)
            if k == 'status' and v not in STATUSES:
                reject("unknown status: %s. Use one of: %s (lower case)" % (v, ', '.join(STATUSES)))
            if k == 'kind' and v not in KINDS:
                reject("unknown kind: %s. Use one of: %s" % (v, ', '.join(KINDS)))
            upd[k] = v
        with X.locked(p):
            cols, rows = X.read_csv(p, COLS, 'session work list')
            hit = [r for r in rows if r['session_id'] == sid]
            if not hit:
                reject('no session %s in the list' % sid)
            for r in hit:
                r.update(upd)
            X.write_csv(p, cols, rows)
        print('updated %s: %s' % (sid, ', '.join("%s=%s" % kv for kv in upd.items())))
        return
    cols, rows = X.read_csv(p, COLS, 'session work list')
    if cmd == 'next':
        proj, kind, n = opt(a, '--project'), opt(a, '--kind', 'working'), opt(a, '--n', '8')
        if not n.isdigit() or int(n) < 1:
            sys.exit("--n needs a whole number of sessions, got: %s" % n)
        if proj and not any(r['project'] == proj for r in rows):
            sys.exit('no project named "%s" in the list. Names are matched exactly. Projects in it: %s'
                     % (proj, '; '.join(sorted({r['project'] for r in rows}, key=str.lower))))
        base = os.path.dirname(os.path.abspath(p))
        hits = [r for r in rows if r['status'] == 'pending' and (not proj or r['project'] == proj) and r['kind'].startswith(kind)][:int(n)]
        for r in hits:
            folder = os.path.join(base, X.folder_name(r['project']), r['session_id'])
            print("%s | project: %s | title: %s | folder: %s" % (r['session_id'], r['project'],
                                                               r['title'] or '(read the title from the page header)', folder))
        if not hits:
            print('nothing pending' + (' in project %s' % proj if proj else '') + ' of kind %s' % kind)
    elif cmd == 'summary':
        c = collections.Counter((r['project'], r['kind'], r['status']) for r in rows)
        for (pr, k, s), v in sorted(c.items()):
            print('%-34s %-13s %-10s %d' % (pr[:34], k, s, v))
        t = collections.Counter(r['status'] for r in rows)
        print('TOTAL ' + ", ".join("%s %d" % kv for kv in sorted(t.items())))


if __name__ == '__main__':
    main()
