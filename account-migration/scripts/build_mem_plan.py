#!/usr/bin/env python3
"""Plan the memory import: which memory files go in which message, in which project.

Reads the packages folder written by build_project_packages.py and the record of projects created in the
destination account, and writes mem_plan.csv with one row per memory file. The memory-import procedure works
through that file with memplan.py.

Usage:
    python3 build_mem_plan.py PACKAGES_DIR NEW_PROJECTS_JSON OUT_CSV [--per-message 6] [--alone-over 20000] [--force]

    PACKAGES_DIR        folder with one sub-folder per project (each with package.json) and _account_memory/
    NEW_PROJECTS_JSON   new_projects.json, written with newproj.py
    OUT_CSV             where to write the plan
    --force             write over an existing plan in which nothing has been recorded yet. A plan that holds
                        results is never written over: write the new plan to another file

Rules built in:
    - up to --per-message files per message, in one chat per project
    - a file larger than --alone-over bytes gets a message to itself
    - project memory first (by project name), account memory last
    - only the memory files that package.json lists are planned, so a file left over from an earlier build
      cannot slip in
    - a project with memory files but no usable entry in NEW_PROJECTS_JSON is not planned. It is listed on
      screen and in <OUT_CSV>.skipped.txt so the owner can decide where those files should go. That includes
      the second of two old projects that share a name: its memory is never sent to the other one's project

Sizes in the plan, per file: bytes is the packaged file as it is uploaded (content plus its wrapper lines),
content_bytes is the memory content alone, and plain_bytes is that content without the bracketed source stamps
at the ends of lines. The destination account reported sizes without those stamps in the tested run, so
plain_bytes is the number to hold against what the saving chat reports.
"""
import argparse
import importlib.util
import os
import re
import sys

FIELDS = ["msg", "scope", "url", "file", "bytes", "content_bytes", "plain_bytes", "status", "chat_url", "notes"]
NEED = ["msg", "scope", "url", "file", "bytes", "status", "chat_url", "notes"]   # what any earlier plan has too
# The same markers and stamp pattern as build_project_packages.py and verify_memory.py (the self-test checks that they agree).
BEGIN, END = '===== BEGIN FILE =====\n', '===== END FILE =====\n'
STAMP = re.compile(r'[ \t]*\[s:[^\]\n]*\][ \t]*$', re.M)
ACCOUNT_SCOPE = "(account)"
NEW_CHAT_URL = "https://claude.ai/new"


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def group_files(files, per_message, alone_over):
    big = [f for f in files if os.path.getsize(f) > alone_over]
    small = [f for f in files if f not in big]
    groups = [[f] for f in big]
    groups += [small[i:i + per_message] for i in range(0, len(small), per_message)]
    return groups


def sizes(path):
    """(bytes of the wrapped file, bytes of the memory content in it, the same without source stamps at line ends)."""
    with open(path, encoding='utf-8', newline='') as f:
        t = f.read().replace('\r\n', '\n')
    i, j = t.find(BEGIN), t.rfind(END)
    content = t[i + len(BEGIN):j] if 0 <= i <= j else ''
    return os.path.getsize(path), len(content.encode('utf-8')), len(STAMP.sub('', content).encode('utf-8'))


def row(msg, scope, url, base, f):
    whole, content, plain = sizes(f)
    return {"msg": msg, "scope": scope, "url": url, "file": os.path.relpath(f, base).replace(os.sep, "/"),
            "bytes": whole, "content_bytes": content, "plain_bytes": plain, "status": "", "chat_url": "", "notes": ""}


def listed(folder, entries, problems, label):
    """The packaged memory files that a package lists and that are on disk."""
    out = []
    for e in entries or []:
        f = os.path.join(folder, e.get('disk') or '')
        if e.get('disk') and os.path.isfile(f):
            out.append(f)
        else:
            problems.append("%s: listed memory file is not on disk: %s" % (label, e.get('disk') or e.get('target')))
    return sorted(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packages_dir")
    ap.add_argument("new_projects_json")
    ap.add_argument("out_csv")
    ap.add_argument("--per-message", type=int, default=6)
    ap.add_argument("--alone-over", type=int, default=20000)
    ap.add_argument("--account-dir", default="_account_memory")
    ap.add_argument("--force", action="store_true", help="write over a plan in which nothing has been recorded yet")
    args = ap.parse_args(argv)
    X = lib()
    if args.per_message < 1:
        sys.exit("--per-message must be 1 or more")
    pkgs = X.packages(args.packages_dir)
    new_projects = X.load_recorded(args.new_projects_json)
    if os.path.isfile(args.out_csv):
        _, old = X.read_csv(args.out_csv, NEED, 'memory plan')       # stops when it cannot be read as a plan
        if any(r['status'].strip() or r['chat_url'].strip() for r in old):
            sys.exit("REFUSED: %s already holds results. It is never written over. Write the new plan to another file."
                     % args.out_csv)
        if not args.force:
            sys.exit("REFUSED: %s exists. Nothing is recorded in it yet; pass --force to write it again." % args.out_csv)

    rows, skipped, problems, msg = [], [], [], 0
    base = os.path.abspath(args.packages_dir)
    for pdir, pk in sorted(pkgs, key=lambda x: (str(x[1]['project']).lower(), x[0])):
        files = listed(pdir, pk.get('memory'), problems, pk['project'])
        if not files:
            continue
        project = str(pk['project'])
        entry, why = X.recorded_for(new_projects, project, pk.get('old_uuid') or '')
        url = (entry or {}).get('url') or ''
        if entry is not None and not X.project_id(url):
            entry, why = None, 'the URL recorded for this project holds no project ID'
        if entry is None:
            skipped.append((project, os.path.basename(pdir), len(files), why))
            continue
        for group in group_files(files, args.per_message, args.alone_over):
            msg += 1
            for f in group:
                rows.append(row(msg, project, url, base, f))

    adir = os.path.join(base, args.account_dir)
    acc_json = os.path.join(adir, 'account_memory.json')
    account_files = listed(adir, X.load_json(acc_json), problems, ACCOUNT_SCOPE) if os.path.isfile(acc_json) else []
    for group in group_files(account_files, args.per_message, args.alone_over):
        msg += 1
        for f in group:
            rows.append(row(msg, ACCOUNT_SCOPE, NEW_CHAT_URL, base, f))
    if not rows and not skipped:
        sys.exit("NOTHING TO PLAN: no memory files are listed in the packages under %s" % args.packages_dir)

    X.write_csv(args.out_csv, FIELDS, rows, backup=False)
    skip_path = args.out_csv + ".skipped.txt"
    if skipped:
        X.write_text(skip_path, "".join("%s\t%s\t%d memory files\t%s\n" % s for s in skipped))
    elif os.path.isfile(skip_path):
        os.replace(skip_path, skip_path + ".old")

    scopes = {}
    for r in rows:
        scopes[r["scope"]] = scopes.get(r["scope"], 0) + 1
    print("%d files in %d messages across %d scopes -> %s" % (len(rows), msg, len(scopes), args.out_csv))
    for scope, n in scopes.items():
        print("  %4d  %s" % (n, scope))
    if rows:
        print("largest file: %d bytes" % max(r['bytes'] for r in rows))
    if skipped:
        print("NOT PLANNED (memory files whose project has no usable entry in %s):" % os.path.basename(args.new_projects_json))
        for project, folder, n, why in skipped:
            print("  %4d  %s (package folder %s): %s" % (n, project, folder, why))
        print("Ask the owner where these should go. Listed in %s" % skip_path)
    for p in problems:
        print("WARNING:", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
