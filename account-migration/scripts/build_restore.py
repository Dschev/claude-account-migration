#!/usr/bin/env python3
"""Build chat restore files from a Claude data export.

Usage:
  python3 build_restore.py CONVERSATIONS_JSON OUTDIR [--map MAP_JSON] [--priority "Project A,Project B"]
                           [--skip SKIP_JSON] [--skip-projects "Name,Name"] [--only-project NAME]
                           [--user-name NAME] [--part-max 36000] [--chat-max 150000] [--att-max 80000]
                           [--keep-empty] [--force]

CONVERSATIONS_JSON  conversations.json from the export of the SOURCE account
MAP_JSON            {"<chat uuid>": "<project name>"} as written by build_map.py.
                    Chats not listed go to "(no project)".
SKIP_JSON           chats to leave out: a JSON list of chat uuids, or {"any label": ["<chat uuid>", ...]}.
                    May be given more than once.
--priority          project names to restore first, in this order
--skip-projects     leave out every chat of these projects (for projects the owner is holding back)
--only-project      build one project only
                    Names are matched exactly against the map. A name that matches no project stops the build.
                    --priority and --skip-projects take a comma-separated list and may be repeated; give a name
                    that itself contains a comma in an option of its own.
--user-name         label for the owner's turns in the record (default: User)
--keep-empty        also restore chats that have no text at all (deleted chats often export that way)
--force             build again over a work list in which nothing has been sent yet. The files of the earlier
                    build are moved into OUTDIR/_replaced_<time>/. A work list that records progress is never
                    written over, with or without --force: build into another folder instead.

Outputs in OUTDIR:
  <project folder>/<date> <title> <code>[ part k of n].md   one file per message to send (a "part")
  <project folder>/<date> <title> <code> attachments.md     text of the old chat's attachments, when small enough
  control.csv          one row per part: the resumable work list (read and update it with ctl.py)
  manifest.json        full detail per chat (hashes, sizes, parts, redactions, notes)
  skipped_empty.json   chats left out because they held no text
  build_summary.txt    what this script printed, kept for the plan
Nothing is uploaded or sent by this script.

Each part ends with a line ENDMARK-<code>-<k>of<n>. A copy is complete when that line shows up in the reply.
File names are reduced to plain ASCII on purpose: upload tools and synced folders handle them reliably.
The full title is kept in control.csv.
"""
import argparse
import collections
import difflib
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

COLS = ['order', 'project', 'chat_uuid', 'title', 'created', 'updated', 'group', 'part', 'first_in_chat', 'file',
        'chars', 'endmark', 'companion', 'new_title', 'status', 'new_chat_url', 'model', 'sent_at', 'done_at', 'notes']
NOPROJ = '(no project)'
PART_MIN = 3000
NO_TEXT = "(no text in this turn)"


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


# ---------------------------------------------------------------------------------------------------------------
# Secret scrubbing. Old chats often hold keys and passwords. Every restored copy goes through scrub() so those
# values are not sent again. It is a fixed list of shapes: it misses secrets of other shapes (a short password,
# a card number, a recovery code), and now and then it hides a harmless word. It leans toward hiding.
# ---------------------------------------------------------------------------------------------------------------
def looks_random(v):
    """True for a value that mixes letters and digits and is not a slug of plain words and numbers."""
    if not (re.search(r'\d', v) and re.search(r'[A-Za-z]', v)):
        return False
    chunks = [c for c in re.split(r'[-_.]', v) if c]
    return not (len(chunks) >= 3 and all(c.isalpha() or c.isdigit() for c in chunks))


def _if_random(marker, value_group=0, lead_group=None):
    def sub(m):
        if not looks_random(m.group(value_group)):
            return m.group(0)
        return (m.group(lead_group) if lead_group else '') + marker
    return sub


