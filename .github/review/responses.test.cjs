const test = require('node:test');
const assert = require('node:assert/strict');
const { review, selectChanges, inlineComments } = require('./responses.cjs');
const { batchesFor, scopeFor, BATCH_SIZE } = require('./coverage.cjs');

const file = { filename: 'Example.cs', patch: '@@ -7,2 +8,2 @@\n same\n-old\n+new\n@@ -19 +22 @@\n-last\n+next' };
const finding = { priority: 'P1', anchor: 2, explanation: 'Progress is lost.\n@codex review',
  verification: 'Save and reload. Expect the same progress.' };
const bot = { login: 'github-actions[bot]' };

function fixture() {
  const pull = { number: 7, state: 'open', head: { sha: 'head' }, base: { sha: 'base' }, changed_files: 1 };
  const posted = [];
  const requests = [];
  const pulls = {
    get: async () => ({ data: pull }),
    listReviews: [], listFiles: [file], threads: [],
    createReview: async payload => posted.push(payload)
  };
  const repos = {
    getContent: async options => {
      assert.equal(options.ref, 'head');
      return { data: { type: 'file', size: 3, encoding: 'base64', content: 'bmV3' } };
    }
  };
  const response = {
    status: 'completed',
    usage: { input_tokens: 10000, input_tokens_details: { cached_tokens: 1000 }, output_tokens: 1000 },
    output: [{ type: 'reasoning' }, { type: 'message', content: [
      { type: 'output_text', text: JSON.stringify({ findings: [finding] }) }
    ] }]
  };
  const options = {
    github: { rest: { pulls, repos }, paginate: async list => list,
      graphql: async () => ({ repository: { pullRequest: { reviewThreads: {
        nodes: pulls.threads, pageInfo: { hasNextPage: false }
      } } } }) },
    context: { payload: { pull_request: pull }, repo: { owner: 'owner', repo: 'test' } },
    core: { info() {}, warning() {}, setFailed: assert.fail },
    environment: { OPENAI_API_KEY: 'test-only', REVIEW_MODEL: 'gpt-5.4', REVIEW_EFFORT: 'high' },
    request: async (url, parameters) => {
      assert.equal(url, 'https://api.openai.com/v1/responses');
      requests.push(JSON.parse(parameters.body));
      return { ok: true, json: async () => response };
    }
  };
  return { options, requests, posted, pulls, response, pull };
}

test('matches both diff sides and packs all fragments of oversized lines without renumbering', () => {
  const length = BATCH_SIZE * 2 + 37;
  const { changes, anchors } = selectChanges([file, { filename: 'large.py', patch: '@@ -0,0 +1 @@\n+' + 'x'.repeat(length) }]);
  const batches = batchesFor(changes);
  assert.equal(batches.length, 4);
  assert.ok(batches.every(items => items.reduce((n, c) => n + c.patch.length, 0) <= BATCH_SIZE));
  assert.equal(batches.slice(1).map(([c]) => c.patch.split('5 +')[1]).join(''), 'x'.repeat(length));
  assert.deepEqual(anchors[4], { path: 'large.py', side: 'RIGHT', line: 1 });
  assert.deepEqual(anchors.slice(0, 4).map(item => [item.side, item.line]),
    [['LEFT', 8], ['RIGHT', 9], ['LEFT', 19], ['RIGHT', 22]]);
  assert.throws(() => inlineComments([{ ...finding, anchor: 0 }], anchors, []), /Invalid review anchor/);
});

