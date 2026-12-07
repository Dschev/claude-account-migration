#!/usr/bin/env python3
"""Read and update the restore work list (control.csv). The file on disk is the single source of truth.

  python3 ctl.py CONTROL_CSV summary
  python3 ctl.py CONTROL_CSV next [--project NAME] [--n 10]          next unfinished chats (whole chats, never half a chat)
  python3 ctl.py CONTROL_CSV next --redo [--project NAME] [--n 10]   chats the lead has marked for a redo batch
  python3 ctl.py CONTROL_CSV next --failed [--project NAME] [--n 10] chats with a failed part, for the lead to decide about
  python3 ctl.py CONTROL_CSV set ORDER key=value [key=value ...]      update one row (ORDER is the number in the first column)
  python3 ctl.py CONTROL_CSV setchat CHAT_UUID GROUP key=value ...    update every row of one new chat (GROUP like "1 of 1")
  python3 ctl.py CONTROL_CSV show ORDER
  python3 ctl.py CONTROL_CSV check [--project NAME]                   the lead's check after a batch (see below)

What set and setchat may change: status, new_chat_url, model, sent_at, done_at, notes, new_title.
A value with a space in it must be quoted as a whole: "notes=declined part 2", "model=Haiku 5.5".
Use the word now to stamp the current time: sent_at=now, done_at=now.
When a command is rejected it prints NOTHING WAS SAVED and why. Fix the command and run it again.
When a command prints WARNING, the change was saved but something looks wrong: stop and report it.

Statuses:
  pending   not sent yet
  sent      the part was sent; nobody has confirmed the reply yet. Unknown until someone looks at the chat
  done      the reply ended with the part's end marker
  renamed   every part of the new chat is done and the chat carries its final title. The normal finished state
  verified  set by hand, if the lead wants to mark a chat that passed the final check. Counts as finished
  failed    the copy failed. The row waits for the lead; its note says why
  skipped   the owner decided, after the list was built, not to restore this chat. Counts as finished

Plain `next` leaves out every chat that is waiting on the lead: a chat with a failed part, and a chat whose
note starts with REDO or INDEX ONLY. A restore batch can therefore do exactly what `next` lists.
The lead resets a failed chat's rows to pending with a note that starts with "REDO:"; `next --redo` then lists
it for a redo batch on a stronger model. A chat restored as an index keeps its rows failed with a note that
starts with "INDEX ONLY:".

check lists rows left in 'sent', finished rows without a chat URL, one URL recorded for two different new chats,
one new chat recorded under two URLs, new chats that are only partly finished, and notes that do not fit their
status. It prints OK when it finds none. Exit code 1 when something is listed.

summary ends with the time the file was last saved, so a lead can tell whether a sub-agent is still working.

Two commands that arrive together wait for each other, so neither update is lost.
"""
import collections
import datetime
import importlib.util
import os
import re
import sys
import time

COLS = ['order', 'project', 'chat_uuid', 'title', 'created', 'updated', 'group', 'part', 'first_in_chat', 'file',
        'chars', 'endmark', 'companion', 'new_title', 'status', 'new_chat_url', 'model', 'sent_at', 'done_at', 'notes']
STATUSES = ('pending', 'sent', 'done', 'renamed', 'verified', 'failed', 'skipped')
SETTABLE = ('status', 'new_chat_url', 'model', 'sent_at', 'done_at', 'notes', 'new_title')
FINISHED = ('renamed', 'verified', 'skipped')
COPIED = ('done', 'renamed', 'verified')
CHAT_URL = re.compile(r'^https?://\S+/chat/[0-9a-f]{8}-[0-9a-f-]{27}\S*$')
REDO = re.compile(r'^REDO(?:[: ]|$)')
INDEX = re.compile(r'^INDEX ONLY(?:[: ]|$)')
USAGE = "usage: python3 ctl.py CONTROL_CSV summary | next | set | setchat | show | check   (python3 ctl.py -h for details)"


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


