#!/usr/bin/env python3
"""Check that every project file and every project's instructions in the DESTINATION account match what was packaged.

Usage: python3 verify_docs.py PACKAGES_DIR DEST_PROJECTS [--projects NEW_PROJECTS_JSON] [--report report.csv]

PACKAGES_DIR   folder made by build_project_packages.py (one folder per project with package.json)
DEST_PROJECTS  the projects part of an export of the destination account (a folder of JSON files, or one file)
--projects     new_projects.json. With it, each project is matched by the ID in its recorded URL. Without it,
               projects are matched by name. Give it whenever it exists.

Results per file:
  identical          the same text, character for character
  same text          the same after ignoring line endings, spaces at the ends of lines and blank lines at the
                     start and end of the file
  DIFFERENT          the text differs
  MISSING            not in the destination project (or the destination project itself is missing)
  MOVED TO ROOT      a claude/ file that is not at its path but sits at the top level with the same text
                     (this happens when a large file had to be uploaded through the project page). Anything
                     that reads the file by its old path, such as a scheduled-task prompt, needs the new path
  original re-added  the package held only the text of a PDF or Office file, and the destination project has a
                     file under the original name. The note says whether its text matches the packaged text
  not planned        the project has no entry in NEW_PROJECTS_JSON, so nothing of it was sent
Each project's instructions are checked the same way, as the path "(instructions)".
Extra files in the destination project that were not in the package are listed as notes, not failures.
Exit code 0 means something was checked and nothing is DIFFERENT or MISSING.

Note: this check has been run on one real destination export, two days after that migration's switch: 160 packaged
files and instructions, 159 identical and 1 moved to the project's top level, nothing missing.
"""
import argparse
import hashlib
import importlib.util
import os
import sys

