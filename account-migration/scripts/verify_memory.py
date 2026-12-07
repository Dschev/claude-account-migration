#!/usr/bin/env python3
"""Check the memory files in the DESTINATION account against the memory files that were packaged for it.

Usage: python3 verify_memory.py PACKAGES_DIR DEST_MEMORIES NEW_PROJECTS_JSON [--report report.csv]

PACKAGES_DIR       folder made by build_project_packages.py
DEST_MEMORIES      the memories part of an export of the destination account (a folder, or one JSON file)
NEW_PROJECTS_JSON  new_projects.json, which gives each project's ID in the destination account

For every packaged memory file the script looks for the file at the same path in the destination account
(project memory under /projects/<destination project ID>/, account memory at its own path) and compares it
with the text between the BEGIN FILE and END FILE lines of the packaged copy. Results:
  identical        same text
  same text        same after removing bracketed source stamps such as [s:1a2b3c] at the ends of lines and
                   ignoring whitespace at the ends of lines. The destination account keeps such stamps as its
                   own metadata, so this is the expected result for most files
  DIFFERENT        the text differs. The number of differing lines is given so small changes can be told from
                   large ones (the saving chat may, for example, have touched a line of the header)
  MISSING          no file at that path in the destination account
  not planned      the project has no entry in NEW_PROJECTS_JSON, so its memory was never sent
Files in the destination account that match no packaged file are listed as notes.
Exit code 0 means something was checked and nothing is DIFFERENT or MISSING.

Note: this script was written for the skill after the first migration. It has been run on one real destination
export, two days after that migration's switch: of 166 files sent, 164 came back identical or same text, and 2 were
DIFFERENT because the new account had gone on using them (a scheduled task changed one line of one file; a chat
that set up scheduled tasks rewrote the other).
Treat a wall of DIFFERENT results as a reason to read two files by hand before concluding anything.
"""
import argparse
import difflib
import importlib.util
import os
import re
import sys

STAMP = re.compile(r'[ \t]*\[s:[^\]\n]*\][ \t]*$', re.M)
BEGIN, END = '===== BEGIN FILE =====\n', '===== END FILE =====\n'


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def unwrap(path):
    try:
        with open(path, encoding='utf-8', newline='') as f:
            t = f.read().replace('\r\n', '\n')
    except OSError:
        return None
    i, j = t.find(BEGIN), t.rfind(END)
    if i < 0 or j < 0 or j < i:
        return None
    return t[i + len(BEGIN):j]


def soft(t):
    t = STAMP.sub('', t.replace('\r\n', '\n').replace('\r', '\n'))
    return "\n".join(l.rstrip() for l in t.split('\n')).strip()


def compare(src, got):
    if src.rstrip('\n') == got.replace('\r\n', '\n').rstrip('\n'):
        return 'identical', ''
    a, b = soft(src), soft(got)
    if a == b:
        return 'same text', ''
    al, bl = a.split('\n'), b.split('\n')
    sm = difflib.SequenceMatcher(None, al, bl, autojunk=False)
    same = sum(blk.size for blk in sm.get_matching_blocks())
    return 'DIFFERENT', f'{max(len(al), len(bl)) - same} of {max(len(al), len(bl))} lines differ'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('packages')
    ap.add_argument('dest_memories')
    ap.add_argument('new_projects')
    ap.add_argument('--report', default='')
    a = ap.parse_args()
    X = lib()
    dest = {m['path']: (m.get('content') if isinstance(m.get('content'), str) else '') for m in X.load_memories(a.dest_memories)['memory_files']}
    recorded = X.load_recorded(a.new_projects)
    pkgs = X.packages(a.packages)
    acc_json = os.path.join(a.packages, '_account_memory', 'account_memory.json')
    if not pkgs and not os.path.exists(acc_json):
        sys.exit("NOTHING CHECKED: no project package and no _account_memory folder under %s" % a.packages)
    rows, used = [], set()

    def check(scope, target_path, disk_path):
        src = unwrap(disk_path)
        if src is None:
            rows.append({'scope': scope, 'path': target_path, 'result': 'DIFFERENT',
                         'detail': 'the packaged copy cannot be read or has no BEGIN/END lines: %s' % disk_path})
            return
        if target_path not in dest:
            rows.append({'scope': scope, 'path': target_path, 'result': 'MISSING', 'detail': ''})
            return
        used.add(target_path)
        res, detail = compare(src, dest[target_path])
        rows.append({'scope': scope, 'path': target_path, 'result': res, 'detail': detail})

    for pdir, pk in pkgs:
        if not pk.get('memory'):
            continue
        name = pk['project']
        entry, why = X.recorded_for(recorded, name, pk.get('old_uuid') or '')
        pid = X.project_id(entry.get('url')) if entry else ''
        for e in pk['memory']:
            disk = os.path.join(pdir, e.get('disk') or ('memory/' + e['target'] + '.restore.md'))
            if entry is None:
                rows.append({'scope': name, 'path': e['target'], 'result': 'not planned', 'detail': why})
            elif not pid:
                rows.append({'scope': name, 'path': e['target'], 'result': 'MISSING',
                             'detail': 'the URL recorded for this project in new_projects.json holds no project ID'})
            else:
                check(name, "/projects/%s/%s" % (pid, e['target']), disk)
    if os.path.exists(acc_json):
        for e in X.load_json(acc_json):
            disk = os.path.join(a.packages, '_account_memory', e.get('disk') or (e['target'].lstrip('/') + '.restore.md'))
            check('(account)', e['target'], disk)
    extra = sorted(p for p in dest if p not in used)
    c = {}
    for r in rows:
        c[r['result']] = c.get(r['result'], 0) + 1
    if a.report:
        X.write_csv(a.report, ['scope', 'path', 'result', 'detail'],
                    rows + [{'scope': '', 'path': p, 'result': 'extra', 'detail': 'in the destination account, not in the packages'} for p in extra],
                    backup=False)
    print(f"memory files packaged: {len(rows)}   " + "   ".join(f"{k}: {v}" for k, v in sorted(c.items())))
    for r in rows:
        if r['result'] in ('DIFFERENT', 'MISSING'):
            print(f"  {r['result']:9} {r['scope'][:28]:28} {r['path']}  {r['detail']}")
    np_ = [r for r in rows if r['result'] == 'not planned']
    if np_:
        scopes = sorted({r['scope'] for r in np_})
        print(f"NOT PLANNED: {len(np_)} files of {len(scopes)} project(s) were never sent, because no destination project is recorded "
              "for them: " + ", ".join(scopes))
    print(f"files in the destination account that match no packaged file: {len(extra)}")
    for p in extra[:40]:
        print('  -', p)
    if len(extra) > 40:
        print(f'  ... and {len(extra) - 40} more')
    if a.report:
        print(f"report written to {a.report}")
    bad = c.get('DIFFERENT', 0) + c.get('MISSING', 0)
    if not any(r['result'] != 'not planned' for r in rows):
        sys.exit("NOTHING CHECKED: no packaged memory file could be compared with the destination export.")
    sys.exit(0 if bad == 0 else 1)


if __name__ == '__main__':
    main()
