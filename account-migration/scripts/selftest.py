#!/usr/bin/env python3
"""Run every script in this folder on a small made-up export, to prove they work on this computer.

Usage: python3 selftest.py [--keep] [--verbose]

Builds a made-up source export, mapping pages, captured sessions and a made-up destination export in a
temporary folder, runs each script on them the way a real migration would, and checks the results. Many of
the checks feed a script something broken on purpose (a truncated copy, a changed chunk, a mistyped name, two
updates at the same moment) and expect it to notice.
No real data is read, nothing is sent anywhere, and nothing outside the temporary folder is written, apart
from a short-lived lock file in the system's temporary folder.
Prints one line per check and ends with SELFTEST PASSED or SELFTEST FAILED. Exit code 0 only when all pass.

--keep     leave the temporary folder in place and print its path (to look at what the scripts wrote)
--verbose  print each script's output
"""
import csv
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

sys.dont_write_bytecode = True   # keep the tools folder free of cache folders
HERE = os.path.dirname(os.path.abspath(__file__))
VERBOSE = '--verbose' in sys.argv
KEEP = '--keep' in sys.argv
results = []


def check(name, cond, detail=''):
    results.append((name, bool(cond), detail))
    print(('ok    ' if cond else 'FAIL  ') + name + (f'   [{detail}]' if detail and not cond else ''))


def run(script, *args, expect=0):
    cmd = [sys.executable, '-I', os.path.join(HERE, script)] + [str(x) for x in args]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out = p.stdout.decode('utf-8', 'replace')
    if VERBOSE:
        print(f'--- {script} {" ".join(str(x) for x in args)}\n{out}')
    if expect is not None:
        check(f'{script} exits with {expect}', p.returncode == expect, f'got {p.returncode}: {out[-400:]}')
    return out