ORDER = ['identical', 'same text', 'DIFFERENT', 'MISSING', 'MOVED TO ROOT', 'original re-added']


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def soft(t):
    lines = [l.rstrip() for l in t.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


def compare(src, got):
    if got == src:
        return 'identical'
    if soft(got) == soft(src):
        return 'same text'
    return 'DIFFERENT'


def read_exact(path):
    with open(path, 'rb') as f:
        b = f.read()
    return b.decode('utf-8', 'replace'), hashlib.sha256(b).hexdigest()


class Docs:
    """The files of one destination project. Several files may carry one name; each is matched once."""

    def __init__(self, X, project):
        self.items = [(str(d.get('filename') or ''), d.get('content') if isinstance(d.get('content'), str) else '')
                      for d in X.dicts(project.get('docs'))] if project else []
        self.used = set()

    def take(self, name, src, must_match=False):
        """Index of an unused file called `name`: one with the same text if there is one, else the first."""
        cands = [i for i, (n, _) in enumerate(self.items) if n == name and i not in self.used]
        for i in cands:
            if compare(src, self.items[i][1]) != 'DIFFERENT':
                return i
        return None if (must_match or not cands) else cands[0]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('packages')
    ap.add_argument('dest_projects')
    ap.add_argument('--projects', default='', help='new_projects.json')
    ap.add_argument('--report', default='')
    a = ap.parse_args()
    X = lib()
    dest = X.load_projects(a.dest_projects)
    if not dest:
        sys.exit("NOTHING CHECKED: no projects found in " + a.dest_projects)
    pkgs = X.packages(a.packages)
    if not pkgs:
        sys.exit("NOTHING CHECKED: no project package (a folder with package.json) under %s" % a.packages)
    by_name, by_id = {}, {}
    for p in dest:
        by_name.setdefault((p.get('name') or '').strip(), []).append(p)
        by_id[p['uuid']] = p
    recorded = X.load_recorded(a.projects) if a.projects else None
    rows, bad, unplanned = [], 0, []
    print("%-34s %5s %9s %9s %9s %7s %5s %8s %5s" % ('project', 'files', 'identical', 'same text', 'DIFFERENT', 'MISSING', 'moved',
                                                    're-added', 'extra'))
    for pdir, pk in pkgs:
        name = pk['project']
        exp = list(pk.get('root') or []) + list(pk.get('claude') or [])
        target, note, planned = None, '', True
        if recorded is not None:
            entry, why = X.recorded_for(recorded, name, pk.get('old_uuid') or '')
            if entry is None:
                planned, note = False, why
            else:
                pid = X.project_id(entry.get('url'))
                if pid in by_id:
                    target = by_id[pid]
                elif pid:
                    note = 'the project ID recorded in new_projects.json is not in the destination export'
                else:
                    note = 'the URL recorded in new_projects.json holds no project ID'
        else:
            cands = by_name.get(name, [])
            if len(cands) == 1:
                target = cands[0]
            elif not cands:
                note = 'no project with this name in the destination export'
            else:
                note = '%d projects with this name in the destination export; pass --projects to tell them apart' % len(cands)
        ins_path = os.path.join(pdir, 'instructions.txt')
        ins = read_exact(ins_path)[0] if os.path.isfile(ins_path) else ''
        if not planned:
            unplanned.append(name)
            rows.append({'project': name, 'path': '(project)', 'expected_chars': '', 'found_chars': '', 'result': 'not planned',
                         'note': '%s; %d files and %d characters of instructions were packaged' % (note, len(exp), len(ins.strip()))})
            continue
        c = {k: 0 for k in ORDER}
        docs = Docs(X, target)
        if target is None:
            bad += 1
            c['MISSING'] += 1
            rows.append({'project': name, 'path': '(project)', 'expected_chars': '', 'found_chars': '', 'result': 'MISSING', 'note': note})
        for info in exp:
            path = info['path']
            disk = os.path.join(pdir, info.get('disk') or (path if path.startswith('claude/') else 'root/' + path))
            notes = [info.get('note') or '']
            found_chars = ''
            if not os.path.isfile(disk):
                res = 'MISSING'
                notes.append('the packaged copy is not on disk: %s' % disk)
            else:
                src, digest = read_exact(disk)
                if info.get('sha256') and digest != info['sha256']:
                    notes.append('the packaged copy on disk is not the one the build recorded (changed or written over)')
                res, hit = 'MISSING', None
                names = [path] + ([info['export_name']] if info.get('export_name') and info['export_name'] != path else [])
                converted = 're-add the original' in (info.get('note') or '') and path.endswith('.txt')
                for nm in names:
                    if converted and nm == info.get('export_name'):
                        continue                     # the original's own name is handled below
                    hit = docs.take(nm, src)
                    if hit is not None:
                        res = compare(src, docs.items[hit][1])
                        break
                if hit is None and path.startswith('claude/'):
                    hit = docs.take(path[len('claude/'):], src, must_match=True)
                    if hit is not None:
                        res = 'MOVED TO ROOT'
                if hit is None and converted:
                    hit = docs.take(path[:-4], src)
                    if hit is not None:
                        res = 'original re-added'
                        notes.append('its text matches the packaged text' if compare(src, docs.items[hit][1]) != 'DIFFERENT'
                                     else 'its text differs from the packaged text (expected when the original was extracted again)')
                if hit is not None:
                    docs.used.add(hit)
                    found_chars = len(docs.items[hit][1])
            c[res] += 1
            if res in ('DIFFERENT', 'MISSING'):
                bad += 1
            rows.append({'project': name, 'path': path, 'expected_chars': info.get('chars', ''), 'found_chars': found_chars,
                         'result': res, 'note': '; '.join(n for n in notes if n)})
        # instructions
        got = target.get('prompt_template') if target is not None and isinstance(target.get('prompt_template'), str) else ''
        if target is not None and not ins.strip() and got.strip():
            rows.append({'project': name, 'path': '(instructions)', 'expected_chars': 0, 'found_chars': len(got), 'result': 'extra',
                         'note': 'the destination project has instructions and the package had none'})
        elif ins.strip():
            res = 'MISSING' if (target is None or not got.strip()) else compare(ins, got)
            c[res] += 1
            if res in ('DIFFERENT', 'MISSING'):
                bad += 1
            rows.append({'project': name, 'path': '(instructions)', 'expected_chars': len(ins), 'found_chars': len(got) if target is not None else '',
                         'result': res, 'note': note})
        extra = [i for i in range(len(docs.items)) if i not in docs.used]
        for i in extra:
            rows.append({'project': name, 'path': docs.items[i][0], 'expected_chars': '', 'found_chars': len(docs.items[i][1]),
                         'result': 'extra', 'note': 'in the destination project, not in the package'})
        print("%-34s %5d %9d %9d %9d %7d %5d %8d %5d  %s" % (name[:34], sum(c.values()), c['identical'], c['same text'], c['DIFFERENT'],
                                                           c['MISSING'], c['MOVED TO ROOT'], c['original re-added'], len(extra), note))
    if a.report:
        X.write_csv(a.report, ['project', 'path', 'expected_chars', 'found_chars', 'result', 'note'], rows, backup=False)
    checked = sum(1 for r in rows if r['result'] not in ('extra', 'not planned'))
    print("items checked: %d   problems: %d" % (checked, bad))
    for r in rows:
        if r['result'] in ('DIFFERENT', 'MISSING', 'MOVED TO ROOT'):
            print("  %-13s %-28s %s%s" % (r['result'], r['project'][:28], r['path'], ('   [' + r['note'] + ']') if r['result'] == 'MISSING' and r['note'] else ''))
    if unplanned:
        print("NOT PLANNED: %d packaged project(s) have no destination project recorded, so nothing of them was checked: %s"
              % (len(unplanned), '; '.join(unplanned)))
    if a.report:
        print("report written to %s" % a.report)
    if not checked:
        sys.exit("NOTHING CHECKED: no packaged project could be compared with the destination export.")
    sys.exit(0 if bad == 0 else 1)


if __name__ == '__main__':
    main()