def kv(args):
    out = {}
    if not args:
        reject("give at least one key=value, for example status=done")
    for a in args:
        k, sep, v = a.partition('=')
        if not sep:
            reject("expected key=value, got: %s\nA value with a space in it must be quoted as a whole, for example "
                   "\"notes=declined part 2\" or \"model=Haiku 5.5\"." % a)
        if k not in COLS:
            reject("unknown column: %s. Columns that can be set: %s" % (k, ', '.join(SETTABLE)))
        if k not in SETTABLE:
            reject("column %s is written by the build and is not changed here. Columns that can be set: %s"
                   % (k, ', '.join(SETTABLE)))
        if k == 'status' and v not in STATUSES:
            reject("unknown status: %s. Use one of: %s (lower case)" % (v, ', '.join(STATUSES)))
        if k == 'new_chat_url' and v and not CHAT_URL.match(v):
            reject("new_chat_url must be the address of the chat itself (https://claude.ai/chat/<id>), got: %s" % v)
        if k in ('sent_at', 'done_at') and v == 'now':
            v = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        out[k] = v
    return out


def opt(rest, name, default=None):
    if name in rest:
        i = rest.index(name)
        if i + 1 >= len(rest):
            sys.exit("%s needs a value" % name)
        return rest[i + 1]
    return default


def count(rest):
    v = opt(rest, '--n', '10')
    if not v.isdigit() or int(v) < 1:
        sys.exit("--n needs a whole number of chats, got: %s" % v)
    return int(v)


def known_project(rows, proj):
    if proj and not any(r['project'] == proj for r in rows):
        names = sorted({r['project'] for r in rows}, key=str.lower)
        sys.exit('no project named "%s" in the work list. Names are matched exactly. Names in it: %s'
                 % (proj, '; '.join(names)))


def by_chat(rows):
    by = collections.OrderedDict()
    for r in rows:
        by.setdefault((r['chat_uuid'], r['group']), []).append(r)
    return by


