"""
web_assistant.py — Local AI Coding Assistant Web UI
3-panel layout: file tree | Monaco code editor | chat + memory

OpenClaw creates/writes files  ->  Ollama generates code  ->  Mem0 remembers style

Run: bash run_web.sh
Then open: http://127.0.0.1:8765
"""

import json
import sys
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent))

from config import DEFAULT_USER_ID, OLLAMA_CHAT_MODEL
from main import WORKSPACE_DIR, handle_request, list_workspace, read_workspace_file

PORT = 8765
RUNS_DIR = Path(__file__).parent.parent / "web_runs"

# ── HTML ──────────────────────────────────────────────────────────────────────

HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Local AI Coding Assistant</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;background:#0d1117;color:#e2e8f0;height:100vh;overflow:hidden;display:flex;flex-direction:column}

/* ── Header ── */
header{background:#161b22;border-bottom:1px solid #30363d;padding:10px 18px;display:flex;align-items:center;gap:10px;flex-shrink:0}
header h1{font-size:15px;font-weight:600;color:#f0f6fc}
.badge{font-size:11px;background:#0d4429;color:#3fb950;padding:2px 8px;border-radius:12px}
.status-dots{margin-left:auto;display:flex;gap:10px}
.dot{font-size:11px;color:#8b949e;display:flex;align-items:center;gap:5px}
.dot span{width:7px;height:7px;border-radius:50%;background:#3fb950;display:inline-block}
.dot span.off{background:#f85149}
.reset-btn{margin-left:10px;background:#2d1515;color:#f85149;border:1px solid #5a1f1f;border-radius:6px;padding:5px 12px;font-size:12px;font-weight:500;cursor:pointer;transition:all .15s}
.reset-btn:hover{background:#3d1c1c;border-color:#f85149}

/* ── App layout: 3 columns ── */
.app{display:grid;grid-template-columns:210px 1fr 360px;flex:1;overflow:hidden}

/* ── File tree ── */
.filetree{background:#161b22;border-right:1px solid #30363d;display:flex;flex-direction:column;overflow:hidden}
.filetree-header{padding:10px 12px;font-size:11px;font-weight:600;color:#8b949e;text-transform:uppercase;letter-spacing:.06em;border-bottom:1px solid #30363d;display:flex;align-items:center;justify-content:space-between}
.filetree-actions{display:flex;gap:4px}
.icon-btn{background:none;border:1px solid #30363d;color:#8b949e;border-radius:4px;padding:2px 7px;font-size:12px;cursor:pointer;transition:all .15s}
.icon-btn:hover{background:#21262d;color:#f0f6fc;border-color:#8b949e}
.filetree-body{flex:1;overflow-y:auto;padding:6px 0}
.tree-item{padding:4px 12px;font-size:13px;cursor:pointer;display:flex;align-items:center;gap:6px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;border-radius:4px;margin:1px 4px;color:#c9d1d9;transition:background .1s}
.tree-item:hover{background:#21262d}
.tree-item.active{background:#1f3a5f;color:#79c0ff}
.tree-item.folder{color:#8b949e;font-weight:500}
.tree-children{padding-left:14px}
.tree-icon{font-size:12px;flex-shrink:0}

/* ── Editor panel ── */
.editor-panel{display:flex;flex-direction:column;overflow:hidden;background:#0d1117}
.editor-tab{background:#161b22;border-bottom:1px solid #30363d;padding:8px 14px;font-size:13px;color:#8b949e;display:flex;align-items:center;gap:8px;min-height:36px}
.editor-tab .filename{color:#f0f6fc;font-weight:500}
.editor-tab .hint{font-size:11px;color:#484f58;margin-left:auto}
#editor{flex:1;overflow:hidden}
.no-file{flex:1;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:10px;color:#484f58}
.no-file .icon{font-size:36px}
.no-file p{font-size:13px}

/* ── Right panel ── */
.right-panel{border-left:1px solid #30363d;display:flex;flex-direction:column;overflow:hidden}

/* ── Chat ── */
.chat-panel{display:flex;flex-direction:column;flex:1;overflow:hidden;border-bottom:1px solid #30363d;min-height:0}
.chat-header{padding:8px 14px;font-size:11px;font-weight:600;color:#8b949e;text-transform:uppercase;letter-spacing:.06em;border-bottom:1px solid #30363d;flex-shrink:0}
.chat-history{flex:1;overflow-y:auto;padding:10px}
.turn{margin-bottom:14px}
.user-msg{background:#1c2128;border-left:3px solid #388bfd;padding:8px 10px;border-radius:0 6px 6px 0;font-size:13px;color:#79c0ff;margin-bottom:7px}
.ai-msg{background:#161b22;border:1px solid #30363d;border-radius:6px;padding:10px 12px;font-size:13px;line-height:1.65;color:#c9d1d9;white-space:pre-wrap;word-break:break-word}
.ai-msg code{background:#21262d;padding:1px 5px;border-radius:4px;font-family:'JetBrains Mono','Fira Code',monospace;font-size:12px}
.ai-msg pre{background:#21262d;border:1px solid #30363d;border-radius:6px;padding:10px;overflow-x:auto;margin:6px 0;font-size:12px}
.openclaw-badge{display:flex;align-items:center;gap:6px;font-size:11px;color:#3fb950;background:#0d2618;border:1px solid #1a4a2e;padding:4px 8px;border-radius:4px;margin-bottom:6px;font-family:monospace}
.meta{font-size:11px;color:#484f58;margin-top:5px}
.tag{display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;margin-right:3px}
.tag-stored{background:#0d2618;color:#3fb950}
.tag-skipped{background:#21262d;color:#8b949e}
.loading{display:flex;align-items:center;gap:8px;color:#484f58;font-size:12px;padding:8px 0}
.spinner{width:14px;height:14px;border:2px solid #21262d;border-top-color:#388bfd;border-radius:50%;animation:spin .7s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}
.chat-input{padding:10px;border-top:1px solid #30363d;flex-shrink:0}
.chat-input textarea{width:100%;background:#21262d;border:1px solid #30363d;border-radius:6px;color:#e2e8f0;font-size:13px;font-family:inherit;padding:8px 10px;resize:none;outline:none;transition:border-color .15s}
.chat-input textarea:focus{border-color:#388bfd}
.chat-input .row{display:flex;gap:6px;margin-top:6px;align-items:center}
.chat-input input{background:#21262d;border:1px solid #30363d;border-radius:6px;color:#c9d1d9;font-size:11px;padding:4px 8px;width:110px;outline:none}
.send-btn{margin-left:auto;background:#1f6feb;color:white;border:none;border-radius:6px;padding:6px 16px;font-size:13px;font-weight:500;cursor:pointer;transition:opacity .15s}
.send-btn:hover{opacity:.85}
.send-btn:disabled{opacity:.4;cursor:not-allowed}

/* ── Memory panel ── */
.memory-panel{padding:10px 12px;overflow-y:auto;flex-shrink:0;max-height:220px;background:#0d1117}
.memory-header{font-size:11px;font-weight:600;color:#8b949e;text-transform:uppercase;letter-spacing:.06em;margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #21262d}
.mem-item{background:#161b22;border:1px solid #21262d;border-radius:6px;padding:7px 9px;margin-bottom:5px;font-size:12px;color:#8b949e;line-height:1.5}
.mem-num{color:#388bfd;font-weight:600;font-size:10px}
.no-mem{color:#484f58;font-size:12px;font-style:italic}
</style>
</head>
<body>

<header>
  <span style="font-size:18px"></span>
  <h1>Local AI Coding Assistant <span class="badge">100% local</span></h1>
  <div class="status-dots">
    <div class="dot"><span id="dotOllama" class="off"></span>Ollama</div>
    <div class="dot"><span id="dotQdrant" class="off"></span>Qdrant</div>
    <div class="dot"><span id="dotMem" class="off"></span>Memory</div>
  </div>
  <button class="reset-btn" onclick="resetEverything()" title="Delete all workspace files, folders, and memories"> Reset</button>
</header>

<div class="app">

  <!-- File Tree -->
  <div class="filetree">
    <div class="filetree-header">
      Workspace
      <div class="filetree-actions">
        <button class="icon-btn" title="New file" onclick="quickCreate('file')">+ file</button>
        <button class="icon-btn" title="New folder" onclick="quickCreate('folder')">+ folder</button>
      </div>
    </div>
    <div class="filetree-body" id="fileTree">
      <div style="padding:12px;font-size:12px;color:#484f58">Ask the assistant to create files...</div>
    </div>
  </div>

  <!-- Editor -->
  <div class="editor-panel">
    <div class="editor-tab">
      <span id="editorFilename" class="filename">No file open</span>
      <span class="hint">← ask the assistant to create or open a file</span>
    </div>
    <div id="editorMount" style="flex:1;overflow:hidden"></div>
  </div>

  <!-- Right panel: chat + memory -->
  <div class="right-panel">

    <div class="chat-panel">
      <div class="chat-header"> Chat</div>
      <div class="chat-history" id="chatHistory">
        <div style="padding:16px;text-align:center;color:#484f58;font-size:12px;line-height:1.8">
          Try:<br>
          <em>"create a folder called my_project"</em><br>
          <em>"create utils.py inside my_project"</em><br>
          <em>"I always use type hints and pytest"</em><br>
          <em>"write a retry decorator"</em>
        </div>
      </div>
      <div class="chat-input">
        <textarea id="msgInput" rows="2" placeholder="Create files, write code, share preferences..."></textarea>
        <div class="row">
          <input id="userId" value="PLACEHOLDER_USER" placeholder="user id">
          <button class="send-btn" id="sendBtn" onclick="send()">Send ↵</button>
        </div>
      </div>
    </div>

    <div class="memory-panel">
      <div class="memory-header" style="display:flex;align-items:center;justify-content:space-between">
        <span> Long-Term Memory</span>
        <button class="icon-btn" style="font-size:11px;padding:1px 7px" title="Refresh memories" onclick="refreshMemories()">⟳</button>
      </div>
      <div id="memoryList"><p class="no-mem">Memories appear here as you chat.</p></div>
    </div>

  </div>
</div>

<!-- Monaco Editor via CDN -->
<script src="https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.44.0/min/vs/loader.min.js"></script>
<script>
let editor = null;
let currentFile = '';

// ── Monaco init ──────────────────────────────────────────────────────────────
require.config({ paths: { vs: 'https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.44.0/min/vs' }});
require(['vs/editor/editor.main'], () => {
  editor = monaco.editor.create(document.getElementById('editorMount'), {
    value: '',
    language: 'python',
    theme: 'vs-dark',
    fontSize: 13,
    fontFamily: "'JetBrains Mono', 'Fira Code', monospace",
    minimap: { enabled: false },
    scrollBeyondLastLine: false,
    automaticLayout: true,
    padding: { top: 12 },
    lineNumbers: 'on',
    renderLineHighlight: 'line',
  });
});

function setEditorContent(content, lang='python') {
  if (!editor) return;
  const model = editor.getModel();
  monaco.editor.setModelLanguage(model, lang);
  editor.setValue(content || '');
}

function getEditorContent() {
  return editor ? editor.getValue() : '';
}

function guessLang(filename) {
  const ext = filename.split('.').pop().toLowerCase();
  const map = { py:'python', js:'javascript', ts:'typescript', json:'json',
                md:'markdown', sh:'shell', html:'html', css:'css', txt:'plaintext' };
  return map[ext] || 'plaintext';
}

// ── File tree ────────────────────────────────────────────────────────────────
async function loadFileTree() {
  try {
    const r = await fetch('/files');
    const data = await r.json();
    renderTree(data.files || [], document.getElementById('fileTree'));
  } catch(e) {}
}

function renderTree(items, container) {
  container.innerHTML = '';
  if (!items.length) {
    container.innerHTML = '<div style="padding:10px 12px;font-size:12px;color:#484f58">Workspace empty</div>';
    return;
  }
  items.forEach(item => container.appendChild(makeTreeNode(item)));
}

function makeTreeNode(item) {
  const div = document.createElement('div');
  if (item.type === 'folder') {
    const label = document.createElement('div');
    label.className = 'tree-item folder';
    label.innerHTML = `<span class="tree-icon"> </span>${item.name}`;
    label.onclick = () => children.style.display = children.style.display === 'none' ? 'block' : 'none';
    div.appendChild(label);
    if (item.children && item.children.length) {
      const children = document.createElement('div');
      children.className = 'tree-children';
      item.children.forEach(c => children.appendChild(makeTreeNode(c)));
      div.appendChild(children);
    }
  } else {
    const label = document.createElement('div');
    label.className = 'tree-item' + (item.path === currentFile ? ' active' : '');
    label.innerHTML = `<span class="tree-icon"> </span>${item.name}`;
    label.dataset.path = item.path;
    label.onclick = () => openFile(item.path);
    div.appendChild(label);
  }
  return div;
}

async function openFile(path) {
  try {
    const r = await fetch('/file?path=' + encodeURIComponent(path));
    const data = await r.json();
    if (data.content !== undefined) {
      currentFile = path;
      setEditorContent(data.content, guessLang(path));
      document.getElementById('editorFilename').textContent = path;
      document.querySelector('.hint') && (document.querySelector('.hint').textContent = '');
      loadFileTree(); // refresh active state
    }
  } catch(e) {}
}

// ── Send message ─────────────────────────────────────────────────────────────
document.getElementById('msgInput').addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(); }
});

async function send() {
  const msg = document.getElementById('msgInput').value.trim();
  if (!msg) return;

  const userId = document.getElementById('userId').value.trim() || 'developer';
  const btn = document.getElementById('sendBtn');
  const history = document.getElementById('chatHistory');

  // Clear hint
  const hint = history.querySelector('div[style]');
  if (hint) hint.remove();

  // Show user message + spinner
  const turnDiv = document.createElement('div');
  turnDiv.className = 'turn';
  turnDiv.innerHTML = `<div class="user-msg">${escHtml(msg)}</div>
    <div class="loading" id="spinner"><div class="spinner"></div>Thinking...</div>`;
  history.appendChild(turnDiv);
  history.scrollTop = history.scrollHeight;

  document.getElementById('msgInput').value = '';
  btn.disabled = true;

  try {
    const res = await fetch('/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        message: msg,
        user_id: userId,
        model: 'PLACEHOLDER_MODEL',
        current_file: currentFile,
        current_content: getEditorContent(),
      }),
    });

    const data = await res.json();
    document.getElementById('spinner').remove();

    // OpenClaw action badge
    let badgeHtml = '';
    if (data.openclaw_action) {
      badgeHtml = `<div class="openclaw-badge">⚙ OpenClaw: ${escHtml(data.openclaw_action)}</div>`;
    }

    // Memory tag
    const memTag = data.stored
      ? '<span class="tag tag-stored">memory saved</span>'
      : '';
    const retrieved = data.memories_retrieved ? data.memories_retrieved.length : 0;

    turnDiv.innerHTML += `
      ${badgeHtml}
      <div class="ai-msg">${renderMarkdown(data.response || '')}</div>
      <div class="meta">${memTag} ${retrieved > 0 ? retrieved + ' memories retrieved · ' : ''}${data.duration}s</div>
    `;
    history.scrollTop = history.scrollHeight;

    // If OpenClaw opened/created/modified a file — update editor
    if (data.file_path) {
      currentFile = data.file_path;
      setEditorContent(data.file_content || '', guessLang(data.file_path));
      document.getElementById('editorFilename').textContent = data.file_path;
    }

    // Refresh file tree if needed
    if (data.refresh_tree) loadFileTree();

    // Update memory panel
    updateMemories(data.all_memories || []);

    // Status dots
    document.getElementById('dotOllama').classList.remove('off');
    document.getElementById('dotMem').classList.remove('off');

  } catch(err) {
    document.getElementById('spinner').textContent = '⚠ Error: ' + err.message;
  }

  btn.disabled = false;
}

// ── Quick create (buttons in file tree header) ────────────────────────────────
function quickCreate(type) {
  const name = prompt(type === 'file' ? 'File name (e.g. utils.py):' : 'Folder name:');
  if (!name) return;
  document.getElementById('msgInput').value = type === 'file'
    ? `create a file called ${name}`
    : `create a folder called ${name}`;
  send();
}

// ── Memory panel ─────────────────────────────────────────────────────────────
async function refreshMemories() {
  const userId = document.getElementById('userId').value.trim() || 'developer';
  try {
    const r = await fetch('/memories?user_id=' + encodeURIComponent(userId));
    const d = await r.json();
    updateMemories(d.memories || []);
  } catch(e) {}
}

function updateMemories(mems) {
  const el = document.getElementById('memoryList');
  if (!mems || !mems.length) {
    el.innerHTML = '<p class="no-mem">No memories stored yet.</p>';
    document.getElementById('dotMem').classList.add('off');
    return;
  }
  document.getElementById('dotMem').classList.remove('off');
  el.innerHTML = mems.map((m, i) => {
    const text = m.memory || m.text || JSON.stringify(m);
    return `<div class="mem-item"><span class="mem-num">#${i+1} </span>${escHtml(text)}</div>`;
  }).join('');
}

// ── Tiny markdown renderer ────────────────────────────────────────────────────
function renderMarkdown(text) {
  return text
    .replace(/```(\\w*)\\n([\\s\\S]*?)```/g, '<pre><code>$2</code></pre>')
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\\*\\*(.+?)\\*\\*/g, '<strong>$1</strong>');
}

function escHtml(s) {
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

// ── Reset Everything ─────────────────────────────────────────────────────────
async function resetEverything() {
  if (!confirm('Reset everything?\\n\\nThis will:\\n• Delete all workspace files and folders\\n• Clear all stored memories\\n• Reset the editor and chat\\n\\nThis cannot be undone.')) return;

  const userId = document.getElementById('userId').value.trim() || 'developer';

  try {
    const res = await fetch('/reset', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ user_id: userId }),
    });
    const data = await res.json();
    if (!data.ok) { alert('Reset failed: ' + (data.error || 'unknown error')); return; }

    // Clear chat
    document.getElementById('chatHistory').innerHTML = `
      <div style="padding:16px;text-align:center;color:#484f58;font-size:12px;line-height:1.8">
        Reset complete — workspace and memories cleared.<br><br>
        Try:<br>
        <em>"create a folder called my_project"</em><br>
        <em>"create utils.py inside my_project"</em><br>
        <em>"I always use type hints and pytest"</em><br>
        <em>"write a retry decorator"</em>
      </div>`;

    // Clear editor
    currentFile = '';
    setEditorContent('');
    document.getElementById('editorFilename').textContent = 'No file open';
    const hint = document.querySelector('.hint');
    if (hint) hint.textContent = '← ask the assistant to create or open a file';

    // Clear memory panel
    updateMemories([]);
    document.getElementById('dotMem').classList.add('off');

    // Refresh file tree
    loadFileTree();

  } catch(err) {
    alert('Reset error: ' + err.message);
  }
}

// ── Init ──────────────────────────────────────────────────────────────────────
loadFileTree();

// Load existing memories
fetch('/memories?user_id=' + document.getElementById('userId').value)
  .then(r => r.json()).then(d => updateMemories(d.memories || [])).catch(()=>{});

// Status: check Qdrant
fetch('/health').then(r => r.json()).then(d => {
  if (d.qdrant) document.getElementById('dotQdrant').classList.remove('off');
  if (d.ollama) document.getElementById('dotOllama').classList.remove('off');
}).catch(()=>{});
</script>
</body>
</html>
"""

# ── HTTP handler ──────────────────────────────────────────────────────────────

class Handler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args): pass  # suppress access logs

    def do_GET(self):
        parsed = urlparse(self.path)
        path   = parsed.path
        params = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            html = HTML.replace("PLACEHOLDER_USER", DEFAULT_USER_ID) \
                       .replace("PLACEHOLDER_MODEL", OLLAMA_CHAT_MODEL)
            self._send(200, html.encode(), "text/html")

        elif path == "/files":
            try:
                tree = list_workspace(WORKSPACE_DIR)
                self._json({"files": tree})
            except Exception as e:
                self._json({"files": [], "error": str(e)})

        elif path == "/file":
            rel = params.get("path", [""])[0]
            try:
                content = read_workspace_file(rel, WORKSPACE_DIR)
                self._json({"content": content, "path": rel})
            except Exception as e:
                self._json({"error": str(e)}, 404)

        elif path == "/memories":
            user_id = params.get("user_id", [DEFAULT_USER_ID])[0]
            try:
                from memory_manager import SmartMemoryManager
                mm = SmartMemoryManager()
                mems = mm.get_all(user_id=user_id)
                self._json({"memories": mems})
            except Exception as e:
                self._json({"memories": [], "error": str(e)})

        elif path == "/health":
            status = {"ollama": False, "qdrant": False}
            try:
                import ollama as _ol
                _ol.list(); status["ollama"] = True
            except: pass
            try:
                from qdrant_client import QdrantClient
                QdrantClient(host="localhost", port=6333).get_collections()
                status["qdrant"] = True
            except: pass
            self._json(status)

        else:
            self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        if self.path not in ("/chat", "/reset"):
            self._send(404, b"Not found", "text/plain"); return

        length  = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length))

        # ── Reset endpoint ────────────────────────────────────────────────────
        if self.path == "/reset":
            import shutil
            user_id = payload.get("user_id", DEFAULT_USER_ID)
            errors = []

            # 1. Delete all workspace files/folders (but keep the workspace dir itself)
            try:
                if WORKSPACE_DIR.exists():
                    for item in WORKSPACE_DIR.iterdir():
                        try:
                            if item.is_dir():
                                shutil.rmtree(item)
                            else:
                                item.unlink()
                        except Exception as e:
                            errors.append(f"file: {e}")
            except Exception as e:
                errors.append(f"workspace: {e}")

            # 2. Clear Mem0 memories for this user
            try:
                from memory_manager import SmartMemoryManager
                mm = SmartMemoryManager()
                mm.memory.delete_all(user_id=user_id)
            except Exception as e:
                errors.append(f"memory: {e}")

            if errors:
                self._json({"ok": False, "error": "; ".join(errors)}, 500)
            else:
                self._json({"ok": True, "message": "Workspace and memories cleared."})
            return

        message         = payload.get("message", "").strip()
        user_id         = payload.get("user_id", DEFAULT_USER_ID)
        model           = payload.get("model", OLLAMA_CHAT_MODEL)
        current_file    = payload.get("current_file", "")
        current_content = payload.get("current_content", "")

        if not message:
            self._json({"error": "empty message"}, 400); return

        try:
            result = handle_request(
                message=message,
                user_id=user_id,
                model=model,
                current_file=current_file,
                current_content=current_content,
            )
            # Persist run outputs
            ts = time.strftime("%Y%m%d_%H%M%S")
            run_dir = RUNS_DIR / f"run_{ts}"
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "tool_trace.json").write_text(
                json.dumps(result, indent=2, default=str)
            )
            self._json(result)
        except Exception as e:
            self._json({"error": str(e), "response": f"Error: {e}"}, 500)

    # ── Helpers ───────────────────────────────────────────────────────────────
    def _send(self, code, body, ct):
        self.send_response(code)
        self.send_header("Content-Type", ct)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code=200):
        body = json.dumps(data, default=str).encode()
        self._send(code, body, "application/json")


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    WORKSPACE_DIR.mkdir(parents=True, exist_ok=True)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)

    server = HTTPServer(("127.0.0.1", PORT), Handler)
    print(f"\n Local AI Coding Assistant")
    print(f"   OpenClaw  file I/O  (create, read, write)")
    print(f"   Ollama    {OLLAMA_CHAT_MODEL}  (code generation)")
    print(f"   Mem0      Qdrant local  (persistent memory)")
    print(f"\n   Open  http://127.0.0.1:{PORT}\n")
    print("   Ctrl+C to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
