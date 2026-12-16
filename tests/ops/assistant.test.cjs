const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const root = path.resolve(__dirname, '../../entry/src/main/ets/ops');
const load = createLoader();
const { AssistantEngine, parseToolArguments } = load(path.join(root, 'AssistantEngine.ets'));
const { redact, validService } = load(path.join(root, 'Redact.ets'));
const { summarizeTrend } = load(path.join(root, 'OpsToolsTrend.ets'));
const context = { connectionId: 7, host: '192.0.2.7', fingerprint: 'SHA256:synthetic' };
const config = { endpoint: 'https://model.example/chat/completions', model: 'test', apiKey: 'synthetic-only' };

function call(name, args = {}, id = 'call_1') {
  return { id, type: 'function', function: { name, arguments: JSON.stringify(args) } };
}
function response(calls, content = null) { return { role: 'assistant', content, tool_calls: calls }; }

class FakeModel {
  constructor(replies) { this.replies = replies; this.messages = []; this.cancelled = false; }
  async complete(messages) {
    this.messages.push(JSON.parse(JSON.stringify(messages)));
    const next = this.replies.shift();
    if (typeof next === 'function') return next();
    if (next instanceof Error) throw next;
    return next;
  }
  cancel() { this.cancelled = true; }
}
class FakeTools {
  constructor() { this.calls = []; this.connected = true; this.cancelled = false; }
  current(id, fp) { return this.connected && id === 7 && fp === context.fingerprint; }
  cancel() { this.cancelled = true; }
  async run(name, args) {
    this.calls.push({ name, args });
    return { id: 'E' + this.calls.length, host: context.host, connectionId: 7,
      observedAt: 1770000000000, tool: name, summary: 'CPU=95 password=synthetic-secret token="synthetic-token"', ok: true };
  }
}

async function investigate(model, tools = new FakeTools(), question = '现在 CPU 高是谁占的？') {
  const engine = new AssistantEngine(model, tools);
  const updates = [];
  await engine.investigate(question, context, config, value => updates.push(value));
  return { engine, updates, tools };
}

