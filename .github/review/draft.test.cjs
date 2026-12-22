const test = require('node:test');
const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');

// Execute the same GitHub Script body as the workflow against paginated fixtures.
const workflow = readFileSync('.github/workflows/codex-review.yml', 'utf8');
const AsyncFunction = Object.getPrototypeOf(async () => {}).constructor;
const check = new AsyncFunction('context', 'github', 'core', workflow.split('script: |')[1]);

async function checkThreads(login, body, isResolved) {
  let mutations = 0;
  const github = {
    async graphql(query, parameters) {
      if (query.includes('convertPullRequestToDraft')) {
        mutations++;
        return;
      }
      const root = { author: { login, __typename: 'Bot' }, body, url: 'thread' };
      const reviewThreads = {
        pageInfo: { hasNextPage: !parameters.cursor, endCursor: 'next' },
        nodes: parameters.cursor ? [{ isResolved, comments: { nodes: [root] } }] : []
      };
      return { repository: { pullRequest: { state: 'OPEN', isDraft: false, reviewThreads } } };
    }
  };
  const summary = { addHeading() {}, addLink() { return this; }, addBreak() {}, addRaw() { return this; }, write() {} };
  await check({ payload: { pull_request: { number: 4 } }, repo: {} }, github, { info() {}, notice() {}, summary });
  return mutations;
}

test('draft enforcement handles both reviewers, excluding unrelated and resolved threads', async () => {
  const marker = '<!-- responses-review:v1 -->';
  assert.equal(await checkThreads('chatgpt-codex-connector', 'finding', false), 1);
  assert.equal(await checkThreads('github-actions', marker, false), 1);
  assert.equal(await checkThreads('github-actions', 'unrelated', false), 0);
  assert.equal(await checkThreads('github-actions', marker, true), 0);
  assert.equal(await checkThreads('other', marker, false), 0);
});
