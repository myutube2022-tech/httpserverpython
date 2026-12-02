#!/usr/bin/env python3
"""
fileserver.py — tiny authenticated HTTP file server (browse / upload / download).

    python3 fileserver.py -d /path/to/share -p 8000

Standard library only. Features: HTTP Basic auth, responsive UI, list & thumbnail
views, sortable columns, multiple tabs (optionally side-by-side), drag & drop
upload, new-folder, Range (resumable) downloads, and 5 themes.
"""

import argparse
import base64
import hmac
import json
import mimetypes
import os
import re
import secrets
import socket
import sys
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# ============================================================================
#  FRONTEND
# ============================================================================

INDEX_HTML = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>File Server</title>
<script>
  (function () {
    var t = 'dark';
    var ok = ['light', 'dark', 'nord', 'dracula', 'solarized'];
    try {
      var s = localStorage.getItem('fileserver.theme');
      if (s && ok.indexOf(s) !== -1) t = s;
    } catch (e) {}
    document.documentElement.setAttribute('data-theme', t);
  })();
</script>
<style>
  /* ---------- THEMES ---------- */
  :root, :root[data-theme="dark"]{
    --bg:#0d1117; --bg-header:#161b22; --bg-panel:#0f141a; --bg-surface:#151c25;
    --bg-thumb:#0b1016; --bg-input:#21262d; --bg-hover:#2b333d; --bg-row-hover:#141b23;
    --bg-tab-active:#1c2430;
    --fg:#e6edf3; --fg-muted:#9aa7b8;
    --border:#2a3340; --border-strong:#3d4854;
    --accent:#7fb0ff; --accent-soft:rgba(59,130,246,.13); --shadow:none;
  }
  :root[data-theme="light"]{
    --bg:#f6f8fa; --bg-header:#ffffff; --bg-panel:#ffffff; --bg-surface:#ffffff;
    --bg-thumb:#f6f8fa; --bg-input:#ffffff; --bg-hover:#eaeef2; --bg-row-hover:#f6f8fa;
    --bg-tab-active:#ffffff;
    --fg:#1f2328; --fg-muted:#656d76;
    --border:#d0d7de; --border-strong:#afb8c1;
    --accent:#0969da; --accent-soft:rgba(9,105,218,.08);
    --shadow:0 2px 8px rgba(31,35,40,.08);
  }
  :root[data-theme="nord"]{
    --bg:#2e3440; --bg-header:#3b4252; --bg-panel:#2e3440; --bg-surface:#3b4252;
    --bg-thumb:#272c36; --bg-input:#434c5e; --bg-hover:#4c566a; --bg-row-hover:#3b4252;
    --bg-tab-active:#434c5e;
    --fg:#eceff4; --fg-muted:#a3aec2;
    --border:#434c5e; --border-strong:#4c566a;
    --accent:#88c0d0; --accent-soft:rgba(136,192,208,.15); --shadow:none;
  }
  :root[data-theme="dracula"]{
    --bg:#282a36; --bg-header:#21222c; --bg-panel:#282a36; --bg-surface:#343746;
    --bg-thumb:#1e1f29; --bg-input:#44475a; --bg-hover:#44475a; --bg-row-hover:#343746;
    --bg-tab-active:#44475a;
    --fg:#f8f8f2; --fg-muted:#8a95b8;
    --border:#44475a; --border-strong:#6272a4;
    --accent:#bd93f9; --accent-soft:rgba(189,147,249,.15); --shadow:none;
  }
  :root[data-theme="solarized"]{
    --bg:#fdf6e3; --bg-header:#eee8d5; --bg-panel:#fdf6e3; --bg-surface:#eee8d5;
    --bg-thumb:#eee8d5; --bg-input:#ffffff; --bg-hover:#e6ddc4; --bg-row-hover:#eee8d5;
    --bg-tab-active:#fdf6e3;
    --fg:#586e75; --fg-muted:#93a1a1;
    --border:#d8d0b8; --border-strong:#b5a98a;
    --accent:#268bd2; --accent-soft:rgba(38,139,210,.1);
    --shadow:0 2px 8px rgba(88,110,117,.08);
  }

  /* ---------- LAYOUT ---------- */
  *{box-sizing:border-box}
  html,body{height:100%;margin:0}
  body{display:flex;flex-direction:column;overflow:hidden;background:var(--bg);color:var(--fg);
       font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
  header{display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:8px 12px;
         background:var(--bg-header);border-bottom:1px solid var(--border)}
  .brand{font-weight:700;margin-right:auto;white-space:nowrap}
  .btn{background:var(--bg-surface);color:var(--fg);border:1px solid var(--border);
       border-radius:7px;padding:6px 10px;font:inherit;cursor:pointer;white-space:nowrap}
  .btn:hover:not(:disabled){background:var(--bg-hover);border-color:var(--border-strong)}
  .btn:disabled{opacity:.4;cursor:default}
  .chk{display:flex;align-items:center;gap:6px;color:var(--fg-muted);font-size:13px;
       cursor:pointer;user-select:none}
  .chk select, .tools select{background:var(--bg-input);color:var(--fg);
       border:1px solid var(--border);border-radius:7px;padding:4px 6px;font:inherit}
  .tabbar{display:flex;gap:4px;padding:6px 8px 0;overflow-x:auto;
          background:var(--bg-header);flex:0 0 auto}
  .tab{display:flex;align-items:center;gap:6px;flex:0 0 auto;max-width:230px;
       padding:6px 6px 6px 12px;border:1px solid var(--border);border-bottom:none;
       border-radius:8px 8px 0 0;background:var(--bg-header);color:var(--fg-muted);
       cursor:pointer}
  .tab.active{background:var(--bg-tab-active);color:var(--fg);
              border-color:var(--border-strong)}
  .tab .tname{max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .tab .x{border:0;background:transparent;color:inherit;font-size:16px;line-height:1;
          padding:0 4px;border-radius:4px;cursor:pointer;opacity:.65}
  .tab .x:hover{background:var(--bg-hover);opacity:1}
  .panels{flex:1;min-height:0;display:flex}
  .panels.side{overflow-x:auto}
  .panel{display:flex;flex-direction:column;flex:1;min-width:0;min-height:0;
         background:var(--bg-panel)}
  .panels.vertical .panel{display:none}
  .panels.vertical .panel.active{display:flex}
  .panels.side .panel{flex:1 0 340px;min-width:300px;border-right:1px solid var(--border)}
  .toolbar{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:8px 10px;
           background:var(--bg-header);border-bottom:1px solid var(--border)}
  .crumbs{display:flex;align-items:center;flex:1 1 200px;min-width:0;overflow:hidden;
          white-space:nowrap}
  .crumbs a{color:var(--accent);text-decoration:none;padding:2px 5px;border-radius:5px;
            overflow:hidden;text-overflow:ellipsis}
  .crumbs a:hover{background:var(--bg-hover)}
  .crumbs .sep{color:var(--border-strong)}
  .tools{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
  .status{padding:8px 12px;font-size:12.5px;color:var(--accent);
          background:var(--bg-header);border-bottom:1px solid var(--border);word-break:break-word}
  .status:empty{display:none}
  .content-wrap{position:relative;flex:1;min-height:0;display:flex}
  .content{flex:1;min-width:0;overflow:auto;padding:10px}
  .drop{position:absolute;inset:8px;display:none;align-items:center;justify-content:center;
        border:2px dashed var(--accent);border-radius:12px;background:var(--accent-soft);
        color:var(--accent);font-weight:600;pointer-events:none;font-size:15px;z-index:5}
  .drop.show{display:flex}
  .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(112px,1fr));gap:10px}
  .card{display:flex;flex-direction:column;overflow:hidden;text-decoration:none;
        color:var(--fg);background:var(--bg-surface);border:1px solid var(--border);
        border-radius:10px;transition:border-color .15s,transform .15s,box-shadow .15s}
  .card:hover{border-color:var(--accent);transform:translateY(-1px);
              box-shadow:var(--shadow)}
  .card .thumb{aspect-ratio:1/1;display:flex;align-items:center;justify-content:center;
               background:var(--bg-thumb);font-size:36px;overflow:hidden}
  .card .thumb img{width:100%;height:100%;object-fit:cover;display:block}
  .card .name{padding:6px 8px;font-size:12.5px;line-height:1.25;word-break:break-word;
              display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;
              overflow:hidden}
  table.list{width:100%;border-collapse:collapse}
  table.list th{position:sticky;top:0;z-index:1;background:var(--bg-header);text-align:left;
                font-size:11.5px;letter-spacing:.05em;text-transform:uppercase;
                color:var(--fg-muted);padding:8px 10px;
                border-bottom:1px solid var(--border);cursor:pointer;user-select:none}
  table.list th:hover,table.list th.sorted{color:var(--accent)}
  table.list td{padding:8px 10px;border-bottom:1px solid var(--border);
                vertical-align:middle}
  table.list tr:hover td{background:var(--bg-row-hover)}
  .fname{display:flex;align-items:center;gap:8px;color:var(--fg);text-decoration:none;
         word-break:break-word}
  .fname:hover{color:var(--accent)}
  .ico{flex:0 0 auto}
  td.col-size{white-space:nowrap;color:var(--fg-muted);font-variant-numeric:tabular-nums}
  td.col-date{white-space:nowrap;color:var(--fg-muted);font-size:12.5px}
  .empty{display:flex;align-items:center;justify-content:center;min-height:220px;
         height:100%;text-align:center;line-height:1.8;color:var(--fg-muted)}
  @media (max-width:640px){
    .col-size,.col-date{display:none}
    .crumbs{flex-basis:100%}
    .panels.side .panel{flex:0 0 100vw;min-width:100vw;border-right:0}
    .grid{grid-template-columns:repeat(auto-fill,minmax(94px,1fr));gap:8px}
  }
</style>
</head>
<body>
<header>
  <div class="brand">📁 File Server</div>
  <label class="chk"><input type="checkbox" id="split"> Side by side</label>
  <label class="chk">Theme
    <select id="theme">
      <option value="light">Light</option>
      <option value="dark">Dark</option>
      <option value="nord">Nord</option>
      <option value="dracula">Dracula</option>
      <option value="solarized">Solarized Light</option>
    </select>
  </label>
  <button class="btn" id="newTab">＋ New tab</button>
</header>
<div class="tabbar" id="tabbar"></div>
<main class="panels vertical" id="panels"></main>

<script>
(function () {
  'use strict';

  var panelsEl = document.getElementById('panels');
  var tabbarEl = document.getElementById('tabbar');
  var splitBox = document.getElementById('split');

  /* ------------------------------ theme ----------------------------- */
  var themeSel = document.getElementById('theme');
  var THEMES = ['light', 'dark', 'nord', 'dracula', 'solarized'];
  function applyTheme(name) {
    if (THEMES.indexOf(name) === -1) name = 'dark';
    document.documentElement.setAttribute('data-theme', name);
    try { localStorage.setItem('fileserver.theme', name); } catch (e) {}
    themeSel.value = name;
  }
  applyTheme(document.documentElement.getAttribute('data-theme') || 'dark');
  themeSel.onchange = function () { applyTheme(themeSel.value); };

  var tabs = [];
  var activeId = null;
  var uid = 0;
  var statusTimer = null;

  var SORTS = [['name', 'Name'], ['mtime', 'Modified'], ['size', 'Size'], ['type', 'Type']];
  var IMG_EXT = new Set(['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'avif', 'ico']);
  var ICONS = {
    png: '🖼️', jpg: '🖼️', jpeg: '🖼️', gif: '🖼️', webp: '🖼️', bmp: '🖼️', avif: '🖼️', ico: '🖼️',
    mp4: '🎬', mkv: '🎬', mov: '🎬', webm: '🎬', avi: '🎬', m4v: '🎬',
    mp3: '🎵', wav: '🎵', flac: '🎵', ogg: '🎵', m4a: '🎵', opus: '🎵',
    pdf: '📕', zip: '🗜️', gz: '🗜️', tgz: '🗜️', tar: '🗜️', rar: '🗜️', '7z': '🗜️',
    bz2: '🗜️', xz: '🗜️',
    py: '🧩', js: '🧩', ts: '🧩', html: '🧩', htm: '🧩', css: '🧩', json: '🧩', sh: '🧩',
    c: '🧩', h: '🧩', cpp: '🧩', java: '🧩', rs: '🧩', go: '🧩', rb: '🧩', php: '🧩',
    yml: '🧩', yaml: '🧩', toml: '🧩',
    txt: '📄', md: '📄', log: '📄', csv: '📄', tsv: '📄', rtf: '📄',
    doc: '📄', docx: '📄', xls: '📄', xlsx: '📄', ppt: '📄', pptx: '📄',
    exe: '⚙️', bin: '⚙️', iso: '💿', dmg: '💿'
  };

  function extOf(name) {
    var i = name.lastIndexOf('.');
    return i > 0 ? name.slice(i + 1).toLowerCase() : '';
  }
  function encPath(p) {
    return p.split('/').filter(Boolean).map(encodeURIComponent).join('/');
  }
  function fileUrl(p, inline) {
    return '/files/' + encPath(p) + (inline ? '?inline=1' : '');
  }
  function joinPath(dir, name) { return dir ? dir + '/' + name : name; }
  function parentOf(p) { var i = p.lastIndexOf('/'); return i < 0 ? '' : p.slice(0, i); }
  function fmtSize(n) {
    if (!n) return '0 B';
    var u = ['B', 'KB', 'MB', 'GB', 'TB'], i = 0, v = n;
    while (v >= 1024 && i < u.length - 1) { v /= 1024; i++; }
    return (i === 0 ? v : v.toFixed(v < 10 ? 1 : 0)) + ' ' + u[i];
  }
  function fmtDate(t) {
    try { return new Date(t * 1000).toLocaleString(); } catch (e) { return ''; }
  }
  function iconFor(e) {
    return e.is_dir ? '📁' : (ICONS[extOf(e.name)] || '📄');
  }

  /* ------------------------------ tabs ------------------------------ */

  function createTab(path) {
    var id = ++uid;
    var tab = { id: id, path: path || '', view: 'grid',
                sortKey: 'name', sortDir: 1, entries: [] };

    var panel = document.createElement('section');
    panel.className = 'panel';
    panel.dataset.id = id;
    panel.innerHTML =
      '<div class="toolbar">' +
        '<div class="crumbs"></div>' +
        '<div class="tools">' +
          '<button class="btn up" title="Up one level">↑</button>' +
          '<button class="btn upload">⬆ Upload</button>' +
          '<input type="file" multiple hidden>' +
          '<button class="btn mkdir">＋ Folder</button>' +
          '<select class="sort" title="Sort by"></select>' +
          '<button class="btn dir" title="Sort direction">↑</button>' +
          '<button class="btn view" title="Toggle list / thumbnails">☰</button>' +
        '</div>' +
      '</div>' +
      '<div class="status"></div>' +
      '<div class="content-wrap">' +
        '<div class="content"></div>' +
        '<div class="drop">Drop files here to upload</div>' +
      '</div>';

    tab.panel = panel;
    panelsEl.appendChild(panel);

    var fileInput = panel.querySelector('input[type=file]');
    var sortSel = panel.querySelector('.sort');
    SORTS.forEach(function (s) {
      var o = document.createElement('option');
      o.value = s[0]; o.textContent = s[1];
      sortSel.appendChild(o);
    });

    panel.querySelector('.upload').onclick = function () { fileInput.click(); };
    fileInput.onchange = function () {
      if (fileInput.files.length) uploadFiles(tab, fileInput.files);
      fileInput.value = '';
    };
    panel.querySelector('.up').onclick = function () { navigate(tab, parentOf(tab.path)); };
    panel.querySelector('.mkdir').onclick = function () { newFolder(tab); };
    panel.querySelector('.view').onclick = function () {
      tab.view = tab.view === 'grid' ? 'list' : 'grid';
      render(tab);
    };
    sortSel.onchange = function () { tab.sortKey = sortSel.value; render(tab); };
    panel.querySelector('.dir').onclick = function () { tab.sortDir *= -1; render(tab); };

    /* ------------------------ drag & drop ------------------------ */
    var drop = panel.querySelector('.drop');
    var dragTimer = null;

    function overlayShow() {
      if (dragTimer) { clearTimeout(dragTimer); dragTimer = null; }
      drop.classList.add('show');
      dragTimer = setTimeout(function () {
        dragTimer = null;
        drop.classList.remove('show');
      }, 150);
    }
    function overlayHide() {
      if (dragTimer) { clearTimeout(dragTimer); dragTimer = null; }
      drop.classList.remove('show');
    }
    function extractFiles(dt) {
      var files = [];
      if (!dt) return files;
      if (dt.files && dt.files.length) {
        for (var i = 0; i < dt.files.length; i++) files.push(dt.files[i]);
        return files;
      }
      if (dt.items) {
        for (var j = 0; j < dt.items.length; j++) {
          var it = dt.items[j];
          if (it && it.kind === 'file') {
            var f = it.getAsFile();
            if (f) files.push(f);
          }
        }
      }
      return files;
    }

    // Attach to the whole panel so dropping on the toolbar also works.
    // ALWAYS preventDefault on dragover (no types-check — that's the bug).
    panel.addEventListener('dragover', function (e) {
      e.preventDefault();
      if (e.dataTransfer) {
        try { e.dataTransfer.dropEffect = 'copy'; } catch (x) {}
      }
      overlayShow();
    });

    panel.addEventListener('drop', function (e) {
      e.preventDefault();
      e.stopPropagation();
      overlayHide();

      var dt = e.dataTransfer;
      var files = extractFiles(dt);

      if (files.length) {
        uploadFiles(tab, files);
        return;
      }

      /* ---- DIAGNOSTICS ---- */
      var typesList = [];
      if (dt && dt.types) {
        for (var i = 0; i < dt.types.length; i++) typesList.push(dt.types[i]);
      }
      var filesLen = dt && dt.files ? dt.files.length : 0;
      var itemsLen = dt && dt.items ? dt.items.length : 0;

      var entriesInfo = '';
      if (dt && dt.items) {
        var entries = [];
        for (var j = 0; j < dt.items.length; j++) {
          try {
            var ent = dt.items[j].webkitGetAsEntry ? dt.items[j].webkitGetAsEntry() : null;
            if (ent) entries.push((ent.isDirectory ? 'dir:' : 'file:') + ent.name);
          } catch (x) {}
        }
        if (entries.length) entriesInfo = ' entries=[' + entries.join(',') + ']';
      }

      var hint = '';
      if (typesList.indexOf('Files') !== -1 && filesLen === 0 && itemsLen === 0) {
        hint = ' ➜ On Windows: File Explorer is probably running as Administrator ' +
               '(right-click its shortcut → Run as normal user, then drag again). ' +
               'Or your file manager cannot share file data with the browser.';
      } else if (typesList.indexOf('text/uri-list') !== -1 ||
                 typesList.indexOf('text/plain') !== -1 ||
                 typesList.indexOf('text/html') !== -1) {
        hint = ' ➜ That was a link/text drag, not a file. Drag actual files ' +
               'from your file manager.';
      } else if (typesList.length === 0 && filesLen === 0 && itemsLen === 0) {
        hint = ' ➜ The drag contained no data at all (empty drag event).';
      } else if (entriesInfo && entriesInfo.indexOf('dir:') !== -1) {
        hint = ' ➜ Folders are not supported. Drag the individual files inside.';
      }

      var msg = '⚠ No files detected: types=[' + typesList.join(',') + '] ' +
                'files=' + filesLen + ' items=' + itemsLen + entriesInfo + '.' + hint;
      setStatus(tab, msg, true);
    });

    document.addEventListener('dragend', overlayHide);

    tabs.push(tab);
    return tab;
  }

  function renderTabbar() {
    tabbarEl.innerHTML = '';
    tabs.forEach(function (tab) {
      var chip = document.createElement('div');
      chip.className = 'tab' + (tab.id === activeId ? ' active' : '');
      var name = document.createElement('span');
      name.className = 'tname';
      name.textContent = tab.path ? tab.path.split('/').pop() : 'Home';
      name.title = '/' + tab.path;
      var x = document.createElement('button');
      x.className = 'x'; x.textContent = '×'; x.title = 'Close tab';
      x.onclick = function (e) { e.stopPropagation(); closeTab(tab.id); };
      chip.onclick = function () { activate(tab.id); };
      chip.appendChild(name);
      chip.appendChild(x);
      tabbarEl.appendChild(chip);
    });
  }

  function activate(id) {
    activeId = id;
    tabs.forEach(function (tab) {
      tab.panel.classList.toggle('active', tab.id === id);
    });
    renderTabbar();
  }

  function addTab(path) {
    var tab = createTab(path);
    activate(tab.id);
    load(tab);
    return tab;
  }

  function closeTab(id) {
    var i = -1;
    for (var k = 0; k < tabs.length; k++) { if (tabs[k].id === id) { i = k; break; } }
    if (i < 0) return;
    var tab = tabs.splice(i, 1)[0];
    tab.panel.remove();
    if (activeId === id) {
      var next = tabs[Math.min(i, tabs.length - 1)];
      activeId = next ? next.id : null;
      if (next) activate(next.id);
    }
    renderTabbar();
    if (!tabs.length) addTab('');
  }

  /* ------------------------------ data ------------------------------ */

  function setStatus(tab, msg, hold) {
    var el = tab.panel.querySelector('.status');
    el.textContent = msg;
    if (statusTimer) { clearTimeout(statusTimer); statusTimer = null; }
    if (msg && !hold) {
      statusTimer = setTimeout(function () { el.textContent = ''; }, 4000);
    }
  }

  function navigate(tab, path) { tab.path = path; load(tab); }

  function load(tab) {
    setStatus(tab, 'Loading…', true);
    fetch('/api/list?path=' + encodeURIComponent(tab.path))
      .then(function (res) {
        return res.json().catch(function () { return {}; })
          .then(function (data) {
            if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
            return data;
          });
      })
      .then(function (data) {
        tab.path = data.path || '';
        tab.entries = data.entries || [];
        setStatus(tab, '');
      })
      .catch(function (err) {
        tab.entries = [];
        setStatus(tab, '⚠ ' + err.message, true);
      })
      .then(function () {
        render(tab);
        renderTabbar();
      });
  }

  function uploadFiles(tab, fileList) {
    var files = Array.prototype.slice.call(fileList);
    if (!files.length) return;
    var fd = new FormData();
    files.forEach(function (f) { fd.append('file', f, f.name); });

    setStatus(tab, 'Uploading ' + files.length + ' file(s)…', true);
    fetch('/api/upload?path=' + encodeURIComponent(tab.path), { method: 'POST', body: fd })
      .then(function (res) {
        return res.json().catch(function () { return {}; })
          .then(function (data) {
            if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
            return data;
          });
      })
      .then(function (data) {
        load(tab);
        setStatus(tab, 'Uploaded ' + data.saved.length + ' file(s) ✔');
      })
      .catch(function (err) {
        setStatus(tab, '⚠ Upload failed: ' + err.message, true);
      });
  }

  function newFolder(tab) {
    var name = window.prompt('New folder name');
    if (!name) return;
    fetch('/api/mkdir?path=' + encodeURIComponent(tab.path), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name })
    })
      .then(function (res) {
        return res.json().catch(function () { return {}; })
          .then(function (data) {
            if (!res.ok) throw new Error(data.error || ('HTTP ' + res.status));
            return data;
          });
      })
      .then(function () { load(tab); })
      .catch(function (err) { setStatus(tab, '⚠ ' + err.message, true); });
  }

  /* ------------------------------ render ---------------------------- */

  function render(tab) {
    var panel = tab.panel;

    var crumbs = panel.querySelector('.crumbs');
    crumbs.innerHTML = '';
    var parts = tab.path ? tab.path.split('/') : [];
    var trail = [{ name: '🏠 Home', path: '' }];
    parts.forEach(function (p, i) {
      trail.push({ name: p, path: parts.slice(0, i + 1).join('/') });
    });
    trail.forEach(function (item, i) {
      if (i) {
        var sep = document.createElement('span');
        sep.className = 'sep';
        sep.textContent = '/';
        crumbs.appendChild(sep);
      }
      var a = document.createElement('a');
      a.href = '#';
      a.textContent = item.name;
      a.onclick = function (e) { e.preventDefault(); navigate(tab, item.path); };
      crumbs.appendChild(a);
    });

    panel.querySelector('.up').disabled = !tab.path;
    panel.querySelector('.sort').value = tab.sortKey;
    panel.querySelector('.dir').textContent = tab.sortDir === 1 ? '↑' : '↓';
    panel.querySelector('.view').textContent = tab.view === 'grid' ? '☰' : '▦';

    renderEntries(tab);
  }

  function sortedEntries(tab) {
    var k = tab.sortKey, d = tab.sortDir;
    var copy = tab.entries.slice();
    copy.sort(function (a, b) {
      if (a.is_dir !== b.is_dir) return a.is_dir ? -1 : 1;
      var va, vb;
      if (k === 'name') { va = a.name.toLowerCase(); vb = b.name.toLowerCase(); }
      else if (k === 'size') { va = a.is_dir ? -1 : a.size; vb = b.is_dir ? -1 : b.size; }
      else if (k === 'mtime') { va = a.mtime; vb = b.mtime; }
      else { va = extOf(a.name); vb = extOf(b.name); }

      var r;
      if (typeof va === 'string') {
        r = va.localeCompare(vb, undefined, { numeric: true });
      } else {
        r = va - vb;
      }
      if (r === 0 && k !== 'name') {
        r = a.name.localeCompare(b.name, undefined, { numeric: true });
      }
      return r * d;
    });
    return copy;
  }

  function renderEntries(tab) {
    var content = tab.panel.querySelector('.content');
    content.innerHTML = '';
    var entries = sortedEntries(tab);

    if (!entries.length) {
      var empty = document.createElement('div');
      empty.className = 'empty';
      empty.textContent = 'This folder is empty. Drop files here or press Upload.';
      content.appendChild(empty);
      return;
    }

    if (tab.view === 'grid') {
      var grid = document.createElement('div');
      grid.className = 'grid';
      entries.forEach(function (e) { grid.appendChild(gridCard(tab, e)); });
      content.appendChild(grid);
      return;
    }

    var table = document.createElement('table');
    table.className = 'list';
    table.innerHTML =
      '<thead><tr>' +
        '<th data-k="name">Name</th>' +
        '<th data-k="size" class="col-size">Size</th>' +
        '<th data-k="mtime" class="col-date">Modified</th>' +
      '</tr></thead><tbody></tbody>';
    var tbody = table.querySelector('tbody');
    entries.forEach(function (e) { tbody.appendChild(listRow(tab, e)); });

    Array.prototype.forEach.call(table.querySelectorAll('th'), function (th) {
      th.onclick = function () {
        var k = th.dataset.k;
        if (tab.sortKey === k) { tab.sortDir *= -1; }
        else { tab.sortKey = k; tab.sortDir = 1; }
        render(tab);
      };
      if (th.dataset.k === tab.sortKey) th.classList.add('sorted');
    });
    content.appendChild(table);
  }

  function gridCard(tab, e) {
    var childPath = joinPath(tab.path, e.name);
    var card = document.createElement('a');
    card.className = 'card';

    var thumb = document.createElement('div');
    thumb.className = 'thumb';
    if (!e.is_dir && IMG_EXT.has(extOf(e.name))) {
      var img = document.createElement('img');
      img.loading = 'lazy';
      img.alt = e.name;
      img.src = fileUrl(childPath, true);
      thumb.appendChild(img);
    } else {
      thumb.textContent = iconFor(e);
    }

    var name = document.createElement('div');
    name.className = 'name';
    name.textContent = e.name;
    name.title = e.name;

    card.appendChild(thumb);
    card.appendChild(name);
    card.href = e.is_dir ? '#' : fileUrl(childPath, false);
    if (!e.is_dir) card.setAttribute('download', e.name);
    card.onclick = function (ev) {
      if (e.is_dir) { ev.preventDefault(); navigate(tab, childPath); }
    };
    return card;
  }

  function listRow(tab, e) {
    var childPath = joinPath(tab.path, e.name);
    var tr = document.createElement('tr');

    var tdName = document.createElement('td');
    var a = document.createElement('a');
    a.className = 'fname';
    a.href = e.is_dir ? '#' : fileUrl(childPath, false);
    if (!e.is_dir) a.setAttribute('download', e.name);
    a.onclick = function (ev) {
      if (e.is_dir) { ev.preventDefault(); navigate(tab, childPath); }
    };
    var ico = document.createElement('span');
    ico.className = 'ico';
    ico.textContent = iconFor(e);
    a.appendChild(ico);
    a.appendChild(document.createTextNode(e.name));
    tdName.appendChild(a);

    var tdSize = document.createElement('td');
    tdSize.className = 'col-size';
    tdSize.textContent = e.is_dir ? '—' : fmtSize(e.size);

    var tdDate = document.createElement('td');
    tdDate.className = 'col-date';
    tdDate.textContent = fmtDate(e.mtime);

    tr.appendChild(tdName);
    tr.appendChild(tdSize);
    tr.appendChild(tdDate);
    return tr;
  }

  /* ------------------------------ wiring ---------------------------- */

  document.getElementById('newTab').onclick = function () {
    var cur = null;
    for (var i = 0; i < tabs.length; i++) { if (tabs[i].id === activeId) cur = tabs[i]; }
    addTab(cur ? cur.path : '');
  };

  splitBox.onchange = function () {
    panelsEl.classList.toggle('side', splitBox.checked);
    panelsEl.classList.toggle('vertical', !splitBox.checked);
  };

  window.addEventListener('dragover', function (e) { e.preventDefault(); }, { passive: false });
  window.addEventListener('drop', function (e) { e.preventDefault(); }, { passive: false });

  addTab('');
})();
</script>
</body>
</html>
"""

# ============================================================================
#  BACKEND
# ============================================================================

INLINE_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".avif", ".ico"}


def parse_multipart(body, boundary):
    """Minimal multipart/form-data parser -> [(filename, bytes), ...]"""
    delim = b"--" + boundary
    out = []
    for part in body.split(delim)[1:]:
        if part.startswith(b"--"):
            break
        if part.startswith(b"\r\n"):
            part = part[2:]
        if b"\r\n\r\n" not in part:
            continue
        head, content = part.split(b"\r\n\r\n", 1)
        if content.endswith(b"\r\n"):
            content = content[:-2]
        headers = head.decode("utf-8", "replace")
        match = re.search(r'filename="((?:[^"\\]|\\.)*)"', headers)
        if not match:
            continue
        name = re.sub(r"\\(.)", r"\1", match.group(1))
        if name:
            out.append((name, content))
    return out


def clean_name(name):
    """Strip directories / control chars, keep the bare filename."""
    name = str(name or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r'[\x00-\x1f<>:"|?*]', "_", name).strip()
    if name in ("", ".", ".."):
        return ""
    if len(name) > 200:
        stem, ext = os.path.splitext(name)
        name = stem[: 200 - len(ext)] + ext
    return name


def unique_path(directory, name):
    target = os.path.join(directory, name)
    if not os.path.exists(target):
        return target
    stem, ext = os.path.splitext(name)
    for i in range(1, 10001):
        candidate = os.path.join(directory, "%s (%d)%s" % (stem, i, ext))
        if not os.path.exists(candidate):
            return candidate
    raise RuntimeError("Too many name collisions")


class Handler(BaseHTTPRequestHandler):
    server_version = "FileServer/1.0"
    protocol_version = "HTTP/1.1"

    root = "."
    username = "admin"
    password = ""
    max_upload_bytes = 200 * 1024 * 1024

    def _auth_ok(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            raw = base64.b64decode(header[6:].strip()).decode("utf-8")
        except Exception:
            return False
        user, _, pw = raw.partition(":")
        return hmac.compare_digest(user, self.username) and \
            hmac.compare_digest(pw, self.password)

    def _require_auth(self):
        if self._auth_ok():
            return True
        self.close_connection = True
        body = b"Authentication required\n"
        self.send_response(HTTPStatus.UNAUTHORIZED)
        self.send_header("WWW-Authenticate",
                         'Basic realm="FileServer", charset="UTF-8"')
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        return False

    def _safe_path(self, rel):
        rel = (rel or "").replace("\\", "/").strip("/")
        full = os.path.realpath(os.path.join(self.root, rel))
        if full != self.root and not full.startswith(self.root + os.sep):
            raise PermissionError("Path escapes the served root")
        return full, rel

    def _send_json(self, obj, status=HTTPStatus.OK):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if not self._require_auth():
            return
        try:
            url = urllib.parse.urlsplit(self.path)
            raw = urllib.parse.unquote(url.path)
            qs = urllib.parse.parse_qs(url.query)

            if raw in ("/", "/index.html"):
                self._send_html()
            elif raw == "/api/list":
                self._handle_list(qs)
            elif raw.startswith("/files/"):
                self._handle_download(raw[len("/files/"):],
                                      inline=qs.get("inline", ["0"])[0] == "1")
            else:
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except PermissionError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)},
                            HTTPStatus.INTERNAL_SERVER_ERROR)

    def _send_html(self):
        body = INDEX_HTML.encode("utf-8")
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _handle_list(self, qs):
        full, rel = self._safe_path(qs.get("path", [""])[0])
        if not os.path.isdir(full):
            self._send_json({"error": "Not a directory"}, HTTPStatus.NOT_FOUND)
            return
        entries = []
        with os.scandir(full) as it:
            for entry in it:
                try:
                    st = entry.stat()
                except OSError:
                    continue
                is_dir = entry.is_dir()
                entries.append({
                    "name": entry.name,
                    "is_dir": is_dir,
                    "size": 0 if is_dir else st.st_size,
                    "mtime": st.st_mtime,
                })
        self._send_json({"path": rel, "entries": entries})

    def _handle_download(self, rel, inline=False):
        full, _ = self._safe_path(rel)
        if not os.path.isfile(full):
            self._send_json({"error": "File not found"}, HTTPStatus.NOT_FOUND)
            return

        size = os.path.getsize(full)
        ext = os.path.splitext(full)[1].lower()
        disposition = "inline" if (inline and ext in INLINE_TYPES) else "attachment"

        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        start, end, status = 0, size - 1, HTTPStatus.OK

        rng = self.headers.get("Range")
        if rng:
            m = re.match(r"bytes=(\d*)-(\d*)\s*$", rng)
            if m:
                first, last = m.groups()
                if first:
                    start = int(first)
                    if last:
                        end = min(int(last), size - 1)
                elif last:
                    start = max(0, size - int(last))
                if size and start >= size:
                    self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                    self.send_header("Content-Range", "bytes */%d" % size)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                status = HTTPStatus.PARTIAL_CONTENT

        length = max(0, end - start + 1) if size else 0
        filename = os.path.basename(full)
        ascii_name = filename.encode("ascii", "replace").decode("ascii").replace('"', "_")

        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Disposition",
                         "%s; filename=\"%s\"; filename*=UTF-8''%s"
                         % (disposition, ascii_name,
                            urllib.parse.quote(filename, safe="")))
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self.end_headers()

        if not length:
            return
        with open(full, "rb") as fh:
            fh.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fh.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_POST(self):
        if not self._require_auth():
            return
        try:
            url = urllib.parse.urlsplit(self.path)
            raw = urllib.parse.unquote(url.path)
            qs = urllib.parse.parse_qs(url.query)

            if raw == "/api/upload":
                self._handle_upload(qs)
            elif raw == "/api/mkdir":
                self._handle_mkdir(qs)
            else:
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
        except PermissionError as exc:
            self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._send_json({"error": "%s: %s" % (type(exc).__name__, exc)},
                            HTTPStatus.INTERNAL_SERVER_ERROR)

    def _handle_upload(self, qs):
        dest, _ = self._safe_path(qs.get("path", [""])[0])
        if not os.path.isdir(dest):
            self._send_json({"error": "Destination is not a directory"},
                            HTTPStatus.NOT_FOUND)
            return

        ctype = self.headers.get("Content-Type", "")
        match = re.search(r'boundary=(?:"([^"]+)"|([^;]+))', ctype)
        if "multipart/form-data" not in ctype or not match:
            self._send_json({"error": "Expected multipart/form-data"},
                            HTTPStatus.BAD_REQUEST)
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length <= 0:
            self._send_json({"error": "Empty request body"}, HTTPStatus.BAD_REQUEST)
            return
        if length > self.max_upload_bytes:
            self.close_connection = True
            self._send_json(
                {"error": "Upload too large (max %d MiB)"
                          % (self.max_upload_bytes // (1024 * 1024))},
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return

        body = self.rfile.read(length)
        boundary = (match.group(1) or match.group(2)).strip().encode("utf-8")
        files = parse_multipart(body, boundary)
        if not files:
            self._send_json({"error": "No file parts found in the request"},
                            HTTPStatus.BAD_REQUEST)
            return

        saved = []
        for original, data in files:
            name = clean_name(original)
            if not name:
                continue
            target = unique_path(dest, name)
            with open(target, "wb") as fh:
                fh.write(data)
            saved.append(os.path.basename(target))

        if not saved:
            self._send_json({"error": "No valid filenames in the request"},
                            HTTPStatus.BAD_REQUEST)
            return
        self._send_json({"saved": saved})

    def _handle_mkdir(self, qs):
        parent, _ = self._safe_path(qs.get("path", [""])[0])
        if not os.path.isdir(parent):
            self._send_json({"error": "Not a directory"}, HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, TypeError):
            payload = {}

        name = clean_name(payload.get("name", "") if isinstance(payload, dict) else "")
        if not name:
            self._send_json({"error": "Invalid folder name"}, HTTPStatus.BAD_REQUEST)
            return

        target = os.path.join(parent, name)
        if os.path.exists(target):
            self._send_json({"error": "Already exists"}, HTTPStatus.CONFLICT)
            return
        os.mkdir(target)
        self._send_json({"ok": True, "name": name})


# ============================================================================
#  MAIN
# ============================================================================

def local_urls(host, port):
    urls = []
    if host in ("0.0.0.0", "::", ""):
        urls.append("http://127.0.0.1:%d/" % port)
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.connect(("8.8.8.8", 80))
            ip = sock.getsockname()[0]
            sock.close()
            if ip and not ip.startswith("127."):
                urls.append("http://%s:%d/" % (ip, port))
        except OSError:
            pass
    else:
        urls.append("http://%s:%d/" % (host, port))
    return urls


def main():
    parser = argparse.ArgumentParser(
        description="Simple authenticated file server (browse / upload / download).")
    parser.add_argument("-d", "--directory", default=".",
                        help="root directory to serve (default: current directory)")
    parser.add_argument("-p", "--port", type=int, default=8000)
    parser.add_argument("--host", default="0.0.0.0",
                        help="interface to bind (default: all; use 127.0.0.1 to stay local)")
    parser.add_argument("-u", "--user", default="admin", help="basic-auth username")
    parser.add_argument("--password", default=os.environ.get("FILESERVER_PASSWORD", ""),
                        help="basic-auth password (or set FILESERVER_PASSWORD; "
                             "if empty a random one is generated)")
    parser.add_argument("--max-upload-mb", type=int, default=200,
                        help="max size of one upload request in MiB (default 200)")
    args = parser.parse_args()

    root = os.path.realpath(os.path.expanduser(args.directory))
    if not os.path.isdir(root):
        sys.exit("Not a directory: %s" % root)

    password = args.password or secrets.token_urlsafe(9)

    Handler.root = root
    Handler.username = args.user
    Handler.password = password
    Handler.max_upload_bytes = max(1, args.max_upload_mb) * 1024 * 1024

    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    httpd.daemon_threads = True

    print("Serving  : %s" % root)
    print("Login    : %s / %s" % (args.user, password))
    for url in local_urls(args.host, args.port):
        print("Open     : %s" % url)
    print("Stop     : Ctrl+C\n")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping…")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()