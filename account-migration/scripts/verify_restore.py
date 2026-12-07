#!/usr/bin/env python3
"""Check restored chats against their source files, using an export of the DESTINATION account.

Usage:
  python3 verify_restore.py DEST_CONVERSATIONS_JSON RESTORE_DIR [--report report.csv]
                            [--min-coverage 0.98] [--gap 8]

DEST_CONVERSATIONS_JSON  conversations.json from an export of the destination account
RESTORE_DIR              the folder made by build_restore.py (holds control.csv and the part files)

For every part in control.csv the script finds the restored chat in the destination export (by the chat ID in
new_chat_url, else by a title that only one chat carries) and compares Claude's reply with the part file,
word by word and in both directions: words of the part that the reply lacks, and words of the reply that are
not in the part.
  - the part's ENDMARK line must be in the reply
  - coverage: the share of the record's words that the reply holds, in the same order. Lines are lined up
    first, then the words inside lines that differ
  - gaps: stretches of --gap or more words in a row that are missing from the reply (a dropped paragraph,
    table row or link address)
  - whole lines: no line of the record may be missing from the reply altogether, however short it is
  - turn headings: every line that starts with "## " must be in the reply. A heading that is there with a
    word or two changed (a wrong time stamp) counts as an edit, not as a missing heading
  - small edits: every single word that was changed, dropped or added is counted and its place is listed

What is compared: every letter and digit, and the signs that carry meaning in numbers, code and tables:
currency signs, % / & @ ! and the per mille sign, < > = + and the other math signs, a minus sign right in
front of a number (-5, -.5, -$5), a point or comma inside a number, a point in front of one (.5), and symbols
such as check marks, arrows, degree signs and emoji. In this file "word" means any of these. An accent or vowel
sign belongs to its letter.
What is NOT compared, because a model that retypes text changes these and the meaning stays: letter case;
sentence punctuation (. , ; : ? and brackets); quote marks; dashes and hyphens; the marks Markdown uses for
layout (* _ # ` ~ | ^ and backslashes); bullets ("-", "*" or "+" and a space at the start of a line, which
also takes the markers of a unified diff when a space follows them), and ONE list number of up to three digits
at the start of a line; quote markers at the start of a line; a minus sign followed by a space or a letter;
spacing and line breaks; characters that cannot be seen (soft
hyphens, zero-width spaces, direction marks); a line that is nothing but one math sign repeated, such as
"=====" or a table border; and the label on a code fence when it is a short name such as "python" or
"shell-session" (anything longer is read as text). Three or more of the same math sign in a row read
as three, so "===" and "=====" are the same and "==" is not. Compatibility forms are folded first (NFKC): a
superscript 2 reads as 2, so "10" with a superscript 2 and "102" are the same to this script.
So a changed "<" or a dropped "$" shows, and a changed "~5" or "a | b" does not. Expect a few EDITS that are
only typography: an arrow sign typed as "->", a web address put in angle brackets, "&lt;" for "<".

Every word that the reply holds and the part does not counts as added text, wherever it stands: a sentence of
its own in front of the copy, a reworded header line, a line between the header and the first turn, a closing
remark after the end marker. Four things are compared but do not decide the result, because they are not part
of the conversation or not part of this copy. They are noted in the report's "other" column:
  - header lines, or words of them, that the reply left out (the lines build_restore.py puts above the record:
    title, chat ID, dates, down to the "---" line)
  - the export's own placeholder line "This block is not supported on your current device yet.", dropped or
    doubled
  - the words of an earlier reply in the same chat that holds nothing of this record (a first answer such as
    "I do not see the file", or the copy of another part that lost its own end marker). That reply is called
    out in the detail text: read it. An earlier reply that holds part of the record is part of the copy,
    and every word it adds counts
  - the part's attachments file, when the reply copied at least half of it in front of the record. Only words
    that stand in a five-word run of that file are set aside; any other word there counts

Results per part:
  PASS            end marker present, the record is in the reply word for word, and the reply added no word
                  of its own
  EDITS           end marker present and every line is there at least in part, but words differ: changed,
                  dropped or added by the model that made the copy (fewer than --gap missing in a row). A
                  sentence of the model's own in front of or behind its copy is an edit too. The report
                  lists each place as [words of the part] -> [words of the reply]. Read them all. Most are
                  corrected typos, but one changed word can change a meaning. The owner accepts them or has
                  the chat redone
  GAPS            end marker present and coverage high enough, but a whole line, a turn heading or a stretch
                  of --gap words is missing. The report gives the first words of each missing stretch
  FAIL            the end marker is missing, or coverage is below --min-coverage with at least --gap words
                  missing (in a part of a few lines, one changed word is an edit, not a failed copy)
  MISSING         the chat was not found in the destination export
  SOURCE MISSING  the part file is not in RESTORE_DIR, or it holds no text of the record
Exit code 0 means every part that the work list says was copied (done, renamed, verified) is a PASS and no
part is left in "sent". Exit code 1 means at least one such part is GAPS, FAIL, MISSING or SOURCE MISSING, or
is still in "sent", or carries a status this script does not know. Exit code 3 means nothing worse than EDITS
was found. Parts whose status is failed, pending or skipped were never copied word for word; they are checked
the same way, reported in their own section, and do not affect the exit code.

The script also lists chats in the destination export that hold an end marker but are not recorded in the work
list (failed copies that were renamed "ZZ redo" belong there; anything else is a leftover or a double send),
and the rows of the work list whose recorded chat is itself named "ZZ...", which usually means the work list
points at a copy that was set aside.

What the first real run showed (1,560 parts, about 3.9 million words, copied by a small fast model): 96 percent
of the parts held the record word for word. 5 parts had lost 300 to 1,100 words each, and all 5 carried their
end marker, so the marker alone proves nothing. About 3 percent had small edits of 1 to 30 words, and in a
handful the edit changed a meaning. The 18 parts that a larger model had copied were all word for word. Of
about 180,000 signs, the copies had changed some only in parts whose words had changed too, and in one part
more, where a dropped "/" was the only difference.
"""
import argparse
import bisect
import collections
import difflib
import importlib.util
import os
import re
import sys
import unicodedata

