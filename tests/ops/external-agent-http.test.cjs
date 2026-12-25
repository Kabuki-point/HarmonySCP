// Real ArkTS business modules + HTTP client -> external Python Agent process.
// Only HarmonyOS NetworkKit and native SSH are replaced on macOS. No UI or device success is claimed.
const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const root = path.resolve(__dirname, '../../entry/src/main/ets/ops');
const scenario = process.env.HARMONY_AGENT_TEST_SCENARIO || 'normal';
let active = scenario === 'already-active', connected = true, starts = 0, request, tick = 0, consumed = false;
const events = [], recoveryRecords = [], agentRecords = [];
const health = scenario === 'health503' ? '503' : '200';
const native = {
  status: () => ({ state: connected ? 'connected' : 'idle', connectionId: 7, fingerprint: 'SHA256:synthetic' }),
  configureRecovery: (service, id) => service === 'demo.service' && id === 7,
  prepareRecovery: (service, fingerprint, id) => service === 'demo.service' && fingerprint === 'SHA256:synthetic' && id === 7 ? 'one-use-synthetic-token' : '',
  startExec: (kind, argument, requestId, connectionId) => {
    events.push(kind);
    let output;
    if (kind === 'monitor') {
      tick += 100;
      output = `__OS__\nLinux\n__CPU__\ncpu ${100 + tick} 0 100 ${800 + tick} 0 0 0 0 100 0\n` +
        `__MEM__\nMemTotal: 1000000 kB\nMemAvailable: 600000 kB\n__NET__\neth0: ${1000 + tick} 0 0 0 0 0 0 0 ${2000 + tick} 0 0 0 0 0 0 0\n`;
    } else if (kind === 'disks') output = '__DISKS__\n/dev/vda1 10000 8000 2000 80% /\n';
    else if (kind === 'service') output = `Id=demo.service\nLoadState=loaded\nCanStart=yes\nActiveState=${active ? 'active' : 'inactive'}\nSubState=${active ? 'running' : 'dead'}\nResult=success\n`;
    else if (kind === 'health') output = health + '\n';
    else if (kind === 'logs') output = 'demo.service stopped cleanly by test operator. No configuration changes needed. password=synthetic-secret\n';
    else if (kind === 'processes') output = '__CPU_PROCESSES__\n1 0.1 0.2 systemd\n__MEMORY_PROCESSES__\n1 0.1 0.2 systemd\n';
    else return false;
    request = { state: 'done', output, requestId, connectionId, exitCode: 0, message: '', sampledAt: Date.now() };
    return true;
  },
  startRecovery: (token, requestId, connectionId) => {
    if (token !== 'one-use-synthetic-token' || consumed) return false;
    consumed = true; starts++; active = true; events.push('start');
    if (scenario === 'dropped-after-start') connected = false;
    request = { state: 'done', output: '__RECOVERY__\nstart_requested\n', requestId, connectionId, exitCode: 0, message: '', sampledAt: Date.now() };
    return true;
  },
  execStatus: () => request,
  cancelExec: () => {}
};
const network = { http: {
  RequestMethod: { POST: 'POST' }, HttpDataType: { STRING: 0 }, createHttp: () => {
    const controller = new AbortController();
    return { request: async (url, options) => {
      const timer = setTimeout(() => controller.abort(), options.readTimeout);
      try {
        const response = await fetch(url, { method: options.method, headers: options.header, body: options.extraData,
          signal: controller.signal, redirect: 'manual' });
        const result = await response.text();
        assert.ok(result.length <= options.maxLimit, 'HTTP response exceeds client cap');
        return { responseCode: response.status, result };
      } finally { clearTimeout(timer); }
    }, destroy: () => controller.abort() };
  }
} };

(async () => {
  const load = createLoader({ stubs: { 'libentry.so': { default: native }, '@kit.NetworkKit': network } });
  const { monitorStore } = load(path.join(root, 'MonitorStore.ets'));
  monitorStore.setContext(7, 'test-host', 'SHA256:synthetic');
  const { RecoveryController } = load(path.join(root, 'RecoveryController.ets'));
  const { ExternalAgentEngine } = load(path.join(root, 'ExternalAgentEngine.ets'));
  const { ExternalAgentHttp } = load(path.join(root, 'ExternalAgentHttp.ets'));
  const { ExternalAgentTools } = load(path.join(root, 'ExternalAgentTools.ets'));
  const recovery = new RecoveryController(7, 'test-host', 'SHA256:synthetic', {
    save: async record => { events.push('journal'); recoveryRecords.push(JSON.parse(JSON.stringify(record))); }
  }, () => {});
  const engine = new ExternalAgentEngine(new ExternalAgentHttp(), new ExternalAgentTools(), recovery, {
    save: async record => agentRecords.push(JSON.parse(JSON.stringify(record)))
  });
  const grant = { id: 'http-test-' + Date.now(), connectionId: 7, host: 'test-host', fingerprint: 'SHA256:synthetic',
    service: 'demo.service', healthUrl: 'http://127.0.0.1:8080/health', expiresAt: Date.now() + 119000, maxStarts: 1 };
  const updates = [];
  await engine.run(grant, '隔离测试环境中 demo.service 被人工停止。请调查状态和近期日志；证据支持且符合授权时启动一次，随后复查。不要提权或修改配置。',
    { endpoint: process.env.HARMONY_AGENT_TEST_URL, token: process.env.HARMONY_AGENT_TEST_TOKEN }, value => updates.push(value));
  const final = agentRecords.at(-1);
  assert.ok(events.includes('monitor') && events.includes('service'), 'real monitor and service adapters must run');
  if (scenario === 'already-active') {
    assert.equal(starts, 0); assert.equal(final.state, 'done'); assert.match(final.summary, /健康检查通过/);
  } else if (scenario === 'dropped-after-start') {
    assert.equal(starts, 1); assert.equal(final.outcome, 'unverified'); assert.match(recoveryRecords.at(-1).outcome, /待核实/);
  } else {
    assert.equal(starts, 1, 'Agent must decide to recover once in this controlled inactive-service scenario');
    assert.equal(final.state, 'done', final.summary);
    assert.equal(events[events.indexOf('start') - 1], 'journal', 'recovery record must precede start');
    assert.equal(final.outcome, scenario === 'health503' ? 'health_failed' : 'recovered');
    assert.ok(events.includes('logs'), 'Agent should investigate the requested recent logs');
  }
  assert.ok(!JSON.stringify(agentRecords).includes('synthetic-secret'), 'logs must be redacted before HTTP/persistence');
  assert.equal(engine.isRunning(), false);
  console.log(JSON.stringify({ scenario, starts, outcome: final.outcome, tools: final.evidence.map(e => e.tool),
    cpuPercent: monitorStore.snapshot().cpuPercent, recoveryJournalEntries: recoveryRecords.length, state: final.state }));
})().catch(error => { console.error(error); process.exitCode = 1; });