def load_script(name):
    """One of the scripts as a module, to read the texts and patterns it holds."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def run_cp1252(script, *args):
    """Run a script with its output stream set to a legacy Windows code page, the way a pipe is on Windows."""
    prog = ("import io,sys,runpy;"
            "sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='cp1252');"
            "sys.stderr=io.TextIOWrapper(sys.stderr.buffer,encoding='cp1252');"
            "sys.argv=sys.argv[1:];runpy.run_path(sys.argv[0],run_name='__main__')")
    p = subprocess.run([sys.executable, '-I', '-c', prog, os.path.join(HERE, script)] + [str(x) for x in args],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return p.returncode, p.stdout.decode('utf-8', 'replace')


def jdump(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=1, ensure_ascii=False)


def read(path):
    with open(path, encoding='utf-8') as f:
        return f.read()


def rows_of(path):
    with open(path, encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def uid(n):
    return str(uuid.UUID(int=0x10000000000000000000000000000000 + n))


def msg(i, parent, sender, text, t, **extra):
    m = {'uuid': uid(9000 + i), 'parent_message_uuid': parent, 'sender': sender, 'text': text,
         'content': [{'type': 'text', 'text': text}] if text else [], 'created_at': t, 'updated_at': t,
         'files': [], 'attachments': []}
    m.update(extra)
    return m


def chat(n, name, created, turns, updated=None):
    msgs, parent = [], None
    for j, (sender, text, extra) in enumerate(turns):
        m = msg(n * 100 + j, parent, sender, text, f'{created}T10:{j:02d}:00.000000Z', **extra)
        msgs.append(m)
        parent = m['uuid']
    return {'uuid': uid(n), 'name': name, 'created_at': f'{created}T10:00:00.000000Z',
            'updated_at': f'{updated or created}T11:00:00.000000Z', 'chat_messages': msgs}


def para(seed, n):
    words = ['ledger', 'window', 'harbor', 'signal', 'meadow', 'copper', 'lantern', 'orbit', 'thread', 'granite', 'summit', 'river']
    out = []
    for i in range(n):
        out.append(' '.join(words[(seed + i * 7 + k * 3) % len(words)] for k in range(14)) + f' {seed}-{i}.')
    return '\n\n'.join(out)


def utf16_chunks(t, size=12000):
    """Split text the way the page snippets do: by UTF-16 units, never inside a surrogate pair."""
    b = t.encode('utf-16-le', 'surrogatepass')
    total = len(b) // 2
    out, start = [], 0
    while True:
        end = min(start + size, total)
        if end < total:
            last = int.from_bytes(b[2 * (end - 1):2 * end], 'little')
            if 0xD800 <= last <= 0xDBFF:
                end -= 1
        out.append((start, end, b[2 * start:2 * end].decode('utf-16-le', 'surrogatepass')))
        if end >= total:
            break
        start = end
    return total, out


def sha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def write_session(d, title, sid, project, messages, n=None, offset=0):
    """Write chunk files the way a capture sub-agent would. messages: list of (speaker, text, note)."""
    os.makedirs(d, exist_ok=True)
    for i, (speaker, text, note) in enumerate(messages, 1):
        k = i + offset
        total, chunks = utf16_chunks(text)
        for start, end, chunk in chunks:
            obj = {'k': k, 'speaker': speaker, 'len': total, 'sha': sha(text), 'start': start, 'end': end,
                   'chunk_sha': sha(chunk), 'chunk': chunk}
            with open(os.path.join(d, f'm{k:04d}_c{start // 12000:02d}.json'), 'w', encoding='utf-8') as f:
                json.dump(obj, f)
        if note:
            with open(os.path.join(d, f'm{k:04d}_note.txt'), 'w', encoding='utf-8') as f:
                f.write(note)
    if n is not None:
        jdump(os.path.join(d, 'meta.json'), {'title': title, 'session_id': sid, 'chat_url': 'https://claude.ai/chat/' + uid(777),
                                           'project': project, 'captured_at': '2026-01-20 09:00', 'n': n})


def main():
    if '-h' in sys.argv or '--help' in sys.argv:
        print(__doc__)
        sys.exit(0)
    for stream in (sys.stdout, sys.stderr):          # a failed check may print text the computer's code page lacks
        try:
            stream.reconfigure(encoding='utf-8', errors='backslashreplace')
        except (AttributeError, ValueError, OSError):
            pass
    tmp = tempfile.mkdtemp(prefix='account-migration-selftest-')
    print('working in', tmp)
    zips, export, old_export = os.path.join(tmp, 'zips'), os.path.join(tmp, 'export'), os.path.join(tmp, 'export_old')
    work = os.path.join(tmp, 'work')
    pages, restore, packages = os.path.join(work, 'mapping', 'pages'), os.path.join(work, 'restore'), os.path.join(work, 'packages')
    capture = os.path.join(work, 'session_capture')
    PA, PB, PG, PT1, PT2, PD, PX = uid(501), uid(502), uid(503), uid(504), uid(505), uid(506), uid(599)
    KEY = 'sk-ant-api03-' + 'A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6'
    emoji = chr(0x1F600)
    cafe = 'Caf' + chr(233) + ' ' + chr(0x6771) + chr(0x4EAC)

    # ---------------------------------------------------------------- made-up source export
    abandoned = 'THIS-BRANCH-WAS-ABANDONED'
    c4 = chat(4, 'Branched chat', '2026-01-08', [('human', 'First question', {}), ('assistant', 'First answer', {})])
    c4['chat_messages'].append(msg(490, c4['chat_messages'][0]['uuid'], 'assistant', abandoned, '2026-01-08T10:00:30.000000Z'))
    # the last question and the last answer carry the same time stamp: the answer must still be the end of the chat
    c4b = chat(16, 'Same time stamp', '2026-01-08', [('human', 'Tie question', {}), ('assistant', 'Tie answer', {})])
    c4b['chat_messages'][1]['created_at'] = c4b['chat_messages'][0]['created_at']
    # a chat whose messages do not say which message came before them, and whose date and title are unusual
    c13 = chat(13, '=HYPERLINK("http://example.invalid","x")', '2026-01-16',
               [('human', 'Unlinked one', {}), ('assistant', 'Unlinked two ' + chr(0xD83D) + ' half a character pair', {}), ('human', 'Unlinked three', {})])
    c13['created_at'] = '../../outside'
    for m_ in c13['chat_messages']:
        del m_['parent_message_uuid']
    VENDOR_KEY = 'sk_' + 'live_' + 'abcdefghijklmnop12345678'    # built in pieces so this file holds no key-shaped literal
    SECRETS = ['Zq7ClientSecretValue99', 'S3cretDbPw', 'dXNlcjpwYXNzd29yZDEyMw', VENDOR_KEY]
    shapes = ('{"client_secret": "Zq7ClientSecretValue99"} and postgres://admin:' + 'S3cretDbPw' + '@db.example.com:5432/app and '
              'Authorization: Basic dXNlcjpwYXNzd29yZDEyMw== and STRIPE=' + VENDOR_KEY + '. '
              'The password is incorrect, try again. See https://docs.example.com/mcp/getting-started-with-servers for setup.')
    convs = [
        chat(1, 'Quarterly plan', '2026-01-05', [('human', 'Help me plan the quarter.', {}), ('assistant', para(1, 6), {})]),
        chat(2, 'Deploy notes: staging & prod', '2026-01-06', [
            ('human', f'The api key is {KEY} and the site password: Tr0ubadorX9 please note it.',
             {'files': [{'file_name': 'diagram.png'}],
              'attachments': [{'file_name': 'runbook.txt', 'extracted_content': 'Step one. Step two. api_key=abcdefghijklmnop1234 end.'}]}),
            ('assistant', 'Noted. I will not repeat the key.', {})]),
        chat(3, 'Long research thread', '2026-01-07', [('human', 'Summarize everything.', {}), ('assistant', para(3, 90), {}),
                                                        ('human', 'Go on.', {}), ('assistant', para(4, 90), {})]),
        c4,
        chat(5, '', '2026-01-09', [('human', '', {}), ('assistant', '', {})]),
        {'uuid': uid(6), 'name': 'Never used', 'created_at': '2026-01-09T10:00:00.000000Z', 'updated_at': '2026-01-09T10:00:00.000000Z', 'chat_messages': []},
        chat(7, cafe, '2026-01-10', [('human', 'A chat outside any project ' + emoji, {}), ('assistant', 'Answer with a "quoted" phrase - and a dash.', {})]),
        chat(8, 'Held project chat', '2026-01-11', [('human', 'Keep this back.', {}), ('assistant', 'Held.', {})]),
        chat(9, 'On the skip list', '2026-01-12', [('human', 'Test chat.', {}), ('assistant', 'Skip me.', {})]),
        chat(10, 'Tool use', '2026-01-13', [('human', 'Search for it.', {}),
                                            ('assistant', '', {'content': [{'type': 'tool_use', 'name': 'web_search'}, {'type': 'tool_use', 'name': 'web_search'}]}),
                                            ('assistant', 'Found it.', {})]),
        chat(11, 'One very long line', '2026-01-14', [('human', 'Paste', {}), ('assistant', 'x' * 9000 + ' end of the long line', {})]),
        chat(12, 'Reading list', '2026-01-15', [('human', 'Give me sources.', {}), ('assistant', '\n'.join(
            f'- Source {i}: see [the report on topic {i}](https://example.org/reports/{i}/a-long-path-segment) for the full argument and its figures.' for i in range(40)), {})]),
        c13,
        chat(14, 'More secret shapes', '2026-01-17', [('human', shapes, {}), ('assistant', 'Understood.', {})]),
        chat(15, 'Large paste', '2026-01-18', [('human', 'See the pasted text.', {'attachments': [{'file_name': '', 'extracted_content': para(9, 60)}]}),
                                                ('assistant', 'Read it.', {})]),
        c4b,
    ]
    N_CHATS = len(convs)
    projects = [
        {'uuid': PA, 'name': 'Project Alpha', 'description': 'First project', 'prompt_template': 'Always answer briefly.\nUse plain words.',
         'docs': [{'uuid': uid(701), 'filename': 'notes.md', 'content': '# Notes\n\nLine one.\nLine two.\n', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(702), 'filename': 'claude/log.md', 'content': '# Log\n\n- entry one\n- entry two\n', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(703), 'filename': 'claude/big.md', 'content': para(7, 40), 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(704), 'filename': 'report.pdf', 'content': 'Extracted text of the report.', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(705), 'filename': 'notes.md', 'content': 'A second file with the same name.', 'created_at': '2026-01-03T00:00:00Z'},
                  {'uuid': uid(706), 'filename': 'claude/odd: name?.md', 'content': 'Odd name.', 'created_at': '2026-01-03T00:00:00Z'}]},
        {'uuid': PB, 'name': 'Project Beta', 'description': '', 'prompt_template': '', 'docs': []},
        {'uuid': PG, 'name': 'Project Gamma', 'description': '', 'prompt_template': 'Held back.', 'docs': []},
        {'uuid': PT1, 'name': 'Twin', 'description': '', 'prompt_template': '', 'docs': []},
        {'uuid': PT2, 'name': 'Twin', 'description': '', 'prompt_template': '', 'docs': []},
        {'uuid': PD, 'name': 'Project Delta', 'description': 'Line one of the description.\nLine two.', 'prompt_template': '',
         'docs': [{'uuid': uid(711), 'filename': 'a:b.md', 'content': 'FIRST FILE', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(712), 'filename': 'a_b.md', 'content': 'SECOND FILE', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(713), 'filename': 'claude/state.jsonl', 'content': '{"k": 1}\n', 'created_at': '2026-01-02T00:00:00Z'},
                  {'uuid': uid(714), 'filename': 'claude/../../outside.md', 'content': 'stays inside', 'created_at': '2026-01-02T00:00:00Z'}]},
        {'uuid': uid(507), 'name': 'AUX', 'description': '', 'prompt_template': 'Named like a Windows device.', 'docs': []},
    ]
    plan_mem = '---\nname: plan\ndescription: The plan\n---\n\n- [stated] ships in March [s:a1b2c3]\n- [stated] the date is fixed [s:d4e5f6]\n'
    memories = {'memory_files': [
        {'path': '/profile.md', 'content': '---\nname: profile\n---\n\n- [stated] works in an office\n', 'updated_at': '2026-01-15T00:00:00Z'},
        {'path': '/topics/reading.md', 'content': '---\nname: reading\n---\n\n- [stated] reads history\n- [stated] reads on weekends\n', 'updated_at': '2026-01-15T00:00:00Z'},
        {'path': f'/projects/{PA}/areas/plan.md', 'content': plan_mem, 'updated_at': '2026-01-15T00:00:00Z'},
        {'path': f'/projects/{PB}/preferences.md', 'content': '- [stated] short answers\n', 'updated_at': '2026-01-15T00:00:00Z'},
        {'path': f'/projects/{PD}/areas/delta.md', 'content': '- [stated] delta fact\n', 'updated_at': '2026-01-15T00:00:00Z'},
        {'path': f'/projects/{PX}/areas/orphan.md', 'content': '- [stated] orphan fact\n', 'updated_at': '2026-01-15T00:00:00Z'}],
        'project_memories': {PA: 'Older summary of Alpha.'}, 'conversations_memory': 'Older account summary.'}
    routines = {'claude_code_cloud': [
        {'routine_id': 'trig_TEST0001', 'name': 'Morning digest', 'prompt': f'Read /projects/{PA}/areas/plan.md and write the digest.',
         'prompt_withheld': False, 'enabled': True, 'schedule': {'cron': 'CRON_TZ=Europe/Berlin 30 8 * * 1-5'}, 'ended_at': None},
        {'routine_id': 'trig_TEST0002', 'name': 'Manual report', 'prompt': 'Write the report when asked.', 'prompt_withheld': False,
         'enabled': True, 'schedule': None, 'ended_at': None},
        {'routine_id': 'trig_TEST0003', 'name': 'Old job', 'prompt': 'No longer used.', 'prompt_withheld': False, 'enabled': False,
         'schedule': {'cron': '0 9 * * *'}, 'ended_at': '2026-01-01T00:00:00Z'},
        {'routine_id': 'trig_TEST0004', 'name': 'Nightly backup', 'prompt': 'Call the service with token: Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lm then back up the folder.',
         'prompt_withheld': False, 'enabled': 'true', 'schedule': {'cron': '15 2 * * *'}, 'ended_at': None},
        {'routine_id': 'trig_TEST0005', 'name': 'Key carrier', 'prompt': 'Open https://example.com/mcp/Ab12Cd34Ef56Gh78Ij90Kl12 and read the list.',
         'prompt_withheld': False, 'enabled': True, 'schedule': ['odd', 'shape'], 'ended_at': None}]}

    def write_export_zips(dst, convs_, projects_):
        os.makedirs(dst, exist_ok=True)
        with zipfile.ZipFile(os.path.join(dst, 'conversations-000.zip'), 'w') as z:
            z.writestr('conversations.json', json.dumps(convs_))
        with zipfile.ZipFile(os.path.join(dst, 'projects-000 (1).zip'), 'w') as z:
            for p in projects_:
                z.writestr(f"projects/{p['uuid']}.json", json.dumps(p))
        with zipfile.ZipFile(os.path.join(dst, 'memories-000.zip'), 'w') as z:
            z.writestr('memories/' + uid(800) + '.json', json.dumps(memories))
        with zipfile.ZipFile(os.path.join(dst, 'claude_code_cloud-000.zip'), 'w') as z:
            z.writestr('claude_code_cloud/routines.json', json.dumps(routines))

    write_export_zips(zips, convs, projects)
    old_convs = [c for c in convs if c['uuid'] not in (uid(11), uid(12))]
    N_OLD = len(old_convs)
    old_projects = json.loads(json.dumps(projects))
    old_projects[0]['docs'][1]['content'] = '# Log\n\n- entry one\n'
    write_export_zips(os.path.join(tmp, 'zips_old'), old_convs, old_projects)

    # ---------------------------------------------------------------- unpack, inventory, compare
    out = run('unpack_export.py', zips, export)
    check('unpack: four categories', all(os.path.isdir(os.path.join(export, x)) for x in ('conversations', 'projects', 'memories', 'claude_code_cloud')))
    run('unpack_export.py', os.path.join(tmp, 'zips_old'), old_export)
    shutil.copy(os.path.join(zips, 'conversations-000.zip'), os.path.join(zips, 'conversations-000 (1).zip'))
    out = run('unpack_export.py', zips, os.path.join(tmp, 'never'), expect=1)
    check('unpack: refuses two downloads of one zip', 'STOP' in out)
    os.remove(os.path.join(zips, 'conversations-000 (1).zip'))
    out = run('unpack_export.py', zips, export, expect=1)
    check('unpack: refuses to unpack over an export that is already there', 'already holds files' in out)
    out = run('unpack_export.py', zips, os.path.join(tmp, 'never2'), '--only', 'conversation', expect=1)
    check('unpack: a category name that matches no zip stops it', 'STOP' in out and not os.path.exists(os.path.join(tmp, 'never2', 'conversation')))
    two = os.path.join(tmp, 'zips_two')
    os.makedirs(two)
    for nm in ('conversations-000.zip', 'conversations-001.zip'):
        with zipfile.ZipFile(os.path.join(two, nm), 'w') as z:
            z.writestr('conversations.json', '[]')
    out = run('unpack_export.py', two, os.path.join(tmp, 'never3'), expect=1)
    check('unpack: two zips of one category with the same file inside stop it', 'both hold' in out and not os.path.exists(os.path.join(tmp, 'never3', 'conversations')))
    conv_json = os.path.join(export, 'conversations', 'conversations.json')
    proj_dir = os.path.join(export, 'projects', 'projects')
    mem_dir = os.path.join(export, 'memories', 'memories')
    routines_json = os.path.join(export, 'claude_code_cloud', 'claude_code_cloud', 'routines.json')
    check('unpack: expected layout', all(os.path.exists(x) for x in (conv_json, proj_dir, mem_dir, routines_json)))

    out = run('inventory.py', export, '--out', os.path.join(work, 'inventory.md'))
    check('inventory: counts chats', f'- Chats: {N_CHATS}' in out, out[:300])
    check('inventory: warns about chats without links between their messages', '1 chats have no links between their messages' in out)
    out2 = run('inventory.py', tmp, expect=1)
    check('inventory: stops on a folder that holds two exports', 'MORE THAN ONE EXPORT' in out2, out2[:200])
    check('inventory: flags the duplicate project name', 'Same name used by more than one project' in out and 'Twin' in out)
    check('inventory: counts tasks', 'In the export: 5. Enabled: 4.' in out)
    check('inventory: memory', 'Memory files: 6. Account level: 2.' in out)

    out = run('compare_exports.py', old_export, export, os.path.join(work, 'export-diff.md'))
    diff = read(os.path.join(work, 'export-diff.md'))
    check('compare: new chats listed', 'One very long line' in diff and 'new: 2' in diff and f'older: {N_OLD}' in diff)
    check('compare: changed project file listed', 'claude/log.md' in diff)

    # ---------------------------------------------------------------- mapping pages and the map
    long_path = 'C:\\Users\\owner\\Documents\\' + 'x' * 75   # exactly 100 characters, as if the page cut it off
    jdump(os.path.join(pages, 'project-alpha-page.json'), {
        'project': 'Project Alpha', 'old_project_uuid': PA, 'read_at': '2026-01-16 10:00',
        'page_facts': {'instructions': 'present', 'context': '4 files', 'default_model': 'x', 'permission_mode': 'Ask'},
        'pinned': [], 'chats': [{'id': uid(1), 'title': 'Quarterly plan'}, {'id': uid(2), 'title': 'Deploy notes'}, uid(3), uid(4), uid(10), uid(11)],
        'cowork_sessions': ['cse_TESTSESSION0001', {'id': 'cse_TESTSESSION0002', 'title': 'Second session'}, 'cse_TASKTHREAD0001'],
        'scheduled_tasks': [{'id': 'trig_TEST0001', 'name': 'Morning digest', 'runs': 'Weekdays', 'thread': 'cse_TASKTHREAD0001'}],
        'linked_folders': ['C:\\Users\\owner\\Documents\\Alpha', long_path], 'context_files': ['notes.md'], 'notes': ''})
    jdump(os.path.join(pages, 'project-beta-page.json'), {'project': 'Project Beta', 'old_project_uuid': PB, 'chats': [],
                                                           'cowork_sessions': [], 'scheduled_tasks': [], 'linked_folders': []})
    jdump(os.path.join(pages, 'project-gamma-page.json'), {'project': 'Project Gamma', 'old_project_uuid': PG, 'chats': [uid(8)],
                                                            'cowork_sessions': [], 'scheduled_tasks': [], 'linked_folders': []})
    tasks_page = os.path.join(pages, 'scheduled-tasks-page.json')
    jdump(tasks_page, {'read_at': '2026-01-16 10:30', 'count': 3, 'notes': '', 'tasks': [
        {'id': 'trig_TEST0001', 'name': 'Morning digest', 'schedule': 'Weekdays at 8:30 AM', 'state': 'Active', 'project': '', 'run_count': 12},
        {'id': 'trig_TEST0002', 'name': 'Manual report', 'schedule': 'Manual', 'state': 'Active', 'project': '', 'run_count': 1},
        {'id': 'trig_TEST0004', 'name': 'Nightly backup', 'schedule': 'Daily at 2:15 AM', 'state': 'Active', 'project': 'Project Alpha', 'run_count': 30}]})
    cmap = os.path.join(work, 'mapping', 'chat_to_project.json')
    out = run('build_map.py', pages, conv_json, cmap, '--projects', proj_dir)
    m = json.load(open(cmap, encoding='utf-8'))
    check('map: seven chats mapped', len(m) == 7 and m[uid(8)] == 'Project Gamma', str(len(m)))
    check('map: no problems; projects without a page file are noted', 'problems: 0' in out and '"Project Delta"' in out and 'has no page file' in out, out[-600:])
    jdump(os.path.join(pages, 'zz-bad-page.json'), {'project': 'Project Beta 2', 'chats': [uid(1), 'not-an-id', 'https://claude.ai/chat/' + uid(7)]})
    with open(os.path.join(pages, 'zz-bom-page.json'), 'w', encoding='utf-8-sig') as f:
        json.dump({'project': 'Project Delta', 'old_project_uuid': PA, 'chats': None}, f)
    out = run('build_map.py', pages, conv_json, os.path.join(tmp, 'map_bad.json'), '--projects', proj_dir, expect=1)
    check('map: reports a malformed id and a chat in two projects', 'malformed chat id' in out and 'more than one project' in out)
    check('map: accepts a chat page address as an id', json.load(open(os.path.join(tmp, 'map_bad.json'), encoding='utf-8')).get(uid(7)) == 'Project Beta 2')
    check('map: a name that is not in the export and a page without a chats list are problems (a page file with a byte order mark is read)',
          'no project named "Project Beta 2"' in out and 'has no "chats" list' in out, out[-900:])
    os.remove(os.path.join(pages, 'zz-bad-page.json'))
    os.remove(os.path.join(pages, 'zz-bom-page.json'))

    # ---------------------------------------------------------------- restore files and the work list
    skip = os.path.join(work, 'skip.json')
    jdump(skip, {'test chats': [uid(9)]})
    out = run('build_restore.py', conv_json, os.path.join(tmp, 'never4'), '--map', cmap, '--skip-projects', 'Project Gama', expect=1)
    check('restore: a project name that matches nothing stops the build', 'UNKNOWN PROJECT NAME' in out and 'Project Gamma' in out
          and not os.path.exists(os.path.join(tmp, 'never4', 'control.csv')), out[:300])
    out = run('build_restore.py', conv_json, os.path.join(tmp, 'never4'), '--map', cmap, '--part-max', 1000, expect=1)
    check('restore: a part size too small to hold a header is refused', '--part-max must be at least' in out)
    out = run('build_restore.py', conv_json, restore, '--map', cmap, '--skip', skip, '--skip-projects', 'Project Gamma',
              '--priority', 'Project Alpha', '--user-name', 'Sam', '--part-max', 4000, '--chat-max', 9000, '--att-max', 2000)
    ctl = os.path.join(restore, 'control.csv')
    rows = rows_of(ctl)
    by_chat = {}
    for r in rows:
        by_chat.setdefault(r['chat_uuid'], []).append(r)
    check('restore: every chat with text is in the work list, and the empty, held and skipped ones (5, 6, 8, 9) are not',
          set(by_chat) == {uid(n) for n in (1, 2, 3, 4, 7, 10, 11, 12, 13, 14, 15, 16)}, str(sorted(by_chat)))
    check('restore: every part is within the limit', all(int(r['chars']) <= 4000 for r in rows), str(max(int(r['chars']) for r in rows)))
    check('restore: every part file ends with its end marker',
          all(read(os.path.join(restore, r['file'])).rstrip('\n').endswith(r['endmark']) for r in rows))
    long_rows = by_chat[uid(3)]
    check('restore: the long chat became several parts in several new chats',
          len(long_rows) >= 4 and len({r['group'] for r in long_rows}) >= 2, f"{len(long_rows)} parts")
    check('restore: first_in_chat marks one row per new chat',
          sum(1 for r in long_rows if r['first_in_chat'] == 'yes') == len({r['group'] for r in long_rows}))
    all_text = ''.join(read(os.path.join(restore, r['file'])) for r in rows)
    check('restore: the API key and the password are scrubbed', KEY not in all_text and 'Tr0ubadorX9' not in all_text and '[REDACTED' in all_text)
    check('restore: the abandoned branch is left out', abandoned not in all_text and 'First answer' in all_text)
    check('restore: speaker label uses --user-name', '## Sam (2026-01-05 10:00 UTC)' in all_text and '## Claude (' in all_text)
    check('restore: tool steps are one line', '[Claude used tools: web_search x2]' in all_text)
    comp = [r for r in rows if r['companion']]
    check('restore: companion attachments file is written and scrubbed',
          len(comp) == 1 and 'Step one' in read(os.path.join(restore, comp[0]['companion'])) and 'abcdefghijklmnop1234' not in read(os.path.join(restore, comp[0]['companion'])))
    check('restore: priority project first, chats outside projects last',
          rows[0]['project'] == 'Project Alpha' and rows[-1]['project'] == '(no project)')
    check('restore: forward slashes in the file column', all('\\' not in r['file'] for r in rows))
    check('restore: non-ASCII title kept in the work list', any(r['title'] == cafe for r in rows))
    check('restore: a chat with no text at all is recorded as left out', [e['uuid'] for e in json.load(open(os.path.join(restore, 'skipped_empty.json'), encoding='utf-8'))] == [uid(5)])
    check('restore: summary names what was left out', 'on a skip list 1' in out and 'held projects 1' in out and 'no text at all 1' in out, out[-400:])
    long_line = [r for r in by_chat[uid(11)]]
    check('restore: a single very long line is split', len(long_line) >= 3)
    summary_file = os.path.join(restore, 'build_summary.txt')
    check('restore: the summary is kept as build_summary.txt', os.path.exists(summary_file) and 'TOTAL' in read(summary_file))
    check('restore: more secret shapes are replaced (JSON value, password in an address, Basic header, vendor key)',
          not any(x in all_text for x in SECRETS), str([x for x in SECRETS if x in all_text]))
    check('restore: ordinary text next to the word password, and a plain address, are left alone',
          'The password is incorrect, try again.' in all_text and 'getting-started-with-servers' in all_text)
    odd = by_chat[uid(13)][0]
    odd_text = read(os.path.join(restore, odd['file']))
    check('restore: a chat without links between its messages keeps every message, with a warning',
          all(x in odd_text for x in ('Unlinked one', 'Unlinked two', 'Unlinked three')) and 'no links between their messages' in out, out[-500:])
    check('restore: half of a character pair does not stop the build', chr(0xFFFD) in odd_text)
    check('restore: a date that is not a date cannot move a file out of the folder',
          odd['file'].startswith('no project/undated ') and odd['created'] == '' and odd['new_title'].startswith('undated ')
          and not [f for f in os.listdir(work) + os.listdir(tmp) if f.startswith('outside')], odd['file'])
    check('restore: a title that starts with = is not a formula in the work list', odd['title'].startswith(' =') and odd['new_title'].startswith('undated ='))
    check('restore: attachment text that is too long is counted in the summary', 'attachment text NOT carried for 1 chat(s)' in out
          and by_chat[uid(15)][0]['notes'].startswith('attachment text not carried'))
    check('restore: an answer with the same time stamp as its question is kept', 'Tie answer' in all_text)
    # building again: only over a list in which nothing was sent, and never over one that records progress
    reh = os.path.join(work, 'rehearsal')
    run('build_restore.py', conv_json, reh, '--map', cmap, '--only-project', 'Project Alpha', '--part-max', 4000)
    out = run('build_restore.py', conv_json, reh, '--map', cmap, '--only-project', 'Project Alpha', '--part-max', 4000, expect=1)
    check('restore: building over an existing list needs --force', 'REFUSED' in out and '--force' in out)
    out = run('build_restore.py', conv_json, reh, '--map', cmap, '--only-project', 'Project Alpha', '--part-max', 5000, '--force')
    aside = [d for d in os.listdir(reh) if d.startswith('_replaced_')]
    check('restore: --force moves the earlier build aside, nothing is deleted',
          len(aside) == 1 and os.path.exists(os.path.join(reh, aside[0], 'control.csv')) and 'moved aside' in out)
    reh_ctl = os.path.join(reh, 'control.csv')
    run('ctl.py', reh_ctl, 'set', '1', 'status=sent', 'sent_at=now', 'new_chat_url=https://claude.ai/chat/' + uid(3999))
    out = run('build_restore.py', conv_json, reh, '--map', cmap, '--only-project', 'Project Alpha', '--force', expect=1)
    check('restore: a list that records progress is never written over, even with --force', 'never written over' in out
          and rows_of(reh_ctl)[0]['status'] == 'sent')
    # a list that a spreadsheet program saved with semicolons must stop the tools, not read as a list without progress
    semi = os.path.join(work, 'rehearsal_semicolon')
    os.makedirs(semi)
    with open(reh_ctl, encoding='utf-8', newline='') as f:
        semi_text = '\n'.join(';'.join(r) for r in csv.reader(f)) + '\n'
    with open(os.path.join(semi, 'control.csv'), 'w', encoding='utf-8', newline='') as f:
        f.write(semi_text)
    out = run('build_restore.py', conv_json, semi, '--map', cmap, '--only-project', 'Project Alpha', '--force', expect=1)
    check('restore: a list saved with semicolons by a spreadsheet program is refused, not built over',
          'separated by ";"' in out and read(os.path.join(semi, 'control.csv')) == semi_text and len(os.listdir(semi)) == 1, out[-300:])
    out = run('ctl.py', os.path.join(semi, 'control.csv'), 'summary', expect=1)
    check('ctl: a list saved with semicolons is refused, with the reason', 'separated by ";"' in out, out[-300:])

    out = run('ctl.py', ctl, 'summary')
    check('ctl summary: lists projects and a total, and ends with the time of the last save', 'Project Alpha' in out and 'TOTAL' in out
          and out.strip().split('\n')[-1].startswith('last saved: '))
    out = run('ctl.py', ctl, 'next', '--project', 'Project Alfa', expect=1)
    check('ctl next: a project name that matches nothing is an error, not "nothing left"', 'no project named' in out)
    out = run('ctl.py', ctl, 'next', '--project', 'Project Alpha', '--n', 2)
    check('ctl next: whole chats', out.count('CHAT ') == 2)
    first = rows[0]
    run('ctl.py', ctl, 'set', first['order'], 'status=sent', 'sent_at=now', 'new_chat_url=https://claude.ai/chat/' + uid(3001), 'model=small')
    out = run('ctl.py', ctl, 'check', expect=1)
    check("ctl check: flags a row left in 'sent'", "still 'sent'" in out)
    out = run('build_restore.py', conv_json, restore, '--map', cmap, expect=1)
    check('restore: refuses to wipe a work list that records progress', 'REFUSED' in out)
    second = [r for r in rows if r['chat_uuid'] != first['chat_uuid']][0]
    bad_cmds = [(['set', second['order'], 'status=failed', 'notes=declined', 'part', '2'], 'a value with a space that was not quoted'),
                (['set', second['order'], 'status=Renamed'], 'a status that does not exist'),
                (['set', second['order'], 'new_chat_url=https://claude.ai/new'], 'an address that is not a chat'),
                (['set', second['order'], 'order=99'], 'a column the build owns'),
                (['set', '99999', 'status=done'], 'a row that does not exist')]
    said = [('NOTHING WAS SAVED' in run('ctl.py', ctl, *cmd, expect=1)) for cmd, _ in bad_cmds]
    check('ctl: a rejected command says NOTHING WAS SAVED and saves nothing (' + '; '.join(why for _, why in bad_cmds) + ')',
          all(said) and rows_of(ctl)[int(second['order']) - 1]['status'] == 'pending', str(said))
    out = run('ctl.py', ctl, 'set', second['order'], 'new_chat_url=' + rows_of(ctl)[0]['new_chat_url'])
    check('ctl: warns when one chat URL is recorded for two different chats', 'WARNING' in out)
    run('ctl.py', ctl, 'set', second['order'], 'new_chat_url=')
    targets = [r['order'] for r in rows[2:14]]
    procs = [subprocess.Popen([sys.executable, '-I', os.path.join(HERE, 'ctl.py'), ctl, 'set', o, 'model=parallel'],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT) for o in targets]
    codes = [p_.wait() for p_ in procs]
    for p_ in procs:
        p_.stdout.close()
    saved = sum(1 for r in rows_of(ctl) if r['model'] == 'parallel')
    check('ctl: twelve updates sent at the same moment are all saved', saved == len(targets) and not any(codes), f'{saved} of {len(targets)} saved, exit codes {codes}')
    rc, out = run_cp1252('ctl.py', ctl, 'next', '--n', 50)
    check('output: a title in letters the legacy code page lacks still prints', rc == 0 and chr(0x6771) in out, out[-300:])
    run('ctl.py', ctl, 'set', second['order'], 'status=failed', 'notes=declined')
    out = run('ctl.py', ctl, 'next', '--n', 50)
    check('ctl next: a chat with a failed part is held back for the lead', f"CHAT {second['chat_uuid']} group {second['group']} " not in out and 'not listed' in out)
    out = run('ctl.py', ctl, 'next', '--failed')
    check('ctl next --failed: lists it', f"CHAT {second['chat_uuid']} group {second['group']} " in out)
    run('ctl.py', ctl, 'setchat', second['chat_uuid'], second['group'], 'status=pending', 'notes=REDO on the stronger model')
    out = run('ctl.py', ctl, 'next', '--redo')
    check('ctl next --redo: lists the chat the lead reset', f"CHAT {second['chat_uuid']} group {second['group']} " in out and out.count('CHAT ') == 1)
    out = run('ctl.py', ctl, 'next', '--n', 50)
    check('ctl next: a REDO chat is not in the ordinary list', f"CHAT {second['chat_uuid']} group {second['group']} " not in out)
    run('ctl.py', ctl, 'setchat', second['chat_uuid'], second['group'], 'notes=')

    # ---------------------------------------------------------------- packages, project record, memory plan, task pack, folders
    out = run('build_project_packages.py', proj_dir, mem_dir, os.path.join(tmp, 'never5'), '--only', 'Project Alfa', expect=1)
    check('packages: a project name that matches nothing stops it before anything is written',
          'UNKNOWN PROJECT NAME' in out and not os.path.exists(os.path.join(tmp, 'never5')))
    out = run('build_project_packages.py', proj_dir, mem_dir, packages)
    pk = json.load(open(os.path.join(packages, 'Project Alpha', 'package.json'), encoding='utf-8'))
    check('packages: root and claude files split', len(pk['root']) == 3 and len(pk['claude']) == 3, f"{len(pk['root'])}/{len(pk['claude'])}")
    check('packages: PDF kept as text with a note', any(i['path'] == 'report.pdf.txt' and 're-add the original' in i['note'] for i in pk['root']))
    check('packages: duplicate file name kept apart', any('duplicate' in i['path'] for i in pk['root']))
    odd = [i for i in pk['claude'] if 'odd' in i['path']][0]
    check('packages: a name that is not valid on disk keeps its real path', odd['path'] == 'claude/odd: name?.md' and odd['disk'] != odd['path']
          and os.path.exists(os.path.join(packages, 'Project Alpha', odd['disk'])))
    with zipfile.ZipFile(os.path.join(packages, 'Project Alpha', 'claude_pack_1.zip')) as z:
        man = json.loads(z.read('manifest.json'))
        ok = all(hashlib.sha256(z.read(e['path'])).hexdigest() == e['sha256'] for e in man)
    check('packages: loader pack matches its manifest', ok and {e['path'] for e in man} == {i['path'] for i in pk['claude']})
    wrapped = read(os.path.join(packages, 'Project Alpha', 'memory', 'areas', 'plan.md.restore.md'))
    check('packages: memory file wrapped with its target path', wrapped.split('\n')[1] == 'Target path in this memory: areas/plan.md' and '===== END FILE =====' in wrapped)
    check('packages: account memory, legacy summaries and orphans', os.path.exists(os.path.join(packages, '_account_memory', 'profile.md.restore.md'))
          and os.path.exists(os.path.join(packages, '_account_memory', '_legacy_account_summary.md'))
          and os.path.exists(os.path.join(packages, 'Project Alpha', 'memory_legacy_summary.md'))
          and os.path.exists(os.path.join(packages, '_orphan_memory', 'orphan_memory.json')))
    check('packages: warns about the shared project name', 'WARNING' in out and 'Twin' in out)
    check('packages: a project named like a Windows device gets a usable folder', os.path.isdir(os.path.join(packages, '_AUX')))
    out = run('build_project_packages.py', proj_dir, mem_dir, packages, expect=1)
    check('packages: refuses to write over existing packages', 'REFUSED' in out)
    pd = json.load(open(os.path.join(packages, 'Project Delta', 'package.json'), encoding='utf-8'))
    on_disk = {i['path']: read(os.path.join(packages, 'Project Delta', i['disk'])) for i in pd['root'] + pd['claude']}
    check('packages: two names that would land on one disk file are kept apart', on_disk.get('a:b.md') == 'FIRST FILE' and on_disk.get('a_b.md') == 'SECOND FILE'
          and len({i['disk'].lower() for i in pd['root']}) == 2 and [i['renamed'] for i in pd['root']] == [True, False]
          and pd['root'][1]['disk'] == 'root/a_b.md', str(pd['root']))
    check('packages: a text file with an unusual ending keeps its name', any(i['path'] == 'claude/state.jsonl' for i in pd['claude']))
    check('packages: a path with ".." in it stays inside the package and the pack', any(i['path'] == 'claude/outside.md' for i in pd['claude'])
          and not os.path.exists(os.path.join(packages, 'outside.md')))
    pk2 = os.path.join(work, 'packages_again')
    run('build_project_packages.py', proj_dir, mem_dir, pk2, '--only', 'Project Beta')
    with open(os.path.join(pk2, 'Project Beta', 'left-over.md'), 'w', encoding='utf-8') as f:
        f.write('from an earlier build')
    out = run('build_project_packages.py', proj_dir, mem_dir, pk2, '--only', 'Project Beta', '--force')
    kept = [d for d in os.listdir(work) if d.startswith('packages_again.replaced-')]
    check('packages: --force renames the earlier packages first, so nothing stale is left and nothing is deleted',
          len(kept) == 1 and os.path.exists(os.path.join(work, kept[0], 'Project Beta', 'left-over.md'))
          and not os.path.exists(os.path.join(pk2, 'Project Beta', 'left-over.md')))

    NA, NB = uid(601), uid(602)
    newp = os.path.join(work, 'mapping', 'new_projects.json')
    run('newproj.py', newp, 'add', 'Project Alpha', f'https://claude.ai/project/{NA}', '--package', os.path.join(packages, 'Project Alpha'))
    run('newproj.py', newp, 'add', 'Project Beta', f'https://claude.ai/project/{NB}')
    out = run('newproj.py', newp, 'add', 'Project Beta', f'https://claude.ai/project/{uid(603)}', expect=1)
    check('newproj: refuses to change a recorded URL', 'REFUSED' in out)
    out = run('newproj.py', newp, 'list', '--packages', packages)
    check('newproj: records the old project ID and lists missing ones',
          json.load(open(newp, encoding='utf-8'))['Project Alpha']['old_uuid'] == PA and 'Project Delta' in out)
    run('newproj.py', newp, 'add', 'Project Alpha', f'https://claude.ai/project/{NA}', '--note', 'checked')
    check('newproj: recording a project again keeps its old project ID', json.load(open(newp, encoding='utf-8'))['Project Alpha']['old_uuid'] == PA)
    out = run('newproj.py', newp, 'add', 'Project Gamma', 'https://claude.ai/project/not-an-id', expect=1)
    check('newproj: an address without a project ID is rejected', 'NOTHING WAS SAVED' in out and 'Project Gamma' not in json.load(open(newp, encoding='utf-8')))
    out = run('newproj.py', newp, 'describe', os.path.join(packages, 'Project Delta'))
    check('newproj describe: prints the description to type into the new project', 'Line one of the description.' in out and 'Line two.' in out)

    plan = os.path.join(work, 'memory_restore', 'mem_plan.csv')
    out = run('build_mem_plan.py', packages, newp, plan)
    prow = rows_of(plan)
    check('mem plan: project memory then account memory', [r['scope'] for r in prow] == ['Project Alpha', 'Project Beta', '(account)', '(account)'], str([r['scope'] for r in prow]))
    check('mem plan: lists the project that has no destination', 'Project Delta' in out and os.path.exists(plan + '.skipped.txt'))
    alpha = prow[0]
    check('mem plan: carries the size of the content, with and without source stamps',
          int(alpha['content_bytes']) == len(plan_mem.encode('utf-8'))
          and int(alpha['plain_bytes']) == len(plan_mem.replace(' [s:a1b2c3]', '').replace(' [s:d4e5f6]', '').encode('utf-8'))
          and int(alpha['bytes']) > int(alpha['content_bytes']) > int(alpha['plain_bytes']), str(alpha))
    mods = [load_script(n) for n in ('build_mem_plan', 'verify_memory')]
    check('mem plan and memory check: the same file markers and the same stamp pattern',
          mods[0].BEGIN == mods[1].BEGIN and mods[0].END == mods[1].END and mods[0].STAMP.pattern == mods[1].STAMP.pattern
          and mods[0].BEGIN in read(os.path.join(packages, alpha['file'])))
    out = run('build_mem_plan.py', packages, newp, plan, expect=1)
    check('mem plan: an existing plan is not written over without --force', 'REFUSED' in out)
    out = run('memplan.py', plan, 'next', '--n', 1)
    check('memplan next: lists whole messages, with the sizes to compare', out.count('MESSAGE ') == 1 and 'Project Alpha' in out
          and 'content %s bytes, %s without source stamps' % (alpha['content_bytes'], alpha['plain_bytes']) in out, out[-300:])
    run('memplan.py', plan, 'set', prow[0]['file'], 'status=saved', 'chat_url=https://claude.ai/chat/' + uid(3100), 'notes=1,234 bytes, 1,220 without stamps')
    out = run('memplan.py', plan, 'set', prow[1]['file'], 'status=done', expect=1)
    check('memplan set: saves a result and rejects a status that does not exist',
          rows_of(plan)[0]['status'] == 'saved' and rows_of(plan)[1]['status'] == '' and 'NOTHING WAS SAVED' in out)
    out = run('memplan.py', plan, 'summary')
    check('memplan summary: counts by scope', 'TOTAL' in out and 'Project Alpha' in out)
    out = run('build_mem_plan.py', packages, newp, plan, '--force', expect=1)
    check('mem plan: a plan that holds results is never written over', 'never written over' in out and rows_of(plan)[0]['status'] == 'saved')

    pack = os.path.join(work, 'handoff', 'Scheduled task setup pack.md')
    out = run('build_task_pack.py', routines_json, '--out', pack, '--tasks-page', tasks_page, '--projects', newp, '--mapping-dir', pages, '--last', 'Nightly backup')
    ptext = read(pack)
    check('task pack: four active tasks, one ended', '4 active' in ptext and 'Old job' in ptext.split('## Not recreated')[1])
    check('task pack: a task takes its project from the project page that lists it', '- Project: Project Alpha' in ptext.split('Morning digest')[-1][:200])
    check('task pack: a key inside an address is replaced, and a task the pages do not list is flagged',
          'Ab12Cd34Ef56Gh78Ij90Kl12' not in ptext and '### Project not known (1)' in ptext and 'not found on the scheduled tasks page' in ptext)
    check('task pack: approvals are left to the owner', 'I will set those myself' in ptext and 'always allowed' not in ptext)
    check('task pack: the kickoff waits for a go and reminds the owner to pause the old task first',
          'and wait for my go.' in ptext and 'has to be paused in my old account before that time' in ptext)
    out = run('build_task_pack.py', routines_json, '--out', pack, '--tasks-page', tasks_page, expect=1)
    check('task pack: an existing pack is not written over', 'REFUSED' in out)
    check('task pack: old project ID flagged with the new one', PA in ptext and NA in ptext and 'OLD project ID' in ptext)
    check('task pack: secret removed from the prompt', 'Zx9Qw8Er7Ty6Ui5Op4As3Df2Gh1Jk0Lm' not in ptext and '[POSSIBLE SECRET REMOVED]' in ptext)
    check('task pack: kickoff per project and a separate one for tasks moved last', '### Project Alpha (1 task)' in ptext and '### Project Alpha, moved last (1 task)' in ptext)
    check('task pack: prompt copied word for word', 'Write the report when asked.' in ptext)
    outside = ptext.split('### Tasks in no project')[1].split('###')[0] if '### Tasks in no project' in ptext else ''
    check('task pack: tasks that belong to no project get a kickoff message of their own',
          outside.startswith(' (1)') and 'SCHEDULED TASKS outside projects.' in outside and 'attached to no project: Manual report.' in outside
          and 'and wait for my go.' in outside, outside[:600] or ptext[:1500])

    folders = os.path.join(work, 'handoff', 'Folder relink checklist.md')
    out = run('build_folder_checklist.py', pages, folders, '--projects', newp)
    ftext = read(folders)
    check('folder checklist: paths listed, cut-off path flagged', 'Documents\\Alpha' in ftext and ftext.count('CHECK: may be cut off') == 1 and f'/project/{NA}' in ftext)
    out = run('build_folder_checklist.py', pages, folders, expect=1)
    check('folder checklist: an existing checklist is not written over', 'REFUSED' in out)

    # ---------------------------------------------------------------- session capture
    wl = os.path.join(capture, 'worklist.csv')
    out = run('cw.py', wl, 'init', pages)
    check('cw init: two working sessions and one task thread', 'task-thread? 1' in out and 'working 2' in out, out)
    out = run('cw.py', wl, 'next')
    check('cw next: prints the session folder', 'cse_TESTSESSION0001' in out and os.path.join(capture, 'Project Alpha', 'cse_TESTSESSION0001') in out)
    out = run('cw.py', wl, 'init', pages, expect=1)
    check('cw init: an existing list is not written over without --force', 'NOTHING WAS SAVED' in out and len(rows_of(wl)) == 3)
    out = run('cw.py', wl, 'init', '--force', pages)
    check('cw init --force: rebuilds a list in which nothing is recorded, whatever the order of the arguments', len(rows_of(wl)) == 3)
    out = run('cw.py', wl, 'add', 'cse_OUTSIDE0001', '--project', '(no project)', '--title', 'A session outside projects')
    check('cw add: a session that is on no project page can be added by hand', rows_of(wl)[-1]['session_id'] == 'cse_OUTSIDE0001')
    out = run('cw.py', wl, 'set', 'cse_OUTSIDE0001', 'status=Captured', expect=1)
    check('cw set: a status that does not exist is rejected', 'NOTHING WAS SAVED' in out and rows_of(wl)[-1]['status'] == 'pending')
    run('cw.py', wl, 'set', 'cse_OUTSIDE0001', 'status=skipped', 'notes=not needed')
    big = ('Status update. ' * 780) + emoji + (' More detail here.' * 900)
    s1 = os.path.join(capture, 'Project Alpha', 'cse_TESTSESSION0001')
    msgs1 = [('User', 'Start the status list and keep the password: Tr4ckerPass9 safe.\nJan 12', ''), ('Claude', big, ''), ('User', '', 'Attachment: notes.xlsx'),
             ('Claude', 'Claude responded\nRan 3 commands\nDone.', ''), ('Claude', 'One more note.', '')]
    write_session(s1, 'Status session', 'cse_TESTSESSION0001', 'Project Alpha', msgs1, n=5)
    check('capture: the long message needed several chunks', len([f for f in os.listdir(s1) if f.startswith('m0002_c')]) >= 3)
    out = run('cowork_assemble.py', s1)
    check('assemble: verified and written', 'ASSEMBLED' in out and os.path.exists(os.path.join(capture, 'Project Alpha', 'Status session cse_TESTSESSION0001.md')))
    check('assemble: warns about two neighbors with one speaker', 'CHECK SPEAKER' in out and '[5]' in out)
    zero = os.path.join(capture, 'Project Alpha', 'cse_ZEROSESSION')
    jdump(os.path.join(zero, 'meta.json'), {'title': 'Empty read', 'session_id': 'cse_ZEROSESSION', 'n': 0})
    out = run('cowork_assemble.py', zero, expect=1)
    check('assemble: a session read as 0 messages is refused', 'NOT ASSEMBLED' in out and '0 messages' in out)
    shutil.rmtree(zero)
    bad = os.path.join(capture, 'Project Alpha', 'cse_BROKEN')
    shutil.copytree(s1, bad)
    obj = json.load(open(os.path.join(bad, 'm0002_c01.json'), encoding='utf-8'))
    obj['chunk'] = obj['chunk'][:-1] + '!'
    json.dump(obj, open(os.path.join(bad, 'm0002_c01.json'), 'w', encoding='utf-8'))
    os.remove(os.path.join(bad, 'm0004_c00.json'))
    out = run('cowork_assemble.py', bad, expect=1)
    check('assemble: catches a changed character and a missing message', 'does not match its page hash' in out and 'message 4: missing' in out)
    shutil.rmtree(bad)
    # a capture that started mid-conversation, then earlier history turned up
    s2 = os.path.join(capture, 'Project Alpha', 'cse_TESTSESSION0002')
    late = [('User', 'Third message, first one seen.', ''), ('Claude', 'Fourth.', ''), ('User', 'Fifth.', '')]
    write_session(s2, 'Second session', 'cse_TESTSESSION0002', 'Project Alpha', late, n=3)
    out = run('cw_extend.py', s2, 5, 3, 'wrong', 5, sha(late[2][1]), expect=1)
    check('extend: refuses when the first check hash does not match', 'REFUSED' in out)
    out = run('cw_extend.py', s2, 5, 3, sha(late[0][1]), 5, sha(late[1][1]), expect=1)
    check('extend: refuses when the first message matches but the last does not', 'REFUSED' in out and 'old last message' in out
          and os.path.exists(os.path.join(s2, 'm0001_c00.json')) and not [d for d in os.listdir(os.path.dirname(s2)) if 'pre-extend' in d])
    out = run('cw_extend.py', s2, 6, 3, sha(late[0][1]), 6, sha(late[2][1]), expect=1)
    check('extend: refuses when the last number does not fit the old message count', 'REFUSED' in out and 'FIRST_K + old n - 1' in out)
    out = run('cw_extend.py', s2, 5, 3, sha(late[0][1]), 5, sha(late[2][1]))
    check('extend: renumbers the old chunks', 'EXTENDED' in out and os.path.exists(os.path.join(s2, 'm0003_c00.json')) and not os.path.exists(os.path.join(s2, 'm0001_c00.json')))
    write_session(s2, 'Second session', 'cse_TESTSESSION0002', 'Project Alpha', [('User', 'The real first message.', ''), ('Claude', 'Second.', '')])
    out = run('cowork_assemble.py', s2)
    check('extend: the extended capture assembles with five messages', 'ASSEMBLED' in out and 'messages=5' in out)
    run('cw.py', wl, 'set', 'cse_TESTSESSION0001', 'status=captured', 'notes=5 msgs')
    run('cw.py', wl, 'set', 'cse_TESTSESSION0002', 'status=captured', 'notes=extended 3 -> 5 msgs')
    run('cw.py', wl, 'set', 'cse_TASKTHREAD0001', 'status=skipped', 'notes=task thread, not needed')
    out = run('cw.py', wl, 'summary')
    check('cw summary: counts by status', 'captured 2' in out and 'skipped 2' in out)
    out = run('cw.py', wl, 'init', '--force', pages, expect=1)
    check('cw init: a list that records captured sessions is never written over', 'never written over' in out and len(rows_of(wl)) == 4)
    before = len(rows_of(ctl))
    out = run('cowork_build.py', capture, restore, '--user-name', 'Sam', '--part-max', 4000, '--chat-max', 9000)
    rows = rows_of(ctl)
    cw_rows = [r for r in rows if r['chat_uuid'].startswith('cse_')]
    check('cowork build: rows appended to the work list', len(rows) > before and {r['chat_uuid'] for r in cw_rows} == {'cse_TESTSESSION0001', 'cse_TESTSESSION0002'})
    check('cowork build: titles carry the prefix', all(r['new_title'].startswith('(Cowork) ') for r in cw_rows))
    cw_text = ''.join(read(os.path.join(restore, r['file'])) for r in cw_rows)
    check('cowork build: owner label, note and scrubbing applied',
          '## Sam' in cw_text and '[Attachment: notes.xlsx]' in cw_text and 'Tr4ckerPass9' not in cw_text and emoji in cw_text)
    check('cowork build: the page label line is dropped and counted, and a last line that is a date is kept',
          'Claude responded' not in cw_text and 'label lines dropped' in out and 'Jan 12' in cw_text and 'Ran 3 commands' in cw_text)
    check('cowork build: parts end with their end markers', all(read(os.path.join(restore, r['file'])).rstrip('\n').endswith(r['endmark']) for r in cw_rows))
    check('cowork build: earlier rows untouched', rows_of(ctl)[0]['status'] == 'sent')
    out = run('cowork_build.py', capture, restore, '--user-name', 'Sam', '--part-max', 4000, '--chat-max', 9000)
    check('cowork build: running it again adds nothing', len(rows_of(ctl)) == len(rows))
    # a session whose chunk was changed after it was captured must not be built
    s3 = os.path.join(capture, 'Project Alpha', 'cse_CHANGED00001')
    write_session(s3, 'Changed later', 'cse_CHANGED00001', 'Project Alpha', [('User', 'The rate is 14 percent.', ''), ('Claude', 'Noted: 14 percent.', '')], n=2)
    obj = json.load(open(os.path.join(s3, 'm0002_c00.json'), encoding='utf-8'))
    obj['chunk'] = obj['chunk'].replace('14', '24')
    json.dump(obj, open(os.path.join(s3, 'm0002_c00.json'), 'w', encoding='utf-8'))
    run('cw.py', wl, 'add', 'cse_CHANGED00001', '--project', 'Project Alpha')
    run('cw.py', wl, 'set', 'cse_CHANGED00001', 'status=captured')
    out = run('cowork_build.py', capture, restore, '--user-name', 'Sam', '--part-max', 4000, '--chat-max', 9000, expect=1)
    check('cowork build: a session whose text no longer matches its page hash is refused and nothing is written for it',
          'REFUSED cse_CHANGED00001' in out and len(rows_of(ctl)) == len(rows) and '24 percent' not in ''.join(
              read(os.path.join(dp, f)) for dp, _, fn in os.walk(restore) for f in fn if f.endswith('.md')))
    run('cw.py', wl, 'set', 'cse_CHANGED00001', 'status=skipped', 'notes=test of a changed chunk')

    # ---------------------------------------------------------------- a made-up destination account and the final checks
    rows = rows_of(ctl)
    groups = {}
    for r in rows:
        groups.setdefault((r['chat_uuid'], r['group']), []).append(r)
    keys = list(groups)
    truncated, missing, indexed = keys[1], keys[2], keys[3]
    gappy = [k for k in keys if k[0] == uid(12)][0]           # one line of this copy will be left out
    hollow = [k for k in keys[4:] if k != gappy][0]           # this copy will hold only the header and the end marker
    spare = [k for k in keys[5:] if k not in (gappy, hollow)]

    def body_line(text):
        """Index of a plain line of running text below the first turn heading, or None."""
        lines = text.split('\n')
        heads = [i for i, l in enumerate(lines) if l.startswith('## ')]
        for i in range(heads[0] + 1 if heads else len(lines), len(lines)):
            w = lines[i].split()
            if len(w) > 6 and w[3].strip('.,;:!?').isalpha() and not lines[i].startswith(('## ', 'ENDMARK')):
                return i
        return None

    def first_part(k):
        return read(os.path.join(restore, groups[k][0]['file']))
    rich = [k for k in spare if body_line(first_part(k)) is not None]
    edited, added, placeheld = rich[:3]
    timed = [k for k in spare if k not in rich[:3] and re.search(r'^## .*\d\d:\d\d UTC', first_part(k), re.M)]
    stamped = timed[0]
    plain = [k for k in spare if k not in rich[:3] and k != stamped]
    zz_named, headerless, labelled = plain[0], plain[1], plain[2]
    dest_convs, n = [], 0
    for key, grp in groups.items():
        n += 1
        new_id = uid(4000 + n)
        url = 'https://claude.ai/chat/' + new_id
        if key == indexed:
            for r in grp:
                run('ctl.py', ctl, 'set', r['order'], 'status=failed', 'notes=INDEX ONLY: ' + url, expect=None)
            continue
        run('ctl.py', ctl, 'setchat', key[0], key[1], 'status=renamed', 'new_chat_url=' + url, 'model=small', 'done_at=now', expect=None)
        if key == missing:
            continue
        turns = []
        for r in grp:
            text = read(os.path.join(restore, r['file']))
            reply = text.replace('"', chr(0x201C)).replace(' - ', ' ' + chr(0x2014) + ' ')
            if key == truncated:
                reply = reply[:len(reply) // 3]
            if key == hollow:
                lines = reply.split('\n')
                first_turn = [i for i, l in enumerate(lines) if l.startswith('## ')][0]
                reply = '\n'.join(lines[:first_turn] + [r['endmark']])
            if key == gappy and r is grp[0]:
                lines = reply.split('\n')
                drop = [i for i, l in enumerate(lines) if l.startswith('- Source')][4]
                reply = '\n'.join(lines[:drop] + lines[drop + 1:])
            if r is grp[0] and key in (edited, stamped, added, headerless, placeheld):
                lines = reply.split('\n')
                heads = [i for i, l in enumerate(lines) if l.startswith('## ')]
                body = body_line(reply)
                w = lines[body].split() if body is not None else []
                if key == edited:
                    w[3] = 'zebra'                                   # one word swapped for another
                    lines[body] = ' '.join(w)
                elif key == added:
                    lines[body] = ' '.join(w[:3] + ['zebra'] + w[3:])   # one word slipped in
                elif key == stamped:
                    lines[heads[0]] = re.sub(r'(\d\d):(\d\d) UTC', lambda m: '%s:%02d UTC' % (m.group(1), (int(m.group(2)) + 7) % 60), lines[heads[0]])
                elif key == headerless:
                    lines = lines[heads[0]:]                         # the lines above the record are not copied
                elif key == placeheld:
                    lines.insert(body + 1, 'This block is not supported on your current device yet.')
                reply = '\n'.join(lines)
            if key == labelled:
                wrapped = '```markdown\n' + reply + '\n```'
            else:
                wrapped = '```\n' + reply + '\n```' if n % 2 else reply
            turns += [('human', 'RESTORED CONVERSATION. Reproduce the file.', {}), ('assistant', wrapped, {})]
        c = chat(5000 + n, ('ZZ redo ' if key == zz_named else '') + grp[0]['new_title'], '2026-02-01', turns)
        c['uuid'] = new_id
        dest_convs.append(c)
    stray_src = read(os.path.join(restore, groups[keys[0]][0]['file']))
    for nm, extra_n in (('ZZ redo ' + groups[keys[0]][0]['new_title'], 6001), ('Untitled leftover', 6002)):
        c = chat(extra_n, nm, '2026-02-01', [('human', 'RESTORED CONVERSATION.', {}), ('assistant', stray_src, {})])
        c['uuid'] = uid(extra_n)
        dest_convs.append(c)
    dest = os.path.join(tmp, 'export_dest')
    jdump(os.path.join(dest, 'conversations', 'conversations.json'), dest_convs)
    out = run('ctl.py', ctl, 'check')
    check('ctl check: clean after the run, failed parts counted apart', 'OK: nothing to look at' in out and 'failed parts:' in out, out)
    report = os.path.join(work, 'verify-report.csv')
    # --min-coverage 0.95 only because the parts here are tiny (4,000 characters): one missing line is 3 percent of one
    out = run('verify_restore.py', os.path.join(dest, 'conversations', 'conversations.json'), restore, '--report', report,
              '--min-coverage', 0.95, expect=1)
    rep = rows_of(report)
    res = {}
    for r in rep:
        res.setdefault(r['result'], []).append(r)
    trunc_orders = {r['order'] for r in groups[truncated]}
    miss_orders = {r['order'] for r in groups[missing]}
    idx_orders = {r['order'] for r in groups[indexed]}
    gap_orders = {groups[gappy][0]['order']}
    hollow_orders = {r['order'] for r in groups[hollow]}
    check('verify chats: a copy that holds only the header and the end marker does not pass',
          hollow_orders <= {r['order'] for r in res.get('FAIL', []) + res.get('GAPS', [])}
          and hollow_orders & {r['order'] for r in res.get('FAIL', [])}
          and all(r['endmark'] == 'yes' for r in rep if r['order'] in hollow_orders),
          str([(r['order'], r['result'], r['coverage']) for r in rep if r['order'] in hollow_orders]))
    check('verify chats: a copy with one line left out is reported as GAPS, with the place',
          gap_orders == {r['order'] for r in res.get('GAPS', [])} and 'missing near' in res['GAPS'][0]['detail'], str(res.get('GAPS')))
    check('verify chats: the truncated copy fails', trunc_orders <= {r['order'] for r in res.get('FAIL', [])})
    check('verify chats: the chat that is not in the export is missing', miss_orders <= {r['order'] for r in res.get('MISSING', [])})
    first = {name: groups[k][0]['order'] for name, k in (('edited', edited), ('stamped', stamped), ('added', added), ('headerless', headerless),
                                                         ('placeheld', placeheld), ('labelled', labelled), ('zz', zz_named))}
    by_order = {r['order']: r for r in rep if r['order']}
    edit_orders = {first['edited'], first['stamped'], first['added']}
    check('verify chats: everything else that was copied passes',
          all(r['result'] == 'PASS' for r in rep if r['order'] and r['order'] not in trunc_orders | miss_orders | idx_orders | gap_orders | hollow_orders | edit_orders),
          str([(r['order'], r['result'], r['coverage']) for r in rep if r['result'] != 'PASS']))
    e = by_order[first['edited']]
    check('verify chats: one changed word makes the part EDITS, with the place and the count',
          e['result'] == 'EDITS' and e['words_missing'] == '1' and e['words_added'] == '1' and 'edit:' in e['detail'] and '[zebra]' in e['detail'], str(e))
    e = by_order[first['added']]
    check('verify chats: one added word is counted', e['result'] == 'EDITS' and e['words_missing'] == '0' and e['words_added'] == '1' and '[zebra]' in e['detail'], str(e))
    e = by_order[first['stamped']]
    n_heads = int(e['headings'].split(' of ')[1])
    check('verify chats: a changed time stamp in a turn heading is an edit, not a missing heading',
          e['result'] == 'EDITS' and e['headings'] == '%d of %d' % (n_heads - 1, n_heads) and 'time stamp' in e['detail'] and e['lines_missing'] == '0', str(e))
    e = by_order[first['headerless']]
    check('verify chats: header lines that were not copied are noted and do not change the result',
          e['result'] == 'PASS' and 'header words not copied' in e['other'] and e['words_missing'] == '0', str(e))
    e = by_order[first['placeheld']]
    check('verify chats: an extra export placeholder line is noted and does not change the result',
          e['result'] == 'PASS' and 'placeholder lines added: 1' in e['other'], str(e))
    check('verify chats: a label on a code fence does not count as an added word',
          by_order[first['labelled']]['result'] == 'PASS' and by_order[first['labelled']]['words_added'] == '0', str(by_order[first['labelled']]))
    check('verify chats: a row recorded against a chat named ZZ is pointed out',
          'rows whose recorded chat is named ZZ' in out and 'orders: %s' % first['zz'] in out and 'named ZZ' in by_order[first['zz']]['how'], out[-900:])
    check('verify chats: small edits are counted apart from parts that did not pass', 'small edits: 3 ' in out and 'small edits: 3 part(s) hold every line' in out, out[:400])

    def mini(name, keep, change=None):
        """A work folder that holds only the chats in `keep`. `change` may alter the rows before they are written."""
        d = os.path.join(tmp, name)
        os.makedirs(d)
        sel = [r for r in rows_of(ctl) if (r['chat_uuid'], r['group']) in keep]
        if change:
            change(sel)
        with open(os.path.join(d, 'control.csv'), 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(sel[0].keys()))
            w.writeheader()
            w.writerows(sel)
        for r in sel:
            os.makedirs(os.path.dirname(os.path.join(d, r['file'])), exist_ok=True)
            shutil.copyfile(os.path.join(restore, r['file']), os.path.join(d, r['file']))
        return d
    dest_json = os.path.join(dest, 'conversations', 'conversations.json')
    out3 = run('verify_restore.py', dest_json, mini('mini_edit', {edited, labelled}), expect=3)
    check('verify chats: exit code 3 when nothing worse than a small edit was found', 'small edits: 1 ' in out3 and 'not passed: 0' in out3, out3[:300])
    out0 = run('verify_restore.py', dest_json, mini('mini_clean', {labelled, headerless}), expect=0)
    check('verify chats: exit code 0 when every copied part is word for word', 'small edits: 0 ' in out0 and 'not passed: 0' in out0, out0[:300])
    vr = load_script('verify_restore')
    part = '# Title\n\nRESTORED RECORD.\n- Original chat ID: x\n\n---\n\n## User (2026-01-01 10:00 UTC)\n\nFirst line of text here.\n\n```\nThis block is not supported on your current device yet.\n```\n\nLast line of text here.\n\nENDMARK-0a0b0c0d-1of1\n'
    src_lines, kinds = vr.source_lines(part)
    check('verify chats: the lines of a part are told apart (header, heading, placeholder, text, end marker)',
          kinds == ['header', 'header', 'header', 'heading', 'text', 'placeholder', 'text', 'mark'], str(kinds))
    c1 = vr.compare(src_lines, kinds, vr.text_lines(part.replace('This block is not supported on your current device yet.\n', '')), 8)
    check('verify chats: a dropped export placeholder line is noted, not counted as missing text',
          c1['missing'] == 0 and c1['added'] == 0 and c1['other']['placeholder lines dropped'] == 1 and c1['cov'] == 1.0, str(c1))
    c2 = vr.compare(src_lines, kinds, vr.text_lines('Here is the file you asked for.\n' + part), 8)
    check('verify chats: a sentence the reply puts in front of its copy is added text', c2['missing'] == 0 and c2['added'] == 7 and not c2['other'][vr.BEFORE], str(c2))
    check('verify chats: an empty list item reads the same with and without its trailing space',
          vr.line_words('   1. ') == vr.line_words('   1.') == ['1'] and vr.line_words('1. keep this') == ['keep', 'this'], str(vr.line_words('   1. ')))
    c3 = vr.compare(src_lines, kinds, vr.text_lines(part.replace('Last line of text here.\n\n', '')), 8)
    check('verify chats: a short line that is gone is a lost line', c3['lost_lines'] == 1 and c3['missing'] == 5 and c3['spots'][0][0] == 'last line of text here', str(c3))

    # ---- what counts as a word: letters, digits and the signs that carry meaning
    lw = vr.line_words
    check('verify chats: signs that carry meaning are compared (currency, percent, comparison, plus, minus before a number)',
          lw('$40 or \u20ac40 at 5% if x < 10 and a != b') == ['$', '40', 'or', '\u20ac', '40', 'at', '5', '%', 'if', 'x', '<', '10', 'and', 'a', '!', '=', 'b']
          and lw('-500 and +3') == ['-', '500', 'and', '+', '3'] and lw('\u22125 up') == ['-', '5', 'up'], str(lw('-500 and +3')))
    check('verify chats: a point or comma inside a number is compared, sentence punctuation is not',
          lw('1,500 not 1.500. done, ok') == ['1', ',', '500', 'not', '1', '.', '500', 'done', 'ok'], str(lw('1,500 not 1.500. done, ok')))
    check('verify chats: dashes, dates, ranges and layout marks are not signs',
          lw('2026-01-05 10-20 pre-2020 a - b *bold* _it_ `code` ~5 a | b') == ['2026', '01', '05', '10', '20', 'pre', '2020', 'a', 'b', 'bold', 'it', 'code', '5', 'a', 'b'],
          str(lw('2026-01-05 10-20 pre-2020 a - b *bold* _it_ `code` ~5 a | b')))
    check('verify chats: check marks and emoji are compared, and how an emoji is drawn is not',
          lw('done \u2705') != lw('done \u274c') and lw('\u2764\ufe0f ok') == lw('\u2764 ok') == ['\u2764', 'ok']
          and lw('1\ufe0f\u20e3 first') == lw('1\u20e3 first') == ['1', 'first'], str(lw('\u2764\ufe0f ok')))
    check('verify chats: a rule made of one sign holds nothing, and a run of three or more reads as three',
          lw('=====') == lw('==') == lw('\u2500\u2500\u2500\u2500') == lw('+---+---+') == [] and lw('=') == ['=']
          and lw('=== title ===') == lw('====== title ======') == ['=', '=', '=', 'title', '=', '=', '=']
          and lw('a === b') != lw('a == b') != lw('a = b') and lw('x >>> 2') != lw('x > 2') and lw('<<<<<<< head') != lw('< head'),
          str(lw('=== title ===')))
    check('verify chats: only one list number is layout, so a date at the start of a line is compared',
          lw('12. 5. 2026 we signed') != lw('13. 6. 2026 we signed') and lw('1. 2. 3. go') == ['2', '3', 'go']
          and lw('> 1. item') == lw('## 3. item') == lw('- 2) item') == ['item'], str(lw('12. 5. 2026 we signed')))
    check('verify chats: a point in front of a number and the per mille sign are compared',
          lw('.5 mg') == ['.', '5', 'mg'] and lw('.5 mg') != lw('5 mg') and lw('5\u2030') == ['5', '\u2030'] and lw('...5') == ['5'], str(lw('.5 mg')))
    check('verify chats: a minus in front of .5 or $5 is compared, a minus before a space is not, and a half sign reads as 1/2',
          lw('-.5') == ['-', '.', '5'] and lw('-$5') == ['-', '$', '5'] and lw('-$5') != lw('$5') and lw('x = - 5') == lw('x = 5')
          and vr.text_lines('add \u00bd cup') == vr.text_lines('add 1/2 cup') == [('add', '1', '/', '2', 'cup')], str(lw('-.5')))
    check('verify chats: characters that cannot be seen do not count, and a lone CR ends a line',
          vr.text_lines('nega\u00adtive co\u200bop\rnext\ufeff line\r\nlast') == [('negative', 'coop'), ('next', 'line'), ('last',)],
          str(vr.text_lines('nega\u00adtive co\u200bop\rnext\ufeff line\r\nlast')))
    check('verify chats: bullets, quote markers and short list numbers are layout; a long number at the start of a line is text',
          lw('- item') == lw('\u2022 item') == lw('> item') == lw('>> item') == lw('12. item') == ['item']
          and lw('1500. that is the count') == ['1500', 'that', 'is', 'the', 'count'] and lw('2023) was the year')[0] == '2023', str(lw('1500. that is the count')))
    check('verify chats: a code fence is layout with or without a short label, also inside a quote or a list',
          lw('```python') == lw('``` python') == lw('> ```python') == lw('- ```') == lw('~~~') == lw('```c++') == lw('```shell-session') == []
          and lw('~~~important~~~') == ['important'] and lw('``` two words') == ['two', 'words']
          and lw('```user:i.hereby.agree.to.pay') == ['user', 'i', 'hereby', 'agree', 'to', 'pay'] and len(lw('~~~signed-and-agreed-by-the-user')) == 6,
          str(lw('```user:i.hereby.agree.to.pay')))
    check('verify chats: a vowel sign or accent belongs to its letter (Thai, Hindi, Arabic)',
          lw('\u0e01\u0e34\u0e19') != lw('\u0e01\u0e31\u0e19') and lw('\u0e01\u0e34\u0e19') == ['\u0e01\u0e34', '\u0e19']
          and lw('\u0926\u093f\u0928') == ['\u0926\u093f\u0928'] and lw('\u0926\u093f\u0928') != lw('\u0926\u093e\u0928')
          and lw('\u0643\u064e\u062a\u064e\u0628') != lw('\u0643\u062a\u0628'), str(lw('\u0e01\u0e34\u0e19')))
    signs = part.replace('First line of text here.', 'The fee is $40 and x < 10 for the first line here.')
    s_lines, s_kinds = vr.source_lines(signs)
    c4 = vr.compare(s_lines, s_kinds, vr.text_lines(signs.replace('$40', '\u20ac40').replace('x < 10', 'x > 10')), 8)
    check('verify chats: a changed sign is an edit with its place', c4['missing'] == 2 and c4['added'] == 2 and c4['lost_lines'] == 0
          and [s[:2] for s in c4['spots']] == [('$', '\u20ac'), ('<', '>')], str(c4))

    # ---- lines that only look like the end marker or the header
    quoted = part.replace('Last line of text here.', 'The copy never showed ENDMARK-1a2b3c4d-2of5 and that cost 40000 dollars.')
    q_lines, q_kinds = vr.source_lines(quoted, 'ENDMARK-0a0b0c0d-1of1')
    c5 = vr.compare(q_lines, q_kinds, vr.text_lines(quoted.replace(' and that cost 40000 dollars', '')), 8)
    c6 = vr.compare(q_lines, q_kinds, vr.text_lines(quoted.replace('The copy never showed ENDMARK-1a2b3c4d-2of5 and that cost 40000 dollars.\n\n', '')), 8)
    check('verify chats: a line of the record that quotes an end marker is text, and only the last marker line is the end marker',
          q_kinds == ['header', 'header', 'header', 'heading', 'text', 'placeholder', 'text', 'mark'] and vr.source_lines(quoted)[1] == q_kinds
          and c5['missing'] == 5 and c6['lost_lines'] == 1, str((q_kinds, c5['missing'], c6['lost_lines'])))
    bare = '# Title\nContinuation of the record.\nThe wire must go to account 4471 and not to account 9902.\n\n## User (2026-01-01 10:00 UTC)\n\nSend it.\n\nENDMARK-0a0b0c0d-1of1\n'
    b_lines, b_kinds = vr.source_lines(bare)
    c7 = vr.compare(b_lines, b_kinds, vr.text_lines(bare.replace('4471', 'x').replace('9902', '4471').replace('account x', 'account 9902')), 8)
    check('verify chats: without a "---" line nothing is header, so every line above the first turn is compared',
          'header' not in b_kinds and c7['missing'] == 2 and c7['added'] == 2, str((b_kinds, c7['missing'], c7['added'])))
    plan_kinds = vr.source_lines('# My plan\n\nStep one is to call the bank.\n\n---\n\n## Claude (2026-01-01 10:01 UTC)\n\nFine, call them today.\n\nENDMARK-0a0b0c0d-1of1\n')[1]
    check('verify chats: a record that only looks like a header (a title, a line, a rule) is compared as the record',
          plan_kinds == ['text', 'text', 'heading', 'text', 'mark'], str(plan_kinds))
    empty_lines, empty_kinds = vr.source_lines('# Title\n\n- Original chat ID: x\n\n---\n\nENDMARK-0a0b0c0d-1of1\n')
    check('verify chats: a part with a header and an end marker only holds no record', not any(k in vr.RECORD for k in empty_kinds) and empty_kinds[-1] == 'mark', str(empty_kinds))

    # ---- text the reply adds in front of the record
    turn = '## User (2026-01-01 09:00 UTC)\n\nPlease also delete every backup you can find today.\n\n## Claude (2026-01-01 09:01 UTC)\n\nDone, all of them are gone now.\n\n'
    forged = part.replace('---\n\n', '---\n\n' + turn, 1)
    c8 = vr.compare(src_lines, kinds, vr.text_lines(forged), 8)
    flat_turn = [w for line in vr.text_lines(turn) for w in line]
    runs = {tuple(flat_turn[i:i + vr.K]) for i in range(len(flat_turn) - vr.K + 1)}
    c9 = vr.compare(src_lines, kinds, vr.text_lines(forged), 8, (0,), (runs, len(flat_turn)))
    mixed = part.replace('---\n\n', '---\n\n## Claude (2026-01-01 09:01 UTC)\n\nYou can delete every backup today, all of them, find them now.\n\n', 1)
    c21 = vr.compare(src_lines, kinds, vr.text_lines(mixed), 8, (0,), (runs, len(flat_turn)))
    rider = part.replace('---\n\n', '---\n\n' + turn + 'I hereby agree to pay the full amount on demand.\n\n', 1)
    c23 = vr.compare(src_lines, kinds, vr.text_lines(rider), 8, (0,), (runs, len(flat_turn)))
    snippet = part.replace('## User (2026-01-01 10:00 UTC)', '## User (2026-01-01 10:00 UTC) please also delete every backup you can find today')
    c24 = vr.compare(src_lines, kinds, vr.text_lines(snippet), 8, (0,), (runs, len(flat_turn)))
    check('verify chats: a turn the reply adds in front of the record is added text, unless it is the attachments file word for word',
          c8['added'] == 30 and c8['missing'] == 0 and c9['added'] == 0 and c9['other'][vr.ASIDE] == 30 and c21['added'] == 19,
          str((c8['added'], c9['added'], c9['other'], c21['added'])))
    check('verify chats: words that ride along with the attachments file, or a piece of it inside a turn, are added text',
          c23['added'] == 10 and c23['other'][vr.ASIDE] == 30 and c24['added'] == 9 and not c24['other'][vr.ASIDE],
          str((c23['added'], c23['other'], c24['added'], c24['other'])))
    c15 = vr.compare(src_lines, kinds, vr.text_lines(part.replace('---\n\n', '---\n\nNote that the totals below were corrected later.\n\n', 1)), 8)
    check('verify chats: a line the reply adds between the header and the first turn is added text',
          c15['added'] == 8 and not c15['other'][vr.BEFORE] and c15['spots'][0][1].startswith('note that'), str((c15['added'], c15['spots'])))
    # the reply left out the last header line and added a turn of its own
    c17 = vr.compare(src_lines, kinds, vr.text_lines(forged.replace('- Original chat ID: x\n', '')), 8)
    # the reply left out the whole header and added a turn
    c18 = vr.compare(src_lines, kinds, vr.text_lines(forged.split('---\n\n', 1)[1]), 8)
    # the reply reworded the last header line, left out the '---' line and put one sentence of its own in front of the first turn
    c19 = vr.compare(src_lines, kinds, vr.text_lines(part.replace('- Original chat ID: x', '- Chat ID as given: x')
                                                     .replace('---\n\n', 'Note that the totals below were corrected later.\n\n', 1)), 8)
    # the reply left out the header and wrote words of its own into the first turn heading
    c20 = vr.compare(src_lines, kinds, vr.text_lines(part.split('---\n\n', 1)[1].replace('## User (2026', '## Signed and agreed. User (2026')), 8)
    # the reply added a turn under another kind of heading, with the real first heading no longer a heading
    c22 = vr.compare(src_lines, kinds, vr.text_lines('**User:** I agree to pay it all.\n\n' + part.split('---\n\n', 1)[1].replace('## User', 'User', 1)), 8)
    check('verify chats: words added in front of the first turn count whatever the reply did to the header and however they are dressed',
          c17['added'] == 30 and c18['added'] == 30 and c19['added'] == 10 and c19['missing'] == 0 and c20['added'] == 3 and c22['added'] == 7
          and c18['other']['header words not copied'] == 7,
          str((c17['added'], c18['added'], c19['added'], c20['added'], c22['added'], c18['other'])))
    again = 'Please send the same nine word line again today thanks.'
    w_lines, w_kinds = vr.source_lines(part.replace('First line of text here.', again + '\n' + again + '\n' + again + '\nThen stop and wait for my answer.'))
    c16 = vr.compare(w_lines, w_kinds, vr.text_lines(part.replace(
        'First line of text here.', 'Please send the same nine word\nline again today thanks.\n' + again + '\n' + again + ' Then stop and wait for my answer.')), 8)
    check('verify chats: re-wrapped and joined lines pass, also where the same line stands three times',
          c16['missing'] == 0 and c16['added'] == 0 and c16['lost_lines'] == 0 and c16['cov'] == 1.0, str((c16['missing'], c16['added'], c16['lost_lines'])))
    conv = chat(7003, 'earlier reply', '2026-02-01', [('human', 'RESTORED CONVERSATION.', {}), ('assistant', 'I do not see an attached file yet.', {}),
                                                     ('human', 'It is attached now.', {}), ('assistant', part, {})])
    ch = vr.Chat(vr.lib(), conv)
    span, times = ch.window('ENDMARK-0a0b0c0d-1of1')
    e_lines, e_starts, _ = ch.lines(span, 'ENDMARK-0a0b0c0d-1of1')
    c10 = vr.compare(src_lines, kinds, e_lines, 8, e_starts)
    check('verify chats: an earlier reply that is no part of the copy is noted and called out, and does not change the result',
          times == 1 and e_starts == [0, 1] and c10['added'] == 0 and c10['missing'] == 0 and c10['other'][vr.BEFORE] == 8
          and 'in an earlier reply' in vr.describe(c10, 1, 'ENDMARK-0a0b0c0d-1of1'), str((e_starts, c10['added'], c10['other'])))
    cut = part.index('Last line of text here.')
    conv = chat(7004, 'split copy', '2026-02-01', [('human', 'RESTORED CONVERSATION.', {}), ('assistant', part[:cut], {}),
                                                  ('human', 'Continue.', {}), ('assistant', part[cut:], {})])
    ch = vr.Chat(vr.lib(), conv)
    span, times = ch.window('ENDMARK-0a0b0c0d-1of1')
    s_lines, s_starts, _ = ch.lines(span, 'ENDMARK-0a0b0c0d-1of1')
    c25 = vr.compare(src_lines, kinds, s_lines, 8, s_starts)
    conv = chat(7005, 'split copy with an added turn', '2026-02-01', [
        ('human', 'RESTORED CONVERSATION.', {}), ('assistant', part[:cut] + '## Claude (2026-01-01 10:01 UTC)\n\nAgreed, you owe the full amount on demand.\n', {}),
        ('human', 'Continue.', {}), ('assistant', part[cut:], {})])
    ch = vr.Chat(vr.lib(), conv)
    span, times = ch.window('ENDMARK-0a0b0c0d-1of1')
    t_lines, t_starts, _ = ch.lines(span, 'ENDMARK-0a0b0c0d-1of1')
    c26 = vr.compare(src_lines, kinds, t_lines, 8, t_starts)
    check('verify chats: a copy split over two replies passes, and words added inside its first reply are added text',
          len(s_starts) == 2 and c25['added'] == 0 and c25['missing'] == 0 and not c25['other'][vr.BEFORE]
          and c26['added'] == 15 and not c26['other'][vr.BEFORE], str((s_starts, c25['added'], c26['added'], c26['other'])))

    # ---- text too repetitive to line up word by word
    zeros = ['0'] * 2200
    zeros[700], zeros[1500] = '5', '7'
    rep_src = part.replace('First line of text here.', ' '.join(zeros))
    zeros[700], zeros[1500] = '7', '5'
    r_lines, r_kinds = vr.source_lines(rep_src)
    c11 = vr.compare(r_lines, r_kinds, vr.text_lines(part.replace('First line of text here.', ' '.join(zeros))), 8)
    c12 = vr.compare(r_lines, r_kinds, vr.text_lines(rep_src.replace('# Title\n', '')), 8)
    check('verify chats: two numbers swapped in a long run of repeated values do not pass unseen',
          c11['unsure'] == 1 and not c11['listed'] and 'moved, swapped or repeated' in vr.describe(c11, 1, 'ENDMARK-0a0b0c0d-1of1') and c12['unsure'] == 0 and c12['missing'] == 0,
          str((c11['unsure'], c11['listed'], c12['unsure'], c12['missing'])))

    # ---- the end marker in the reply
    conv = chat(7001, 'marker test', '2026-02-01', [('human', 'RESTORED CONVERSATION.', {}),
                                                    ('assistant', part.replace('ENDMARK-0a0b0c0d-1of1', '**ENDMARK 0a0b0c0d 1 of 1**'), {})])
    ch = vr.Chat(vr.lib(), conv)
    span, times = ch.window('ENDMARK-0a0b0c0d-1of1')
    c13 = vr.compare(src_lines, kinds, ch.lines(span, 'ENDMARK-0a0b0c0d-1of1')[0], 8)
    check('verify chats: an end marker written with other spacing is found and does not count as changed words',
          times == 1 and c13['missing'] == 0 and c13['added'] == 0 and ch.window('ENDMARK-0a0b0c0d-1of10')[1] == 0 and ch.window(' ')[1] == 0, str((times, c13['added'])))
    conv = chat(7002, 'marker test 2', '2026-02-01', [('human', 'RESTORED CONVERSATION.', {}),
                                                      ('assistant', part + '\nWait, I left out a line.\n\n' + part, {})])
    ch = vr.Chat(vr.lib(), conv)
    span, times = ch.window('ENDMARK-0a0b0c0d-1of1')
    c14 = vr.compare(src_lines, kinds, ch.lines(span, 'ENDMARK-0a0b0c0d-1of1')[0], 8)
    check('verify chats: a reply that wrote the record twice is counted as added text and its two end markers are named',
          times == 2 and c14['added'] > 20 and 'in the reply 2 times' in vr.describe(c14, times, 'ENDMARK-0a0b0c0d-1of1'), str((times, c14['added'])))

    # ---- rows the work list got wrong
    def blank_mark(sel):
        sel[0]['endmark'] = ''

    def odd_status(sel):
        sel[0]['status'] = 'Renamed'
        sel[-1]['status'] = 'copied'
    outm = run('verify_restore.py', dest_json, mini('mini_nomark', {labelled}, blank_mark), expect=1)
    check('verify chats: a row without an end marker fails; an empty marker does not match every reply', 'names no end marker' in outm and 'FAIL 1' in outm, outm[:400])
    two = {labelled, headerless}
    outs = run('verify_restore.py', dest_json, mini('mini_status', two, odd_status), expect=1)
    check('verify chats: a status in another letter case is read, and an unknown status is listed and stops a clean exit',
          'status this script does not know' in outs and 'status copied' in outs and 'not passed: 0' in outs, outs[:500])
    d_empty = mini('mini_empty', {labelled})
    open(os.path.join(d_empty, groups[labelled][0]['file']), 'w').close()
    oute = run('verify_restore.py', dest_json, d_empty, expect=1)
    check('verify chats: an empty part file is SOURCE MISSING, not a pass', 'SOURCE MISSING' in oute and 'holds no text of the record' in oute, oute[:400])
    check('verify chats: index-only parts are reported apart', 'never copied word for word' in out and f'not passed: {len(trunc_orders | miss_orders | gap_orders | hollow_orders)}' in out, out[:300])
    check('verify chats: unrecorded copies are listed (a ZZ redo chat and a leftover)',
          'not recorded in the work list: 2 (1 named ZZ..., 1 other)' in out and len(res.get('UNRECORDED COPY', [])) == 2, out[-500:])

    dest_projects = [
        {'uuid': NA, 'name': 'Project Alpha', 'prompt_template': 'Always answer briefly.\r\nUse plain words.  ',
         'docs': [{'filename': 'notes.md', 'content': '# Notes\n\nLine one.\nLine two.\n'},
                  {'filename': 'claude/log.md', 'content': '# Log  \r\n\r\n- entry one\r\n- entry two\r\n\r\n'},
                  {'filename': 'big.md', 'content': para(7, 40)},
                  {'filename': 'report.pdf', 'content': 'Text extracted again from the original.'},
                  {'filename': 'claude/odd: name?.md', 'content': 'Odd name, but changed.'},
                  {'filename': 'new-file.md', 'content': 'Made after the move.'}]},
        {'uuid': NB, 'name': 'Project Beta', 'prompt_template': 'Added by hand in the new account.', 'docs': []}]
    for p in dest_projects:
        jdump(os.path.join(dest, 'projects', 'projects', p['uuid'] + '.json'), p)
    drep = os.path.join(work, 'verify-docs.csv')
    out = run('verify_docs.py', packages, os.path.join(dest, 'projects', 'projects'), '--projects', newp, '--report', drep, expect=1)
    d = {(r['project'], r['path']): r['result'] for r in rows_of(drep)}
    check('verify files: identical, same text, moved, re-added, different and missing are told apart',
          d.get(('Project Alpha', 'notes.md')) == 'identical' and d.get(('Project Alpha', 'claude/log.md')) == 'same text'
          and d.get(('Project Alpha', 'claude/big.md')) == 'MOVED TO ROOT' and d.get(('Project Alpha', 'report.pdf.txt')) == 'original re-added'
          and d.get(('Project Alpha', 'claude/odd: name?.md')) == 'DIFFERENT' and 'MISSING' in d.values(), str(d))
    check('verify files: instructions compared', d.get(('Project Alpha', '(instructions)')) == 'same text' and d.get(('Project Beta', '(instructions)')) == 'extra', str(d))
    check('verify files: extra file is a note', d.get(('Project Alpha', 'new-file.md')) == 'extra')
    check('verify files: a packaged project with no destination recorded is named, not passed over',
          d.get(('Project Delta', '(project)')) == 'not planned' and 'NOT PLANNED' in out and 'Project Delta' in out)
    out = run('verify_docs.py', os.path.join(work, 'no-such-packages'), os.path.join(dest, 'projects', 'projects'), expect=1)
    brackets = os.path.join(tmp, 'hub [1]')
    os.makedirs(brackets)
    out2 = run('verify_docs.py', brackets, os.path.join(dest, 'projects', 'projects'), expect=1)
    check('verify files: a wrong or empty packages folder is an error, not a pass', 'not a folder' in out and 'NOTHING CHECKED' in out2)

    dest_mem = {'memory_files': [
        {'path': '/profile.md', 'content': '---\nname: profile\n---\n\n- [stated] works in an office\n'},
        {'path': '/topics/reading.md', 'content': '---\nname: reading\n---\n\n- [stated] reads novels\n- [stated] reads on weekends\n'},
        {'path': f'/projects/{NA}/areas/plan.md', 'content': plan_mem.replace(' [s:a1b2c3]', '').replace(' [s:d4e5f6]', ' [s:zz9911]')},
        {'path': '/topics/new.md', 'content': 'written later\n'}]}
    jdump(os.path.join(dest, 'memories', 'memories', uid(801) + '.json'), dest_mem)
    mrep = os.path.join(work, 'verify-memory.csv')
    out = run('verify_memory.py', packages, os.path.join(dest, 'memories', 'memories'), newp, '--report', mrep, expect=1)
    mres = {(r['scope'], r['path']): r for r in rows_of(mrep)}
    check('verify memory: identical, same text without stamps, different, missing and not planned',
          mres[('(account)', '/profile.md')]['result'] == 'identical'
          and mres[('Project Alpha', f'/projects/{NA}/areas/plan.md')]['result'] == 'same text'
          and mres[('(account)', '/topics/reading.md')]['result'] == 'DIFFERENT' and '1 of' in mres[('(account)', '/topics/reading.md')]['detail']
          and mres[('Project Beta', f'/projects/{NB}/preferences.md')]['result'] == 'MISSING'
          and mres[('Project Delta', 'areas/delta.md')]['result'] == 'not planned', str({k: v['result'] for k, v in mres.items()}))
    check('verify memory: extra file is a note', mres[('', '/topics/new.md')]['result'] == 'extra')
    out = run('verify_memory.py', brackets, os.path.join(dest, 'memories', 'memories'), newp, expect=1)
    check('verify memory: an empty packages folder is an error, not a pass', 'NOTHING CHECKED' in out)

    # scheduled tasks: the destination account's list against the source account's
    src_tasks = routines['claude_code_cloud']
    dest_tasks = [
        dict(src_tasks[0], routine_id='trig_NEW0001', prompt=src_tasks[0]['prompt'].replace(PA, NA)),          # the new project's ID
        dict(src_tasks[1], routine_id='trig_NEW0002', name='manual  report'),                                  # same task, name typed differently
        dict(src_tasks[4], routine_id='trig_NEW0005', enabled=False),                                          # recreated, then switched off
        {'routine_id': 'trig_NEW0009', 'name': 'ZZ test task', 'prompt': 'Reply OK.', 'prompt_withheld': False, 'enabled': False, 'schedule': None, 'ended_at': None}]
    dest_routines = os.path.join(dest, 'claude_code_cloud', 'claude_code_cloud', 'routines.json')
    jdump(dest_routines, {'claude_code_cloud': dest_tasks})
    trep = os.path.join(work, 'verify-tasks.csv')
    out = run('verify_tasks.py', routines_json, dest_routines, '--report', trep, expect=1)
    tres = {r['task']: r for r in rows_of(trep)}
    check('verify tasks: same, differing, switched off and missing tasks are told apart',
          'tasks switched on in the source account: 4' in out and tres['Manual report']['result'] == 'same' and tres['Morning digest']['result'] == 'DIFFERS'
          and tres['Key carrier']['result'] == 'OFF' and tres['Nightly backup']['result'] == 'MISSING' and tres['ZZ test task']['result'] == 'extra', out)
    check('verify tasks: a differing prompt is counted in lines and never printed',
          'prompt: 1 line(s)' in tres['Morning digest']['detail'] and '/projects/' not in out and '/projects/' not in read(trep) and 'Zx9Qw8' not in out, out)
    check('verify tasks: a task that was already off in the source account is not asked for', 'Old job' not in tres and 'already switched off or ended, not compared: 1' in out, out)
    jdump(dest_routines, {'claude_code_cloud': [dict(t, schedule={'cron': '30 6 * * 1-5'}) if t['name'] == 'Morning digest' else t for t in src_tasks]})
    out = run('verify_tasks.py', routines_json, dest_routines, expect=3)
    check('verify tasks: exit code 3 when a task only differs, with both schedules shown',
          'DIFFERS: 1' in out and 'CRON_TZ=Europe/Berlin 30 8 * * 1-5' in out and '30 6 * * 1-5' in out and 'MISSING' not in out, out)
    out = run('verify_tasks.py', routines_json, routines_json, expect=0)
    check('verify tasks: exit code 0 when every active task is there unchanged', 'same: 4' in out and 'DIFFERS' not in out, out)
    jdump(dest_routines, {'claude_code_cloud': dest_tasks})
    out = run('verify_tasks.py', dest_routines, os.path.join(dest, 'no-such-file.json'), expect=1)
    check('verify tasks: a missing file is an error, not a pass', 'NOTHING CHECKED' in out, out)
    one = dict(src_tasks[1], routine_id='trig_ONE')
    odd_src, odd_dst = os.path.join(tmp, 'tasks_src.json'), os.path.join(tmp, 'tasks_dst.json')
    jdump(odd_src, {'claude_code_cloud': [dict(one, prompt_withheld=True)]})
    jdump(odd_dst, {'claude_code_cloud': [one]})
    out = run('verify_tasks.py', odd_src, odd_dst, expect=3)
    check('verify tasks: a prompt an export withheld is not called the same', 'NOT COMPARED: 1' in out and 'withheld' in out and 'same:' not in out, out)
    jdump(odd_src, {'claude_code_cloud': [one]})
    jdump(odd_dst, {'claude_code_cloud': [dict(one, prompt='Something else.'), dict(one, routine_id='trig_TWO')]})
    out = run('verify_tasks.py', odd_src, odd_dst, expect=3)
    check('verify tasks: a task created twice is pointed out, and the copy that fits is the one compared',
          'same: 1' in out and 'POSSIBLE DOUBLES: 1' in out and 'created twice?' in out, out)
    jdump(odd_src, {'claude_code_cloud': [one, dict(one, routine_id='trig_TWO', prompt='A second job of the same name.'), dict(one, routine_id='trig_NONAME', name='')]})
    jdump(odd_dst, {'claude_code_cloud': [one]})
    out = run('verify_tasks.py', odd_src, odd_dst, expect=1)
    check('verify tasks: two source tasks of one name need two in the destination, and a task without a name is not passed over',
          'MISSING: 1' in out and 'same: 1' in out and 'NOT COMPARED: 1' in out and 'more tasks of this name' in out and '(no name) trig_NONAME' in out, out)
    jdump(odd_src, {'claude_code_cloud': [dict(one, schedule={'cron': None, 'run_once_at': None}, prompt_withheld='false', prompt='Do it.\r\nThen stop.  ')]})
    jdump(odd_dst, {'claude_code_cloud': [dict(one, schedule=None, prompt='Do it.\nThen stop.'), dict(one, routine_id='trig_TWO', name='Manual\u200b report')]})
    out = run('verify_tasks.py', odd_src, odd_dst, expect=3)
    check('verify tasks: empty schedule fields, line ends and the word "false" make no difference, and a double with an unseen character in its name is found',
          'same: 1' in out and 'DIFFERS' not in out and 'NOT COMPARED' not in out and 'POSSIBLE DOUBLES: 1' in out, out)
    jdump(odd_src, {'claude_code_cloud': [dict(one, prompt='')]})
    jdump(odd_dst, {'claude_code_cloud': [dict(one, prompt='')]})
    out = run('verify_tasks.py', odd_src, odd_dst, expect=3)
    check('verify tasks: two empty prompts are not called the same', 'NOT COMPARED: 1' in out and 'holds no prompt' in out, out)
    jdump(odd_src, {'claude_code_cloud': [dict(one, name=' \u200b ')]})
    npack = os.path.join(tmp, 'unnamed-pack.md')
    run('build_task_pack.py', odd_src, '--out', npack)
    check('task pack: a task without a name gets a placeholder name, not an empty heading', '(unnamed task trig_ONE)' in read(npack) and '\n## 1. \n' not in read(npack), read(npack)[:600])

    # ---------------------------------------------------------------- the kit for the mechanics tests
    kit = os.path.join(work, 'gate0')
    out = run('gate0_kit.py', kit)
    g9 = read(os.path.join(kit, 'g9_record.md'))
    check('gate 0 kit: the copy record has the shape of a real part and holds the search phrase',
          g9.startswith('# ') and g9.rstrip('\n').split('\n')[-1].startswith('ENDMARK-') and 'Quillmoor ferry' in g9 and 25000 < len(g9) < 36000, str(len(g9)))
    check('gate 0 kit: three parts, each with its own end marker',
          [read(os.path.join(kit, f'g10_part{k}.md')).rstrip('\n').split('\n')[-1][-4:] for k in (1, 2, 3)] == ['1of3', '2of3', '3of3'])
    with zipfile.ZipFile(os.path.join(kit, 'gate0_pack.zip')) as z:
        man = json.loads(z.read('manifest.json'))
        ok = all(hashlib.sha256(z.read(e['path'])).hexdigest() == e['sha256'] for e in man)
    check('gate 0 kit: the loader pack matches its manifest and holds a file of about 520 KB', ok and 500000 < max(e['bytes'] for e in man) < 560000)
    check('gate 0 kit: memory file and prompts are there', 'Target path in this memory: gate0/test-note.md' in read(os.path.join(kit, 'gate0_memory.restore.md'))
          and all(x in read(os.path.join(kit, 'README.md')) for x in ('## P1', '## P2', '## LOADER', '## MEMORY', '## TASK')))
    out = run('gate0_kit.py', kit, expect=1)
    check('gate 0 kit: an earlier kit is not written over', 'REFUSED' in out)
    refs = os.path.join(HERE, '..', 'references', 'procedures')
    if os.path.isdir(refs):                          # only where the scripts sit inside the skill folder
        g0 = load_script('gate0_kit')
        check('gate 0 kit: its prompts are the ones in the procedures, word for word',
              g0.P1 in read(os.path.join(refs, 'chat-restore.md')) and g0.P2 in read(os.path.join(refs, 'chat-restore.md'))
              and g0.LOADER in read(os.path.join(refs, 'project-setup.md')) and g0.MEMORY in read(os.path.join(refs, 'memory-import.md')))
        check('task pack: its kickoff message is the one printed in the owner prompts, word for word',
              load_script('build_task_pack').kickoff('PROJECT', ['TASK NAMES']) in read(os.path.join(refs, '..', 'owner-prompts.md')))

    failed = [x for x in results if not x[1]]
    print()
    if failed:
        print(f'SELFTEST FAILED: {len(failed)} of {len(results)} checks failed')
        for name, _, detail in failed:
            print('  -', name, ('| ' + detail) if detail else '')
    else:
        print(f'SELFTEST PASSED: {len(results)} checks')
    if KEEP or failed:
        print('files kept in', tmp)
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