# Shapes the first migration ran with.
SECRET_PATTERNS = [
    (re.compile(r'sk-ant-[A-Za-z0-9]+[\s\-]+[A-Za-z0-9_\-]{20,}'), '[REDACTED ANTHROPIC KEY]'),  # key split by a space or line break
    (re.compile(r'sk-ant-[A-Za-z0-9_\-]{20,}'), '[REDACTED ANTHROPIC KEY]'),
    (re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}'), _if_random('[REDACTED API KEY]')),
    (re.compile(r'\bgh[pousr]_[A-Za-z0-9]{30,}'), '[REDACTED GITHUB TOKEN]'),
    (re.compile(r'\bgithub_pat_[A-Za-z0-9_]{40,}'), '[REDACTED GITHUB TOKEN]'),
    (re.compile(r'\bAIza[0-9A-Za-z_\-]{35}\b'), '[REDACTED GOOGLE KEY]'),
    (re.compile(r'\bAKIA[0-9A-Z]{16}\b'), '[REDACTED AWS KEY ID]'),
    (re.compile(r'\bxox[baprs]-[A-Za-z0-9\-]{10,}'), '[REDACTED SLACK TOKEN]'),
    (re.compile(r'\beyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}'), '[REDACTED TOKEN]'),
    (re.compile(r'(?i)\b(AccountKey|SharedAccessSignature|sig)=([A-Za-z0-9+/%=]{24,})'), r'\1=[REDACTED]'),
    (re.compile(r'(?i)\bBearer\s+[A-Za-z0-9_\-\.=]{24,}'), 'Bearer [REDACTED]'),
    # keys carried inside URLs: a connector address with the key in its path, and query-string keys
    (re.compile(r'(/mcp/)([A-Za-z0-9_\-]{20,})'), _if_random('[REDACTED URL KEY]', 2, 1)),
    (re.compile(r'(?i)([?&](?:key|token|code|secret|sig|signature|api[_-]?key|apikey|access[_-]?token|auth)=)([^&\s\'"`<>)\]]{16,})'),
     _if_random('[REDACTED]', 2, 1)),
]

# Shapes added after the first migration, from a review of what the list above let through. Tested on made-up text.
SECRET_PATTERNS += [
    (re.compile(r'\b[sr]k_(?:live|test)_[A-Za-z0-9]{16,}'), '[REDACTED API KEY]'),
    (re.compile(r'\bwhsec_[A-Za-z0-9]{24,}'), '[REDACTED API KEY]'),
    (re.compile(r'\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}'), '[REDACTED API KEY]'),
    (re.compile(r'\bGOCSPX-[A-Za-z0-9_\-]{20,}'), '[REDACTED API KEY]'),
    (re.compile(r'\bhf_[A-Za-z0-9]{30,}'), '[REDACTED TOKEN]'),
    (re.compile(r'\bglpat-[A-Za-z0-9_\-]{20,}'), '[REDACTED TOKEN]'),
    (re.compile(r'\bnpm_[A-Za-z0-9]{36,}'), '[REDACTED TOKEN]'),
    (re.compile(r'\b(?:secret|ntn)_[A-Za-z0-9]{40,}'), '[REDACTED TOKEN]'),
    (re.compile(r'\b\d{8,10}:[A-Za-z0-9_\-]{35}\b'), '[REDACTED TOKEN]'),
    (re.compile(r'(https://hooks\.slack\.com/services/)[A-Za-z0-9/]{20,}'), r'\1[REDACTED]'),
    (re.compile(r'(https://(?:ptb\.|canary\.)?discord(?:app)?\.com/api/webhooks/\d+/)[A-Za-z0-9_\-]{20,}'), r'\1[REDACTED]'),
    (re.compile(r'(?i)(\bAuthorization\s*[:=]\s*["\']?(?:Basic|Token|Digest|ApiKey)\s+)[A-Za-z0-9+/=_\-\.]{8,}'), r'\1[REDACTED]'),
    # a password inside an address: scheme://user:password@host
    (re.compile(r'(?i)\b([a-z][a-z0-9+.\-]{1,20}://[^/\s:@]{0,64}:)([^\s/]+)(@)(?=[^\s/@:]+)'), lambda m: _url_password(m)),
]
SSHPASS = re.compile(r'(?i)(\bsshpass\s+-p\s*["\']?)[^\s"\']{3,}')
CURL_USER = re.compile(r'(?im)^([^\n]*\bcurl\b[^\n]*?\s(?:-u|--user)[ =]+["\']?[^\s:"\']{1,64}:)[^\s"\']{3,}')
PK_BEGIN = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY[A-Z ]*-----')
PK_END = re.compile(r'-----END [A-Z ]*PRIVATE KEY[A-Z ]*-----')
PK_BODY = re.compile(r'(?:\s*\n[A-Za-z0-9+/=]{16,}[ \t]*)+')

# keyword = value pairs such as "password: Abc12345", "API_KEY=...", {"client_secret": "..."}.
KEYWORD = (r'(?:pass(?:word|wd|phrase|code)|pwd|client[_ -]?secret|secret(?:[_ -]?(?:access[_ -]?)?key)?|'
           r'api[_ -]?(?:key|token|secret)|apikey|(?:access|auth|bearer|refresh|session|bot|personal[_ -]?access)[_ -]?token|'
           r'token|private[_ -]?key|access[_ -]?key)')
KV = re.compile(r'(?i)((?:(?:\b|(?<=[a-z0-9_]))' + KEYWORD + r'|\bpass)["\'`]?(?:\s*[:=]\s*|\s+(?:is|was)\s+(?:now\s+)?))(["\'`]?)'
                r'([^\s"\'`<>]{6,})')