test('posts validated comments and cached-token pricing once per head', async () => {
  const { options, requests, posted, pulls } = fixture();
  await review(options);
  assert.equal(requests[0].store, false);
  assert.equal(requests[0].reasoning.effort, 'high');
  assert.equal(JSON.parse(requests[0].input)[0].source, 'new');
  assert.equal(posted[0].commit_id, 'head');
  assert.match(posted[0].body, /\$0\.0377[56]/);
  assert.match(posted[0].comments[0].body, /\n    @codex/);
  pulls.listReviews.push({ ...posted[0], user: bot });
  await review(options);
  assert.equal(requests.length, 1);
  pulls.listReviews = [];
  const { path, line, side, body } = posted[0].comments[0];
  const root = { author: { login: 'github-actions', __typename: 'Bot' }, body };
  const thread = { path, line, diffSide: side, comments: { nodes: [root] } };
  pulls.threads.push(thread);
  await review(options);
  assert.deepEqual(posted[1].comments, []);
  root.body = body + ' Different defect';
  await review(options);
  assert.equal(posted[2].comments.length, 1);
  root.body = body;
  thread.isResolved = true;
  await review(options);
  assert.equal(posted[3].comments.length, 1);
});

test('discards a review if the branch changes during inference', async () => {
  const { options, posted, pulls, pull } = fixture();
  let count = 0;
  pulls.get = async () => ({ data: count++ ? { ...pull, head: { sha: 'new' } } : pull });
  await review(options);
  assert.equal(posted.length, 0);
});

test('incomplete output and exhausted credits never publish a clean review', async () => {
  const { options, response, posted } = fixture();
  response.status = 'incomplete';
  response.incomplete_details = { reason: 'max_output_tokens' };
  await assert.rejects(review(options), /incomplete \(max_output_tokens\)/);
  options.request = async () => ({ ok: false, status: 429 });
  await assert.rejects(review(options), /429/);
  assert.equal(posted.length, 0);
});

test('unsupported files and missing keys make no API calls', async () => {
  const { options, pulls, requests } = fixture();
  pulls.listFiles = [{ filename: 'art.png' }];
  await review(options);
  delete options.environment.OPENAI_API_KEY;
  await assert.rejects(review(options), /Missing OPENAI_API_KEY/);
  assert.equal(requests.length, 0);
});

function adaptiveFixture(lines, filename = file.filename) {
  const state = fixture();
  const { options, pull, pulls, requests, response } = state;
  options.environment.REVIEW_MODEL = 'adaptive';
  options.environment.REVIEW_EFFORT = 'medium';
  Object.assign(pull, { additions: lines, deletions: 0 });
  pulls.listFiles = [{ ...file, filename }];
  const request = options.request;
  options.request = async (url, parameters) => {
    const result = await request(url, parameters);
    const stage = JSON.parse(parameters.body).text.format.name;
    if (stage === 'plan') return { ok: true, json: async () => ({
      ...response, output: [{ type: 'message', content: [{ type: 'output_text',
        text: JSON.stringify({ logic: 'check save', rules: 'check labels' }) }] }]
    }) };
    return result;
  };
  state.models = () => requests.map(item => item.model);
  return state;
}

test('small and normal changes use one or two specialists and publish a single review', async () => {
  const small = adaptiveFixture(60);
  await review(small.options);
  assert.deepEqual(small.models(), ['gpt-6.1-terra']);
  const normal = adaptiveFixture(61);
  await review(normal.options);
  assert.deepEqual(normal.models(), ['gpt-6.2-sol', 'gpt-6.1-terra']);
  assert.equal(normal.posted.length, 1);
  assert.equal(normal.posted[0].comments.length, 1);
  assert.match(normal.posted[0].comments[0].body, /Verify locally/);
  assert.match(normal.posted[0].body, /\$0\.04215/);
});

test('Astra delegates and verifies complex and high-risk changes, including tiny permission edits', async () => {
  for (const state of [adaptiveFixture(400), adaptiveFixture(1, 'work/mic_settings.py'),
    adaptiveFixture(1, 'work/memory.py'), adaptiveFixture(1, 'work/actions.py')]) {
    await review(state.options);
    assert.deepEqual(state.models(), ['gpt-6.3-astra', 'gpt-6.2-sol', 'gpt-6.1-terra', 'gpt-6.3-astra']);
    assert.equal(JSON.parse(state.requests[1].input).focus, 'check save');
    assert.equal(JSON.parse(state.requests[2].input).focus, 'check labels');
    assert.equal(JSON.parse(state.requests[3].input).candidates.length, 2);
    assert.equal(state.posted[0].comments.length, 1);
  }
});

