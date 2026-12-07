#!/usr/bin/env python3
"""Build the folder relink checklist from the mapping page files.

Usage: python3 build_folder_checklist.py PAGES_DIR OUT_MD [--projects NEW_PROJECTS_JSON] [--cut 100]

Linked folders belong to the desktop app's sign-in. They are not in the export and no prompt or browser tool
can create the links: the owner links each one in the desktop app after it is signed in to the destination
account. This script turns the "linked_folders" lists read from the old project pages into a checklist of
exact paths, one section per project.

A path is marked CHECK when it may be incomplete: project pages cut long paths off (at 100 characters in the
tested run), so a path of exactly --cut characters, or one that ends in an ellipsis, needs the full path from
a chat in the old project (owner prompt "Folder list") or from the folder names on the computer.
The script does not look at the folders themselves, and it does not write over an existing checklist (the owner
may have ticked boxes in it): build to a new name.
"""
import argparse
import importlib.util
import os
import sys

ELLIPSIS = chr(0x2026)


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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('pages_dir')
    ap.add_argument('out_md')
    ap.add_argument('--projects', default='', help='new_projects.json, to print each destination project URL')
    ap.add_argument('--cut', type=int, default=100)
    a = ap.parse_args()
    X = lib()
    if os.path.exists(a.out_md):
        sys.exit("REFUSED: %s exists. A checklist is not written over (the owner may have ticked boxes in it). Build to a new name." % a.out_md)
    if not os.path.isdir(a.pages_dir):
        sys.exit("not a folder: %s" % a.pages_dir)
    recorded = X.load_recorded(a.projects) if a.projects else {}
    per, pages = {}, 0
    for f in X.json_files(a.pages_dir):
        d, why = X.try_json(f)
        if why:
            sys.exit("cannot read the page file %s (%s). Fix or remove it, then run again. Nothing was written." % (f, why))
        if not (isinstance(d, dict) and isinstance(d.get('project'), str) and d['project'].strip()):
            continue
        pages += 1
        if isinstance(d.get('linked_folders'), list) and d['linked_folders']:
            per.setdefault(d['project'], [])
            for x in d['linked_folders']:
                path = (x.get('path') if isinstance(x, dict) else x) or ''
                path = X.one_line(X.fix_text(path)) if isinstance(path, str) else ''
                if path and path not in per[d['project']]:
                    per[d['project']].append(path)
    if not pages:
        sys.exit("no project page file (a JSON object with a \"project\" name) in %s. Nothing was written." % a.pages_dir)
    L = ['# Folder relink checklist', '',
         'Link these in the Claude desktop app, signed in to the destination account: open the project, add each folder '
         'with the exact path below, and tick it off. Do this before the project\'s scheduled tasks are recreated.', '']
    total = checks = 0
    for name in sorted(per, key=str.lower):
        url = (recorded.get(name) or {}).get('url') or ''
        L.append(f'## {name} ({len(per[name])})')
        L.append('')
        if url:
            L.append(f'Destination project: {url}')
            L.append('')
        elif recorded:
            L.append('CHECK: no project with this name is recorded in the destination account.')
            L.append('')
        for path in per[name]:
            total += 1
            flag = ''
            if len(path) == a.cut or path.rstrip().endswith((ELLIPSIS, '...')):
                checks += 1
                flag = f'  **CHECK: may be cut off at {a.cut} characters. Get the full path before linking.**'
            L.append(f'- [ ] `{path}`{flag}')
        L.append('')
    L.append('## Notes for the owner')
    L.append('')
    L.append('- A folder that no longer exists under its recorded name, or an old and a new version of one folder both linked, '
             'is your call. Nothing here was checked against the computer.')
    L.append('- Scheduled tasks need these permanent project links. A chat can ask for a folder for itself, but that lasts only for that chat.')
    X.write_text(a.out_md, '\n'.join(L) + '\n')
    print(f'{total} folders across {len(per)} projects ({pages} project pages read) -> {a.out_md}   paths to check: {checks}')


if __name__ == '__main__':
    main()