KV_SKIP = re.compile(r'(?i)^(os\.|process\.|env\b|getenv|api_key|apikey|self\.|settings\.|config\.|your|xxx|\*\*\*|redacted|'
                     r'\[redacted|none\b|null\b|true\b|false\b|\$|%|\{|\[)')
PW_KEYS = re.compile(r'(?i)^["\'`]?(?:\w*?)(?:password|passwd|pwd|passphrase|passcode)')
CODE_REF = re.compile(r'^[A-Za-z_][\w]*(?:\.[A-Za-z_][\w]*)+(?:[(\[]|$)|^[A-Za-z_][\w.]*\(')
NAMES_A_SECRET = re.compile(r'(?i)pass(?:word|wd|phrase|code)|pwd|secret|token|credential|_key\b|\bkey_')
TRAIL = re.compile(r'[,.;:)\]}]+$')
# ordinary words that follow "password is" or "password:" in prose, schemas and code
COMMON_WORDS = frozenset("""
required optional incorrect correct invalid expired missing changed updated different something anything nothing
everything encrypted protected sensitive available mandatory displayed generated complete compromised temporary
provided supplied entered expected accepted rejected returned validated verified confirmed unchanged forgotten
obviously probably definitely actually currently automatically randomly securely correctly properly basically
literally apparently supposed considered included configured specified defined undefined assigned attached
embedded hardcoded stored saved hashed salted masked hidden visible string number boolean integer nullable
varchar public private secure strong weaker stronger simple unknown working broken needed wanted before after
between through because should would could always never already exactly identical mismatch rotated revoked
leaked exposed shared reused unique managed handled ignored disabled enabled allowed blocked limited stringfield
charfield textfield field column value values object array buffer bytes hidden-input
""".split())

# a quoted value right after the word password, for example: site password (`Abc12345`)
PWQ = re.compile(r'(?i)(password\W{0,4}[`"\'])([^`"\'\s]{6,})(?=[`"\'])')
# "the password for the portal is Abc123!x": a few words between the keyword and the value
PW_PROSE = re.compile(r'(?i)(\bpass(?:word|code|phrase)\b[^\n.;:=]{1,40}?\s(?:is|was)\s+(?:now\s+)?["\'`]?)([^\s"\'`<>]{6,})')


def _url_password(m):
    v = m.group(2)
    if KV_SKIP.match(v) or re.search(r'[<>{}$]', v) or (NAMES_A_SECRET.search(v) and not re.search(r'\d', v)):
        return m.group(0)                            # a placeholder such as user:${DB_PASSWORD}@host
    return m.group(1) + '[REDACTED]' + m.group(3)


def _strong(v):
    return bool(re.search(r'[A-Za-z]', v) and (re.search(r'\d', v) or re.search(r'[!@#$%^&*]', v)))


def _pwq_sub(m):
    val = m.group(2)
    if KV_SKIP.match(val) or not (re.search(r'\d', val) and re.search(r'[A-Za-z]', val)):
        return m.group(0)
    return m.group(1) + '[REDACTED]'


def _prose_sub(m):
    val = TRAIL.sub('', m.group(2))
    if len(val) < 6 or KV_SKIP.match(val) or CODE_REF.match(val) or not _strong(val):
        return m.group(0)
    return m.group(1) + '[REDACTED]' + m.group(2)[len(val):]


def _kv_sub(m):
    lead, quote, raw = m.group(1), m.group(2), m.group(3)
    is_pw = bool(PW_KEYS.match(lead.strip()))
    if not is_pw:
        raw = re.split(r'[,;(){}\[\]]', raw)[0]     # values of keys and tokens do not carry these
    val = TRAIL.sub('', raw)
    if KV_SKIP.match(val) or CODE_REF.match(val):
        return m.group(0)
    if NAMES_A_SECRET.search(val) and not re.search(r'\d', val):
        return m.group(0)                            # the name of a variable (hashed_password), not a secret
    if is_pw:
        if len(val) < 6 or (len(val) < 8 and val.isalpha()):
            return m.group(0)                        # too short to tell from an ordinary word
        if re.fullmatch(r"[A-Za-z'-]+", val) and val.lower() in COMMON_WORDS:
            return m.group(0)
        if re.match(r'[A-Za-z]+[\[(]', val) and re.match(r'[A-Za-z]+', val).group(0).lower() in COMMON_WORDS:
            return m.group(0)                        # a type such as Optional[str]
    elif len(val) < 8 or not looks_random(val):
        return m.group(0)
    return lead + quote + '[REDACTED]' + m.group(3)[len(val):]


