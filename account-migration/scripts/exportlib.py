#!/usr/bin/env python3
"""Shared helpers for the migration scripts. Not run on its own.

Every other script loads this file by its path (it must sit next to them), so they keep working with python3 -I.

Layout of an unzipped export that these helpers understand (the export this skill was tested on, December 2026):
  <root>/conversations/conversations.json                 a list of chats
  <root>/projects/projects/<id>.json                      one file per project
  <root>/memories/memories/<id>.json                      memory_files, project_memories, conversations_memory
  <root>/claude_code_cloud/claude_code_cloud/routines.json  scheduled tasks
Each export zip was unpacked into its own folder, which is where the doubled folder names come from.
A single projects.json or memories.json holding a list or one object is accepted too, but was not field-tested.
"""
import contextlib
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
import time

SHAPE_HELP = ("Stop and read the export by hand before going on; the export format may have changed "
              "since this script was written.")

# The first message of a chat names one of these as the message before it.
ROOT_PARENTS = (None, '', '00000000-0000-4000-8000-000000000000')

# Half of a character pair on its own. It cannot be written to a file, so it is replaced.
LONE = re.compile('[%s-%s]' % (chr(0xD800), chr(0xDFFF)))
REPLACEMENT = chr(0xFFFD)

# Names Windows will not create as a file or folder, whatever follows the first dot.
RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM%d' % i for i in range(1, 10)} | {'LPT%d' % i for i in range(1, 10)}

# Project files of these kinds are in the export as extracted text only. The original has to be added again.
CONVERTED_EXT = {'.pdf', '.doc', '.docx', '.docm', '.dotx', '.xls', '.xlsx', '.xlsm', '.xlsb', '.ppt', '.pptx', '.pptm',
                 '.ppsx', '.rtf', '.odt', '.ods', '.odp', '.epub', '.pages', '.numbers', '.key'}

UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')


def utf8_output():
    """Print UTF-8 whatever the computer's own settings are.

    python -I ignores PYTHONIOENCODING and PYTHONUTF8, and on Windows output that goes to a pipe is otherwise
    written in a legacy code page that cannot hold many chat titles. Without this a script can stop with an
    encoding error after it has already saved its work.
    """
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding='utf-8', errors='backslashreplace')
        except (AttributeError, ValueError, OSError):
            pass


utf8_output()


def fix_text(s):
    """Text that can always be written as UTF-8."""
    return LONE.sub(REPLACEMENT, s) if isinstance(s, str) else s


def one_line(s):
    """A title on one line: tabs and line breaks become single spaces."""
    return ' '.join(str(s or '').split())


def win_safe(name):
    """Put an underscore in front of a name that Windows reserves for a device (CON, AUX, COM1 ...)."""
    return '_' + name if name.split('.')[0].strip().upper() in RESERVED else name


def ascii_name(s, n=70):
    """A plain ASCII file or folder name of at most n characters. The real name is kept elsewhere."""
    s = re.sub(r'[^A-Za-z0-9 ._-]+', '', one_line(s)).strip()
    s = re.sub(r'\s+', ' ', s)[:n].strip(' .') or 'untitled'
    return win_safe(s)


def folder_name(name, fallback='no project'):
    """A folder name that keeps the letters of any language but drops what a file system refuses."""
    s = re.sub(r'[\\/:*?"<>|]+', '-', one_line(fix_text(name)))
    s = ''.join(ch for ch in s if ord(ch) >= 32)[:80].strip(' .') or fallback
    return win_safe(s)


# ------------------------------------------------------------------------------------------------------------
# Reading and writing files
# ------------------------------------------------------------------------------------------------------------
def try_json(path):
    """(content, '') or (None, reason). A byte order mark at the start of the file is accepted."""
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f), ''
    except OSError as e:
        return None, 'cannot read the file: %s' % e
    except ValueError as e:
        return None, 'not valid JSON: %s' % e


def load_json(path):
    d, why = try_json(path)
    if why:
        sys.exit("cannot use %s: %s" % (path, why))
    return d


def json_files(folder):
    """Paths of the .json files directly inside folder, sorted. No pattern matching, so [ ] in a path is safe."""
    try:
        names = sorted(os.listdir(folder))
    except OSError as e:
        sys.exit("cannot list %s: %s" % (folder, e))
    return [os.path.join(folder, n) for n in names
            if n.lower().endswith('.json') and os.path.isfile(os.path.join(folder, n))]


