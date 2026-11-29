# Workflow Atlas

Find every enabled keyword trigger in your installed Alfred workflows. Requires
macOS and Alfred with workflow support. No dependencies or network access.

## Install and use

[Download the latest release](https://github.com/nigelayen/alfred-workflow-atlas/releases/latest/download/Workflow-Atlas.alfredworkflow)
and open the file to install it in Alfred.

Or build it from the repository folder:

```sh
/usr/bin/python3 build.py
open dist/Workflow-Atlas.alfredworkflow
```

Type `wf` or `wf query`. Search matches all whitespace-separated words across
workflow name, keyword, description, category, input title/subtitle, and author.
Return reopens Alfred with the selected keyword typed in; it never runs the
target workflow. Required and optional arguments get a trailing space only
when that input's `withspace` setting enables it.

## Refresh and keyword change

Choose **Refresh workflow index** or type `wf :refresh` to rebuild immediately.
`wf :refresh query` searches for `query` without forcing a rebuild.
Change **Keyword** in the workflow configuration from `wf` to your preferred
keyword. The refresh action follows that setting.

## Privacy

Alfred supplies `alfred_preferences`; there is no default preferences location.
Only keyword-referenced variables are accessed. Their resulting keywords are
stored in the index; unrelated preferences and variable values are neither
cached nor logged. No network requests are made. Warnings contain only workflow
folder names and, for unresolved variables, variable names. A malformed
`prefs.plist` prevents variable-backed triggers from being indexed; literal
triggers still work. Disabled workflows and Workflow Atlas itself are excluded.

## Troubleshooting

Open the workflow in Alfred Preferences and open its debugger to see warnings.
Check that `alfred_preferences` is available and its workflows directory readable.
A workflow folder warning means its plist could not be read; a variable name
means its keyword could not be resolved. Fix the workflow configuration and
refresh. Missing cache permissions do not prevent searches. With no
`alfred_workflow_cache`, the index is built in memory each time.

## Development

`src/atlas.js` is the only runtime code (JXA and Foundation). `build.py` generates
the workflow graph and a reproducible archive with fixed UIDs and timestamps.
Optional `src/icon.png` becomes the workflow icon; no icon is generated.

Run the full fixture suite and build:

```sh
/usr/bin/python3 test_atlas.py && /usr/bin/python3 build.py
```

Tests generate isolated preferences, including a 250-workflow timing fixture;
they never inspect real Alfred preferences. Cold and warm timings are the best
of three runs and must be below 1.0s and 0.2s respectively.

## Cache schema

`$alfred_workflow_cache/index.json` contains `fingerprint` and `entries`.
Schema version 1 fingerprints the preferences path, self bundle ID, and sorted
workflow folders with resolved `info.plist`/`prefs.plist` modification times and
sizes (or null for absence). Metadata changes, workflow removal, corruption,
or explicit refresh rebuild the index. Cache directory permissions are 0700;
the atomically replaced file is 0600.

Each entry stores `id`, `workflow_name`, `bundle_id`, `workflow_version`,
`description`, `category`, `author`, `keyword`, `raw_keyword`, `input_type`,
`input_title`, `subtitle`, `argument_type`, `expects_argument` (required,
optional, none), `arg`, `icon` (absolute path or null), and lowercase
`search_text`. IDs combine bundle ID, input UID (object position if absent),
and resolved keyword. Collisions get deterministic folder/ordinal suffixes.
Variables resolve by presence: prefs, info variables, then user configuration
defaults. An empty override stays empty. Alternatives split on `||` after
resolution. Display placeholders become ellipses except workflow name and
description constants.

## Removal

Delete Workflow Atlas in Alfred Preferences. Remove its Alfred-managed cache
directory if still present. Delete this checkout and its `dist/` directory
when no longer needed.
