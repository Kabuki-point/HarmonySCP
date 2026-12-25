// Real Linux via existing OpenSSH identity/known_hosts; not HarmonyOS NAPI/device validation.
const assert = require('node:assert/strict');
const path = require('node:path');
const { spawn, execFileSync } = require('node:child_process');
const { createLoader } = require('./loader.cjs');
const root = path.resolve(__dirname, '../../entry/src/main/ets/ops');
const service = process.env.HARMONY_LINUX_TEST_SERVICE;
const fingerprint = process.env.HARMONY_LINUX_FINGERPRINT;
const target = process.env.HARMONY_LINUX_SSH_TARGET;
const healthUrl = process.env.HARMONY_LINUX_HEALTH_URL;
const scenario = process.env.HARMONY_AGENT_TEST_SCENARIO || 'normal';
assert.ok(/^harmony-scp-agent-test-[a-f0-9]+\.service$/.test(service));
let request, child, starts = 0, consumed = false;
const events = [], recoveryRecords = [], agentRecords = [];
const sshArgs = ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'HostKeyAlgorithms=ssh-ed25519', '-o', 'ConnectTimeout=5', target];
function start(kind, argument, requestId, connectionId) {
  if (child) return false;
  // This CLI is compiled from the actual product BuildReadCommand/BuildRecoveryCommand, not a shell template in the test.
  const command = execFileSync(process.env.HARMONY_LINUX_COMMAND_CLI, [kind, argument], { encoding: 'utf8' });
  request = { state: 'running', output: '', requestId, connectionId, exitCode: -1, sampledAt: 0, message: '' };
  const local = request;
  events.push(kind);
  child = spawn('/usr/bin/ssh', [...sshArgs, command], { stdio: ['ignore', 'pipe', 'pipe'] });
  let raw = '', errors = '';
  child.stdout.on('data', value => { raw += value.toString(); if (raw.length > 65536) child?.kill(); });
  child.stderr.on('data', value => { errors += value.toString(); if (errors.length > 65536) child?.kill(); });
  const timer = setTimeout(() => child?.kill(), 7500);
  child.on('error', () => { local.state = 'failed'; local.message = 'SSH transport unavailable'; });
  child.on('close', code => {
    clearTimeout(timer); child = undefined;
    Object.assign(local, { state: code === 0 ? 'done' : 'failed', exitCode: code === null ? -1 : code,
      output: (raw + errors).slice(0, 65536), sampledAt: Date.now(), message: code === 0 ? '' : 'SSH command failed' });
  });
  return true;
}
const native = {
  status: () => ({ state: 'connected', connectionId: 7, fingerprint }),
  configureRecovery: (value, id) => value === service && id === 7,
  prepareRecovery: (value, fp, id) => value === service && fp === fingerprint && id === 7 ? 'local-single-use-grant' : '',
  startExec: start,
  startRecovery: (token, requestId, connectionId) => {
    if (consumed || token !== 'local-single-use-grant') return false;
    consumed = true;
    const accepted = start('recover', service, requestId, connectionId);
    if (accepted) starts++;
    return accepted;
  },
  execStatus: () => request,
  cancelExec: () => { child?.kill(); }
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
  monitorStore.setContext(7, 'authorized-linux-test', fingerprint);
  const { RecoveryController } = load(path.join(root, 'RecoveryController.ets'));
  const { ExternalAgentEngine } = load(path.join(root, 'ExternalAgentEngine.ets'));
  const { ExternalAgentHttp } = load(path.join(root, 'ExternalAgentHttp.ets'));
  const { ExternalAgentTools } = load(path.join(root, 'ExternalAgentTools.ets'));
  const recovery = new RecoveryController(7, 'authorized-linux-test', fingerprint, {
    save: async record => { events.push('journal'); recoveryRecords.push(JSON.parse(JSON.stringify(record))); }
  }, () => {});
  const engine = new ExternalAgentEngine(new ExternalAgentHttp(), new ExternalAgentTools(), recovery, {
    save: async record => agentRecords.push(JSON.parse(JSON.stringify(record)))
  });
  const grant = { id: 'linux-test-' + Date.now(), connectionId: 7, host: 'authorized-linux-test', fingerprint,
    service, healthUrl, expiresAt: Date.now() + 119000, maxStarts: 1 };
  await engine.run(grant, '这是已授权隔离测试服务。请先调查该服务的状态和日志；若为 failed 且允许启动，用登记工具启动一次，再复查。不要操作其他服务、不要提权、不要修改配置。',
    { endpoint: process.env.HARMONY_AGENT_TEST_URL, token: process.env.HARMONY_AGENT_TEST_TOKEN }, () => {});
  const final = agentRecords.at(-1);
  assert.equal(final.state, 'done', final.summary);
  assert.equal(starts, scenario === 'normal' ? 1 : 0);
  assert.equal(final.outcome, scenario === 'normal' ? 'recovered' : (scenario === 'health503' ? 'health_failed' : 'already_active'));
  if (starts) assert.equal(events[events.indexOf('recover') - 1], 'journal');
  assert.ok(monitorStore.snapshot().sampledAt > 0);
  assert.equal(engine.isRunning(), false);
  console.log(JSON.stringify({scenario, starts, outcome: final.outcome, state: final.state, tools: final.evidence.map(e => e.tool),
    cpuPercent: monitorStore.snapshot().cpuPercent, recoveryJournalEntries: recoveryRecords.length, native: 'OpenSSH adapter with product command builders'}));
})().catch(error => { console.error(error); process.exitCode = 1; });