MARK = re.compile(r'ENDMARK-([0-9a-f]{8})-\d+of\d+')
LOOSE_MARK = re.compile(r'ENDMARK[\W_]*[0-9a-f]{8}[\W_]*\d+\s*of\s*\d+', re.I)
# what Markdown puts in front of a line: quote markers, heading markers and bullets (also the usual dot and square
# glyphs), then at most ONE list number of up to three digits. A second number is text: "12. 5. 2026" is a date
BULLETS = '\u2022\u2023\u2043\u2219\u25a0\u25a1\u25aa\u25ab\u25cb\u25cf\u25e6'
LEAD = re.compile(r'^(?:\s*(?:[-*+%s]\s+|#{1,6}\s+|>\s*))*(?:\s*\d{1,3}[.)]\s+)?' % BULLETS)
# characters that cannot be seen and that a copy may drop or add: soft hyphen, zero-width spaces and joiners,
# direction marks, byte order mark
INVISIBLE = re.compile('[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff]')
# a code fence, alone or with a label that is a short name ("python", "c++", "shell-session"). Anything longer is text
FENCE = re.compile(r'^\s*(?:`{3,}|~{3,})\s*(?:[a-z0-9+#.]{1,15}(?:[-_][a-z0-9+#.]{1,15})?)?$', re.I)
# what build_restore.py and cowork_build.py write into every header
HEADER_TEXT = re.compile(r'restored|original (?:chat|session) id', re.I)
MINUS = '-\u2010\u2011\u2012\u2013\u2212'
TOKEN = re.compile(r'(?P<w>[^\W_]+)'                                   # letters and digits
                   r'|(?P<n>(?<=\d)[.,](?=\d)|(?<![\w.])\.(?=\d))'    # a point or comma inside a number, or ".5"
                   r'|(?P<m>(?<![^\W_])(?<![%s])[%s](?=[$\u00a2-\u00a5\u20a0-\u20bf]?\.?\d))'   # a minus sign in front of a number, also of $5 and .5
                   r'|(?P<s>[^\w\s])' % (re.escape(MINUS), re.escape(MINUS)))
SIGNS = '%&@/!\u2030'    # punctuation that is compared wherever it stands (the last one is the per mille sign)
LAYOUT = '|~'            # math-class characters that Markdown uses for layout: not compared
COPIED = ('done', 'renamed', 'verified')
STATUSES = COPIED + ('pending', 'sent', 'failed', 'skipped')
GOOD = ('PASS', 'EDITS')
NEED = ['order', 'project', 'chat_uuid', 'group', 'part', 'file', 'endmark', 'new_title', 'status', 'new_chat_url']
K = 5
HEADER_MAX = 40          # build_restore.py writes a header of at most a dozen lines
PLACEHOLDER = ('this', 'block', 'is', 'not', 'supported', 'on', 'your', 'current', 'device', 'yet')
RECORD = ('text', 'heading')
BEFORE = 'words in an earlier reply'
ASIDE = 'words of the attachments file copied too'
SPOTS_KEPT = 40          # places kept per part; the report prints the first eight
# scripts written without spaces between words: every character is compared on its own
UNSPACED = ((0x0E00, 0x0EFF), (0x1000, 0x109F), (0x1780, 0x17FF), (0x3040, 0x30FF), (0x3400, 0x4DBF),
            (0x4E00, 0x9FFF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0x20000, 0x2FA1F))
FIRST_UNSPACED = chr(0x0E00)
_KIND = {}               # what each character outside letters and digits is, filled as characters are met


