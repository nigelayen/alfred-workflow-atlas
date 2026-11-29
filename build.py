#!/usr/bin/python3
"""Build the reproducible Alfred workflow using only the standard library."""
import plistlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parent
FILTER = 'A1F17E00-0000-4000-8000-000000000001'
SHOW = 'A1F17E00-0000-4000-8000-000000000002'


def build():
    info = {
        'bundleid': 'local.workflow-atlas', 'name': 'Workflow Atlas', 'version': '0.1.0',
        'createdby': 'Nigel Ayen', 'category': 'Productivity', 'disabled': False,
        'description': 'Find installed workflow keywords and reopen Alfred with one typed in.',
        'readme': (ROOT / 'README.md').read_text(encoding='utf-8'),
        'objects': [
            {'uid': FILTER, 'type': 'alfred.workflow.input.scriptfilter', 'version': 3,
             'config': {'keyword': '{var:keyword}', 'argumenttype': 1, 'withspace': True,
                        'alfredfiltersresults': False,
                        'script': '/usr/bin/osascript -l JavaScript atlas.js "$1"',
                        'scriptargtype': 1, 'type': 11, 'scriptfile': '', 'escaping': 0,
                        'queuemode': 2, 'queuedelaymode': 0,
                        'argumenttreatemptyqueryasnil': False}},
            {'uid': SHOW, 'type': 'alfred.workflow.utility.showalfred', 'version': 1,
             'config': {'argument': '{query}'}}],
        'connections': {FILTER: [{'destinationuid': SHOW, 'modifiers': 0, 'modifiersubtext': '', 'vitoclose': False}]},
        'uidata': {FILTER: {'xpos': 100, 'ypos': 100}, SHOW: {'xpos': 400, 'ypos': 100}},
        'userconfigurationconfig': [{'type': 'textfield', 'variable': 'keyword', 'label': 'Keyword',
                                     'description': '', 'config': {'default': 'wf', 'placeholder': 'wf',
                                                                   'required': True, 'trim': True}}],
    }
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    data = plistlib.dumps(info, sort_keys=True)
    files = {'info.plist': data, 'atlas.js': (ROOT / 'src/atlas.js').read_bytes(),
             'LICENSE': (ROOT / 'LICENSE').read_bytes()}
    if (ROOT / 'src/icon.png').exists():
        files['icon.png'] = (ROOT / 'src/icon.png').read_bytes()
    target = dist / 'Workflow-Atlas.alfredworkflow'
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (0o100755 if name == 'atlas.js' else 0o100644) << 16
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, content)
    print(target)
    return target


if __name__ == '__main__':
    build()