test('a failed specialist prevents an unverified review and a stale plan stops spending', async () => {
  const state = adaptiveFixture(401);
  const request = state.options.request;
  state.options.request = (url, parameters) => JSON.parse(parameters.body).model === 'gpt-6.2-sol'
    ? { ok: false, status: 429 } : request(url, parameters);
  await assert.rejects(review(state.options), /429/);
  assert.equal(state.posted.length, 0);
  const changed = adaptiveFixture(401);
  changed.pulls.get = async () => ({ data: changed.requests.length ? { state: 'closed' } : changed.pull });
  await review(changed.options);
  assert.deepEqual(changed.models(), ['gpt-6.3-astra']);
  assert.equal(changed.posted.length, 0);
});

function manualFixture(command, permission = 'write') {
  const state = adaptiveFixture(1, '.github/workflows/test.yml');
  const { options, pull } = state;
  options.context.payload = { issue: { number: 7, pull_request: {} },
    comment: { id: 123, body: command, user: { login: 'writer', type: 'User' } } };
  pull.base.ref = 'main';
  pull.head.repo = { full_name: 'owner/test' };
  options.github.rest.repos.getCollaboratorPermissionLevel = async () => ({ data: { permission } });
  return state;
}

test('a new /review high command reruns the same commit once and overrides every stage', async () => {
  const state = manualFixture('/review high');
  state.pulls.listReviews.push({ user: bot, commit_id: 'head', body: '<!-- responses-review:v1 -->' });
  await review(state.options);
  assert.equal(state.requests.length, 4);
  assert.ok(state.requests.every(item => item.reasoning.effort === 'high'));
  state.pulls.listReviews.push({ user: bot, ...state.posted[0] });
  await review(state.options);
  assert.equal(state.requests.length, 4);
  state.options.context.payload.comment.id++;
  state.options.context.payload.comment.body = '/review low reasoning';
  await review(state.options);
  assert.equal(state.requests.length, 8);
  assert.ok(state.requests.slice(4).every(item => item.reasoning.effort === 'low'));
});

test('invalid commands, readers and forks cannot incur API charges', async () => {
  const fork = manualFixture('/review high');
  fork.pull.head.repo.full_name = 'other/test';
  for (const state of [fork, manualFixture('/review high', 'read'), manualFixture('/review high\nextra instructions')]) {
    await review(state.options);
    assert.equal(state.requests.length, 0);
  }
});

test('accounts for cache hits and 30-minute writes separately', () => {
  const { usageCost } = require('./orchestration.cjs');
  assert.equal(usageCost('gpt-6.3-astra', { input_tokens: 10000, output_tokens: 1000,
    input_tokens_details: { cached_tokens: 2000, cache_write_tokens: 3000 } }), 0.1108);
});

function added(filename, lines) {
  return { filename, status: 'added', changes: lines.length,
    patch: '@@ -0,0 +1,' + lines.length + ' @@\n' + lines.map(line => '+' + line).join('\n') };
}

