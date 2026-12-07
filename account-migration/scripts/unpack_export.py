#!/usr/bin/env python3
"""Unpack the zip files of one Claude data export, one folder per category.

Usage: python3 unpack_export.py ZIPS_DIR OUT_DIR [--only conversations,projects,memories,claude_code_cloud]

ZIPS_DIR  the folder holding the zips of ONE export (for example conversations-000.zip, projects-000.zip)
OUT_DIR   a new, empty scratch folder, best outside any synced folder. Unpacked exports are large.

Each zip goes to OUT_DIR/<category>/, where the category is the zip's name in lower case without the trailing
number ("conversations-000.zip" and "conversations-001.zip" both go to OUT_DIR/conversations/).

The script checks everything before it writes anything, and stops when:
  - the folder holds both "x-000.zip" and "x-000 (1).zip". A browser adds " (1)" when a file of that name is
    already in the downloads folder, so this usually means two exports were saved into one folder
  - a category folder in OUT_DIR already holds files (a later export unpacked over an earlier one would leave
    files of both behind)
  - two zips of one category hold a file of the same name (one would replace the other)
  - a zip holds a path that leaves its folder, or a link
  - --only names a category that no zip has

Nothing in ZIPS_DIR is changed.
"""
import argparse
import os
import re
import sys
import zipfile


def lib():
    import importlib.util
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def category(name):
    stem = name[:-4] if name.lower().endswith('.zip') else name
    stem = re.sub(r'\s*\(\d+\)$', '', stem)                      # " (1)" added by a browser
    return re.sub(r'[-_]\d{3,}$', '', stem).lower(), stem.lower()   # category, and the name without the browser suffix


def unsafe(member):
    n = member.replace('\\', '/')
    return n.startswith('/') or bool(re.match(r'^[A-Za-z]:', n)) or any(seg == '..' for seg in n.split('/'))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('zips_dir')
    ap.add_argument('out_dir')
    ap.add_argument('--only', default='', help='comma-separated categories to unpack (default: all)')
    a = ap.parse_args()
    lib()
    only = {x.strip().lower() for x in a.only.split(',') if x.strip()}
    if not os.path.isdir(a.zips_dir):
        sys.exit("not a folder: %s" % a.zips_dir)
    zips = sorted(f for f in os.listdir(a.zips_dir) if f.lower().endswith('.zip'))
    if not zips:
        sys.exit("no zip files in %s" % a.zips_dir)
    seen = {}
    for z in zips:
        cat, stem = category(z)
        if not cat or cat.strip('.') == '':
            sys.exit('STOP: cannot tell the category of "%s" from its name.' % z)
        if stem in seen:
            sys.exit('STOP: "%s" and "%s" look like the same file from two downloads or two exports. '
                     "Keep the zips of one export per folder, then run again." % (seen[stem], z))
        seen[stem] = z
    cats = {category(z)[0] for z in zips}
    if only - cats:
        sys.exit("STOP: --only names %s, but the zips here are: %s. Nothing was unpacked."
                 % (', '.join(sorted(only - cats)), ', '.join(sorted(cats))))
    out_root = os.path.abspath(a.out_dir)
    # ---- check everything first
    plan, members = [], {}
    for z in zips:
        cat, _ = category(z)
        if only and cat not in only:
            continue
        dest = os.path.join(out_root, cat)
        if cat not in members and os.path.isdir(dest) and os.listdir(dest):
            sys.exit("STOP: %s already holds files. Unpack each export into a new, empty OUT_DIR, so that files of "
                     "two exports are never mixed. Nothing was unpacked." % dest)
        try:
            with zipfile.ZipFile(os.path.join(a.zips_dir, z)) as zf:
                infos = zf.infolist()
                broken = zf.testzip() if sum(i.file_size for i in infos) < 300_000_000 else None
        except (zipfile.BadZipFile, OSError) as e:
            sys.exit("STOP: %s is not a complete zip file (%s). Download it again. Nothing was unpacked." % (z, e))
        if broken:
            sys.exit("STOP: %s is damaged (first bad file inside: %s). Download it again. Nothing was unpacked." % (z, broken))
        got = members.setdefault(cat, {})
        for info in infos:
            if unsafe(info.filename):
                sys.exit("STOP: %s holds a path that leaves its folder: %s. Nothing was unpacked." % (z, info.filename))
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                sys.exit("STOP: %s holds a link (%s). An export holds plain files only. Nothing was unpacked." % (z, info.filename))
            if info.is_dir():
                continue
            key = info.filename.replace('\\', '/').lower()
            if key in got:
                sys.exit('STOP: "%s" and "%s" both hold %s. Unpacking both into one folder would replace one with the '
                         "other. This layout was not seen when the scripts were written: unpack each zip by hand into "
                         "its own folder and read them before going on. Nothing was unpacked." % (got[key], z, info.filename))
            got[key] = z
        plan.append((z, cat, dest))
    # ---- then unpack
    total_files = total_bytes = 0
    for z in zips:
        if not any(p[0] == z for p in plan):
            print("skipped   %s" % z)
    for z, cat, dest in plan:
        os.makedirs(dest, exist_ok=True)
        n = size = 0
        with zipfile.ZipFile(os.path.join(a.zips_dir, z)) as zf:
            for info in zf.infolist():
                target = os.path.abspath(os.path.join(dest, info.filename))
                if not (target == dest or target.startswith(dest + os.sep)):
                    sys.exit("STOP: %s holds a path that leaves its folder: %s" % (z, info.filename))
                zf.extract(info, dest)
                if not info.is_dir():
                    n += 1
                    size += info.file_size
        total_files += n
        total_bytes += size
        print("unpacked  %-40s -> %s/   %d files, %.1f MB" % (z, cat, n, size / 1e6))
    print("done: %d files, %.1f MB in %s" % (total_files, total_bytes / 1e6, out_root))


if __name__ == '__main__':
    main()
