# Folder Size Viewer

A lightweight, single-file web UI for inspecting folder sizes on your machine. Defaults to scanning `~`, caches results to disk, and lets you navigate by clicking folders or typing `cd` commands.

No dependencies beyond the Python standard library and `du`.

## Features

- Visual bar chart of each child's size, sorted descending
- Click any folder to navigate into it; clickable breadcrumb path
- `cd` input box: supports `cd ..`, `cd ~/foo`, `cd /abs/path`, or relative paths
- `⬆ Up` / `🏠 Home` buttons; <kbd>Backspace</kbd> goes up
- Persistent on-disk cache (`~/.cache/folder-size-viewer/sizes.json`) — fast on subsequent visits
- `⟳ Refresh` invalidates the current directory and all descendants, then re-scans

## Requirements

- Python 3.8+
- `du` (standard on Linux/macOS)

## Usage

```bash
python3 server.py --port 8765
```

Then open <http://127.0.0.1:8765/> in your browser.

Options:

```
--host  bind address (default 127.0.0.1)
--port  port (default 8765)
```

## How caching works

- Each directory's recursive size (computed via `du -sb`) is cached by absolute path.
- Each directory's listing (its children + their sizes) is also cached.
- The cache survives restarts.
- Clicking **Refresh** drops cache entries for the current path and everything beneath it, then re-scans. Sibling and ancestor caches are untouched.

## File layout

```
folder-size-viewer/
├── server.py     # HTTP server + scanning + cache
├── index.html    # Frontend UI
└── README.md
```
