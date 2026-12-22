const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const root = path.resolve(__dirname, '../../entry/src/main/ets/ops');
const runId = 'a'.repeat(32);

function fixture(options = {}) {
  let clockOffset = 0;
  class TestDate extends Date { static now() { return Date.now() + clockOffset; } }
  let connection = { state: 'connected', connectionId: 7, fingerprint: 'SHA256:synthetic' };
  let active = !!options.alreadyActive;
  let starts = 0;
  let cancelled = false;
  let recovery;
  let engine;
  const events = [], records = [], updates = [], results = [];
  const native = {
    status: () => connection,
    configureRecovery: () => true,
    prepareRecovery: () => 'synthetic-one-use-token'
  };
  const stateText = () => `LoadState=loaded\nCanStart=yes\nActiveState=${active ? 'active' : 'inactive'}\n`;
  const transport = {
    exec: async (kind, argument) => {
      events.push('native:' + kind);
      return { state: 'done', exitCode: 0, output: kind === 'health' ? (options.health || '200') : stateText(), message: '' };
    },
    recover: async () => {
      events.push('native:start'); starts++;
      if (options.dropOnStart) connection.state = 'idle';
      active = !options.staysInactive;
      if (options.onStart) await options.onStart();
      return { state: 'done', output: '', message: '' };
    }
  };
  const load = createLoader({ stubs: { 'libentry.so': { default: native }, './OpsTransport': { opsTransport: transport } }, globals: { Date: TestDate } });
  const recoveryApi = load(path.join(root, 'RecoveryController.ets'));
  recovery = new recoveryApi.RecoveryController(7, 'test-host', connection.fingerprint, {
    save: async record => {
      events.push('recovery:journal');
      if (options.recoveryStorageFails) throw Error('synthetic journal failure');
      if (options.cancelDuringRecoveryJournal) engine.cancel();
      if (options.expireDuringRecoveryJournal) clockOffset += 121000;
    }
  }, () => {});
  const api = load(path.join(root, 'ExternalAgentEngine.ets'));
  const grant = { id: 'grant-1', connectionId: 7, host: 'test-host', fingerprint: connection.fingerprint,
    service: 'demo.service', healthUrl: options.noHealth ? '' : 'http://127.0.0.1:8080/health',
    expiresAt: Date.now() + 119000, maxStarts: 1 };
  const action = (n, name, args = {}) => ({ runId, state: 'tool', action: { id: 'A' + n, name, arguments: args } });
  const plan = options.plan || [
    action(1, 'current_metrics'), action(2, 'service_status', { service: 'demo.service' }),
    action(3, 'recent_logs', { service: 'demo.service' }), action(4, 'recover_service', { service: 'demo.service' }),
    action(5, 'service_status', { service: 'demo.service' }),
    ...(options.noHealth ? [] : [action(6, 'health_check')]),
    { runId, state: 'done', outcome: options.health === '503' ? 'health_failed' :
      (options.noHealth ? 'service_active' : 'recovered'), summary: '合成 Agent 已完成调查。' }
  ];
  let turn = 0;
  const client = {
    create: async () => {
      events.push('agent:create');
      if (options.createFails) throw Error('secret synthetic-token must not escape');
      if (options.onCreate) options.onCreate(grant);
      return plan[turn++];
    },
    advance: async (_id, result) => {
      results.push(result); events.push('agent:advance');
      if (options.advanceFails && result.evidence.tool === 'recover_service') throw Error('response lost');
      return plan[turn++];
    },
    cancel: () => { cancelled = true; }, cancelRun: async () => {}
  };
  let evidenceId = 0;
  const evidence = (name, summary, target) => ({ id: 'E' + (++evidenceId), host: 'test-host',
    connectionId: 7, observedAt: Date.now(), tool: name, summary, ok: true, ...(target ? { target } : {}) });
  const tools = {
    current: (id, fingerprint) => connection.state === 'connected' && id === connection.connectionId && fingerprint === connection.fingerprint,
    cancel: () => { cancelled = true; }, sample: async () => { events.push('sample'); },
    run: async (name, args) => {
      if (options.onRead) options.onRead(name);
      return evidence(name, name === 'service_status' ? stateText() :
        (options.unicodeLogs && name === 'recent_logs' ? '测'.repeat(12000) : 'observed password=synthetic-secret'), args.service);
    },
    health: async () => evidence('health_check', options.health || '200')
  };
  engine = new api.ExternalAgentEngine(client, tools, recovery, {
    save: async record => {
      events.push('agent:journal');
      if (options.agentStorageFails) throw Error('synthetic storage failure');
      records.push(JSON.parse(JSON.stringify(record)));
    }
  });
  return { api, recoveryApi, engine, recovery, grant, events, records, updates, results,
    starts: () => starts, cancelled: () => cancelled, active: () => active,
    disconnect: () => { connection = { ...connection, connectionId: 8 }; },
    run: async () => engine.run(grant, '调查并恢复授权服务', { endpoint: 'http://127.0.0.1:18768/v1', token: 'synthetic-agent-access-token' },
      value => updates.push(value)) };
}