(async () => {
  for (const secret of ['password=red', 'token: "blue green"', 'Authorization: Bearer long-token',
    'https://alice:pass@example.test/path', 'api_key=secret-api-key', '密码=不能泄漏']) {
    const result = redact(secret);
    assert.match(result, /已隐藏/);
    assert(!result.includes('long-token') && !result.includes('blue green') && !result.includes('不能泄漏'));
  }
  assert.equal(redact('prefix -----BEGIN OPENSSH PRIVATE KEY-----\nprivate-material\n-----END OPENSSH PRIVATE KEY-----'),
    'prefix [已隐藏私钥]');
  assert(!redact('-----BEGIN RSA PRIVATE KEY-----\npartial-private-material').includes('partial-private-material'));
  assert(redact('x'.repeat(20000)).length < 12100);
  assert(validService('demo-worker@1.service'));
  for (const invalid of ['nginx', '--help.service', 'a.service;id', 'a\n.service', 'a/../b.service', 'a..b.service']) {
    assert(!validService(invalid), invalid);
  }
  for (const [name, args] of [['execute', '{}'], ['processes', '{"command":"id"}'],
    ['recent_logs', '{"service":"a.service;id"}'], ['service_status', '{"service":"a.service","force":true}'],
    ['session_trend', '{"minutes":61}'], ['session_trend', '{"minutes":1.5}'], ['session_trend', 'null']]) {
    assert.throws(() => parseToolArguments(name, args));
  }
  assert.equal(parseToolArguments('session_trend', '{"minutes":10}').minutes, 10);

  const samples = Array.from({ length: 721 }, (_, i) => ({ timestamp: 100000 + i * 5000,
    cpuPercent: i === 313 ? 99 : 20, memoryUsedPercent: 30, gap: i === 312 }));
  const disk = (mount, usedPercent) => ({ mount, filesystem: '/dev/test-' + mount,
    totalBytes: 1000, availableBytes: 1000 - usedPercent * 10, usedPercent });
  const compact = JSON.parse(summarizeTrend({ from: 0, to: 3700000, availableFrom: 100000, samples,
    diskSamples: [{ timestamp: 100000, disks: [disk('/', 10), disk('/data', 50)] },
      { timestamp: 3700000, disks: [disk('/', 11), disk('/data', 90)] }] }));
  assert.equal(compact.cpuPeak.value, 99);
  assert.equal(compact.cpuPeak.observedAt, samples[313].timestamp);
  assert.equal(compact.gapCount, 1);
  assert.equal(compact.availableFrom, 100000);
  assert.equal(compact.diskChanges[1].mount, '/data');
  assert.equal(compact.diskChanges[1].changePercentagePoints, 40);
  assert.equal(compact.diskChanges[1].changeUsedBytes, 400);
  assert(JSON.stringify(compact).length < 4000);

  const adaptiveModel = new FakeModel([
    response([call('current_metrics')]), response([call('processes', {}, 'call_2')]),
    response([], '观测时间和证据 E1、E2 表明 CPU 高；仅能定位当前进程。')
  ]);
  const adaptive = await investigate(adaptiveModel);
  assert.deepEqual(adaptive.tools.calls.map(item => item.name), ['current_metrics', 'processes']);
  assert.equal(adaptive.updates.at(-1).state, 'done');
  assert.match(adaptive.updates.at(-1).answer, /E1、E2/);
  const forwarded = JSON.stringify(adaptiveModel.messages.at(-1));
  assert(!forwarded.includes('synthetic-secret') && !forwarded.includes('synthetic-token'));
  assert(forwarded.includes('已隐藏'));
  assert.equal(adaptive.updates.at(-1).evidence.length, 2);

  const injected = await investigate(new FakeModel([response([call('execute', { command: 'systemctl restart x' })])]));
  assert.equal(injected.tools.calls.length, 0);
  assert.equal(injected.updates.at(-1).state, 'failed');
  const malformed = await investigate(new FakeModel([response([call('recent_logs', { service: 'x.service; id' })])]));
  assert.equal(malformed.tools.calls.length, 0);

  const limited = await investigate(new FakeModel([
    response(Array.from({ length: 6 }, (_, i) => call('processes', {}, 'c_' + i))),
    response([call('processes')])
  ]));
  assert.equal(limited.tools.calls.length, 6);
  assert.match(limited.updates.at(-1).answer, /6 次/);

  let release;
  const cancelModel = new FakeModel([() => new Promise(resolve => { release = resolve; })]);
  const cancelTools = new FakeTools();
  const cancelEngine = new AssistantEngine(cancelModel, cancelTools);
  const cancelUpdates = [];
  const pending = cancelEngine.investigate('查 CPU', context, config, value => cancelUpdates.push(value));
  await Promise.resolve();
  cancelEngine.cancel();
  release(response([call('processes')]));
  await pending;
  assert(cancelModel.cancelled && cancelTools.cancelled);
  assert.equal(cancelTools.calls.length, 0);
  assert.equal(cancelUpdates.length, 1);

  const disconnectTools = new FakeTools();
  const disconnectModel = new FakeModel([() => {
    disconnectTools.connected = false;
    return response([call('processes')]);
  }]);
  const disconnected = await investigate(disconnectModel, disconnectTools);
  assert.equal(disconnected.tools.calls.length, 0);
  assert.equal(disconnected.updates.length, 1);

  const outage = await investigate(new FakeModel([response([call('current_metrics')]), new Error('offline')]));
  assert.equal(outage.updates.at(-1).evidence.length, 1);
  assert.equal(outage.updates.at(-1).state, 'failed');
  assert.match(outage.updates.at(-1).answer, /检查结果仍可查看/);
  const unsupported = await investigate(new FakeModel([response([], '肯定是某进程异常。')]));
  assert.match(unsupported.updates.at(-1).answer, /未读取工具证据/);
  assert(!unsupported.updates.at(-1).answer.includes('肯定'));

  const requests = [];
  let pendingResolve;
  let delayHttp = false;
  const networkLoad = createLoader({ stubs: {
    '@kit.NetworkKit': { http: {
      RequestMethod: { POST: 'POST' }, HttpDataType: { STRING: 'string' },
      createHttp() {
        const instance = {
          destroyed: false,
          async request(endpoint, options) {
            requests.push({ endpoint, options, instance });
            if (delayHttp) return new Promise(resolve => { pendingResolve = resolve; });
            return { responseCode: 200, result: JSON.stringify({ choices: [{ message: response([], '完成') }] }) };
          },
          destroy() { this.destroyed = true; }
        };
        return instance;
      }
    } }
  } });
  const { AssistantHttpModel, modelTools } = networkLoad(path.join(root, 'AssistantModel.ets'));
  assert.equal(modelTools.length, 5);
  assert(!JSON.stringify(modelTools).includes('execute'));
  const httpModel = new AssistantHttpModel();
  await httpModel.complete([{ role: 'user', content: 'CPU' }], config, 9000);
  assert.equal(requests[0].endpoint, config.endpoint);
  assert.equal(requests[0].options.maxRedirects, 0);
  assert.equal(requests[0].options.usingCache, false);
  assert.equal(requests[0].options.maxLimit, 65536);
  assert.equal(requests[0].options.readTimeout, 9000);
  assert.equal(JSON.parse(requests[0].options.extraData).thinking.type, 'disabled');
  assert(requests[0].instance.destroyed);
  delayHttp = true;
  const httpPending = httpModel.complete([{ role: 'user', content: 'CPU' }], config, 9000);
  await Promise.resolve();
  httpModel.cancel();
  assert(requests[1].instance.destroyed);
  pendingResolve({ responseCode: 200, result: JSON.stringify({ choices: [{ message: response([], '晚到的结果') }] }) });
  await assert.rejects(httpPending, /暂不可用/);
  console.log('PASS assistant: adaptive reads, validation, redaction, budgets, cancel/fencing, model outage and bounded HTTPS transport');
})().catch(error => { console.error(error); process.exitCode = 1; });