def _private_keys(t):
    if 'PRIVATE KEY' not in t:
        return t
    out, pos = [], 0
    while True:
        m = PK_BEGIN.search(t, pos)
        if not m:
            break
        e = PK_END.search(t, m.end(), m.end() + 20000)
        if e:
            end = e.end()
        else:
            b = PK_BODY.match(t, m.end())           # no END line: hide the key lines that follow
            end = b.end() if b else m.end()
        out += [t[pos:m.start()], '[REDACTED PRIVATE KEY]']
        pos = end
    out.append(t[pos:])
    return ''.join(out)


def scrub(t):
    """Return (text with secret-shaped values replaced, number of replacements)."""
    before = t.count('[REDACTED')
    t = _private_keys(t)
    for p, r in SECRET_PATTERNS:
        t = p.sub(r, t)
    if 'sshpass' in t.lower():
        t = SSHPASS.sub(r'\1[REDACTED]', t)
    if 'curl' in t.lower():
        t = CURL_USER.sub(r'\1[REDACTED]', t)
    t = KV.sub(_kv_sub, t)
    t = PWQ.sub(_pwq_sub, t)
    t = PW_PROSE.sub(_prose_sub, t)
    return t, max(0, t.count('[REDACTED') - before)


# ---------------------------------------------------------------------------------------------------------------
# Reading the export
# ---------------------------------------------------------------------------------------------------------------
def load_skip(X, paths):
    skip = set()
    for p in paths or []:
        d = X.load_json(p)
        if isinstance(d, dict):
            for v in d.values():
                skip.update(v if isinstance(v, list) else [v])
        elif isinstance(d, list):
            skip.update(d)
        else:
            sys.exit("%s should hold a JSON list of chat IDs, or {\"label\": [chat IDs]}" % p)
    return {s.strip() for s in skip if isinstance(s, str)}


def safe_name(s, n=70):
    """A plain ASCII file name. Kept here because cowork_build.py uses it too."""
    s = re.sub(r'[^A-Za-z0-9 ._-]+', '', ' '.join(str(s or '').split())).strip()
    s = re.sub(r'\s+', ' ', s)[:n].strip(' .') or 'untitled'
    return '_' + s if s.split('.')[0].strip().upper() in RESERVED else s   # names Windows will not create


RESERVED = {'CON', 'PRN', 'AUX', 'NUL'} | {'COM%d' % i for i in range(1, 10)} | {'LPT%d' % i for i in range(1, 10)}


def render_blocks(X, conv, user_name='User', stats=None):
    """Turn one chat into (messages on the final branch, [(heading, notes, body)], redactions, attachments, note)."""
    msgs, branch_note = X.active_branch(conv.get('chat_messages') or [])
    blocks, red, atts = [], 0, []
    for m in msgs:
        who = user_name if m.get('sender') == 'human' else 'Claude'
        parts, tools = [], []
        for it in X.dicts(m.get('content')):
            ty = it.get('type')
            if stats is not None:
                stats['types'][str(ty or '(none)')] += 1
            if ty == 'text' and isinstance(it.get('text'), str) and it['text'].strip():
                parts.append(X.fix_text(it['text']).strip())
            elif ty == 'tool_use':
                tools.append(X.one_line(it.get('name') or 'tool')[:60])
        if not parts and isinstance(m.get('text'), str) and m['text'].strip():
            parts.append(X.fix_text(m['text']).strip())
        files = [X.one_line(X.fix_text(f['file_name']))[:200] for f in X.dicts(m.get('files'))
                 if isinstance(f.get('file_name'), str) and f['file_name']]
        ts = str(m.get('created_at') or '')[:16].replace('T', ' ')
        ts = ts if re.fullmatch(r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}', ts) else 'time not recorded'
        head = "## %s (%s UTC)" % (who, ts) if ts[0].isdigit() else "## %s (%s)" % (who, ts)
        notes = []
        if files:
            shown = files[:40]
            notes.append("[Attached files: " + ", ".join(shown) + (" and %d more" % (len(files) - 40) if len(files) > 40 else '') + "]")
        for a in X.dicts(m.get('attachments'))[:40]:
            nm = X.one_line(X.fix_text(a.get('file_name') or 'pasted text'))[:200]
            ec = X.fix_text(a.get('extracted_content')) if isinstance(a.get('extracted_content'), str) else ''
            notes.append("[Attachment: %s, %d characters of text]" % (nm, len(ec)))
            if ec.strip():
                atts.append((ts, who, nm, ec))
        if tools:
            c = collections.OrderedDict()
            for t in tools:
                c[t] = c.get(t, 0) + 1
            notes.append("[Claude used tools: " + ", ".join("%s x%d" % kv for kv in list(c.items())[:30]) + "]")
        if stats is not None:
            stats['messages'] += 1
            if not parts:
                stats['no_text'] += 1
        body = "\n\n".join(parts) if parts else NO_TEXT
        body, k = scrub(body)
        red += k
        blocks.append((head, notes, body))
    return msgs, blocks, red, atts, branch_note


