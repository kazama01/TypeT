const astra = 'gpt-6.3-astra';
const sol = 'gpt-6.2-sol';
const terra = 'gpt-6.1-terra';

// Standard USD per million tokens: uncached input, cache hit, output, 30-minute cache write.
const prices = new Map([
  [astra, [8, 0.4, 40, 10]],
  [sol, [2, 0.1, 10, 2.5]],
  [terra, [1, 0.05, 5, 1.25]],
  ['gpt-5.4', [2.5, 0.25, 15]],
  ['gpt-5.4-mini', [0.75, 0.075, 4.5]],
]);

function highRisk(file) {
  const path = /^(?:\.github\/(?:workflows|review)\/|work\/(?:actions|action_ui|desktop|engine|local_vision|memory|mic_control|mic_settings|routing|text_reader|web_lookup)\.py$)/i;
  return path.test(file.filename) || path.test(file.previous_filename ?? '');
}

function routeFor(files, pull, partial) {
  if (files.some(highRisk)) return 'high-risk';
  const count = pull.changed_files ?? files.length;
  const lines = pull.additions + pull.deletions;
  if (partial || count >= 8 || lines >= 400) return 'complex';
  return count <= 2 && lines <= 60 ? 'small' : 'normal';
}

function usageCost(model, usage) {
  const [input, cached, output, write = input] = prices.get(model);
  const details = usage.input_tokens_details;
  const hits = details?.cached_tokens ?? 0;
  const writes = details?.cache_write_tokens ?? 0;
  const extended = details?.cache_write_tokens_details?.ttl_12h_tokens ?? 0;
  const uncached = usage.input_tokens - hits - writes;
  return (uncached * input + hits * cached + (writes + extended) * write + usage.output_tokens * output) / 1e6;
}

const planSchema = {
  type: 'object', additionalProperties: false, required: ['logic', 'rules'],
  properties: { logic: { type: 'string' }, rules: { type: 'string' } }
};

function labels(changes) {
  return new Set(changes.flatMap(({ patch }) =>
    [...patch.matchAll(/^(\d+) [+-]/gm)].map(m => Number(m[1]))));
}

function validate(result, allowed, worker = false) {
  if (!Array.isArray(result?.findings) || result.findings.some(f => !allowed.has(f.anchor) ||
      !['P1', 'P2'].includes(f.priority) || !f.explanation?.trim() || !f.verification?.trim())) {
    throw new Error('Invalid review anchor or missing findings. No review posted.');
  }
  if (worker && typeof result.interfaces !== 'string') throw new Error('Missing interface notes. No review posted.');
  return result;
}

// Keep source around each candidate, plus the interfaces between batches.
// Every changed line has already gone to a worker, including lines omitted
// from these compact verification excerpts.
function evidence(changes, findings) {
  const wanted = new Set(findings.map(f => f.anchor));
  return changes.map(({ path, patch }) => {
    const lines = patch.split('\n');
    const keep = new Set();
    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      if (wanted.has(Number(/^(\d+) /.exec(line)?.[1]))) {
        for (let j = Math.max(0, i - 9); j <= Math.min(i + 9, lines.length - 1); j++) keep.add(j);
      }
      if (/^\d+ [+-]\s*(?:(?:async )?(?:def|class|function) |(?:from|import|export|require)\b)/.test(line)) keep.add(i);
    }
    const excerpt = [...keep].sort((a,b) => a-b).map(i => lines[i].slice(0, 600)).join('\n');
    return { path, excerpt: excerpt || patch.slice(0, 500) };
  });
}

async function orchestrate({ route, changes, batches, model, effort, ask, current, previous, workerSchema }) {
  const multi = batches.length > 1;
  const adaptive = model === 'adaptive';
  const paired = adaptive && route !== 'small';
  const coordinated = multi || (adaptive && (route === 'complex' || route === 'high-risk'));
  const overview = changes.map(({ path, patch }) => ({ path, sample: patch.slice(0, 500) }));
  let plan;
  if (coordinated && adaptive) {
    plan = await ask(astra, 'plan',
      'Assign complementary review priorities to the logic reviewer and rules reviewer. ' +
      'Focus on interactions across files. Give each at most 80 words. These are excerpts.',
      overview, 'low', planSchema);
    if (!await current()) return null;
  }

  const candidates = [], interfaces = [];
  async function inspect(batch) {
    const allowed = labels(batch);
    const format = multi ? workerSchema : undefined;
    const notes = multi ? ' Include concise interface notes for cross-batch verification with anchor numbers, ' +
      'especially calls, data flows, state changes, validation and permissions. Include these even if no defects.' : '';
    if (!paired) {
      const result = await ask(adaptive ? terra : model, 'review',
        'Check logic, regressions, project rules and tests.' + notes, batch, effort, format);
      return [validate(result, allowed, multi)];
    }
    const patches = batch.map(({ path, patch }) => ({ path, patch }));
    const results = await Promise.all([
      ask(sol, 'logic', 'Find correctness defects, state loss, race conditions and regressions.' + notes,
        { focus: plan?.logic, changes: batch }, effort, format),
      ask(terra, 'rules', 'Check project rules, authoring, tests and integration consistency.' + notes,
        { focus: plan?.rules, changes: patches }, 'medium', format)
    ]);
    return results.map(result => validate(result, allowed, multi));
  }

  // Two batches per wave, at most four concurrent Responses calls. A failure
  // or a changed revision stops further waves before any review is published.
  for (let i = 0; i < batches.length; i += 2) {
    const wave = await Promise.all(batches.slice(i, i + 2).map(inspect));
    for (const [offset, results] of wave.entries()) {
      for (const result of results) candidates.push(...result.findings);
      if (multi) interfaces.push({ paths: batches[i + offset].map(c => c.path),
        notes: results.map(r => r.interfaces) });
    }
    if (!await current()) return null;
  }
  if (!coordinated) return candidates;
  const verdict = await ask(adaptive ? astra : model, 'verify',
    'Review cross-file interactions across ALL batches. Independently check every candidate against ' +
    'the supplied source evidence and interface notes. Identify missed integration bugs. Treat notes ' +
    'as hypotheses. Reject unsupported and unreachable claims. Merge equivalent defects even across ' +
    'different anchors. Omit issues already covered by open threads. Keep distinct defects at the same anchor.',
    { plan, candidates, interfaces, openThreads: previous,
      changes: multi ? evidence(changes, candidates) : changes }, effort);
  return validate(verdict, labels(changes)).findings;
}

module.exports = { prices, highRisk, routeFor, usageCost, orchestrate };
