#!/usr/bin/osascript -l JavaScript
ObjC.import('Foundation');
var fm = $.NSFileManager.defaultManager;
var env = $.NSProcessInfo.processInfo.environment;
var SCHEMA = 1;
function is(v, type) { return v && typeof v.isKindOfClass === 'function' && v.isKindOfClass(type); }
function get(d, k) {
    if (!d || typeof d.objectForKey !== 'function') return null;
    var v = d.objectForKey(k);
    return typeof v.isKindOfClass === 'function' ? v : null;
}
function str(v) { var s = v ? ObjC.unwrap(v) : null; return typeof s === 'string' ? s : null; }
function value(d, k) { return str(get(d, k)); }
function environment(k, fallback) { return str(env.objectForKey(k)) || fallback; }
function array(v) { return v && typeof v.objectAtIndex === 'function' ? v : null; }
function number(v, fallback) { var n = v ? ObjC.unwrap(v) : null; return typeof n === 'number' || typeof n === 'boolean' ? Number(n) : fallback; }
function plist(path) {
    var data = $.NSData.dataWithContentsOfFile(path);
    if (!is(data, $.NSData)) throw Error('unreadable');
    var p = $.NSPropertyListSerialization.propertyListWithDataOptionsFormatError(data, 0, null, null);
    if (typeof p.objectForKey !== 'function') throw Error('malformed');
    return p;
}
function warn(folder, variable) { console.log('Workflow Atlas: ' + folder + (variable ? ' ' + variable : '')); }
function display(s, name, description) {
    return (s || '').replace(/\{const:alfred_workflow_name\}/g, function () { return name; })
        .replace(/\{const:alfred_workflow_description\}/g, function () { return description; }).replace(/\{[^{}]*\}/g, '…');
}
function parseWorkflow(folder, path, self) {
    var info = plist(path + '/info.plist');
    var bundle = value(info, 'bundleid') || folder;
    if (number(get(info, 'disabled'), 0) === 1 || bundle === self) return [];
    var name = value(info, 'name') || folder, description = value(info, 'description') || '';
    var prefs = null, badPrefs = false;
    if (fm.fileExistsAtPath(path + '/prefs.plist')) {
        try { prefs = plist(path + '/prefs.plist'); } catch (_) { badPrefs = true; warn(folder); }
    }
    var objects = array(get(info, 'objects')), defaults = array(get(info, 'userconfigurationconfig'));
    objects = objects ? ObjC.unwrap(objects) : null;
    defaults = defaults ? ObjC.unwrap(defaults) : null;
    var result = [];
    if (!objects) return result;
    for (var i = 0; i < objects.length; i++) {
        var obj = objects[i];
        if (typeof obj.objectForKey !== 'function') continue;
        var type = str(obj.objectForKey('type'));
        if (!type || type.indexOf('alfred.workflow.input.') !== 0) continue;
        var config = get(obj, 'config');
        var raw = value(config, 'keyword');
        if (!raw) continue;
        var unresolved = false;
        var resolved = raw.replace(/\{var:([^{}]+)\}/g, function (_, key) {
            if (badPrefs) { unresolved = true; warn(folder, key); return ''; }
            // Read only names referenced by this keyword; never unwrap variable dictionaries.
            var v = get(prefs, key);
            if (!v) v = get(get(info, 'variables'), key);
            if (!v && defaults) {
                for (var j = 0; j < defaults.length; j++) {
                    var def = defaults[j];
                    if (value(def, 'variable') === key) { v = get(get(def, 'config'), 'default'); break; }
                }
            }
            var s = str(v);
            if (s === null) { unresolved = true; warn(folder, key); return ''; }
            return s;
        });
        if (unresolved || /\{[^{}]*\}/.test(resolved)) continue;
        var seen = Object.create(null), alternatives = resolved.split('||');
        for (var a = 0; a < alternatives.length; a++) {
            var keyword = alternatives[a].trim();
            if (!keyword || Object.prototype.hasOwnProperty.call(seen, keyword)) continue;
            seen[keyword] = true;
            var argument = number(get(config, 'argumenttype'), 1);
            if ([0, 1, 2].indexOf(argument) < 0) argument = 1;
            var title = display(value(config, 'title') || value(config, 'text'), name, description);
            var subtitle = display(value(config, 'subtext'), name, description);
            var category = value(info, 'category') || '', author = value(info, 'createdby') || '';
            result.push({id: bundle + ':' + (value(obj, 'uid') || String(i)) + ':' + keyword,
                workflow_name: name, bundle_id: bundle, workflow_version: value(info, 'version') || '',
                description: description, category: category, author: author, keyword: keyword, raw_keyword: raw,
                input_type: type.slice('alfred.workflow.input.'.length), input_title: title, subtitle: subtitle,
                argument_type: argument, expects_argument: ['required', 'optional', 'none'][argument],
                arg: keyword + (number(get(config, 'withspace'), 0) === 1 && argument !== 2 ? ' ' : ''),
                icon: fm.fileExistsAtPath(path + '/icon.png') ? path + '/icon.png' : null,
                search_text: [name, keyword, description, category, title, subtitle, author].join(' ').toLowerCase()});
        }
    }
    return result;
}
function fingerprint(root, self) {
    var dir = root + '/workflows';
    var names = fm.contentsOfDirectoryAtPathError(dir, null);
    if (!array(names)) throw Error('Cannot read workflows directory');
    var folders = ObjC.deepUnwrap(names).sort(), files = [];
    folders.forEach(function (folder) {
        var path = dir + '/' + folder;
        var directory = Ref();
        if (!fm.fileExistsAtPathIsDirectory(path, directory) || !directory[0]) return;
        var stamps = ['info.plist', 'prefs.plist'].map(function (file) {
            var target = path + '/' + file;
            var at = fm.attributesOfItemAtPathError(target, null);
            if (typeof at.objectForKey === 'function' && at.fileType.js === 'NSFileTypeSymbolicLink')
                at = fm.attributesOfItemAtPathError($(target).stringByResolvingSymlinksInPath, null);
            return typeof at.objectForKey === 'function' ? [Number(at.fileModificationDate.timeIntervalSince1970), Number(at.fileSize)] : null;
        });
        files.push([folder, stamps]);
    });
    return {schema: SCHEMA, preferences: root, self: self, files: files};
}
function cache(root, cacheDir, self, refresh) {
    var fp = fingerprint(root, self), file = cacheDir ? cacheDir + '/index.json' : null;
    if (file && !refresh) {
        try {
            var ids = Object.create(null);
            var saved = JSON.parse($.NSString.stringWithContentsOfFileEncodingError(file, $.NSUTF8StringEncoding, null).js);
            if (JSON.stringify(saved.fingerprint) === JSON.stringify(fp) && Array.isArray(saved.entries) &&
                saved.entries.every(function (e) {
                    if (!e || ids[e.id]) return false;
                    ids[e.id] = true;
                    return ['id', 'workflow_name', 'bundle_id', 'workflow_version', 'description', 'category',
                        'author', 'keyword', 'raw_keyword', 'input_type', 'input_title', 'subtitle', 'expects_argument',
                        'arg', 'search_text'].every(function (key) { return typeof e[key] === 'string'; }) &&
                        [0, 1, 2].indexOf(e.argument_type) >= 0 && (e.icon === null || typeof e.icon === 'string');
                })) return saved.entries;
        } catch (_) {}
    }
    var entries = [], used = Object.create(null);
    fp.files.forEach(function (row) {
        var folder = row[0];
        try {
            parseWorkflow(folder, root + '/workflows/' + folder, self).forEach(function (entry) {
                var base = entry.id, suffix = 1;
                while (used[entry.id]) entry.id = base + ':' + folder + ':' + suffix++;
                used[entry.id] = true;
                entries.push(entry);
            });
        } catch (_) { warn(folder); }
    });
    if (file) {
        try {
            var dirAttrs = $.NSDictionary.dictionaryWithObjectForKey(448, $.NSFilePosixPermissions);
            if (!fm.createDirectoryAtPathWithIntermediateDirectoriesAttributesError(cacheDir, true, dirAttrs, null)) throw Error('cache');
            fm.setAttributesOfItemAtPathError(dirAttrs, cacheDir, null);
            var data = $(JSON.stringify({fingerprint: fp, entries: entries})).dataUsingEncoding($.NSUTF8StringEncoding);
            // Atomic replacement inherits this private temporary file's permissions.
            var tmp = cacheDir + '/.index-' + $.NSUUID.UUID.UUIDString.js;
            var fileAttrs = $.NSDictionary.dictionaryWithObjectForKey(384, $.NSFilePosixPermissions);
            if (!fm.createFileAtPathContentsAttributes(tmp, data, fileAttrs)) throw Error('cache');
            var url = $.NSURL.fileURLWithPath(file), tempURL = $.NSURL.fileURLWithPath(tmp);
            if (fm.fileExistsAtPath(file)) {
                if (!fm.replaceItemAtURLWithItemAtURLBackupItemNameOptionsResultingItemURLError(url, tempURL, $(), 1, null, null)) fm.removeItemAtPathError(tmp, null);
            } else if (!fm.moveItemAtPathToPathError(tmp, file, null)) fm.removeItemAtPathError(tmp, null);
        } catch (_) {}
    }
    return entries;
}
function rank(entries, query) {
    var q = query.toLowerCase(), tokens = q.split(/\s+/).filter(Boolean);
    function score(e) {
        var k = e.keyword.toLowerCase();
        return !q ? 0 : k === q ? 0 : k.indexOf(q) === 0 ? 1 : k.indexOf(q) >= 0 ? 2 : e.workflow_name.toLowerCase().indexOf(q) >= 0 ? 3 : 4;
    }
    function compare(a, b) { return a < b ? -1 : a > b ? 1 : 0; }
    return entries.filter(function (e) { return tokens.every(function (t) { return e.search_text.indexOf(t) >= 0; }); })
        .sort(function (a, b) { return score(a) - score(b) || compare(a.workflow_name.toLowerCase(), b.workflow_name.toLowerCase()) || compare(a.keyword.toLowerCase(), b.keyword.toLowerCase()); });
}
function render(entries, query, refreshed, own) {
    var matches = rank(entries, query), items = matches.map(function (e) {
        // Skip text that was only placeholders, such as '…'.
        var text = [e.subtitle, e.input_title, e.description].filter(function (t) { return /[^…'"\s]/.test(t); })[0];
        var item = {uid: e.id, title: e.workflow_name + ' — ' + e.keyword,
            subtitle: (text ? text + ' • ' : '') + ['needs an argument', 'accepts an argument', 'no argument'][e.argument_type], arg: e.arg, valid: true};
        if (e.icon) item.icon = {path: e.icon};
        return item;
    });
    if (refreshed) items.unshift({title: 'Index refreshed — ' + entries.length + ' triggers', valid: false});
    else if (!items.length) items.push({title: 'No matching keyword', valid: false});
    return output(items, own);
}
function output(items, own) {
    items.push({title: 'Refresh workflow index', valid: true, arg: own + ' :refresh'});
    return JSON.stringify({skipknowledge: true, items: items});
}
function run(argv) {
    var own = environment('keyword', 'wf');
    try {
        var root = environment('alfred_preferences', null);
        if (!root) return output([{title: 'alfred_preferences is required', valid: false}], own);
        root = $(root).stringByStandardizingPath.js;
        var q = (argv[0] || '').trim(), refresh = q === ':refresh';
        if (refresh) q = '';
        else if (q.indexOf(':refresh ') === 0) q = q.slice(9).trim();
        return render(cache(root, environment('alfred_workflow_cache', null), environment('alfred_workflow_bundleid', 'local.workflow-atlas'), refresh), q, refresh, own);
    } catch (_) { return output([{title: 'Cannot read workflow index; check preferences and permissions', valid: false}], own); }
}