def lib():
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exportlib.py')
    if not os.path.exists(p):
        sys.exit("exportlib.py must sit next to this script (looked for %s). Copy the whole scripts folder." % p)
    sys.dont_write_bytecode = True  # keep the tools folder free of cache folders
    spec = importlib.util.spec_from_file_location('exportlib', p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def unspaced(ch):
    o = ord(ch)
    return o >= 0x0E00 and any(a <= o <= b for a, b in UNSPACED)


def char_kind(ch):
    """What a character outside letters and digits is: 'sign' (compared), 'run' (a sign whose runs of three or
    more count once: math signs and box-drawing lines), 'mark' (an accent or vowel sign, part of the letter
    before it) or '' (not compared)."""
    k = _KIND.get(ch)
    if k is None:
        cat, o = unicodedata.category(ch), ord(ch)
        if ch in MINUS:
            k = ''                    # a dash; the true minus sign too, unless it stands in front of a number
        elif ch in SIGNS or cat in ('Sc', 'So'):
            k = 'run' if 0x2500 <= o <= 0x259F else 'sign'
        elif cat == 'Sm' and ch not in LAYOUT:
            k = 'run'
        elif cat in ('Mn', 'Mc') and not (0xFE00 <= o <= 0xFE0F or 0x180B <= o <= 0x180F or 0xE0100 <= o <= 0xE01EF):
            k = 'mark'                # variation selectors are left out: they change how a sign is drawn, not what it is
        else:
            k = ''
        _KIND[ch] = k
    return k


def line_words(line):
    """The words and signs of one line, in order. The text at the top of this file says what counts."""
    line = line.rstrip()              # "1. " and "1." must read the same: an empty list item keeps its number
    body = LEAD.sub('', line)
    if FENCE.match(body):
        return []                     # a code fence, with or without a language label
    out = []
    end = -1                          # where the last word ended: a mark right after it belongs to it
    run_at, run_len, solid = -1, 0, 0  # a run of one repeated math sign; tokens that are not such signs
    for m in TOKEN.finditer(body):
        k, t = m.lastgroup, m.group()
        if k == 'w':
            solid += 1
            if max(t) < FIRST_UNSPACED:
                if m.start() == end and not unspaced(out[-1][0]):
                    out[-1] += t      # the word goes on after a mark inside it
                else:
                    out.append(t)
            else:
                cur = ''
                for ch in t:
                    if unspaced(ch):
                        if cur:
                            out.append(cur)
                            cur = ''
                        out.append(ch)
                    else:
                        cur += ch
                if cur:
                    out.append(cur)
            end = m.end()
        elif k == 'n':
            out.append(t)
            solid += 1
        elif k == 'm':
            out.append('-')
            solid += 1
        else:
            c = char_kind(t)
            if c == 'mark':
                if m.start() == end:
                    out[-1] += t
                    end = m.end()
            elif c == 'run' and run_len and m.start() == run_at and out[-1] == t:
                run_len += 1
                run_at = m.end()
                if run_len <= 3:      # a run counts up to three: "===" and "=====" read the same, "===", "==" and "=" do not
                    out.append(t)
            elif c == 'run':
                out.append(t)
                run_at, run_len = m.end(), 1
            elif c:
                out.append(t)
                solid += 1
    if not solid and len(out) > 1 and out.count(out[0]) == len(out):
        return []                     # nothing but one math sign repeated ("=====", "==", a box-drawing line): a rule
    return out


def clean(text):
    """A text as it is compared: compatibility forms folded (NFKC, so a superscript 2 reads as 2 and a full-width
    letter as the plain one), every line end an LF, and the characters that cannot be seen removed."""
    text = unicodedata.normalize('NFKC', text).replace('\r\n', '\n').replace('\r', '\n')
    return INVISIBLE.sub('', text).replace('\u2044', '/')     # NFKC writes a half sign as 1, fraction slash, 2


def text_lines(text):
    """The lines of a text that hold at least one word, each as a tuple of its words."""
    out = []
    for line in clean(text).casefold().split('\n'):
        w = line_words(line)
        if w:
            out.append(tuple(w))
    return out


def source_lines(text, mark=''):
    """The worded lines of a part file as tuples of words, and what each line is.

    'header'       a line build_restore.py put above the record: everything before the first '---' line, when
                   the file starts with a '# ' title, that line comes before the first turn heading, and the
                   lines above it hold the words the build scripts write there ("RESTORED RECORD", "Original
                   chat ID"). A file without such a header has none, and all of it is compared as the record
    'heading'      a turn heading, a line that starts with '## '
    'mark'         the part's own end marker: the last line that holds `mark` (or, when it is not given or
                   not in the file, the last line shaped like an end marker). Any other line that quotes an
                   end marker is text like the rest
    'placeholder'  the export's own line for a block it could not export
    'text'         everything else
    """
    raw = clean(text).split('\n')
    first_head = next((i for i, l in enumerate(raw) if l.startswith('## ')), None)
    sep = next((i for i, l in enumerate(raw[:HEADER_MAX]) if l.strip() == '---'), None)
    head_end = 0
    if raw and raw[0].startswith('# ') and sep is not None and (first_head is None or sep < first_head) and any(
            HEADER_TEXT.search(l) for l in raw[:sep]):
        head_end = sep
    own = None
    if mark:
        own = next((i for i in range(len(raw) - 1, -1, -1) if mark in raw[i]), None)
    if own is None:
        own = next((i for i in range(len(raw) - 1, -1, -1) if MARK.search(raw[i])), None)
    lines, kinds = [], []
    for i, l in enumerate(raw):
        w = tuple(line_words(l.casefold()))
        if not w:
            continue
        if i < head_end:
            k = 'header'
        elif i == own:
            k = 'mark'
        elif l.startswith('## '):
            k = 'heading'
        elif w == PLACEHOLDER:
            k = 'placeholder'
        else:
            k = 'text'
        lines.append(w)
        kinds.append(k)
    return lines, kinds


def match_words(a, b):
    """For two word lists, a list of True/False: which words of a are found in b, in order."""
    ok = [False] * len(a)
    if not a or not b:
        return ok
    busiest = collections.Counter(b).most_common(1)[0][1]
    if len(a) * busiest > 4000000:
        # too repetitive to line up word by word in reasonable time: count runs of five matching words instead
        if len(a) < K or len(b) < K:
            have = collections.Counter(b)
            for i, w in enumerate(a):
                if have[w] > 0:
                    have[w] -= 1
                    ok[i] = True
            return ok
        grams = collections.Counter(tuple(b[i:i + K]) for i in range(len(b) - K + 1))
        for i in range(len(a) - K + 1):
            g = tuple(a[i:i + K])
            if grams.get(g, 0) > 0:
                grams[g] -= 1
                for j in range(i, i + K):
                    ok[j] = True
        return ok
    for blk in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for j in range(blk.a, blk.a + blk.size):
            ok[j] = True
    return ok


def diff_words(a, b):
    """Line up two word lists.

    Returns (which words of a are in b, which words of b are in a, the places where they differ as
    (a1, a2, b1, b2)). The places are None when the text is too repetitive to list them.
    """
    ok_a, ok_b = [False] * len(a), [False] * len(b)
    if not a or not b:
        return ok_a, ok_b, ([(0, len(a), 0, len(b))] if (a or b) else [])
    busiest = collections.Counter(b).most_common(1)[0][1]
    if len(a) * busiest > 4000000:
        return match_words(a, b), match_words(b, a), None
    ops = []
    for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == 'equal':
            for i in range(a1, a2):
                ok_a[i] = True
            for j in range(b1, b2):
                ok_b[j] = True
        else:
            ops.append((a1, a2, b1, b2))
    return ok_a, ok_b, ops


def only_placeholders(words):
    n = len(PLACEHOLDER)
    return bool(words) and len(words) % n == 0 and all(tuple(words[i:i + n]) == PLACEHOLDER for i in range(0, len(words), n))


def compare(src_lines, kinds, rep_lines, gap, rep_starts=(0,), aside=None):
    """Line up the lines of a part with the lines of the reply, then the words inside lines that differ.

    `rep_starts` holds, for each reply of the chat that belongs to this part, the index of its first line; the
    last one is the reply that holds the end marker. `aside` is (the set of five-word runs of the part's
    attachments file, the number of words in that file), if the part has one.
    A word that only the reply has counts as added text wherever it stands. Three kinds are noted in `other`
    instead: the words of an earlier reply that holds nothing of the record (a first answer, or the copy of
    another part that lost its own end marker), the attachments file copied in front of the record, and the
    export's placeholder line.
    Returns a dict:
      cov          share of the record's words (text and turn headings) that the reply holds
      gaps         [(index of first word, length)] of missing stretches of at least `gap` words
      words        the record's words as one list (the indexes in gaps point into it)
      lost_lines   whole lines of the record that are not in the reply
      missing      words of the record that the reply lacks
      added        words of the reply that the part does not have
      heads        (turn headings in the part, of which not found, of which found with a word changed)
      spots        places where single words differ: (words of the part, words of the reply, words before,
                   words after). Empty when the text is too repetitive to list them (see listed)
      listed       False when the places could not be listed
      unsure       stretches too repetitive to line up word by word whose words are not the reply's words in
                   the same order and number, although every word was found somewhere. Something was moved,
                   swapped or repeated there, and this script cannot say what
      other        counts of differences that do not decide the result
    """
    n = len(src_lines)
    ok = [[False] * len(line) for line in src_lines]
    first_record = next((i for i, k in enumerate(kinds) if k != 'header'), n)
    out = {'added': 0, 'spots': [], 'more_spots': 0, 'listed': True, 'unsure': 0, 'other': collections.Counter()}
    holds_record = set()     # reply lines that hold words of the record
    events = []              # what the line-up finds, in order. It is booked below, once every reply is known

    def spot(old, new, before, after):
        if len(out['spots']) < SPOTS_KEPT:
            out['spots'].append((' '.join(old), ' '.join(new), ' '.join(before), ' '.join(after)))
        else:
            out['more_spots'] += 1

    # First the plain case: the reply's words are the part's words, in order, with or without the lines that
    # are not conversation. Line breaks do not count, so re-wrapped and joined lines are settled here, also
    # where the same line stands several times and the line-by-line pass below could pair the wrong copies.
    flat = [w for line in rep_lines for w in line]
    same_as = None
    for drop in ((), ('header',), ('placeholder',), ('header', 'placeholder')):
        if flat == [w for line, k in zip(src_lines, kinds) if k not in drop for w in line]:
            same_as = drop
            break
    if same_as is not None:
        ok = [[k not in same_as] * len(line) for line, k in zip(src_lines, kinds)]
    else:
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, src_lines, rep_lines, autojunk=False).get_opcodes():
            if tag == 'equal':
                for i, j in zip(range(i1, i2), range(j1, j2)):
                    ok[i] = [True] * len(src_lines[i])
                    if kinds[i] in RECORD:
                        holds_record.add(j)
            elif tag == 'delete':
                for i in range(i1, i2):
                    if kinds[i] in RECORD:
                        events.append(('gone', src_lines[i]))
            elif tag == 'insert':
                new = [w for j in range(j1, j2) for w in rep_lines[j]]
                at = [j for j in range(j1, j2) for _ in rep_lines[j]]
                events.append(('extra', (), new, at, i1 <= first_record, False,
                               src_lines[i1 - 1][-3:] if i1 else (), src_lines[i1][:3] if i1 < n else ()))
            elif tag == 'replace':
                a = [w for i in range(i1, i2) for w in src_lines[i]]
                where = [(i, t) for i in range(i1, i2) for t in range(len(src_lines[i]))]
                b = [w for j in range(j1, j2) for w in rep_lines[j]]
                where_b = [j for j in range(j1, j2) for _ in rep_lines[j]]
                ok_a, ok_b, ops = diff_words(a, b)
                for k, hit in enumerate(ok_a):
                    if hit:
                        ok[where[k][0]][where[k][1]] = True
                if ops is None:
                    out['listed'] = False
                    with_record = any(kinds[i] in RECORD for i in range(i1, i2))
                    if with_record:
                        holds_record.update(where_b[k] for k, hit in enumerate(ok_b) if hit)
                    only = [k for k, hit in enumerate(ok_b) if not hit]
                    events.append(('extra', (), [b[k] for k in only], [where_b[k] for k in only],
                                   all(k == 'header' for k in kinds[i1:i2]), False, (), ()))
                    # Words were only counted here, not lined up. If the reply's words are not the part's words
                    # in the same order (with or without the lines that are not conversation), say so.
                    if with_record:
                        same = False
                        for drop in ((), ('header',), ('header', 'placeholder'), ('header', 'placeholder', 'mark')):
                            if b == [w for i in range(i1, i2) if kinds[i] not in drop for w in src_lines[i]]:
                                same = True
                                break
                        if not same:
                            out['unsure'] += 1
                    continue
                pa = pb = 0
                for a1, a2, b1, b2 in ops + [(len(a), len(a), len(b), len(b))]:
                    for t in range(a1 - pa):         # the words that are the same on both sides, pair by pair
                        if kinds[where[pa + t][0]] in RECORD:
                            holds_record.add(where_b[pb + t])
                    pa, pb = a2, b2
                    if a1 == a2 and b1 == b2:
                        continue
                    old, new = a[a1:a2], b[b1:b2]
                    # Added words stand "in front of the record" when no word of the record comes before them:
                    # they replace header words, or they sit right before the first word of the first record line.
                    if a1 < len(a):
                        near, line_start = where[a1][0], where[a1][1] == 0
                    else:
                        near, line_start = i2, True
                    in_front = (all(kinds[where[k][0]] == 'header' for k in range(a1, a2))
                                and (near < first_record or (near == first_record and (line_start or a1 < a2))))
                    events.append(('extra', old, new, where_b[b1:b2], in_front,
                                   any(kinds[where[k][0]] in RECORD for k in range(a1, a2)), a[max(0, a1 - 3):a1], a[a2:a2 + 3]))
    # An earlier reply that holds part of the record is part of the copy, and what it adds counts. One that
    # holds none of it (a first answer, the stray copy of another part) is only noted.
    bounds = list(rep_starts) + [len(rep_lines)]
    counts = [r == len(rep_starts) - 1 or any(j in holds_record for j in range(bounds[r], bounds[r + 1])) for r in range(len(rep_starts))]

    def counted_words(new, at, in_front, old):
        """Book the words that only the reply has. Returns those that count as added text."""
        keep = []
        for w, j in zip(new, at):
            r = bisect.bisect_right(bounds, j) - 1
            if 0 <= r < len(counts) and not counts[r]:
                out['other'][BEFORE] += 1
            else:
                keep.append(w)
        if not keep:
            return []
        if only_placeholders(keep) and not old:
            out['other']['placeholder lines added'] += len(keep) // len(PLACEHOLDER)
            return []
        if in_front and aside and len(keep) >= K:
            # The attachments file, copied in front of the record: set aside every word that stands in a five-word
            # run of that file, if that is at least half the file. A word outside such a run is added text.
            runs, size = aside
            covered = [False] * len(keep)
            for i in range(len(keep) - K + 1):
                if tuple(keep[i:i + K]) in runs:
                    covered[i:i + K] = [True] * K
            if sum(covered) * 2 >= size:
                out['other'][ASIDE] += sum(covered)
                keep = [w for w, c in zip(keep, covered) if not c]
        out['added'] += len(keep)
        return keep

    for ev in events:
        if ev[0] == 'gone':
            spot(ev[1], (), (), ())
        else:
            _, old, new, at, in_front, record_words, before, after = ev
            counted = counted_words(new, at, in_front, old)
            if counted or record_words:
                spot(old, counted if (counted and not old) else new, before, after)
    flat_ok, words = [], []
    lost_lines = missing = heads = heads_lost = heads_changed = 0
    for i, line in enumerate(src_lines):
        k, found = kinds[i], sum(ok[i])
        if k == 'header':
            out['other']['header words not copied'] += len(line) - found
        elif k == 'placeholder':
            out['other']['placeholder lines dropped'] += found < len(line)
        elif k in RECORD:
            flat_ok += ok[i]
            words += line
            missing += len(line) - found
            lost_lines += found == 0
            if k == 'heading':
                heads += 1
                if found * 2 < len(line):
                    heads_lost += 1
                elif found < len(line):
                    heads_changed += 1
    gaps, i, m = [], 0, len(flat_ok)
    while i < m:
        if flat_ok[i]:
            i += 1
            continue
        j = i
        while j < m and not flat_ok[j]:
            j += 1
        if j - i >= gap:
            gaps.append((i, j - i))
        i = j
    out.update({'cov': (sum(flat_ok) / m) if m else 1.0, 'gaps': gaps, 'words': words, 'lost_lines': lost_lines, 'missing': missing,
                'heads': (heads, heads_lost, heads_changed)})
    return out