def is_empty(blocks):
    """True when a chat has nothing to restore: no text, no attachment and no file name in any turn."""
    return all(body == NO_TEXT and not notes for _, notes, body in blocks)


# ---------------------------------------------------------------------------------------------------------------
# Splitting into parts
# ---------------------------------------------------------------------------------------------------------------
def split_long(text, limit):
    """Split text into pieces of at most limit characters, at paragraph, then line, then hard boundaries."""
    if len(text) <= limit:
        return [text]
    out, cur = [], ''

    def flush():
        nonlocal cur
        if cur:
            out.append(cur)
            cur = ''
    for para in text.split('\n\n'):
        if len(para) > limit:
            flush()
            line_cur = ''
            for line in para.split('\n'):
                while len(line) > limit:
                    if line_cur:
                        out.append(line_cur)
                        line_cur = ''
                    out.append(line[:limit])
                    line = line[limit:]
                if line_cur and len(line_cur) + len(line) + 1 > limit:
                    out.append(line_cur)
                    line_cur = line
                else:
                    line_cur = (line_cur + '\n' + line) if line_cur else line
            if line_cur:
                out.append(line_cur)
            continue
        if len(cur) + len(para) + 2 > limit:
            flush()
            cur = para
        else:
            cur = (cur + '\n\n' + para) if cur else para
    flush()
    return out


def block_units(blocks, limit):
    """Turn (head, notes, body) blocks into text units no longer than limit."""
    units = []
    for head, notes, body in blocks:
        pre = head + "\n\n" + ("\n\n".join(notes) + "\n\n" if notes else "")
        if len(pre) > limit // 2:                   # a turn with a very long list of attachment notes
            for piece in split_long(pre.rstrip('\n'), limit):
                units.append(piece)
            pre = (head[:-1] + ", continued)\n\n") if head.endswith(')') else (head + " (continued)\n\n")
        room = max(500, limit - len(pre) - 40)
        pieces = split_long(body, room)
        for i, p in enumerate(pieces):
            if i == 0:
                units.append(pre + p)
            elif head.endswith(')'):
                units.append(head[:-1] + ", continued)\n\n" + p)
            else:
                units.append(head + " (continued)\n\n" + p)
    return units


def pack(units, limit):
    """Group units into parts of at most limit characters. A unit is never split here."""
    parts, cur = [], []
    size = 0
    for u in units:
        if cur and size + len(u) + 2 > limit:
            parts.append(cur)
            cur = []
            size = 0
        cur.append(u)
        size += len(u) + 2
    if cur:
        parts.append(cur)
    return parts


def group_parts(parts, chat_max):
    """Group part indexes into new chats so that no new chat holds more than chat_max characters."""
    groups, cur, size = [], [], 0
    for i, p in enumerate(parts):
        plen = sum(len(u) + 2 for u in p)
        if cur and size + plen > chat_max:
            groups.append(cur)
            cur = []
            size = 0
        cur.append(i)
        size += plen
    if cur:
        groups.append(cur)
    return groups


def rel(path, root):
    """Relative path with forward slashes, so the work list reads the same on every system."""
    return os.path.relpath(path, root).replace(os.sep, '/')


def cell(s):
    """A title as a work list cell. A cell that starts with = + - or @ is read as a formula by spreadsheet
    programs, so such a title gets a space in front. The title used for the new chat is in new_title."""
    return ' ' + s if s[:1] in ('=', '+', '-', '@') else s


def guard_existing(X, outdir, force):
    """Never write over a work list that records progress. Move an unstarted earlier build aside on --force."""
    ctl = os.path.join(outdir, 'control.csv')
    if not os.path.exists(ctl):
        return ''
    cols, old = X.read_csv(ctl, COLS)   # stops when the file cannot be read as a work list
    started = [r for r in old if r['status'] != 'pending']
    if started:
        sys.exit("REFUSED: %s already records progress (%d rows are past 'pending'). It is never written over, "
                 "with or without --force. Build into another folder." % (ctl, len(started)))
    if not force:
        sys.exit("REFUSED: %s exists. Nothing in it has been sent yet. Pass --force to build again here "
                 "(the earlier files are moved into a _replaced_ folder), or build into another folder." % ctl)
    aside = os.path.join(outdir, '_replaced_' + time.strftime('%Y%m%d-%H%M%S'))
    moved = 0
    names = ['control.csv', 'control.csv.bak', 'manifest.json', 'skipped_empty.json', 'build_summary.txt']
    names += [r[k] for r in old for k in ('file', 'companion') if r.get(k)]
    for name in dict.fromkeys(names):
        src = os.path.normpath(os.path.join(outdir, name))
        if not src.startswith(os.path.normpath(outdir) + os.sep) or not os.path.isfile(src):
            continue
        dst = os.path.join(aside, os.path.relpath(src, outdir))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(src, dst)
        moved += 1
    return "earlier build moved aside: %d files -> %s" % (moved, aside)