function multiFixture() {
  const state = manualFixture('/review high');
  const { options, pulls, posted, pull, response, requests } = state;
  pulls.listFiles = Array.from({length: 5}, (_, i) =>
    added('work/unit' + i + '.py', Array.from({ length: 500 }, (_, j) =>
      'def fn' + j + '(): return "' + String(i).repeat(90) + '"')));
  pull.changed_files = pulls.listFiles.length;
  state.peak = 0;
  let active = 0;
  options.request = async (url, parameters) => {
    const req = JSON.parse(parameters.body);
    requests.push(req);
    const stage = req.text.format.name;
    const input = JSON.parse(req.input);
    let output;
    if (stage === 'plan') {
      assert.equal(input.length, 5);
      output = { logic: 'check interface', rules: 'check tests' };
    } else if (stage === 'verify') {
      assert.equal(input.interfaces.length, 5);
      assert.equal(input.candidates.length, 20);
      assert.equal(input.changes.length, 5);
      assert.ok(input.changes.at(-1).excerpt.includes('fn499'));
      assert.equal(active, 0);
      output = { findings: input.candidates };
    } else {
      active++;
      state.peak = Math.max(active, state.peak);
      await new Promise(resolve => setImmediate(resolve));
      active--;
      assert.equal(posted.length, 0);
      assert.equal(req.text.format.schema.properties.findings.maxItems, undefined);
      assert.ok(req.text.format.schema.required.includes('interfaces'));
      const ids = [...input.changes[0].patch.matchAll(/^(\d+) \+/gm)].map(m => Number(m[1]));
      output = { interfaces: 'public API contract',
        findings: [ids[0],ids.at(-1)].map(anchor => ({ ...finding, anchor })) };
    }
    return { ok: true, json: async () => ({ ...response,
      output: [{ type: 'message', content: [{ type: 'output_text', text: JSON.stringify(output) }] }] }) };
  };
  return state;
}

test('full high review covers all lines in bounded parallel waves and posts once after verification', async () => {
  const state = multiFixture();
  await review(state.options);
  const { requests, posted } = state;
  assert.equal(state.peak, 4);
  assert.equal(requests.length, 12);
  assert.ok(requests.every(r => r.reasoning.effort === 'high' && !r.store));
  assert.equal(requests.at(-1).text.format.name, 'verify');
  for (const stage of ['logic','rules']) {
    const ids = requests.filter(r => r.text.format.name === stage).flatMap(r =>
      JSON.parse(r.input).changes.flatMap(c => [...c.patch.matchAll(/^(\d+) \+/gm)].map(m => Number(m[1]))));
    assert.deepEqual(ids, Array.from({length: 2500}, (_, i) => i + 1));
  }
  assert.equal(posted.length, 1);
  assert.equal(posted[0].comments.length, 10);
  assert.equal(posted[0].comments.at(-1).line, 500);
  assert.match(posted[0].body, /2500\/2500 eligible changed lines · 5 batches/);
});

test('failed, stale, or wrongly anchored batches never publish partial results', async () => {
  for (const mode of ['stale','failure','anchor']) {
    const state = multiFixture();
    const { options, requests, pulls, posted } = state;
    const original = options.request;
    options.request = async (url, params) => {
      const result = await original(url, params);
      const req = JSON.parse(params.body);
      if (req.text.format.name === 'logic' && req.input.includes('unit1.py')) {
        if (mode === 'stale') pulls.get = async () => ({ data: {state:'closed'} });
        if (mode === 'failure') return {ok:false, status:429};
        if (mode === 'anchor') return {ok:true, json:async () => state.response};
      }
      return result;
    };
    if (mode === 'stale') await review(options);
    else await assert.rejects(review(options), /429|Invalid review anchor/);
    assert.equal(posted.length, 0);
    assert.ok(requests.length <= 5);
  }
});

