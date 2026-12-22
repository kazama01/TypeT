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

async function orchestrate({ route, changes, model, effort, ask, current }) {
  const patches = changes.map(({ path, patch }) => ({ path, patch }));
  const fullReview = 'Check logic, regressions, project rules and tests.';
  if (model !== 'adaptive' || route === 'small') {
    const reviewer = model === 'adaptive' ? terra : model;
    return (await ask(reviewer, 'review', fullReview, changes, effort)).findings;
  }

  const coordinated = route === 'complex' || route === 'high-risk';
  let plan;
  if (coordinated) {
    const overview = patches.map(({ path, patch }) => ({
      path, sample: patch.slice(0, 500)
    })).slice(0, 40);
    plan = await ask(astra, 'plan',
      'Assign complementary review priorities to the logic reviewer and rules reviewer. ' +
      'Focus on interactions across files. Give each at most 60 words. These are excerpts.',
      overview, 'low', planSchema);
    if (!await current()) return null;
  }

  const [logic, rules] = await Promise.all([
    ask(sol, 'logic', 'Find correctness defects, state loss, race conditions and regressions.',
      { focus: plan?.logic, changes }, effort),
    ask(terra, 'rules', 'Check project rules, authoring, tests and integration consistency.',
      { focus: plan?.rules, changes: patches }, 'medium')
  ]);
  const candidates = [...logic.findings, ...rules.findings];
  if (!coordinated) {
    // Prefer the logic review when both specialists describe exactly the same defect.
    return candidates.filter((item, index) => candidates.findIndex(other =>
      other.anchor === item.anchor && other.explanation === item.explanation) === index);
  }
  if (!await current()) return null;
  const verdict = await ask(astra, 'verify',
    'Independently verify the candidates against the supplied code, including source beyond the diff. ' +
    'Reject unsupported claims and merge duplicate defects. Check the highest risk interactions for missed bugs. ' +
    'Treat worker suggestions as hypotheses. Keep separate defects even at the same anchor.',
    { plan, candidates, changes }, effort);
  return verdict.findings;
}

module.exports = { prices, highRisk, routeFor, usageCost, orchestrate };