def unknown_name(name, known, option):
    close = difflib.get_close_matches(name, sorted(known), n=3, cutoff=0.6)
    sys.exit('UNKNOWN PROJECT NAME given with %s: "%s". Names are matched exactly against the map%s.\n'
             'Projects in the map: %s\nA name that contains a comma goes in an option of its own, and a '
             'project without chats is not in the map (leave it out). Nothing was built.'
             % (option, name, ' (did you mean: %s?)' % '; '.join(close) if close else '',
                '; '.join(sorted(known, key=str.lower))))


def names_given(values, known, option):
    """Project names from a repeatable, comma-separated option, checked against the names in the map."""
    out = []
    for v in values or []:
        v = v.strip()
        if not v:
            continue
        for name in ([v] if v in known else [x.strip() for x in v.split(',') if x.strip()]):
            if name not in known:
                unknown_name(name, known, option)
            if name not in out:
                out.append(name)
    return out


def header_lines(title, uuid, date, updated, project, n_branch, n_stored, k, n):
    if k == 1:
        hdr = ["# %s" % title + (" (record part 1 of %d)" % n if n > 1 else ''), "",
               "RESTORED RECORD of a conversation from my previous Claude account.",
               "- Original chat ID: %s" % uuid,
               "- Started: %s   Last message: %s" % (date or 'not recorded', updated or 'not recorded'),
               "- Project: %s" % project,
               "- Messages on the final branch: %d (of %d stored)" % (n_branch, n_stored)]
        if n > 1:
            hdr.append("- This file is part 1 of %d of the record." % n)
        hdr += ["- Facts and numbers here are as of the dates shown and may be out of date.", "", "---", "", ""]
    else:
        hdr = ["# %s (record part %d of %d)" % (title, k, n), "",
               "Continuation of the restored record. Original chat ID: %s" % uuid, "", "---", "", ""]
    return "\n".join(hdr)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src', help='conversations.json of the source account')
    ap.add_argument('outdir')
    ap.add_argument('--map', help='chat_to_project.json from build_map.py')
    ap.add_argument('--skip', action='append', help='JSON file listing chat uuids to leave out; may repeat')
    ap.add_argument('--skip-projects', action='append', help='project names to leave out; comma-separated, may repeat')
    ap.add_argument('--priority', action='append', help='project names to restore first, in this order; comma-separated, may repeat')
    ap.add_argument('--only-project')
    ap.add_argument('--user-name', default='User', help="label for the owner's turns (default: User)")
    ap.add_argument('--part-max', type=int, default=36000)
    ap.add_argument('--chat-max', type=int, default=150000)
    ap.add_argument('--att-max', type=int, default=80000)
    ap.add_argument('--keep-empty', action='store_true')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args()
    X = lib()
    if a.part_max < PART_MIN:
        sys.exit("--part-max must be at least %d: every part carries a header and an end marker." % PART_MIN)
    if a.chat_max < a.part_max:
        sys.exit("--chat-max must not be smaller than --part-max.")
    user_name = X.one_line(a.user_name) or 'User'

    convs = X.load_conversations(a.src)
    cmap = {}
    if a.map:
        cmap = X.load_json(a.map)
        if not isinstance(cmap, dict) or not all(isinstance(v, str) for v in cmap.values()):
            sys.exit("%s should hold {\"<chat uuid>\": \"<project name>\"}, as written by build_map.py" % a.map)
    known = set(cmap.values()) | {NOPROJ}
    held = set(names_given(a.skip_projects, known, '--skip-projects'))
    prio = names_given(a.priority, known, '--priority')
    only = (a.only_project or '').strip() or None
    if only and only not in known:
        unknown_name(only, known, '--only-project')
    skip = load_skip(X, a.skip)
    os.makedirs(a.outdir, exist_ok=True)
    moved_note = guard_existing(X, a.outdir, a.force)

    def pkey(p):
        if p in prio:
            return (0, prio.index(p), '')
        if p == NOPROJ:
            return (2, 0, '')
        return (1, 0, p.lower())

    total_in = len(convs)
    n_skip_list = sum(1 for c in convs if c['uuid'] in skip)
    n_no_msgs = sum(1 for c in convs if c['uuid'] not in skip and not c.get('chat_messages'))
    convs = [c for c in convs if c['uuid'] not in skip and c.get('chat_messages')]
    convs.sort(key=lambda c: (pkey(cmap.get(c['uuid'], NOPROJ)), str(c.get('created_at') or '')))

    stats = {'types': collections.Counter(), 'messages': 0, 'no_text': 0}
    rows, manifest, empties = [], [], []
    branch_notes = collections.OrderedDict()
    att_dropped = []
    n_held = n_other = 0
    order = 0
    over = 0
    for c in convs:
        project = cmap.get(c['uuid'], NOPROJ)
        if only and project != only:
            n_other += 1
            continue
        if project in held:
            n_held += 1
            continue
        title = X.one_line(X.fix_text(c.get('name'))) or '(untitled)'
        msgs, blocks, red, atts, branch_note = render_blocks(X, c, user_name, stats)
        if not blocks:
            continue
        if is_empty(blocks) and not a.keep_empty:
            empties.append({'uuid': c['uuid'], 'name': title, 'created': X.day(c.get('created_at')), 'messages': len(msgs)})
            continue
        if branch_note:
            branch_notes.setdefault(branch_note, []).append((c['uuid'], title))
        code = hashlib.sha1(c['uuid'].encode()).hexdigest()[:8]
        date, updated = X.day(c.get('created_at')), X.day(c.get('updated_at'))
        n_stored = len(c['chat_messages'])
        # room for the header and the end marker: 700 characters, more when the title or project name is long
        h_title, h_project = title, project
        head_room = max(700, len(header_lines(h_title, c['uuid'], date, updated, h_project, len(msgs), n_stored, 1, 999)) + 60)
        if head_room > a.part_max // 2:             # an extremely long title or project name: shorten it in the header only
            h_title, h_project = title[:200] + ' ...', project[:200]
            head_room = max(700, len(header_lines(h_title, c['uuid'], date, updated, h_project, len(msgs), n_stored, 1, 999)) + 60)
        units = block_units(blocks, a.part_max - head_room)
        parts = pack(units, a.part_max - head_room)
        n = len(parts)
        # companion file with the text of attachments from the old chat
        att_total = sum(len(e[3]) for e in atts)
        companion, att_note = '', ''
        pdir = os.path.join(a.outdir, safe_name(project, 60))
        os.makedirs(pdir, exist_ok=True)
        base = "%s %s" % (date or 'undated', safe_name(title))
        if atts and att_total <= a.att_max:
            lines = ["# Attachments from: %s" % title, "",
                     "Text of the files and pasted content that were attached in the original conversation.",
                     "Reference only. Do not reproduce this file.", ""]
            for ts, who, nm, ec in atts:
                ec, k = scrub(ec)
                red += k
                lines += ["## Attachment: %s (%s, %s UTC)" % (nm, who, ts), "", ec, ""]
            companion = os.path.join(pdir, "%s %s attachments.md" % (base, code))
            X.write_text(companion, "\n".join(lines))
        elif atts:
            att_note = "attachment text not carried (%d chars, over limit)" % att_total
            att_dropped.append((c['uuid'], title, att_total))
        # group parts into new chats
        groups = group_parts(parts, a.chat_max - (att_total // 2 if companion else 0))
        G = len(groups)
        entry = {'chat_uuid': c['uuid'], 'title': title, 'project': project, 'created': c.get('created_at'),
                 'updated': c.get('updated_at'), 'msgs_branch': len(msgs), 'msgs_stored': n_stored,
                 'redactions': red, 'code': code, 'parts': [], 'groups': G, 'branch_note': branch_note,
                 'attachments_chars': att_total, 'companion': rel(companion, a.outdir) if companion else ''}
        total = 0
        for gi, g in enumerate(groups, 1):
            new_title = "%s %s" % (date or 'undated', title) + (" (%d of %d)" % (gi, G) if G > 1 else '')
            for pos, i in enumerate(g):
                k = i + 1
                mark = "ENDMARK-%s-%dof%d" % (code, k, n)
                hdr = header_lines(h_title, c['uuid'], date, updated, h_project, len(msgs), n_stored, k, n)
                text = hdr + "\n\n".join(parts[i]) + "\n\n%s\n" % mark
                fn = "%s %s" % (base, code) + (" part %d of %d" % (k, n) if n > 1 else '') + ".md"
                fp = os.path.join(pdir, fn)
                X.write_text(fp, text)
                sha = hashlib.sha256(text.encode('utf-8')).hexdigest()
                total += len(text)
                over += len(text) > a.part_max
                order += 1
                entry['parts'].append({'k': k, 'n': n, 'group': gi, 'file': rel(fp, a.outdir),
                                       'chars': len(text), 'sha256': sha, 'endmark': mark})
                rows.append({'order': order, 'project': project, 'chat_uuid': c['uuid'], 'title': cell(title),
                             'created': date, 'updated': updated, 'group': "%d of %d" % (gi, G),
                             'part': "%d of %d" % (k, n), 'first_in_chat': 'yes' if pos == 0 else 'no',
                             'file': rel(fp, a.outdir), 'chars': len(text), 'endmark': mark,
                             'companion': (rel(companion, a.outdir) if (companion and k == 1) else ''),
                             'new_title': new_title, 'status': 'pending', 'new_chat_url': '', 'model': '',
                             'sent_at': '', 'done_at': '', 'notes': att_note if k == 1 else ''})
        entry['chars'] = total
        manifest.append(entry)

    X.write_csv(os.path.join(a.outdir, 'control.csv'), COLS, rows, backup=False)
    with open(os.path.join(a.outdir, 'manifest.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=1)
    with open(os.path.join(a.outdir, 'skipped_empty.json'), 'w', encoding='utf-8') as f:
        json.dump(empties, f, indent=1)

    # summary, printed and kept as build_summary.txt
    L = []

    def say(s=''):
        L.append(s)
        print(s)
    per = collections.OrderedDict()
    for e in manifest:
        d = per.setdefault(e['project'], {'chats': 0, 'parts': 0, 'chars': 0, 'new_chats': 0, 'redactions': 0})
        d['chats'] += 1
        d['parts'] += len(e['parts'])
        d['chars'] += e['chars']
        d['new_chats'] += e['groups']
        d['redactions'] += e['redactions']
    say("%-40s %6s %9s %8s %11s %10s" % ('project', 'chats', 'new chats', 'messages', 'chars', 'redactions'))
    for p, d in per.items():
        say("%-40s %6d %9d %8d %11d %10d" % (p[:40], d['chats'], d['new_chats'], d['parts'], d['chars'], d['redactions']))
    say("%-40s %6d %9d %8d %11d %10d" % ('TOTAL', sum(d['chats'] for d in per.values()), sum(d['new_chats'] for d in per.values()),
                                          sum(d['parts'] for d in per.values()), sum(d['chars'] for d in per.values()),
                                          sum(d['redactions'] for d in per.values())))
    say()
    say("chats in the export: %d   restored here: %d   left out: on a skip list %d, no messages %d, no text at all %d, "
        "held projects %d" % (total_in, len(manifest), n_skip_list, n_no_msgs, len(empties), n_held)
        + (", other projects (--only-project) %d" % n_other if only else ''))
    if moved_note:
        say(moved_note)
    if stats['messages']:
        share = stats['no_text'] / stats['messages']
        kinds = ", ".join("%s %d" % kv for kv in stats['types'].most_common(8))
        say("message content kinds seen: %s" % (kinds or '(none)'))
        if share > 0.3:
            say("WARNING: %d of %d turns had no text (%.0f%%). The export format may have changed. Open one part file and "
                "compare it with the same chat in the source account before going on." % (stats['no_text'], stats['messages'], 100 * share))
    if att_dropped:
        say("attachment text NOT carried for %d chat(s), %d characters in all (over --att-max, %d per chat). "
            "The largest: %s. Tell the owner; the text is still in the export."
            % (len(att_dropped), sum(x[2] for x in att_dropped), a.att_max,
               "; ".join("%s (%d)" % (t[:50], n) for _, t, n in sorted(att_dropped, key=lambda x: -x[2])[:5])))
    explain = {'no parent links': "had no links between their messages, so every stored message was kept in stored order "
                                  "(edited or retried turns, if any, are all in the record)",
               'broken chain': "have a final branch that stops at a message whose predecessor is not in the export, so "
                               "earlier turns may be missing from the record"}
    for note, chats in branch_notes.items():
        say("WARNING: %d chat(s) %s. Compare them with the source account: %s"
            % (len(chats), explain.get(note, note), "; ".join("%s (%s)" % (t[:40], u) for u, t in chats[:8])
               + (" ... and %d more, marked branch_note in manifest.json" % (len(chats) - 8) if len(chats) > 8 else '')))
    if over:
        say("WARNING: %d part(s) are longer than --part-max. Look for them in control.csv (chars column)." % over)
    if a.map:
        usable = {c['uuid'] for c in convs}
        unknown = [u for u in cmap if u not in usable and u not in skip]
        if unknown:
            say("note: %d chats in the map are not restorable from this export (not in it, or without messages)." % len(unknown))
    X.write_text(os.path.join(a.outdir, 'build_summary.txt'), "\n".join(L) + "\n")


if __name__ == '__main__':
    main()