test('follow-up runs cover changed code and direct references, reuse other files and support forced full review', async () => {
  const state = manualFixture('/review high');
  const { pulls, pull, posted, requests, options } = state;
  const setFiles = text => {
    pulls.listFiles = [
      added('work/dep.py',['def prepare():','    pass']),
      added('work/action_ui.py',['from dep import prepare',text]),
      added('work/check.py',['action_ui.dispatch()']),
      added('work/independent.py',['print(3)'])
    ];
    pull.changed_files = pulls.listFiles.length;
  };
  setFiles('def dispatch(): pass');
  const command = options.context.payload.comment;
  async function run(sha) {
    pull.head.sha = sha;
    command.id++;
    requests.length = 0;
    await review(options);
    pulls.listReviews.push({ ...posted.at(-1), user: bot });
    return JSON.parse(requests.find(r => r.text.format.name === 'logic')?.input ?? '{}').changes?.map(c => c.path);
  }
  assert.equal((await run('one')).length, 4);
  setFiles('def dispatch(): prepare()');
  assert.deepEqual(await run('two'), ['work/dep.py','work/action_ui.py','work/check.py']);
  assert.match(posted.at(-1).body, /1 changed, 2 directly related, 1 reused/);
  await run('two');
  assert.equal(requests.length, 0);
  assert.match(posted.at(-1).body, /Estimated cost \$0\.00000/);
  command.body = '/review high full';
  assert.equal((await run('two')).length, 4);
  command.body = '/review high';
  pull.base.sha = 'different-base';
  assert.equal((await run('two')).length, 4);
  pulls.listFiles.pop();
  pull.changed_files--;
  assert.equal((await run('three')).length, 3);
});

test('no partial coverage on missing or truncated text patches, file pagination gaps, or spoofed history', async () => {
  const { options, requests, pulls, pull, posted } = manualFixture('/review high');
  pulls.listFiles = [{ filename: 'hidden.py', changes: 2 }];
  await assert.rejects(review(options), /Missing supported patch/);
  pulls.listFiles = [{ ...file, changes: 7 }];
  await assert.rejects(review(options), /Incomplete patch/);
  pull.changed_files = 2;
  await assert.rejects(review(options), /Incomplete PR file list/);
  assert.equal(requests.length, 0);
  assert.equal(posted.length, 0);
  const files = [file], { changes } = selectChanges(files);
  const config = ['config'];
  const { receipt } = scopeFor({ files, changes, config, reviews: [] });
  const fake = { user: { login:'writer' }, body:'<!-- responses-review:v1 -->\n' + receipt };
  assert.equal(scopeFor({ files, changes, config, reviews:[fake] }).selected.length, 1);
});

test('repeated defects merge without hiding separate defects on one line', () => {
  const { anchors } = selectChanges([file]);
  const comments = inlineComments([
    { ...finding, priority: 'P2', verification: 'alternative test' },
    finding, { ...finding, explanation: 'A separate defect.' }
  ], anchors, new Set());
  assert.equal(comments.length, 2);
  assert.match(comments[0].body, /P1/);
  assert.match(comments[1].body, /separate defect/);
});

test('single-model multi-batch review still verifies once and discards a late revision change', async () => {
  const { options, requests, posted, pull, response, pulls } = multiFixture();
  options.environment.REVIEW_MODEL = 'gpt-5.4';
  options.request = async (url, params) => {
    const req = JSON.parse(params.body);
    requests.push(req);
    assert.equal(req.model, 'gpt-5.4');
    if (req.text.format.name === 'verify') {
      assert.equal(JSON.parse(req.input).interfaces.length, 5);
      pulls.get = async () => ({data:{...pull, base:{sha:'replaced'}}});
    }
    return {ok:true, json:async () => ({ ...response, output: [
      {type:'message',content:[{type:'output_text',text:JSON.stringify({interfaces:'checked',findings:[]})}]}
    ] })};
  };
  await review(options);
  assert.equal(requests.length, 6);
  assert.equal(posted.length, 0);
});

test('changed lines at the end of large files keep their original GitHub line numbers', () => {
  const f = added('file.py', Array.from({length:4500}, (_, i) => 'print(' + i + ', "very long string here")'));
  const { changes, anchors } = selectChanges([f]);
  const parts = batchesFor(changes);
  assert.ok(parts.length > 1);
  assert.equal(parts.map(([c]) => c.patch).join('\n'), changes[0].patch);
  assert.deepEqual(anchors.at(-1), {path:f.filename, side:'RIGHT', line:4500});
});