def mark_pattern(mark):
    """The end marker as it may appear in a reply: any punctuation or spacing between its three pieces."""
    m = re.fullmatch(r'ENDMARK-([0-9a-f]{8})-(\d+)of(\d+)', mark)
    if not m:
        return re.compile(re.escape(mark))
    return re.compile(r'ENDMARK[\W_]*%s[\W_]*%s\s*of\s*%s(?!\d)' % m.groups(), re.I)


class Chat:
    """Claude's replies in one destination chat, and where each end marker sits."""

    def __init__(self, X, conv):
        self.replies = []
        for m in X.active_branch(conv.get('chat_messages') or [])[0]:
            if m.get('sender') == 'human':
                continue
            parts = [it['text'] for it in X.dicts(m.get('content')) if it.get('type') == 'text' and isinstance(it.get('text'), str)]
            if not parts and isinstance(m.get('text'), str):
                parts = [m['text']]
            self.replies.append('\n'.join(parts))
        self.marked = [i for i, t in enumerate(self.replies) if LOOSE_MARK.search(t)]
        self._lines = {}

    def window(self, mark):
        """(the replies that belong to one part as (first, one past last), how often its end marker is in them).

        Zero means the marker was not found (or the work list names none); the span is then every reply.
        """
        if not mark.strip():
            return (0, len(self.replies)), 0
        pat = mark_pattern(mark)
        hits = [i for i, t in enumerate(self.replies) if pat.search(t)]
        if not hits:
            return (0, len(self.replies)), 0
        i = hits[-1]
        before = [j for j in self.marked if j < i]
        span = ((before[-1] + 1) if before else 0, i + 1)
        return span, sum(len(pat.findall(t)) for t in self.replies[span[0]:span[1]])

    def lines(self, span, mark=''):
        """(lines of the replies in `span`, the index of the first line of each of those replies, their text).
        An end marker that the reply wrote with other spacing or punctuation is read as `mark`, so it does not
        count as changed words."""
        if (span, mark) not in self._lines:
            pat = mark_pattern(mark) if mark.strip() else None
            lines, starts, texts = [], [], []
            for i in range(span[0], span[1]):
                text = pat.sub(lambda m: mark, self.replies[i]) if pat else self.replies[i]
                starts.append(len(lines))
                lines += text_lines(text)
                texts.append(text)
            self._lines[(span, mark)] = (lines, starts or [0], '\n'.join(texts))
        return self._lines[(span, mark)]


