#!/usr/bin/env python3
"""Read and update the memory import plan (mem_plan.csv, written by build_mem_plan.py).

  python3 memplan.py PLAN_CSV summary
  python3 memplan.py PLAN_CSV next [--scope NAME] [--n 3]     next messages with a file that has no result yet
  python3 memplan.py PLAN_CSV set FILE key=value [...]         update one row; FILE is the row's file column
  python3 memplan.py PLAN_CSV setmsg MSG key=value [...]       update every row of one message number

What set and setmsg may change: status, chat_url, notes.
Statuses: saved, held, conflict, failed (see the memory import procedure). An empty status means not done yet.
A value with a space in it must be quoted as a whole: "notes=4,210 bytes, 4,180 without stamps".
When a command is rejected it prints NOTHING WAS SAVED and why. Two commands that arrive together wait for each
other, so neither update is lost.
"""
import collections
import importlib.util
import os
import sys

NEED = ["msg", "scope", "url", "file", "bytes", "status", "chat_url", "notes"]   # every plan has these; newer ones also carry content_bytes and plain_bytes
STATUSES = ('', 'saved', 'held', 'conflict', 'failed')
SETTABLE = ('status', 'chat_url', 'notes')
USAGE = "usage: python3 memplan.py PLAN_CSV summary | next | set | setmsg   (python3 memplan.py -h for details)"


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
        reject("give at least one key=value, for example status=saved")
    for a in args:
        k, sep, v = a.partition('=')
        if not sep:
            reject("expected key=value, got: %s\nA value with a space in it must be quoted as a whole, for example "
                   "\"notes=held: one line needs consent\"." % a)
        if k not in SETTABLE:
            reject("only these columns can be set: %s (got %s)" % (', '.join(SETTABLE), k))
        if k == 'status' and v not in STATUSES:
            reject("unknown status: %s. Use one of: saved, held, conflict, failed" % v)
        if k == 'chat_url' and v and '/chat/' not in v:
            reject("chat_url must be the address of the chat itself (https://claude.ai/chat/<id>), got: %s" % v)
        out[k] = v
    return out


def opt(rest, name, default=None):
    if name in rest:
        i = rest.index(name)
        if i + 1 >= len(rest):
            sys.exit("%s needs a value" % name)
        return rest[i + 1]
    return default


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(USAGE)
    X = lib()
    p, cmd, rest = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd not in ('summary', 'next', 'set', 'setmsg'):
        sys.exit("unknown command: %s\n%s" % (cmd, USAGE))
    if not os.path.isfile(p):
        sys.exit("no plan at %s. The first argument is the path of mem_plan.csv." % p)
    if cmd in ('set', 'setmsg'):
        if not rest:
            reject("%s needs %s and at least one key=value" % (cmd, 'a FILE' if cmd == 'set' else 'a message number'))
        key, upd = rest[0], kv(rest[1:])
        with X.locked(p):
            cols, rows = X.read_csv(p, NEED, 'memory plan')
            hit = [r for r in rows if (r['file'] if cmd == 'set' else r['msg']) == key]
            if not hit:
                reject("no row with %s %s" % ('file' if cmd == 'set' else 'msg', key))
            for r in hit:
                r.update(upd)
            X.write_csv(p, cols, rows)
        print("updated %d row(s): %s" % (len(hit), ', '.join("%s=%s" % x for x in upd.items())))
        return
    cols, rows = X.read_csv(p, NEED, 'memory plan')
    if cmd == 'summary':
        per = collections.OrderedDict()
        for r in rows:
            per.setdefault(r['scope'], collections.Counter())[r['status'] or 'to do'] += 1
        print("%-40s %6s %6s %6s %5s %9s %7s" % ('scope', 'files', 'to do', 'saved', 'held', 'conflict', 'failed'))
        tot = collections.Counter()
        for scope, c in per.items():
            print("%-40s %6d %6d %6d %5d %9d %7d" % (scope[:40], sum(c.values()), c['to do'], c['saved'], c['held'], c['conflict'], c['failed']))
            tot.update(c)
        print("%-40s %6d %6d %6d %5d %9d %7d" % ('TOTAL', sum(tot.values()), tot['to do'], tot['saved'], tot['held'], tot['conflict'], tot['failed']))
        other = sorted({r['status'] for r in rows} - set(STATUSES))
        if other:
            print("rows with a status this script does not know: %s" % ', '.join(other))
    else:
        scope = opt(rest, '--scope')
        n = opt(rest, '--n', '3')
        if not n.isdigit() or int(n) < 1:
            sys.exit("--n needs a whole number of messages, got: %s" % n)
        if scope and not any(r['scope'] == scope for r in rows):
            sys.exit('no scope named "%s" in the plan. Scopes in it: %s' % (scope, '; '.join(sorted({r['scope'] for r in rows}))))
        by = collections.OrderedDict()
        for r in rows:
            by.setdefault(r['msg'], []).append(r)
        shown = 0
        for m, g in by.items():
            if (scope and g[0]['scope'] != scope) or all(r['status'] for r in g):
                continue
            if shown >= int(n):
                break
            print("MESSAGE %s | scope: %s | url: %s | %d file(s)" % (m, g[0]['scope'], g[0]['url'], len(g)))
            for r in g:
                size = ('content %s bytes, %s without source stamps' % (r['content_bytes'], r['plain_bytes'])
                        if r.get('content_bytes') and r.get('plain_bytes') else '%s bytes with its wrapper' % r['bytes'])
                print("   file: %s | %s | status: %s" % (r['file'], size, r['status'] or '-'))
            shown += 1
        if not shown:
            print('nothing left' + (' in scope %s' % scope if scope else ''))


if __name__ == '__main__':
    main()
