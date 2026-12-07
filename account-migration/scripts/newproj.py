#!/usr/bin/env python3
"""Record the projects created in the DESTINATION account (new_projects.json).

  python3 newproj.py NEW_PROJECTS_JSON add "PROJECT NAME" PROJECT_URL [--package PACKAGE_DIR] [--note TEXT] [--force]
  python3 newproj.py NEW_PROJECTS_JSON list [--packages PACKAGES_DIR]
  python3 newproj.py NEW_PROJECTS_JSON describe PACKAGE_DIR

add       records one project right after it is created: its exact name and the URL of its page
          (https://claude.ai/project/<id>). With --package, the old project's ID and description are copied from
          that package's package.json; give it whenever the project has a package, because the memory plan and
          the final checks use the old ID to keep two projects of the same name apart. A name that is already
          recorded with another URL is refused unless --force, and a URL is never recorded for two names.
list      prints what is recorded. With --packages, also lists packaged projects that have no entry yet.
describe  prints the name and the description of a packaged project, for typing into the new project's form.

The file is {"<project name>": {"url": ..., "old_uuid": ..., "created": ..., "note": ...}}. The memory plan,
the scheduled-task pack and the final checks read it, so the name must match the old project's name exactly.
"""
import datetime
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


def opt(a, name, default=None):
    if name in a:
        i = a.index(name)
        if i + 1 >= len(a):
            sys.exit("%s needs a value" % name)
        v = a[i + 1]
        del a[i:i + 2]
        return v
    return default


def package_json(X, package):
    pj = os.path.join(package, 'package.json')
    if not os.path.isfile(pj):
        sys.exit("no package.json in %s. Give the folder of one project's package." % package)
    pk = X.load_json(pj)
    if not isinstance(pk, dict) or not pk.get('project'):
        sys.exit("%s is not a project package file" % pj)
    return pk


def main():
    if len(sys.argv) > 1 and sys.argv[1] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0)
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    X = lib()
    p, cmd, a = sys.argv[1], sys.argv[2], sys.argv[3:]
    if cmd == 'describe':
        if len(a) != 1:
            sys.exit('describe needs one PACKAGE_DIR')
        pk = package_json(X, a[0])
        print("name: %s" % pk['project'])
        print("description (%d characters, between the lines):" % len(pk.get('description') or ''))
        print('-----')
        print(pk.get('description') or '')
        print('-----')
        return
    d = X.load_recorded(p) if os.path.exists(p) else {}
    if cmd == 'add':
        with X.locked(p):
            d = X.load_recorded(p) if os.path.exists(p) else {}
            force = '--force' in a
            if force:
                a.remove('--force')
            package, note = opt(a, '--package'), opt(a, '--note', '')
            if len(a) != 2:
                sys.exit('NOTHING WAS SAVED: add needs "PROJECT NAME" and PROJECT_URL')
            name, url = a[0], a[1].strip()
            if name != name.strip() or not name:
                sys.exit('NOTHING WAS SAVED: the project name has a leading or trailing space, or is empty')
            if not X.project_id(url):
                sys.exit("NOTHING WAS SAVED: this is not the address of a project page (https://claude.ai/project/<id>): %s" % url)
            if name in d and d[name].get('url') != url and not force:
                sys.exit('REFUSED: "%s" is already recorded with %s. Pass --force to replace it.' % (name, d[name].get('url')))
            other = [k for k, v in d.items() if k != name and X.project_id(v.get('url')) == X.project_id(url)]
            if other:
                sys.exit('REFUSED: this URL is already recorded for "%s".' % other[0])
            entry = dict(d.get(name) or {})          # keep what an earlier add recorded (old_uuid, description)
            entry.update({'url': url, 'created': datetime.datetime.now().strftime('%Y-%m-%d %H:%M')})
            if note or 'note' not in entry:
                entry['note'] = note
            if package:
                pk = package_json(X, package)
                if pk.get('project') != name:
                    sys.exit('REFUSED: the package is for "%s", not "%s". The names must match exactly.' % (pk.get("project"), name))
                if entry.get('old_uuid') and pk.get('old_uuid') and entry['old_uuid'] != pk['old_uuid'] and not force:
                    sys.exit('REFUSED: "%s" is already recorded for another old project of the same name (%s). Two old projects '
                             'that share a name cannot both be recorded; see the note on shared names.' % (name, entry['old_uuid']))
                entry['old_uuid'] = pk.get('old_uuid', '')
                entry['description'] = pk.get('description', '')
            d[name] = entry
            os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
            tmp = '%s.%d.tmp' % (p, os.getpid())
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(d, f, indent=1, ensure_ascii=True)
            os.replace(tmp, p)
        print('recorded "%s" -> %s   (%d projects recorded)' % (name, url, len(d)))
        if not entry.get('old_uuid'):
            print('note: no old project ID is recorded for it. If the project has a package, run add again with --package.')
    elif cmd == 'list':
        packages = opt(a, '--packages')
        for name in sorted(d, key=str.lower):
            print("%-40s %s" % (name[:40], d[name].get('url', '')))
        print("%d projects recorded" % len(d))
        if packages:
            missing = []
            for pdir, pk in X.packages(packages):
                entry, _ = X.recorded_for(d, pk['project'], pk.get('old_uuid') or '')
                if entry is None:
                    missing.append("%s (package folder %s)" % (pk['project'], os.path.basename(pdir)))
            print("packaged projects without an entry: %d" % len(missing))
            for nm in missing:
                print('  -', nm)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