def describe(c, times, mark):
    """The detail text of one compared part."""
    words, detail = c['words'], []
    if not mark.strip():
        detail.append('the work list names no end marker for this part')
    elif not times:
        detail.append('end marker not found')
    elif times > 1:
        detail.append('the end marker is in the reply %d times (the model may have written a block twice)' % times)
    detail += ['missing near: ' + ' '.join(words[i:i + 10]) + (' ...' if n > 10 else '') + ' (%d words)' % n for i, n in c['gaps'][:4]]
    if len(c['gaps']) > 4:
        detail.append('and %d more stretches' % (len(c['gaps']) - 4))
    if c['lost_lines']:
        detail.append('%d whole line(s) of the record are not in the reply' % c['lost_lines'])
    heads, lost, changed = c['heads']
    if lost:
        detail.append('%d turn heading(s) not found' % lost)
    if changed:
        detail.append('%d turn heading(s) with a word changed (for example a time stamp)' % changed)
    for old, new, before, after in c['spots'][:8]:
        old = old[:120] + (' ...' if len(old) > 120 else '')
        new = new[:120] + (' ...' if len(new) > 120 else '')
        detail.append(('edit: %s [%s] %s -> [%s]' % (before, old, after, new)).replace('  ', ' '))
    more = len(c['spots']) - 8 + c['more_spots']
    if more > 0:
        detail.append('and %d more places' % more)
    if c['unsure']:
        detail.append('%d stretch(es) too repetitive to line up word by word hold the same words as the reply but not in the same'
                      ' order or number: something was moved, swapped or repeated there. Compare that stretch by eye' % c['unsure'])
    elif not c['listed']:
        detail.append('part of the text is too repetitive to list each place')
    if c['other'][BEFORE]:
        detail.append('the chat holds %d words in an earlier reply that is no part of this copy: read that reply' % c['other'][BEFORE])
    if c['other'][ASIDE]:
        detail.append('the reply also copied the attachments file in front of the record (%d words)' % c['other'][ASIDE])
    return '; '.join(detail)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('dest_export')
    ap.add_argument('restore_dir')
    ap.add_argument('--report', default='')
    ap.add_argument('--min-coverage', type=float, default=0.98)
    ap.add_argument('--gap', type=int, default=8, help='report a missing stretch of this many words or more (default 8)')
    a = ap.parse_args()
    X = lib()
    if a.gap < 2 or not 0 < a.min_coverage <= 1:
        sys.exit("--gap must be 2 or more, and --min-coverage between 0 and 1")
    convs = X.load_conversations(a.dest_export)
    by_id = {c['uuid']: c for c in convs}
    by_name = {}
    for c in convs:
        by_name.setdefault(X.one_line(c.get('name')), []).append(c)
    ctl = os.path.join(a.restore_dir, 'control.csv')
    if not os.path.isfile(ctl):
        sys.exit("no control.csv in %s. The second argument is the folder made by build_restore.py." % a.restore_dir)
    _, rows = X.read_csv(ctl, NEED)
    if not rows:
        sys.exit("NOTHING CHECKED: %s has no rows." % ctl)
    chats, out, matched, asides = {}, [], set(), {}
    for r in rows:
        conv = None
        m = re.search(r'/chat/(%s)' % X.UUID.pattern, r['new_chat_url'])
        if m:
            conv = by_id.get(m.group(1))
        how = 'url'
        if conv is None:
            cands = by_name.get(X.one_line(r['new_title']), [])
            if len(cands) == 1:
                conv, how = cands[0], 'title'
            elif len(cands) > 1:
                how = 'title matched %d chats' % len(cands)
            elif m:
                how = 'chat ID from the work list is not in the export'
            else:
                how = 'no URL in the work list and no chat with this title'
        status = r['status'].strip().lower()
        res = {'order': r['order'], 'project': r['project'], 'new_title': r['new_title'], 'part': r['part'], 'file': r['file'],
               'status': status, 'found': 'no', 'endmark': '', 'coverage': '', 'gaps': '', 'lines_missing': '', 'headings': '',
               'words_missing': '', 'words_added': '', 'other': '', 'result': 'MISSING', 'how': how, 'detail': '', 'zz': False}
        src_path = os.path.join(a.restore_dir, r['file'])
        src = None
        if r['file'].strip() and os.path.isfile(src_path):
            with open(src_path, encoding='utf-8') as f:
                src = f.read()
            src_lines, kinds = source_lines(src, r['endmark'].strip())
        if src is None:
            res['result'] = 'SOURCE MISSING'
        elif not any(k in RECORD for k in kinds):
            res['result'] = 'SOURCE MISSING'
            res['detail'] = 'the part file holds no text of the record (it is empty, or only a header and an end marker)'
        elif conv is not None:
            matched.add(conv['uuid'])
            if conv['uuid'] not in chats:
                chats[conv['uuid']] = Chat(X, conv)
            chat = chats[conv['uuid']]
            mark = r['endmark'].strip()
            span, times = chat.window(mark)
            rep_lines, rep_starts, _ = chat.lines(span, mark)
            comp = (r.get('companion') or '').strip()
            if comp and comp not in asides:
                asides[comp] = None
                if os.path.isfile(os.path.join(a.restore_dir, comp)):
                    with open(os.path.join(a.restore_dir, comp), encoding='utf-8') as f:
                        flat = [w for line in text_lines(f.read()) for w in line]
                    asides[comp] = ({tuple(flat[i:i + K]) for i in range(len(flat) - K + 1)}, len(flat))
            c = compare(src_lines, kinds, rep_lines, a.gap, rep_starts, asides.get(comp))
            heads, lost, changed = c['heads']
            if not times or (c['cov'] < a.min_coverage and c['missing'] >= a.gap):
                result = 'FAIL'
            elif c['gaps'] or c['lost_lines'] or lost:
                result = 'GAPS'
            elif c['missing'] or c['added'] or c['unsure']:
                result = 'EDITS'
            else:
                result = 'PASS'
            if X.one_line(conv.get('name')).upper().startswith('ZZ'):
                res['zz'] = True
                res['how'] += '; the recorded chat is named ZZ...'
            detail = describe(c, times, mark)
            if mark and mark not in src:
                detail = 'the part file does not hold the end marker the work list names; ' + detail
            res.update({'found': 'yes', 'endmark': 'yes' if times else 'NO', 'coverage': "%.3f" % c['cov'], 'gaps': len(c['gaps']),
                        'lines_missing': c['lost_lines'], 'headings': '%d of %d' % (heads - lost - changed, heads),
                        'words_missing': c['missing'], 'words_added': c['added'],
                        'other': '; '.join('%s: %d' % kv for kv in sorted(c['other'].items()) if kv[1]),
                        'result': result, 'detail': detail.rstrip('; ')})
        out.append(res)
    # chats that hold copied parts but are not the chat the work list recorded for them
    recorded = set(matched)
    for r in rows:
        m = re.search(r'/chat/(%s)' % X.UUID.pattern, r['new_chat_url'])
        if m:
            recorded.add(m.group(1))
    codes = {r['endmark'].split('-')[1] for r in rows if r['endmark'].count('-') >= 2}
    strays = []
    for c in convs:
        if c['uuid'] in recorded:
            continue
        found = sorted({x for t in Chat(X, c).replies for x in MARK.findall(t)} & codes)
        if found:
            strays.append((c, found))
    cols = ['order', 'project', 'new_title', 'part', 'file', 'status', 'found', 'endmark', 'coverage', 'gaps', 'lines_missing', 'headings',
            'words_missing', 'words_added', 'other', 'result', 'how', 'detail']
    zz_rows = [x for x in out if x.pop('zz')]
    for c, found in strays:
        out.append({'order': '', 'project': '', 'new_title': X.one_line(c.get('name')), 'part': '', 'file': '', 'status': '',
                    'found': 'yes', 'endmark': 'yes', 'coverage': '', 'gaps': '', 'lines_missing': '', 'headings': '',
                    'words_missing': '', 'words_added': '', 'other': '', 'result': 'UNRECORDED COPY',
                    'how': "chat %s holds end markers of %d restored chat(s) and is not in the work list" % (c['uuid'], len(found)),
                    'detail': ''})
    if a.report:
        X.write_csv(a.report, cols, out, backup=False)
    copied = [x for x in out if x['status'] in COPIED]
    sent = [x for x in out if x['status'] == 'sent']
    unknown = [x for x in out if x['status'] not in STATUSES and x['result'] != 'UNRECORDED COPY']
    other = [x for x in out if x['status'] in STATUSES and x['status'] not in COPIED + ('sent',)]
    bad = [x for x in copied if x['result'] not in GOOD]
    edits = [x for x in copied if x['result'] == 'EDITS']

    def line(res):
        return ("  %-14s order %5s  %-22s  %-50s  part %-9s endmark=%s coverage=%s gaps=%s missing=%s added=%s (%s)%s"
                % (res['result'], res['order'], res['project'][:22], X.one_line(res['new_title'])[:50], res['part'],
                   res['endmark'] or '-', res['coverage'] or '-', res['gaps'] if res['gaps'] != '' else '-',
                   res['words_missing'] if res['words_missing'] != '' else '-', res['words_added'] if res['words_added'] != '' else '-',
                   res['how'], ('\n      ' + res['detail']) if res['detail'] else ''))

    c = collections.Counter(x['result'] for x in copied)
    print("parts the work list says were copied: %d   pass: %d   small edits: %d   not passed: %d%s"
          % (len(copied), c['PASS'], len(edits), len(bad),
             ('   (' + ', '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if k not in GOOD) + ')') if bad else ''))
    for res in bad:
        print(line(res))
    if edits:
        print("small edits: %d part(s) hold every line, but words or signs were changed, dropped or added by the model that copied them"
              " (%d missing or changed, %d added). Read each place below or in the report: most are corrected typos,"
              " but one changed word or sign can change a meaning."
              % (len(edits), sum(x['words_missing'] for x in edits), sum(x['words_added'] for x in edits)))
        for res in edits:
            print(line(res))
    noted = [x for x in copied if x['other']]
    if noted:
        print("differences that do not change a result (header lines not copied, export placeholders, an earlier reply in the chat,"
              " an attachments file copied too): %d part(s). See the report's 'other' column." % len(noted))
        for res in noted:
            if res['result'] == 'PASS' and res['detail']:
                print(line(res))
    if sent:
        print("parts left in 'sent' (sent, never confirmed): %d   of which found word for word: %d. Settle each one in the work list."
              % (len(sent), sum(1 for x in sent if x['result'] == 'PASS')))
        for res in sent:
            print(line(res))
    if unknown:
        print("parts whose status this script does not know (the work list was not written by ctl.py there): %d."
              " Run ctl.py check, settle each one, and run this again." % len(unknown))
        for res in unknown:
            print("  status %-8s" % (res['status'] or '(empty)') + line(res))
    if other:
        print("parts never copied word for word (status failed, pending or skipped): %d   of which found word for word anyway: %d"
              % (len(other), sum(1 for x in other if x['result'] == 'PASS')))
        for res in other:
            print("  status %-8s" % res['status'] + line(res))
    if zz_rows:
        print("rows whose recorded chat is named ZZ... (the work list may point at a copy that was set aside): %d   orders: %s"
              % (len(zz_rows), ', '.join(str(x['order']) for x in zz_rows[:40]) + (' ...' if len(zz_rows) > 40 else '')))
    if strays:
        zz = sum(1 for c_, _ in strays if X.one_line(c_.get('name')).upper().startswith('ZZ'))
        print("chats that hold copied parts but are not recorded in the work list: %d (%d named ZZ..., %d other)"
              % (len(strays), zz, len(strays) - zz))
        for c_, found in strays:
            print("  %-70s https://claude.ai/chat/%s" % ((X.one_line(c_.get('name')) or '(untitled)')[:70], c_['uuid']))
    if a.report:
        print("report written to %s" % a.report)
    if not copied and not sent and not unknown:
        sys.exit("NOTHING CHECKED: no part in the work list is marked done, renamed or verified, so there was nothing to check.")
    sys.exit(1 if bad or sent or unknown else (3 if edits else 0))


if __name__ == '__main__':
    main()
