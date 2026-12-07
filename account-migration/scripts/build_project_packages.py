#!/usr/bin/env python3
"""Build one package per project from a Claude data export: instructions, files, loader packs and memory files.

Usage:
  python3 build_project_packages.py PROJECTS MEMORIES OUTDIR [--only "Project A,Project B"] [--force]

PROJECTS  the projects part of the export: a folder of project JSON files (projects/projects), or one JSON file
MEMORIES  the memories part of the export: a folder (memories/memories) or one JSON file. Use "-" if there is none
--only    build these projects only. Names are matched exactly; a name that matches no project stops the script.
          Comma-separated, may be repeated (give a name that contains a comma in an option of its own)
--force   build again where packages already exist. The existing OUTDIR is first renamed to
          OUTDIR.replaced-<time>, so nothing from an earlier build can be picked up by mistake and nothing is
          deleted

For each project it writes OUTDIR/<project>/:
  instructions.txt          project instructions (empty file if the export has none for the project)
  root/<file>               files that sit at the top level of the project (upload these through the project page)
  claude/<file>             files under claude/ (written at their exact paths by a loader chat)
  claude_pack_N.zip         the claude/ files zipped in packs of at most 3.4 MB, for attaching to the loader chat.
                            Each pack holds a manifest.json with every path, size and SHA-256
  memory/<path>.restore.md  the project's memory files, each wrapped with its target path
  memory_legacy_summary.md  the older one-page project memory summary, if the export has one
  package.json              names, sizes and sha256 of everything above. For each file: "path" is its real path
                            in the project, "disk" is where the copy sits in the package, and "renamed" is true
                            when the name on disk had to differ from the real name
Also writes:
  OUTDIR/_account_memory/   the account-level memory files, wrapped the same way, and account_memory.json
  OUTDIR/_orphan_memory/    memory files of projects that are not in the projects part (ask the owner about them)
  OUTDIR/packages.csv       one summary row per project

The export carries PDF, Word, Excel and similar project files as extracted text only. Such a file is written as
"<name>.txt" with a note in package.json; the owner adds the original again. Every other file keeps its name.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import zipfile

PACK_MAX = 3_400_000
LARGE_FILE = 400_000
CTRL = re.compile('[%s-%s]' % (chr(0), chr(31)))


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def clean_rel(X, rel):
    """A project path as the export gives it, with forward slashes and without empty, '.' and '..' pieces."""
    segs = [s for s in X.fix_text(str(rel or '')).replace('\\', '/').split('/') if s.strip() not in ('', '.', '..')]
    return '/'.join(segs) or 'untitled'


def plain_rel(X, rel):
    """A path that can be created inside the package folder on any system. The true path stays in package.json."""
    segs = []
    for seg in rel.split('/'):
        seg = CTRL.sub('_', re.sub(r'[<>:"|?*]', '_', seg)).lstrip(' ').rstrip(' .')   # a leading dot (.env) is kept
        if not seg:
            continue
        stem, ext = os.path.splitext(seg)
        if len(seg) > 120:                           # keep the extension when a long name is cut
            ext = ext[:20]
            seg = stem[:120 - len(ext)].rstrip(' .') + ext
        segs.append(X.win_safe(seg))
    return '/'.join(segs) or 'untitled'


def disk_rel(X, rel, used):
    """plain_rel(), made different from every path already in `used` (compared without regard to case)."""
    base = plain_rel(X, rel)
    out, k = base, 1
    while out.lower() in used:
        k += 1
        stem, ext = os.path.splitext(base)
        out = "%s (%d)%s" % (stem, k, ext)
    used.add(out.lower())
    return out


def sha(b):
    return hashlib.sha256(b).hexdigest()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    b = text.encode('utf-8', 'replace')
    with open(path, 'wb') as f:
        f.write(b)
    return {'bytes': len(b), 'chars': len(text), 'sha256': sha(b)}


def wrap_memory(rel, content):
    return ("MEMORY FILE TO RESTORE\n"
            "Target path in this memory: %s\n" % rel
            + "===== BEGIN FILE =====\n" + content + ("" if content.endswith("\n") else "\n") + "===== END FILE =====\n")


def names_given(values, known):
    out = []
    for v in values or []:
        v = v.strip()
        if not v:
            continue
        for name in ([v] if v in known else [x.strip() for x in v.split(',') if x.strip()]):
            if name not in known:
                sys.exit('UNKNOWN PROJECT NAME given with --only: "%s". Names are matched exactly. Projects in this export: %s\n'
                         'Nothing was written.' % (name, '; '.join(sorted(known, key=str.lower))))
            if name not in out:
                out.append(name)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('projects')
    ap.add_argument('memories')
    ap.add_argument('outdir')
    ap.add_argument('--only', action='append', help='project names; comma-separated, may repeat')
    ap.add_argument('--force', action='store_true', help='build again; the existing OUTDIR is renamed first')
    a = ap.parse_args()
    X = lib()
    projects = X.load_projects(a.projects)
    if not projects:
        sys.exit("UNEXPECTED EXPORT SHAPE: no projects found in " + a.projects + ". " + X.SHAPE_HELP)
    mem = X.load_memories(None if a.memories == '-' else a.memories)
    mfiles = mem['memory_files']
    legacy = mem['project_memories']
    names = X.project_names(projects)
    only = names_given(a.only, set(names.values()))
    moved = ''
    if os.path.isdir(a.outdir) and os.listdir(a.outdir):
        if not a.force:
            sys.exit("REFUSED: %s is not empty. Use a new OUTDIR, or pass --force to build again here (the existing "
                     "folder is renamed first, nothing is deleted)." % a.outdir)
        moved = X.move_aside(a.outdir)
    summary, used_dirs, warnings = [], {'_account_memory', '_orphan_memory', 'packages.csv'}, []
    by_name = {}
    for p in projects:
        by_name.setdefault(names[p['uuid']], []).append(p['uuid'])
    for nm, us in by_name.items():
        if len(us) > 1:
            warnings.append('%d projects are named "%s". The scripts tell projects apart by name, so only one of them can be '
                            'recorded and checked. Ask the owner to rename one in the source account and take the export '
                            'again, or to leave one behind. Their packages are "%s" plus the project ID.' % (len(us), nm, X.ascii_name(nm, 60)))
    for p in sorted(projects, key=lambda x: (names[x['uuid']].lower(), x['uuid'])):
        name = names[p['uuid']]
        if only and name not in only:
            continue
        folder = X.ascii_name(name, 60)
        if folder.lower() in used_dirs:
            folder = folder + ' ' + p['uuid'][:8]
        used_dirs.add(folder.lower())
        pdir = os.path.join(a.outdir, folder)
        pk = {'project': name, 'old_uuid': p['uuid'], 'description': X.fix_text(p.get('description') or ''),
              'instructions': {}, 'root': [], 'claude': [], 'packs': [], 'memory': [], 'legacy_memory': {}}
        pk['instructions'] = write(os.path.join(pdir, 'instructions.txt'), X.fix_text(p.get('prompt_template') or ''))
        seen, used, items = {}, {'root': set(), 'claude': set()}, []
        for d in X.dicts(p.get('docs')):
            export_name = clean_rel(X, d.get('filename'))
            content = X.fix_text(d.get('content')) if isinstance(d.get('content'), str) else ''
            kind = 'claude' if export_name.startswith('claude/') and len(export_name) > len('claude/') else 'root'
            rel = export_name[len('claude/'):] if kind == 'claude' else export_name
            note = ''
            if export_name != str(d.get('filename') or ''):
                note = 'path cleaned (it held empty or ".." pieces)'
            ext = os.path.splitext(rel)[1].lower()
            if ext in X.CONVERTED_EXT:
                # the export keeps only the extracted text of PDFs, Word files and the like
                rel = rel + '.txt'
                note = (note + '; ' if note else '') + 'original was a %s; export has text only, re-add the original' % ext
            key = (kind, rel.lower())
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > 1:
                base, ext2 = os.path.splitext(rel)
                rel = "%s (duplicate %d)%s" % (base, seen[key], ext2)
                note = (note + '; ' if note else '') + 'duplicate filename in export'
            items.append([d, kind, rel, note, content, export_name, None])
        for it in items:                             # a name that needs no change on disk gets its own name first
            if plain_rel(X, it[2]) == it[2] and it[2].lower() not in used[it[1]]:
                used[it[1]].add(it[2].lower())
                it[6] = it[2]
        for d, kind, rel, note, content, export_name, dname in items:
            if dname is None:
                dname = disk_rel(X, rel, used[kind])
            on_disk = kind + '/' + dname
            renamed = dname != rel
            if renamed:
                note = (note + '; ' if note else '') + 'file name adjusted on disk; the path field has the real name'
            info = write(os.path.join(pdir, on_disk), content)
            if kind == 'claude' and info['bytes'] >= LARGE_FILE:
                note = (note + '; ' if note else '') + 'large file: a loader chat may refuse it (see the project setup procedure)'
            info.update({'path': (('claude/' + rel) if kind == 'claude' else rel), 'disk': on_disk, 'renamed': renamed,
                         'export_name': export_name, 'created': X.day(d.get('created_at')), 'note': note})
            pk[kind].append(info)
        # zip packs of the claude/ files, at most PACK_MAX bytes of content per pack
        pack, size, n = [], 0, 0

        def flush():
            nonlocal pack, size, n
            if not pack:
                return
            n += 1
            zp = os.path.join(pdir, "claude_pack_%d.zip" % n)
            with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
                man = []
                for info in pack:
                    z.write(os.path.join(pdir, info['disk']), info['path'])
                    man.append({'path': info['path'], 'bytes': info['bytes'], 'sha256': info['sha256']})
                z.writestr('manifest.json', json.dumps(man, indent=1))
            pk['packs'].append({'zip': os.path.basename(zp), 'files': len(pack), 'zip_bytes': os.path.getsize(zp)})
            pack, size = [], 0
        for info in pk['claude']:
            if pack and size + info['bytes'] > PACK_MAX:
                flush()
            pack.append(info)
            size += info['bytes']
        flush()
        # memory files of this project
        pref = "/projects/%s/" % p['uuid']
        mused = set()
        for m in mfiles:
            if m['path'].startswith(pref):
                rel = clean_rel(X, m['path'][len(pref):])
                content = X.fix_text(m.get('content')) if isinstance(m.get('content'), str) else ''
                on_disk = 'memory/' + disk_rel(X, rel, mused) + '.restore.md'
                info = write(os.path.join(pdir, on_disk), wrap_memory(rel, content))
                info.update({'target': rel, 'disk': on_disk, 'content_chars': len(content),
                             'content_bytes': len(content.encode('utf-8')),
                             'content_sha256': sha(content.encode('utf-8')), 'updated': X.day(m.get('updated_at'))})
                pk['memory'].append(info)
        if isinstance(legacy.get(p['uuid']), str) and legacy[p['uuid']].strip():
            pk['legacy_memory'] = write(os.path.join(pdir, 'memory_legacy_summary.md'),
                                        "# Older project memory summary: %s\n\nCarried over from my previous Claude account. " % name
                                        + "It is the one-page summary Claude kept for this project before memory files existed. "
                                        "Facts are as of the export date and may be out of date.\n\n---\n\n" + X.fix_text(legacy[p['uuid']]))
        with open(os.path.join(pdir, 'package.json'), 'w', encoding='utf-8') as f:
            json.dump(pk, f, indent=1)
        summary.append({'project': name, 'folder': folder, 'instructions_chars': pk['instructions']['chars'], 'root_files': len(pk['root']),
                        'claude_files': len(pk['claude']), 'doc_chars': sum(i['chars'] for i in pk['root'] + pk['claude']),
                        'packs': len(pk['packs']), 'memory_files': len(pk['memory']),
                        'memory_chars': sum(i['content_chars'] for i in pk['memory']),
                        'legacy_summary_chars': pk['legacy_memory'].get('chars', 0),
                        'originals_to_readd': sum(1 for i in pk['root'] + pk['claude'] if 're-add the original' in i['note']),
                        'large_claude_files': sum(1 for i in pk['claude'] if i['bytes'] >= LARGE_FILE)})
    # account-level memory, and memory of projects that are not in the projects part
    adir = os.path.join(a.outdir, '_account_memory')
    odir = os.path.join(a.outdir, '_orphan_memory')
    acc, orphans, aused, oused = [], [], set(), set()
    for m in mfiles:
        content = X.fix_text(m.get('content')) if isinstance(m.get('content'), str) else ''
        if not m['path'].startswith('/projects/'):
            rel = clean_rel(X, m['path'])
            on_disk = disk_rel(X, rel, aused) + '.restore.md'
            info = write(os.path.join(adir, on_disk), wrap_memory('/' + rel, content))
            info.update({'target': '/' + rel, 'disk': on_disk, 'content_chars': len(content),
                         'content_bytes': len(content.encode('utf-8')), 'content_sha256': sha(content.encode('utf-8'))})
            acc.append(info)
        else:
            bits = m['path'].split('/')
            pu = bits[2] if len(bits) > 3 else ''
            if pu not in names:
                rel = clean_rel(X, '/'.join(bits[3:]))
                on_disk = disk_rel(X, clean_rel(X, pu) + '/' + rel, oused) + '.restore.md'
                info = write(os.path.join(odir, on_disk), wrap_memory(rel, content))
                info.update({'old_project_uuid': pu, 'target': rel, 'disk': on_disk})
                orphans.append(info)
    if mem['conversations_memory'].strip():
        write(os.path.join(adir, '_legacy_account_summary.md'),
              "# Older account memory summary\n\nCarried over from my previous Claude account. Facts are as of the export date.\n\n---\n\n"
              + X.fix_text(mem['conversations_memory']))
    os.makedirs(adir, exist_ok=True)
    with open(os.path.join(adir, 'account_memory.json'), 'w', encoding='utf-8') as f:
        json.dump(acc, f, indent=1)
    if orphans:
        with open(os.path.join(odir, 'orphan_memory.json'), 'w', encoding='utf-8') as f:
            json.dump(orphans, f, indent=1)
    cols = ['project', 'folder', 'instructions_chars', 'root_files', 'claude_files', 'doc_chars', 'packs', 'memory_files',
            'memory_chars', 'legacy_summary_chars', 'originals_to_readd', 'large_claude_files']
    X.write_csv(os.path.join(a.outdir, 'packages.csv'), cols, summary, backup=False)
    print("%-32s %6s %4s %6s %10s %5s %9s %9s %6s %6s %5s" % ('project', 'instr', 'root', 'claude', 'doc chars', 'packs', 'mem files',
                                                          'mem chars', 'legacy', 're-add', 'large'))
    for s in summary:
        print("%-32s %6d %4d %6d %10d %5d %9d %9d %6d %6d %5d" % (s['project'][:32], s['instructions_chars'], s['root_files'], s['claude_files'],
                                                              s['doc_chars'], s['packs'], s['memory_files'], s['memory_chars'],
                                                              s['legacy_summary_chars'], s['originals_to_readd'], s['large_claude_files']))
    print("projects packaged: %d   account memory files: %d   memory files of projects not in the export's projects part: %d"
          % (len(summary), len(acc), len(orphans)))
    renamed = sum(1 for d_, pk_ in X.packages(a.outdir) for i in pk_['root'] + pk_['claude'] if i.get('renamed'))
    if renamed:
        print("files whose name had to change on disk: %d (marked \"renamed\": true in package.json)" % renamed)
    if moved:
        print("earlier packages kept as %s. Hand edits made there (for example an instructions.txt filled in from a "
              "project page) are not carried over: copy them across." % moved)
    for w_ in warnings:
        print('WARNING:', w_)


if __name__ == '__main__':
    main()