def cmd_summary(p, rows):
    per = collections.OrderedDict()
    for r in rows:
        d = per.setdefault(r['project'], collections.Counter())
        d[r['status'] if r['status'] in STATUSES else '_other'] += 1
        chars = int(r['chars']) if r['chars'].isdigit() else 0
        d['_chars'] += chars
        if r['status'] in COPIED:
            d['_done_chars'] += chars
    head = "%-34s %6s %8s %5s %5s %8s %9s %7s %8s %8s" % ('project', 'parts', 'pending', 'sent', 'done', 'renamed',
                                                         'verified', 'failed', 'skipped', '% chars')
    print(head)

    def line(name, d):
        n = sum(v for k, v in d.items() if k != '_chars' and k != '_done_chars')
        pct = 100.0 * d['_done_chars'] / d['_chars'] if d['_chars'] else 0
        return "%-34s %6d %8d %5d %5d %8d %9d %7d %8d %7.1f%%" % (name[:34], n, d['pending'], d['sent'], d['done'],
                                                              d['renamed'], d['verified'], d['failed'], d['skipped'], pct)
    tot = collections.Counter()
    for k, d in per.items():
        print(line(k, d))
        tot.update(d)
    print(line('TOTAL', tot))
    if tot['_other']:
        print("%d row(s) carry a status this script does not know. Run check to list them." % tot['_other'])
    stamps = sorted(s for r in rows for s in (r['sent_at'], r['done_at']) if s)
    saved = os.path.getmtime(p)
    ago = max(0, int((time.time() - saved) // 60))
    print("last saved: %s (%d minute%s ago)   latest sent_at or done_at: %s"
          % (datetime.datetime.fromtimestamp(saved).strftime('%Y-%m-%d %H:%M:%S'), ago, '' if ago == 1 else 's',
             stamps[-1] if stamps else 'none'))


def cmd_next(X, rows, rest):
    proj, n = opt(rest, '--project'), count(rest)
    known_project(rows, proj)
    mode = 'redo' if '--redo' in rest else ('failed' if '--failed' in rest else 'normal')
    shown = held = 0
    for (cu, grp), g in by_chat(rows).items():
        if proj and g[0]['project'] != proj:
            continue
        if all(x['status'] in FINISHED for x in g):
            continue
        has_failed = any(x['status'] == 'failed' for x in g)
        redo = any(REDO.match(x['notes']) for x in g)
        index = any(INDEX.match(x['notes']) for x in g)
        if mode == 'normal' and (has_failed or redo or index):
            held += 1
            continue
        if mode == 'redo' and (not redo or has_failed or index):
            continue
        if mode == 'failed' and (not has_failed or index):
            continue
        if shown >= n:
            continue   # keep going, so that the count of chats held back for the lead is complete
        r0 = g[0]
        print("CHAT %s group %s | project: %s | new title: %s | url: %s"
              % (cu, grp, r0['project'], X.one_line(r0['new_title']), r0['new_chat_url'] or '-'))
        for x in g:
            print("   order %5s | part %-9s | %-8s | %6s chars | %s | file: %s" % (x['order'], x['part'], x['status'],
                                                                             x['chars'], x['endmark'], x['file'])
                  + (" | companion: %s" % x['companion'] if x['companion'] else '')
                  + (" | notes: %s" % X.one_line(x['notes']) if x['notes'] else ''))
        shown += 1
    if not shown:
        print({'normal': 'nothing left', 'redo': 'no chat is marked REDO', 'failed': 'no chat has a failed part that still needs a decision'}[mode]
              + (' in project %s' % proj if proj else ''))
    if mode == 'normal' and held:
        print("(%d chat(s) not listed: they have a failed part or a REDO / INDEX ONLY note. "
              "The lead sees them with next --failed and next --redo.)" % held)


def cmd_check(rows, rest):
    proj = opt(rest, '--project')
    known_project(rows, proj)
    rows = [r for r in rows if not proj or r['project'] == proj]
    problems = []
    for r in rows:
        if r['status'] not in STATUSES:
            problems.append("order %s: unknown status '%s'. It was not set by this script" % (r['order'], r['status']))
        if r['status'] == 'sent':
            problems.append("order %s: still 'sent'. Open %s and look for %s before sending anything again"
                            % (r['order'], r['new_chat_url'] or 'the chat', r['endmark']))
        if r['status'] in COPIED and not r['new_chat_url']:
            problems.append("order %s: status %s but no chat URL recorded" % (r['order'], r['status']))
        if r['new_chat_url'] and not CHAT_URL.match(r['new_chat_url']):
            problems.append("order %s: chat URL does not look like a chat page: %s" % (r['order'], r['new_chat_url']))
        if INDEX.match(r['notes']) and r['status'] != 'failed':
            problems.append("order %s: the note says INDEX ONLY but the status is %s. A chat restored as an index keeps "
                            "its rows failed" % (r['order'], r['status']))
        if REDO.match(r['notes']) and r['status'] in FINISHED:
            problems.append("order %s: the note still says REDO but the status is %s. Clear or reword the note"
                            % (r['order'], r['status']))
    owners = collections.defaultdict(set)
    urls = collections.defaultdict(set)
    states = collections.defaultdict(set)
    for r in rows:
        key = (r['chat_uuid'], r['group'])
        states[key].add(r['status'])
        if r['new_chat_url'] and r['status'] != 'failed':
            owners[r['new_chat_url']].add(key)
            urls[key].add(r['new_chat_url'])
    for u, keys in owners.items():
        if len(keys) > 1:
            problems.append("one URL recorded for %d different new chats: %s -> %s"
                            % (len(keys), u, "; ".join("%s group %s" % k for k in sorted(keys))))
    for key, us in urls.items():
        if len(us) > 1:
            problems.append("chat %s group %s is recorded under %d URLs: %s" % (key[0], key[1], len(us), ", ".join(sorted(us))))
    for key, st in states.items():
        if 'failed' in st:
            continue  # counted below; a failed chat waits for a redo or stays as an index
        if len(st) > 1 and not st <= set(FINISHED):
            problems.append("chat %s group %s is partly finished: %s" % (key[0], key[1], ", ".join(sorted(st))))
        elif st == {'done'}:
            problems.append("chat %s group %s is copied but not renamed yet" % key)
    finished = sum(1 for st in states.values() if st <= set(FINISHED))
    print("new chats: %d   finished: %d   distinct chat URLs: %d" % (len(states), finished, len(owners)))
    failed = [r for r in rows if r['status'] == 'failed']
    if failed:
        redo = sum(1 for r in failed if REDO.match(r['notes']))
        index = sum(1 for r in failed if INDEX.match(r['notes']))
        print("failed parts: %d in %d new chats (notes start with REDO: %d, with INDEX ONLY: %d, other: %d)"
              % (len(failed), len({(r['chat_uuid'], r['group']) for r in failed}), redo, index, len(failed) - redo - index))
    if not problems:
        print('OK: nothing to look at')
        return 0
    print("%d thing(s) to look at:" % len(problems))
    for p in problems:
        print('  -', p)
    return 1


def url_warning(rows, hit, upd):
    """A chat URL that another new chat already uses means a part went into the wrong chat."""
    url = upd.get('new_chat_url')
    if not url:
        return
    mine = {(r['chat_uuid'], r['group']) for r in hit}
    other = sorted({(r['chat_uuid'], r['group'], r['order']) for r in rows
                    if r['new_chat_url'] == url and (r['chat_uuid'], r['group']) not in mine and r['status'] != 'failed'})
    if other:
        print("WARNING: this chat URL is already recorded for another new chat (%s group %s, order %s). Two different "
              "chats cannot share one URL. If a part was sent into the wrong chat, stop and report it."
              % (other[0][0], other[0][1], other[0][2]))


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(USAGE)
    X = lib()
    p, cmd, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd not in ('summary', 'next', 'set', 'setchat', 'show', 'check'):
        sys.exit("unknown command: %s\n%s" % (cmd, USAGE))
    if not os.path.isfile(p):
        sys.exit("no work list at %s. The first argument is the path of control.csv." % p)
    if cmd == 'set':
        if not rest:
            reject("set needs an ORDER and at least one key=value")
        order, upd = rest[0], kv(rest[1:])
        with X.locked(p):
            cols, rows = X.read_csv(p, COLS)
            hit = [r for r in rows if r['order'] == order]
            if not hit:
                reject("no row with order %s" % order)
            hit[0].update(upd)
            X.write_csv(p, cols, rows)
        print("updated order %s: %s" % (order, ', '.join("%s=%s" % kv_ for kv_ in upd.items())))
        url_warning(rows, hit, upd)
        return
    if cmd == 'setchat':
        if len(rest) < 3:
            reject('setchat needs CHAT_UUID, GROUP and at least one key=value. The group must be quoted: "1 of 1"')
        cu, grp, upd = rest[0], rest[1], kv(rest[2:])
        with X.locked(p):
            cols, rows = X.read_csv(p, COLS)
            hit = [r for r in rows if r['chat_uuid'] == cu and r['group'] == grp]
            if not hit:
                reject('no rows for chat %s group "%s". The first value is the OLD chat ID from the CHAT line; the '
                       'group looks like "1 of 1" and must be quoted' % (cu, grp))
            for r in hit:
                r.update(upd)
            X.write_csv(p, cols, rows)
        print("updated %d rows: %s" % (len(hit), ', '.join("%s=%s" % kv_ for kv_ in upd.items())))
        url_warning(rows, hit, upd)
        return
    cols, rows = X.read_csv(p, COLS)
    if cmd == 'summary':
        cmd_summary(p, rows)
    elif cmd == 'next':
        cmd_next(X, rows, rest)
    elif cmd == 'show':
        if not rest:
            sys.exit('show needs an ORDER')
        hit = [r for r in rows if r['order'] == rest[0]]
        if not hit:
            sys.exit("no row with order %s" % rest[0])
        for k in cols:
            print("%s: %s" % (k, hit[0][k]))
    elif cmd == 'check':
        sys.exit(cmd_check(rows, rest))


if __name__ == '__main__':
    main()