(async () => {
  let f = fixture();
  await f.run();
  assert.equal(f.starts(), 1);
  assert.equal(f.records.at(-1).state, 'done');
  assert.match(f.updates.at(-1).summary, /本机核验：服务为 active，配置的 HTTP 健康检查通过/);
  assert.equal(f.events[0], 'agent:journal', 'authorization must be durable before contacting Agent');
  assert.equal(f.events[f.events.indexOf('native:start') - 1], 'recovery:journal');
  assert.ok(!JSON.stringify(f.records).includes('synthetic-secret'), 'all outbound/persisted evidence must be redacted');
  assert.equal(f.results.find(r => r.evidence.tool === 'health_check').httpStatus, 200);
  assert.notEqual(f.recovery.snapshot().state, 'failed', 'successful cleanup must not revoke the completed manual controller');

  f = fixture({ health: '503' }); await f.run();
  assert.equal(f.starts(), 1);
  assert.match(f.updates.at(-1).summary, /本机核验：服务为 active，配置的 HTTP 健康检查尚未通过/);

  f = fixture({ noHealth: true }); await f.run();
  assert.match(f.updates.at(-1).summary, /未配置健康检查，业务恢复仍待核实/);

  f = fixture({ unicodeLogs: true }); await f.run();
  assert.ok(Buffer.byteLength(JSON.stringify(f.results.find(r => r.evidence.tool === 'recent_logs')), 'utf8') < 32768,
    'bounded Chinese logs must fit the real HTTP byte cap');

  f = fixture({ agentStorageFails: true }); await f.run();
  assert.equal(f.starts(), 0); assert.ok(!f.events.includes('agent:create'));

  f = fixture({ recoveryStorageFails: true }); await f.run();
  assert.equal(f.starts(), 0);

  f = fixture({ createFails: true }); await f.run();
  assert.equal(f.starts(), 0); assert.ok(!JSON.stringify(f.updates).includes('synthetic-token'));

  f = fixture({ advanceFails: true }); await f.run();
  assert.equal(f.starts(), 1); assert.equal(f.records.at(-1).outcome, 'unverified');

  f = fixture({ dropOnStart: true }); await f.run();
  assert.equal(f.starts(), 1); assert.equal(f.records.at(-1).outcome, 'unverified');

  f = fixture({ cancelDuringRecoveryJournal: true }); await f.run();
  assert.equal(f.starts(), 0, 'cancellation during journal flush must prevent dispatch');
  f = fixture({ expireDuringRecoveryJournal: true }); await f.run();
  assert.equal(f.starts(), 0, 'authorization expiry during journal flush must prevent dispatch');

  const action = (id, name, args = {}) => ({ runId, state: 'tool', action: { id, name, arguments: args } });
  const invalidPlans = [
    [action('A1', 'shell', { service: 'demo.service' })],
    [action('A1', 'service_status', { service: 'other.service' })],
    [action('A1', 'recover_service', { service: 'demo.service' })],
    [action('A2', 'current_metrics')],
    [action('A1', 'current_metrics'), action('A1', 'current_metrics')],
    [action('A1', 'current_metrics'), { runId: 'b'.repeat(32), state: 'done', summary: '', outcome: 'recovered' }],
    [action('A1', 'health_check')],
    [action('A1', 'service_status', { service: 'demo.service', command: 'arbitrary' })],
    [{ runId, state: 'done', summary: 'fake recovery success', outcome: 'recovered' }],
  ];
  for (const plan of invalidPlans) {
    f = fixture({ plan }); await f.run();
    assert.equal(f.starts(), 0); assert.equal(f.records.at(-1).state, 'failed');
  }

  f = fixture({ onCreate: () => f.disconnect() }); await f.run(); assert.equal(f.starts(), 0);
  f = fixture({ onCreate: () => { f.grant.service = 'other.service'; } }); await f.run();
  assert.equal(f.starts(), 1, 'a detached grant must preserve the originally authorized target');
  assert.equal(f.results.find(r => r.evidence.tool === 'recover_service').evidence.target, 'demo.service');

  f = fixture(); f.grant.expiresAt = Date.now() - 1;
  await assert.rejects(f.run(), /120 秒/); assert.equal(f.starts(), 0);
  f = fixture(); f.grant.maxStarts = 2;
  await assert.rejects(f.run(), /120 秒/);

  f = fixture();
  await f.recovery.recoverAuthorized(f.grant, () => true);
  assert.equal(f.starts(), 1);
  await assert.rejects(f.recovery.recoverAuthorized(f.grant, () => true), /已经消费/);

  f = fixture();
  await f.recovery.recoverAuthorized(f.grant, () => false).then(() => assert.fail('revoked grant accepted'), () => {});
  assert.equal(f.starts(), 0);

  // HTTP adapter: no redirect/retry, local-only cleartext, bounded generic errors and explicit cancellation.
  let requests = 0, captured;
  const load = createLoader({ stubs: { '@kit.NetworkKit': { http: {
    RequestMethod: { POST: 'POST' }, HttpDataType: { STRING: 0 }, createHttp: () => ({
      request: async (url, options) => { requests++; captured = options; return { responseCode: 302, result: 'secret-provider-body' }; },
      destroy() {}
    })
  } } } });
  const api = load(path.join(root, 'ExternalAgentHttp.ets'));
  assert.ok(api.validAgentConfig({ endpoint: 'http://127.0.0.1:18768/v1', token: 'x'.repeat(24) }));
  for (const endpoint of ['http://10.0.0.1:18768/v1', 'https://x/v1?q=secret', 'https://user:pass@x/v1', 'https://x:0/v1']) {
    assert.equal(api.validAgentConfig({ endpoint, token: 'x'.repeat(24) }), false);
  }
  f = fixture();
  await assert.rejects(new api.ExternalAgentHttp().create(f.grant, 'question', { endpoint: 'https://agent.test/v1', token: 'x'.repeat(24) }),
    error => !error.message.includes('secret-provider-body'));
  assert.equal(requests, 1); assert.equal(captured.maxRedirects, 0); assert.equal(captured.usingCache, false);

  let stored = JSON.stringify([{ id: 'interrupted-test', host: 'test-host', fingerprint: 'SHA256:synthetic', service: 'demo.service',
    state: 'running', summary: 'pending', evidence: [] }]);
  let flushFails = false;
  const journalLoad = createLoader({ stubs: { '@kit.ArkData': { preferences: { getPreferences: async () => ({
    get: async () => stored, put: async (_key, value) => { stored = value; }, flush: async () => { if (flushFails) throw Error('synthetic storage failure'); }
  }) } } } });
  const { AgentJournalStore } = journalLoad(path.join(root, 'AgentJournalStore.ets'));
  const journal = await AgentJournalStore.open({});
  assert.equal(journal.list()[0].state, 'interrupted', 'opening a pending task must never resume it');
  const detached = journal.list(); detached[0].summary = 'mutated';
  assert.notEqual(journal.list()[0].summary, 'mutated');
  flushFails = true;
  await assert.rejects(journal.save({ ...detached[0], id: 'new' }), /无法保存/);
  assert.equal(journal.list()[0].id, 'interrupted-test', 'failed flush must not publish an in-memory success');
  console.log('PASS external Agent: scoped grant, full loop, local verification, redaction, journals, cancellation, fencing, no replay and bounded HTTP');
})().catch(error => { console.error(error); process.exitCode = 1; });
