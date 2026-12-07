#!/usr/bin/env python3
"""Compare two Claude exports of the same account (older first, newer second) and write a short report.

Usage: python3 compare_exports.py OLD_ROOT NEW_ROOT [REPORT_MD]

Each ROOT is a folder made by unpack_export.py (one sub-folder per category).
Use it to see what changed between a first export and the final one, and later to pick up project files that
scheduled tasks kept writing after the export the restore was built from.
Read-only. A category missing from either export is reported and skipped.
"""
import importlib.util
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


def load(X, root):
    parts = X.find_parts(root)
    if not any(parts.values()):
        sys.exit("no export found under %s. Give the folder made by unpack_export.py." % root)
    convs = {c['uuid']: c for c in X.load_conversations(parts['conversations'])} if parts['conversations'] else None
    projects = {p['uuid']: p for p in X.load_projects(parts['projects'])} if parts['projects'] else None
    routines = {str(r.get('routine_id') or r.get('id') or r.get('name')): r for r in X.load_routines(parts['routines'])} if parts['routines'] else None
    mem = {m['path']: m for m in X.load_memories(parts['memories'])['memory_files']} if parts['memories'] else None
    return convs, projects, routines, mem


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    old_root, new_root = sys.argv[1], sys.argv[2]
    out = sys.argv[3] if len(sys.argv) > 3 else ''
    X = lib()
    if os.path.abspath(old_root) == os.path.abspath(new_root):
        sys.exit("the two folders are the same: %s" % old_root)
    oc, op, ort, om = load(X, old_root)
    nc, np_, nrt, nm = load(X, new_root)
    L = []

    def p(s=''):
        L.append(s)

    def name(d):
        return (d.get('name') or '').strip() or '(untitled)'

    p('# Export comparison')
    p()
    p(f'Older export: {old_root}')
    p(f'Newer export: {new_root}')
    p()
    p('## Chats')
    if oc is None or nc is None:
        p('- not compared: conversations.json is missing from ' + ('both exports' if oc is None and nc is None else 'the older export' if oc is None else 'the newer export'))
    else:
        gone = [u for u in oc if u not in nc]
        new = [u for u in nc if u not in oc]
        changed = [u for u in nc if u in oc and (nc[u].get('updated_at') != oc[u].get('updated_at')
                                                 or len(nc[u].get('chat_messages') or []) != len(oc[u].get('chat_messages') or []))]
        p(f'- older: {len(oc)}   newer: {len(nc)}   removed since older: {len(gone)}   new: {len(new)}   changed: {len(changed)}')
        p()
        p('### Removed since the older export (not restored unless the owner says so)')
        for u in sorted(gone, key=lambda u: oc[u].get('created_at') or ''):
            p(f"- {(oc[u].get('created_at') or '')[:10]} | {name(oc[u])[:80]} | {u}")
        p()
        p('### New in the newer export')
        for u in sorted(new, key=lambda u: nc[u].get('created_at') or ''):
            p(f"- {(nc[u].get('created_at') or '')[:10]} | {name(nc[u])[:80]} | {u}")
        p()
        p('### Changed (continued since the older export)')
        for u in sorted(changed, key=lambda u: nc[u].get('updated_at') or ''):
            p(f"- {name(nc[u])[:80]} | messages {len(oc[u].get('chat_messages') or [])} -> {len(nc[u].get('chat_messages') or [])} | {u}")
    p()
    p('## Projects')
    if op is None or np_ is None:
        p('- not compared: the projects part is missing from one of the exports')
    else:
        pg = [u for u in op if u not in np_]
        pn = [u for u in np_ if u not in op]
        p(f'- older: {len(op)}   newer: {len(np_)}   removed: {len(pg)}   new: {len(pn)}')
        for u in pg:
            p(f"- REMOVED: {name(op[u])} | {u} | docs {len(op[u].get('docs') or [])}")
        for u in pn:
            p(f"- NEW: {name(np_[u])} | {u} | docs {len(np_[u].get('docs') or [])}")
        for u in np_:
            if u in op:
                oa = {str(d.get('filename')): d.get('content') or '' for d in X.dicts(op[u].get('docs'))}
                nb = {str(d.get('filename')): d.get('content') or '' for d in X.dicts(np_[u].get('docs'))}
                diff = [f"{k}: {len(oa[k]) if k in oa else '-'} -> {len(nb[k]) if k in nb else '-'} chars"
                        for k in sorted(set(oa) | set(nb), key=str) if oa.get(k) != nb.get(k)]
                ins = (op[u].get('prompt_template') or '') != (np_[u].get('prompt_template') or '')
                if diff or ins:
                    p(f"- CHANGED: {name(np_[u])}" + (' | instructions changed' if ins else ''))
                    for d in diff:
                        p(f"    - {d}")
    p()
    p('## Scheduled tasks (enabled)')
    if ort is None or nrt is None:
        p('- not compared: routines.json is missing from one of the exports')
    else:
        oe = {k: v for k, v in ort.items() if X.is_enabled(v)}
        ne = {k: v for k, v in nrt.items() if X.is_enabled(v)}
        p(f'- older enabled: {len(oe)}   newer enabled: {len(ne)}')
        for k, v in ne.items():
            if k not in ort:
                tag = 'NEW'
            elif ort[k].get('prompt') != v.get('prompt') or ort[k].get('schedule') != v.get('schedule'):
                tag = 'prompt or schedule changed'
            else:
                tag = 'same'
            p(f"- {v.get('name')} | {X.schedule_text(v.get('schedule')) or 'no schedule'} | {k} | {tag}")
        for k, v in oe.items():
            if k not in ne:
                p(f"- NO LONGER ENABLED: {v.get('name')} | {k}")
    p()
    p('## Memory files')
    if om is None or nm is None:
        p('- not compared: the memories part is missing from one of the exports')
    else:
        mg = [k for k in om if k not in nm]
        mn = [k for k in nm if k not in om]
        mc = [k for k in nm if k in om and nm[k].get('content') != om[k].get('content')]
        p(f'- older: {len(om)}   newer: {len(nm)}   removed: {len(mg)}   new: {len(mn)}   changed: {len(mc)}')
        for k in mg:
            p(f'- REMOVED: {k}')
        for k in mn:
            p(f'- NEW: {k}')
        for k in mc:
            p(f'- CHANGED: {k}')
    text = '\n'.join(L) + '\n'
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
    print('\n'.join(L[:14]))
    if len(L) > 14:
        print('...')
    print(f'report lines: {len(L)}' + (f' written to {out}' if out else ' (give a third argument to save the full report)'))


if __name__ == '__main__':
    main()
