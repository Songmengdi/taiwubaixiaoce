const express = require('express');
const fs = require('fs');
const path = require('path');

const ROOT = __dirname;
const PORT = process.env.PORT || 3000;

const app = express();

// ── Link conversion helper ─────────────────────────────────────────
// Converts <span style="color:#6fb6ff">[text](rel/path.md#anchor)</span>
// to [text](abs/path#anchor) (extensionless, absolute from wiki root)
function convertLinks(mdContent, fileDir) {
  return mdContent.replace(
    /(?:<span[^>]*>)?\[([^\]]*)\]\(([^)]+\.md)(#[^)]*)?\)(?:<\/span>)?/g,
    (match, text, linkPath, anchor) => {
      // Resolve relative path
      const absDir = path.join(ROOT, fileDir);
      const resolved = path.resolve(absDir, linkPath);
      // Convert to URL path (relative to ROOT, no .md)
      let urlPath = path.relative(ROOT, resolved).replace(/\\/g, '/').replace(/\.md$/, '');
      const href = urlPath + (anchor || '');
      return `[${text}](${href})`;
    }
  );
}

// ── Search API ─────────────────────────────────────────────────────
app.get('/api/search', (req, res) => {
  const q = (req.query.q || '').toLowerCase();
  if (q.length < 2) return res.json([]);

  const results = [];
  const MAX_RESULTS = 50;

  function searchDir(dir) {
    if (results.length >= MAX_RESULTS) return;
    let entries;
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    for (const entry of entries) {
      if (results.length >= MAX_RESULTS) return;
      if (entry.name.startsWith('.') || entry.name === 'node_modules') continue;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) { searchDir(full); }
      else if (entry.name.endsWith('.md')) {
        try {
          const content = fs.readFileSync(full, 'utf-8');
          if (content.toLowerCase().includes(q)) {
            const rel = path.relative(ROOT, full).replace(/\\/g, '/');
            const wikiRel = rel.replace(/\.md$/, '');
            let title = wikiRel.split('/').pop();
            const headMatch = content.match(/^#\s+(.+)$/m);
            if (headMatch) title = headMatch[1];
            results.push({ path: wikiRel, title, file: rel });
          }
        } catch (_) {}
      }
    }
  }

  // Quick filename match first
  function searchTitles(dir) {
    if (results.length >= MAX_RESULTS) return;
    let entries;
    try { entries = fs.readdirSync(dir, { withFileTypes: true }); } catch (_) { return; }
    const subdirs = [];
    for (const entry of entries) {
      if (entry.name.startsWith('.') || entry.name === 'node_modules') continue;
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) { subdirs.push(full); }
      else if (entry.name.endsWith('.md') && entry.name.toLowerCase().includes(q)) {
        const rel = path.relative(ROOT, full).replace(/\\/g, '/');
        const wikiRel = rel.replace(/\.md$/, '');
        let title = wikiRel.split('/').pop();
        try {
          const head = fs.readFileSync(full, 'utf-8').split('\n')[0];
          if (head.startsWith('# ')) title = head.slice(2).trim();
        } catch (_) {}
        results.push({ path: wikiRel, title, file: rel });
      }
    }
    for (const sub of subdirs) {
      if (results.length >= MAX_RESULTS) break;
      searchDir(sub);
    }
  }

  searchTitles(ROOT);
  res.json(results);
});

// ── Custom static file server ──────────────────────────────────────
// Handles .md files with link conversion; all other files served as-is
// Must be registered AFTER all API routes
app.use((req, res) => {
  const urlPath = decodeURIComponent(req.path).replace(/\\/g, '/');
  const filePath = path.join(ROOT, urlPath);

  // Security: ensure path stays within ROOT
  if (!filePath.startsWith(ROOT)) {
    res.status(403).send('Forbidden');
    return;
  }

  if (!fs.existsSync(filePath)) {
    res.status(404).send('Not Found: ' + urlPath);
    return;
  }

  const stat = fs.statSync(filePath);
  if (stat.isDirectory()) {
    const indexFile = path.join(filePath, 'index.html');
    if (fs.existsSync(indexFile)) {
      res.sendFile(indexFile);
    } else {
      res.status(404).send('Not Found');
    }
    return;
  }

  // Determine content type
  const ext = path.extname(filePath).toLowerCase();
  const mimeTypes = {
    '.md': 'text/markdown; charset=utf-8',
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.svg': 'image/svg+xml',
    '.ico': 'image/x-icon',
  };
  const mime = mimeTypes[ext] || 'application/octet-stream';

  // Convert links for .md files
  if (ext === '.md') {
    try {
      const content = fs.readFileSync(filePath, 'utf-8');
      const fileDir = path.dirname(urlPath);
      const converted = convertLinks(content, fileDir);
      res.type(mime);
      res.send(converted);
    } catch (err) {
      console.error('Error processing', urlPath, ':', err.message);
      res.status(500).send('Internal Server Error');
    }
  } else {
    res.type(mime);
    res.sendFile(filePath);
  }
});

// ── Start ──────────────────────────────────────────────────────────
app.listen(PORT, () => {
  console.log(`📖 太吾绘卷百晓册 Wiki (Docsify)`);
  console.log(`   地址: http://localhost:${PORT}`);
  console.log(`   Ctrl+C 停止`);
});