def write_text(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', errors='replace', newline='\n') as f:
        f.write(text)


def read_csv(path, need=(), what='work list'):
    """(columns, rows) of a CSV file written by these scripts.

    Stops with a plain message when the file is not in the shape the scripts write, which is what happens after
    a spreadsheet program has opened and saved it. Blank rows are dropped.
    """
    try:
        with open(path, encoding='utf-8-sig', newline='') as f:
            lines = list(csv.reader(f))
    except OSError as e:
        sys.exit("cannot read %s: %s" % (path, e))
    except (UnicodeDecodeError, csv.Error) as e:
        sys.exit("%s cannot be read as a UTF-8 CSV file (%s). If a spreadsheet program saved it, put back the "
                 "copy that ends in .bak or the last good backup." % (path, e))
    if not lines or not any(c.strip() for c in lines[0]):
        sys.exit("%s is empty, so it is not a %s. Put back the copy that ends in .bak or the last good backup."
                 % (path, what))
    cols = lines[0]
    missing = [c for c in need if c not in cols]
    if missing:
        hint = ' Its cells seem to be separated by ";" and not by ",".' if len(cols) == 1 and ';' in cols[0] else ''
        sys.exit("%s is not a %s these scripts can read: it has no column %s.%s If a spreadsheet program saved it, "
                 "put back the copy that ends in .bak or the last good backup. Nothing was changed."
                 % (path, what, ', '.join(missing), hint))
    rows = []
    for n, cells in enumerate(lines[1:], 2):
        if not any(c.strip() for c in cells):
            continue
        if len(cells) != len(cols):
            sys.exit("%s, row %d: %d cells where the header has %d. Something other than these scripts changed "
                     "the file. Fix that row or put back the copy that ends in .bak. Nothing was changed."
                     % (path, n, len(cells), len(cols)))
        rows.append(dict(zip(cols, cells)))
    return cols, rows


def write_csv(path, cols, rows, backup=True):
    """Write the whole file through a temporary copy. A folder that syncs to cloud storage can hold a file for a
    moment, so a failed attempt is repeated. The copy before this change is kept as <path>.bak."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = '%s.%d.tmp' % (path, os.getpid())
    last = None
    for _ in range(8):
        try:
            with open(tmp, 'w', encoding='utf-8', errors='replace', newline='') as f:
                w = csv.DictWriter(f, fieldnames=cols)
                w.writeheader()
                w.writerows(rows)
            if backup and os.path.exists(path):
                try:
                    shutil.copyfile(path, path + '.bak')
                except OSError:
                    pass
            os.replace(tmp, path)
            return
        except OSError as e:
            last = e
            time.sleep(1.5)
    try:
        os.remove(tmp)
    except OSError:
        pass
    sys.exit("NOTHING WAS SAVED: could not write %s after 8 tries: %s" % (path, last))


@contextlib.contextmanager
def locked(path, wait=60, stale=30):
    """Hold a lock for one file while it is read, changed and written back, so that two commands that arrive
    together cannot lose each other's update. The lock is a small file in the computer's temporary folder (not
    next to the work list, where a syncing folder could hold on to it). A lock left behind by a command that was
    killed is taken over after `stale` seconds."""
    key = hashlib.sha1(os.path.normcase(os.path.realpath(path)).encode('utf-8', 'replace')).hexdigest()[:20]
    lock = os.path.join(tempfile.gettempdir(), 'account-migration-%s.lock' % key)
    t0 = time.time()
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.close(fd)
            break
        except FileExistsError:
            try:
                if time.time() - os.path.getmtime(lock) > stale:
                    os.remove(lock)
                    continue
            except OSError:
                pass
            if time.time() - t0 > wait:
                sys.exit("NOTHING WAS SAVED: another command has been updating %s for over %d seconds. "
                         "Run the command again in a minute." % (path, wait))
            time.sleep(0.05)
        except OSError as e:
            sys.exit("NOTHING WAS SAVED: cannot create the lock file %s: %s" % (lock, e))
    try:
        yield
    finally:
        for _ in range(20):
            try:
                os.remove(lock)
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.1)


def move_aside(path, stamp=None):
    """Rename an existing file or folder to <path>.replaced-<time> and return the new name. Nothing is deleted."""
    stamp = stamp or time.strftime('%Y%m%d-%H%M%S')
    new, k = '%s.replaced-%s' % (path.rstrip('/\\'), stamp), 1
    while os.path.exists(new):
        k += 1
        new = '%s.replaced-%s-%d' % (path.rstrip('/\\'), stamp, k)
    os.replace(path, new)
    return new


# ------------------------------------------------------------------------------------------------------------
# The export
# ------------------------------------------------------------------------------------------------------------
PREFERRED_TOP = {'conversations': 'conversations', 'projects': 'projects', 'memories': 'memories',
                 'routines': 'claude_code_cloud'}


def find_parts(root):
    """Locate the known pieces of ONE unzipped export under root. Missing pieces are None.

    Stops when root holds more than one export (for example a folder with a first and a final export side by
    side), because picking one of them without saying so would restore the wrong data.
    """
    if not os.path.isdir(root):
        sys.exit("not a folder: %s" % root)
    root = os.path.abspath(root)
    cands = {'conversations': [], 'projects': [], 'memories': [], 'routines': []}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        rel = os.path.relpath(dp, root)
        segs = [] if rel == '.' else rel.split(os.sep)
        depth, top, base = len(segs), (segs[0] if segs else ''), os.path.basename(dp)
        has_json = any(x.lower().endswith('.json') for x in fn)
        if base == 'projects' and has_json and 'projects.json' not in fn:
            cands['projects'].append((depth, top, dp))
        if base == 'memories' and has_json and 'memories.json' not in fn:
            cands['memories'].append((depth, top, dp))
        for f in sorted(fn):
            key = {'conversations.json': 'conversations', 'routines.json': 'routines',
                   'projects.json': 'projects', 'memories.json': 'memories'}.get(f)
            if key:
                cands[key].append((depth, top, os.path.join(dp, f)))
    parts = {}
    for key, cs in cands.items():
        if not cs:
            parts[key] = None
            continue
        home = [c for c in cs if c[1] in ('', PREFERRED_TOP[key])]   # in root, or in the category's own folder
        pool = home or cs
        best = min(c[0] for c in pool)
        pick = sorted(c[2] for c in pool if c[0] == best)
        if len(pick) > 1 and not home:
            sys.exit("MORE THAN ONE EXPORT under %s: found %s in %d places:\n  %s\nPoint the script at the folder "
                     "of one export." % (root, key, len(pick), '\n  '.join(pick)))
        parts[key] = pick[0]
    return parts


def load_conversations(path):
    """The list of chats in conversations.json. Stops when the file does not look the way these scripts expect.
    A chat that the export lists twice is kept once (the copy updated last)."""
    data = load_json(path)
    if not isinstance(data, list):
        sys.exit("UNEXPECTED EXPORT SHAPE: conversations.json should be a list of chats. " + SHAPE_HELP)
    for i, c in enumerate(data):
        if not (isinstance(c, dict) and isinstance(c.get('uuid'), str) and c['uuid']
                and isinstance(c.get('chat_messages') or [], list)):
            sys.exit("UNEXPECTED EXPORT SHAPE: chat number %d has no 'uuid' or its 'chat_messages' is not a list. "
                     % (i + 1) + SHAPE_HELP)
        for j, m in enumerate(c.get('chat_messages') or []):
            if not (isinstance(m, dict) and isinstance(m.get('uuid'), str) and m['uuid']):
                sys.exit("UNEXPECTED EXPORT SHAPE: message %d of chat number %d (%s) has no 'uuid'. "
                         % (j + 1, i + 1, c['uuid']) + SHAPE_HELP)
    seen, out, twice = {}, [], 0
    for c in data:
        k = seen.get(c['uuid'])
        if k is None:
            seen[c['uuid']] = len(out)
            out.append(c)
        else:
            twice += 1
            if str(c.get('updated_at') or '') > str(out[k].get('updated_at') or ''):
                out[k] = c
    if twice:
        print("note: %d chat(s) are listed more than once in %s; each was kept once." % (twice, path))
    return out


def dicts(items):
    """The dict entries of a list that should hold dicts. Anything else in it is ignored."""
    return [x for x in (items or []) if isinstance(x, dict)] if isinstance(items, list) else []


def day(value):
    """The YYYY-MM-DD at the start of an export time stamp, or '' when the value is not one."""
    s = str(value or '')[:10]
    return s if re.fullmatch(r'\d{4}-\d{2}-\d{2}', s) else ''


def active_branch(msgs):
    """(messages on the final branch of a chat, oldest first; a note when the chat's shape was unusual).

    The export stores each message with the ID of the message before it. A chat whose turns were edited or
    retried therefore holds several branches. The final branch is found by starting at the newest message that
    no other message follows, and walking back through the messages before it.

    The note is '' for an ordinary chat, 'no parent links' when no message names the one before it (every stored
    message is then kept, in stored order), and 'broken chain' when the walk stops at a message whose
    predecessor is not in the export, so earlier turns may be missing from the result.
    """
    msgs = dicts(msgs)
    if not msgs:
        return [], ''
    if not any('parent_message_uuid' in m for m in msgs):
        return list(msgs), ('no parent links' if len(msgs) > 1 else '')
    by = {m['uuid']: m for m in msgs if m.get('uuid')}
    parents = {m.get('parent_message_uuid') for m in msgs}
    pos = {id(m): i for i, m in enumerate(msgs)}
    leaves = [m for m in msgs if m.get('uuid') not in parents] or msgs
    leaf = max(leaves, key=lambda m: (str(m.get('created_at') or ''), str(m.get('updated_at') or ''), pos[id(m)]))
    chain, seen, cur = [], set(), leaf
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        chain.append(cur)
        cur = by.get(cur.get('parent_message_uuid'))
    chain.reverse()
    first = chain[0].get('parent_message_uuid')
    note = ''
    if first not in ROOT_PARENTS and first not in by:
        # Not a known "no message before this one" value. It is still fine when every other starting message
        # names the same value; otherwise a message in the middle of this chat is missing from the export.
        others = [m for m in msgs if m is not chain[0] and m.get('parent_message_uuid') not in by]
        if any(m.get('parent_message_uuid') != first for m in others):
            note = 'broken chain'
    return chain, note


def load_projects(path):
    """Projects from a folder of JSON files (one per project) or from one JSON file holding a list."""
    out = []
    if path is None:
        return out
    for f in (json_files(path) if os.path.isdir(path) else [path]):
        d = load_json(f)
        for x in (d if isinstance(d, list) else [d]):
            if isinstance(x, dict) and isinstance(x.get('uuid'), str) and x['uuid']:
                out.append(x)
    return out


def load_memories(path):
    """Memory from one JSON file, or from every JSON file in a folder, merged into one dict."""
    merged = {'memory_files': [], 'project_memories': {}, 'conversations_memory': ''}
    if path is None:
        return merged
    for f in (json_files(path) if os.path.isdir(path) else [path]):
        d = load_json(f)
        for m in (d if isinstance(d, list) else [d]):
            if not isinstance(m, dict):
                continue
            merged['memory_files'].extend(x for x in dicts(m.get('memory_files')) if isinstance(x.get('path'), str))
            if isinstance(m.get('project_memories'), dict):
                merged['project_memories'].update(m['project_memories'])
            cm = m.get('conversations_memory')
            if isinstance(cm, str) and cm.strip() and not merged['conversations_memory']:
                merged['conversations_memory'] = cm
    return merged


def load_routines(path):
    """Scheduled tasks as a list of dicts."""
    if path is None:
        return []
    d = load_json(path)
    if isinstance(d, dict):
        for key in ('claude_code_cloud', 'routines'):
            if isinstance(d.get(key), list):
                d = d[key]
                break
    if not isinstance(d, list):
        sys.exit("UNEXPECTED EXPORT SHAPE: routines.json should hold a list of scheduled tasks. " + SHAPE_HELP)
    return [r for r in d if isinstance(r, dict)]


def is_enabled(routine):
    # "enabled" has been seen as true/false and as the words "true"/"false"
    return str(routine.get('enabled')).lower() == 'true' and not routine.get('ended_at')


def schedule_text(schedule):
    """The raw schedule of a task as one string, whatever shape the export gives it."""
    if not schedule:
        return ''
    if isinstance(schedule, str):
        return schedule.strip()
    if isinstance(schedule, dict):
        return str(schedule.get('cron') or schedule.get('run_once_at') or '').strip()
    return json.dumps(schedule, ensure_ascii=True)


def project_names(projects):
    """{uuid: display name}. Unnamed projects get a stable placeholder name."""
    return {p['uuid']: ((p.get('name') or '').strip() or "untitled %s" % p['uuid'][:8]) for p in projects}


# ------------------------------------------------------------------------------------------------------------
# Packages and the record of projects made in the destination account
# ------------------------------------------------------------------------------------------------------------
def packages(folder):
    """[(package folder, content of its package.json)] for every project package under folder, by folder name."""
    if not os.path.isdir(folder):
        sys.exit("not a folder: %s" % folder)
    out = []
    for name in sorted(os.listdir(folder)):
        pj = os.path.join(folder, name, 'package.json')
        if os.path.isfile(pj):
            pk = load_json(pj)
            if isinstance(pk, dict) and pk.get('project'):
                out.append((os.path.join(folder, name), pk))
    return out


def load_recorded(path):
    """new_projects.json as {project name: {"url": ..., "old_uuid": ...}}."""
    d = load_json(path)
    if not isinstance(d, dict):
        sys.exit("%s should hold a JSON object: {\"<project name>\": {\"url\": ...}}" % path)
    return {k: (v if isinstance(v, dict) else {'url': v}) for k, v in d.items()}


def recorded_for(recorded, name, old_uuid=''):
    """(entry, '') for a project recorded in new_projects.json, or (None, why).

    Two old projects can share a name. An entry that was recorded for the other one (its old_uuid differs) is
    never used, so one project's files and memory cannot be checked against, or sent to, the other's.
    """
    e = recorded.get(name)
    if e is None:
        return None, 'no destination project is recorded for this project'
    if old_uuid and e.get('old_uuid') and e['old_uuid'] != old_uuid:
        return None, 'the destination project recorded under this name belongs to another old project of the same name'
    return e, ''


def project_id(url):
    """The project ID inside a project page URL, or ''."""
    m = re.search(r'/project/(%s)' % UUID.pattern, str(url or ''))
    return m.group(1) if m else ''
