// PR files are untrusted data. Parse GitHub's diffs without checking out or executing the head.
const { createHash } = require('node:crypto');
const { basename, extname } = require('node:path').posix;

const hash = data => createHash('sha256').update(JSON.stringify(data)).digest('hex');
const BATCH_SIZE = 90000;

function selectChanges(files) {
  const changes = [], anchors = [], skipped = [];
  for (const file of files) {
    const path = file.filename;
    if ((!/\.(cs|py|[cm]?js|ya?ml|sh|ps1|json|toml|md)$/i.test(path) &&
         !/(^|\/)(\.gitignore|requirements\.txt)$/i.test(path)) ||
        /(^|\/)(node_modules|\.venv|vendor)\//.test(path) || file.changes === 0) {
      skipped.push(path);
      continue;
    }
    if (!file.patch) throw new Error('Missing supported patch: ' + path + '. No review posted.');
    const lines = [];
    const start = anchors.length;
    let left, right;
    for (const line of file.patch.split('\n')) {
      const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@/.exec(line);
      if (hunk) {
        left = Number(hunk[1]);
        right = Number(hunk[2]);
        lines.push(line);
        continue;
      }
      if (right === undefined || line.startsWith('\\') || line === '') continue;
      let label = '';
      if (line.startsWith('+') || line.startsWith('-')) {
        const added = line.startsWith('+');
        label = anchors.push({ path, line: added ? right : left, side: added ? 'RIGHT' : 'LEFT' });
      }
      if (!line.startsWith('+')) left++;
      if (!line.startsWith('-')) right++;
      lines.push(label + ' ' + line);
    }
    const count = anchors.length - start;
    if (!count || (file.changes !== undefined && file.changes !== count)) {
      throw new Error('Incomplete patch: ' + path + '. No review posted.');
    }
    changes.push({ path, patch: lines.join('\n') });
  }
  return { changes, anchors, skipped };
}

// Match direct references in both directions, including imports, requires,
// workflow paths and the desktop tests which load other .py files by name.
function references(change, target) {
  const file = basename(target.path);
  const name = basename(file, extname(file));
  const escaped = name.replace(/[.*+?^$()|[\]{}\\]/g, '\\$&');
  return change.patch.includes(file) ||
    new RegExp('\\b' + escaped + '\\.\\w|\\b(?:from|import|using|require)\\b[^\\n;]*\\b' + escaped + '\\b').test(change.patch);
}

// Only a completed bot review of this PR can provide a baseline. The digest
// uses the raw patch, so renumbering anchors in another file can't invalidate it.
function scopeFor({ files, changes, reviews, config, force }) {
  const version = hash(config);
  const fingerprints = new Map(files.map(f =>
    [f.filename, hash([f.filename, f.previous_filename, f.status, f.sha, f.patch])]));
  const manifest = changes.map(c => [hash(c.path), fingerprints.get(c.path)]);
  const prefix = '<!-- review-scope:v2 ' + version + ' ';
  const receipt = prefix + Buffer.from(JSON.stringify(manifest)).toString('base64') + ' -->';
  const full = { selected: changes, direct: changes.length, receipt };
  if (force) return full;
  const previous = [...reviews].reverse().find(r => r.user?.login === 'github-actions[bot]' &&
    r.body?.startsWith('<!-- responses-review:v1 -->') && r.body.includes(prefix));
  if (!previous) return full;
  let old;
  try {
    const encoded = previous.body.split(prefix)[1].split(' -->')[0];
    old = new Map(JSON.parse(Buffer.from(encoded, 'base64').toString()));
  } catch { return full; }
  // A reverted file is no longer in this diff, so its former edges are unknown.
  if ([...old.keys()].some(key => !manifest.some(([id]) => id === key))) return full;
  const direct = changes.filter((_, i) => old.get(manifest[i][0]) !== manifest[i][1]);
  const selected = changes.filter(c => direct.some(d => d === c || references(c, d) || references(d, c)));
  return { selected, direct: direct.length, receipt, baseline: previous.commit_id };
}

// Pack whole files when possible. Split long patches at line boundaries and
// repeat the original anchor on continuation pieces of a very long changed line.
function batchesFor(changes, limit = BATCH_SIZE) {
  const batches = [];
  let batch = [], size = 0;
  function flush() {
    if (batch.length) batches.push(batch);
    batch = [];
    size = 0;
  }
  for (const change of changes) {
    const weight = change.patch.length + (change.source?.length || 0);
    if (size + weight > limit) flush();
    if (weight <= limit) {
      batch.push(change);
      size += weight;
      continue;
    }
    let part = '';
    function emit() {
      if (part) batches.push([{ path: change.path, patch: part }]);
      part = '';
    }
    for (let line of change.patch.split('\n')) {
      if (part.length + line.length + 1 > limit && (line.length <= limit || part.length > limit / 2)) emit();
      const prefix = /^\d+ [+-]/.exec(line)?.[0] || ' ';
      if (part) part += '\n';
      let room = limit - part.length;
      while (line.length > room) {
        // Do not split a UTF-16 surrogate pair.
        const end = /[\uD800-\uDBFF]/.test(line[room - 1]) ? room - 1 : room;
        part += line.slice(0, end);
        emit();
        line = prefix + line.slice(end);
        room = limit;
      }
      part += line;
    }
    emit();
  }
  flush();
  return batches;
}

module.exports = { selectChanges, scopeFor, batchesFor, BATCH_SIZE };
