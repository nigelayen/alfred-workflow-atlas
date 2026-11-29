#!/usr/bin/python3
"""Isolated, assert-based integration tests; never read real Alfred preferences."""
import json
import os
from pathlib import Path
import plistlib
import stat
import subprocess
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parent
SECRET = 'UNRELATED_SENSITIVE_VALUE_7b093'


def write(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(plistlib.dumps(obj))


def trigger(keyword, uid='input', kind='keyword', **config):
    return {'uid': uid, 'type': 'alfred.workflow.input.' + kind,
            'config': dict(keyword=keyword, **config)}


def main():
    with tempfile.TemporaryDirectory(prefix='atlas fixtures ') as temp:
        base = Path(temp)
        prefs = base / 'synced preferences'
        workflows = prefs / 'workflows'
        workflows.mkdir(parents=True)
        cache = base / 'cache'
        env = {k: v for k, v in os.environ.items() if not k.startswith('alfred_') and k != 'keyword'}
        env.update(alfred_preferences=str(prefs), alfred_workflow_cache=str(cache), keyword='atlas')

        def invoke(query='', custom=None):
            start = time.perf_counter()
            p = subprocess.run(['/usr/bin/osascript', '-l', 'JavaScript', str(ROOT / 'src/atlas.js'), query],
                               env=env if custom is None else custom, capture_output=True, text=True)
            elapsed = time.perf_counter() - start
            assert p.returncode == 0, p.stderr
            assert SECRET not in p.stdout + p.stderr
            result = json.loads(p.stdout)
            assert result['skipknowledge'] is True
            assert result['items'][-1] == {'title': 'Refresh workflow index', 'valid': True, 'arg': 'atlas :refresh'}
            return result['items'][:-1], p.stderr, elapsed

        def wf(folder, objects, **fields):
            info = dict(name=folder, bundleid='test.' + folder, objects=objects)
            info.update(fields)
            write(workflows / folder / 'info.plist', info)
            return workflows / folder

        def entries():
            return json.loads((cache / 'index.json').read_text())['entries']

        wf('Alpha', [trigger('literal'), trigger('one || two || one || ', 'alt'),
                     trigger('', 'empty'), trigger('{var:default}', 'default'),
                     trigger('{var:info}', 'info'), trigger('{var:override}', 'override'),
                     trigger('{var:useroverride}', 'useroverride'), trigger('{var:blank}', 'blank'),
                     trigger('pre{var:x}-{var:y}', 'mixed'), trigger('{var:missing}', 'unresolved'),
                     trigger('{query}', 'placeholder'), trigger('duplicate', 'dup1'),
                     trigger('duplicate', 'dup2'), trigger(':punct', 'punct'), trigger('__proto__ || __proto__', 'proto')],
           variables={'info': 'infovalue', 'override': 'wrong', 'blank': 'wrong', 'x': 'X', 'y': 'Y', 'secret': SECRET},
           userconfigurationconfig=[{'variable': key, 'config': {'default': val}} for key, val in
                                    [('default', 'defaultvalue'), ('info', 'wrong'), ('useroverride', 'wrong'), ('secret', SECRET)]],
           description='A description', category='Productivity', createdby='Author')
        write(workflows / 'Alpha/prefs.plist', {'override': 'overridevalue', 'useroverride': 'useroverridevalue', 'blank': '', 'secret': SECRET})
        wf('Beta', [trigger('duplicate'), trigger('file', 'file', 'filefilter'), trigger('list', 'list', 'listfilter')])
        wf('Disabled', [trigger('hidden')], disabled=True)
        wf('Self', [trigger('self')], bundleid='local.workflow-atlas')
        wf('Hotkey', [{'type': 'alfred.workflow.trigger.hotkey', 'config': {}}])
        wf('Malformed', [])
        (workflows / 'Malformed/info.plist').write_bytes(b'broken')
        wf('BadPrefs', [trigger('safe'), trigger('{var:key}', 'bad')], variables={'key': 'unsafe'})
        (workflows / 'BadPrefs/prefs.plist').write_bytes(b'broken')
        wf('WrongTypes', [7, 'x', {}, {'type': 1}, trigger(7), {'type': 'alfred.workflow.input.keyword'},
                          trigger('{var:wrong}')], variables={'wrong': 12})
        missing = wf('NoName', [trigger('nameless')])
        data = plistlib.loads((missing / 'info.plist').read_bytes())
        del data['name'], data['bundleid']
        write(missing / 'info.plist', data)
        outside = base / 'linked target'
        write(outside / 'info.plist', {'name': 'Linked', 'bundleid': 'linked', 'objects': [trigger('linked')]})
        (workflows / 'Link').symlink_to(outside, target_is_directory=True)
        wf('Collision', [trigger('literal')], bundleid='test.Alpha')
        wf('Spacing', [trigger('s%d%d' % (a, w), '%d%d' % (a, w), argumenttype=a, withspace=bool(w))
                       for a in range(3) for w in range(2)] + [trigger('missingarg', 'missing', withspace=True)])
        wf('Hollow', [trigger('hollow', title='Real title', subtext="'{query}'")])
        icon = wf('Display', [trigger('display', title='{const:alfred_workflow_name} {var:secret}',
                                     subtext='{const:alfred_workflow_description} {query} {var:secret}')], description='Details')
        (icon / 'icon.png').write_bytes(b'fixture')
        items, stderr, _ = invoke()
        assert 'Malformed' in stderr and 'BadPrefs' in stderr and 'missing' in stderr, (items, stderr)
        data = entries()
        keywords = [e['keyword'] for e in data]
        for k in ['literal', 'one', 'two', 'defaultvalue', 'infovalue', 'overridevalue',
                  'useroverridevalue', 'preX-Y', ':punct', 'safe', 'nameless', 'linked', 'file', 'list']:
            assert k in keywords, k
        for k in ['', 'wrong', 'hidden', 'self', 'unsafe']:
            assert k not in keywords, k
        assert keywords.count('duplicate') == 3
        assert keywords.count('one') == 1
        assert keywords.count('__proto__') == 1
        assert len({e['id'] for e in data}) == len(data)
        assert next(e for e in data if e['keyword'] == 'nameless')['bundle_id'] == 'NoName'
        assert next(e for e in data if e['keyword'] == 'nameless')['icon'] is None
        display = next(e for e in data if e['keyword'] == 'display')
        assert display['input_title'] == 'Display …' and display['subtitle'] == 'Details … …'
        assert display['icon'] == str(icon / 'icon.png')
        assert next(x for x in items if x.get('arg') == 'hollow')['subtitle'] == 'Real title • accepts an argument'
        assert next(e for e in data if e['keyword'] == 'file')['input_type'] == 'filefilter'
        assert next(e for e in data if e['keyword'] == 'list')['input_type'] == 'listfilter'
        for a in range(3):
            for w in range(2):
                e = next(e for e in data if e['keyword'] == 's%d%d' % (a, w))
                assert e['arg'] == e['keyword'] + (' ' if w and a != 2 else '')
                assert e['expects_argument'] == ['required', 'optional', 'none'][a]
                item = next(x for x in items if x.get('uid') == e['id'])
                assert item['subtitle'] == ['needs an argument', 'accepts an argument', 'no argument'][a]
        assert next(e for e in data if e['keyword'] == 'missingarg')['arg'] == 'missingarg '
        assert SECRET not in (cache / 'index.json').read_text()
        assert stat.S_IMODE((cache / 'index.json').stat().st_mode) == 0o600
        assert stat.S_IMODE(cache.stat().st_mode) == 0o700
        before = (cache / 'index.json').stat().st_mtime_ns
        assert 'Workflow Atlas:' not in invoke()[1]  # Reused cache does not reparse broken fixtures.
        assert (cache / 'index.json').stat().st_mtime_ns == before
        ids = [e['id'] for e in data]
        refreshed, _, _ = invoke(' :refresh ')
        assert refreshed[0]['title'] == 'Index refreshed — %d triggers' % len(data)
        assert ids == [e['id'] for e in entries()]
        assert invoke(':refresh :punct')[0][0]['arg'] == ':punct'
        assert invoke('no such result')[0] == [{'title': 'No matching keyword', 'valid': False}]
        stamp = (workflows / 'Beta/info.plist').stat()
        os.utime(workflows / 'Beta/info.plist', ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 1_000_000_000))
        assert 'Workflow Atlas:' in invoke()[1]  # A rebuild emits fixture warnings.
        write(workflows / 'Alpha/prefs.plist', {'override': 'changed', 'useroverride': 'useroverridevalue', 'blank': '', 'secret': SECRET})
        assert invoke('changed')[0][0]['arg'] == 'changed'
        (workflows / 'Link').unlink()
        invoke()
        assert 'linked' not in [e['keyword'] for e in entries()]
        (cache / 'index.json').write_text('broken')
        assert invoke()[0]
        invalid = json.loads((cache / 'index.json').read_text())
        invalid['entries'] = [{'id': 'bad', 'search_text': '', 'keyword': 'bad', 'workflow_name': 'bad'}]
        (cache / 'index.json').write_text(json.dumps(invalid))
        assert invoke('literal')[0][0]['arg'] == 'literal'
        assert stat.S_IMODE((cache / 'index.json').stat().st_mode) == 0o600
        no_cache = dict(env)
        del no_cache['alfred_workflow_cache']
        assert invoke('literal', no_cache)[0]
        no_prefs = dict(env)
        del no_prefs['alfred_preferences']
        assert 'alfred_preferences' in invoke(custom=no_prefs)[0][0]['title']
        unavailable = dict(env, alfred_preferences=str(base / 'absent'))
        assert invoke(custom=unavailable)[0][0]['valid'] is False
        blocked_cache = base / 'not a directory'
        blocked_cache.write_text('x')
        assert invoke('literal', dict(env, alfred_workflow_cache=str(blocked_cache)))[0][0]['valid']

        # All five ranking tiers, alphabetical ties, case folding and token AND.
        rank_prefs = base / 'ranking'
        env['alfred_preferences'] = str(rank_prefs)
        workflows = rank_prefs / 'workflows'
        workflows.mkdir(parents=True)
        wf('Z exact', [trigger('FOO')])
        wf('Y prefix', [trigger('foobar')])
        wf('X substring', [trigger('afoo')])
        wf('W foo name', [trigger('other')])
        wf('B metadata', [trigger('b')], description='foo')
        wf('A metadata', [trigger('a')], description='foo')
        ranked = invoke('foo')[0]
        assert [x['arg'] for x in ranked] == ['FOO', 'foobar', 'afoo', 'other', 'a', 'b']
        assert len(invoke('foo metadata')[0]) == 2
        assert invoke()[0][0]['title'].startswith('A metadata')

        perf = base / 'performance'
        workflows = perf / 'workflows'
        workflows.mkdir(parents=True)
        env['alfred_preferences'] = str(perf)
        for i in range(250):
            wf('Workflow%03d' % i, [trigger('kw%d' % i)] +
               [{'type': 'alfred.workflow.action.script', 'config': {'script': 'x' * 1000}} for _ in range(29)],
               readme='long documentation\n' * 500)
        cold, warm = [], []
        for _ in range(3):
            cold.append(invoke(':refresh')[2])
            warm.append(invoke()[2])
        print('250 workflows: cold %.4fs, warm %.4fs (best of 3)' % (min(cold), min(warm)), flush=True)
        assert min(cold) < 1.0, cold
        assert min(warm) < 0.2, warm

    subprocess.run(['/usr/bin/python3', str(ROOT / 'build.py')], check=True, capture_output=True)
    archive = ROOT / 'dist/Workflow-Atlas.alfredworkflow'
    first = archive.read_bytes()
    with zipfile.ZipFile(archive) as z:
        expected = {'info.plist', 'atlas.js', 'LICENSE'}
        if (ROOT / 'src/icon.png').exists():
            expected.add('icon.png')
        assert set(z.namelist()) == expected
        info = plistlib.loads(z.read('info.plist'))
        assert info['bundleid'] == 'local.workflow-atlas' and info['version'] == '0.1.0'
        assert info['name'] == 'Workflow Atlas' and info['category'] == 'Productivity'
        assert info['createdby'] == 'Nigel Ayen'
        sf, show = info['objects']
        assert sf['type'] == 'alfred.workflow.input.scriptfilter' and sf['version'] == 3
        assert sf['config'] == {'keyword': '{var:keyword}', 'argumenttype': 1, 'withspace': True,
                               'alfredfiltersresults': False, 'script': '/usr/bin/osascript -l JavaScript atlas.js "$1"',
                               'scriptargtype': 1, 'type': 11, 'scriptfile': '', 'escaping': 0,
                               'queuemode': 2, 'queuedelaymode': 0, 'argumenttreatemptyqueryasnil': False}
        assert show['type'] == 'alfred.workflow.utility.showalfred' and show['version'] == 1
        assert show['config'] == {'argument': '{query}'}
        assert info['connections'][sf['uid']][0]['destinationuid'] == show['uid']
        assert set(info['uidata']) == {sf['uid'], show['uid']}
        assert info['readme'] == (ROOT / 'README.md').read_text()
        field, = info['userconfigurationconfig']
        assert field['variable'] == 'keyword' and field['label'] == 'Keyword'
        assert field['config']['default'] == 'wf'
    subprocess.run(['/usr/bin/python3', str(ROOT / 'build.py')], check=True, capture_output=True)
    assert first == archive.read_bytes(), 'Build is not reproducible'
    print('All tests passed')


if __name__ == '__main__':
    main()
