const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');

function fixture(options = {}) {
  let connection = { state: 'connected', connectionId: 7, fingerprint: 'SHA256:synthetic' };
  let reads = 0;
  const calls = [];
  const records = [];
  const native = {
    status: () => connection,
    configureRecovery: (service, id) => id === connection.connectionId,
    prepareRecovery: () => 'synthetic-one-use-token'
  };
  const transport = {
    exec: async (kind, argument, id) => {
      calls.push([kind, argument, id]);
      if (kind === 'health') return { state: 'done', output: options.health || '200' };
      reads++;
      return { state: 'done', output: 'LoadState=loaded\nCanStart=yes\nActiveState=' +
        (options.alreadyActive || reads > 1 ? 'active' : 'inactive') + '\n', message: '' };
    },
    recover: async (token, id) => {
      calls.push(['recover', token, id]);
      if (options.execute) await options.execute();
      return { state: 'done', output: '', message: '' };
    }
  };
  const load = createLoader({ stubs: { 'libentry.so': { default: native }, './OpsTransport': { opsTransport: transport } } });
  const api = load(path.resolve(__dirname, '../../entry/src/main/ets/ops/RecoveryController.ets'));
  const controller = new api.RecoveryController(7, 'test-host', connection.fingerprint,
    { save: async record => {
      if (options.storageFails) throw Error('synthetic storage failure');
      records.push(JSON.parse(JSON.stringify(record)));
    } }, () => {});
  return { api, controller, calls, records, setConnection: value => { connection = value; } };
}

(async () => {
  let f = fixture();
  assert.equal(f.api.validRecoveryService('demo.service'), true);
  assert.equal(f.api.validRecoveryService('demo.service; id'), false);
  assert.equal(f.api.validHealthUrl('http://127.0.0.1:8080/health'), true);
  assert.equal(f.api.validHealthUrl('http://169.254.169.254/credentials'), false);
  assert.equal(f.api.validHealthUrl('http://127.0.0.1:0/health'), false);
  assert.equal(f.api.validHealthUrl('http://127.0.0.1:8080/health;id'), false);
  await f.controller.propose('demo.service', '');
  assert.equal(f.controller.snapshot().state, 'confirm');
  f.controller.cancel();
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 0, 'cancel must not dispatch');

  let release;
  f = fixture({ execute: () => new Promise(resolve => { release = resolve; }) });
  await f.controller.propose('demo.service', 'http://127.0.0.1:8080/health');
  const confirmation = f.controller.confirm();
  await new Promise(resolve => setImmediate(resolve));
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 1, 'double click must dispatch once');
  assert.match(f.records[0].outcome, /待核实/, 'journal must precede dispatch');
  release();
  await confirmation;
  assert.match(f.controller.snapshot().message, /业务已恢复/);

  f = fixture({ health: '503' });
  await f.controller.propose('demo.service', 'http://127.0.0.1:8080/health');
  await f.controller.confirm();
  assert.match(f.controller.snapshot().message, /服务已启动.*健康检查未通过/);

  f = fixture();
  await f.controller.propose('demo.service', '');
  await f.controller.confirm();
  assert.match(f.controller.snapshot().message, /未配置健康检查.*仍待核实/);

  f = fixture({ alreadyActive: true });
  await f.controller.propose('demo.service', '');
  assert.equal(f.controller.snapshot().state, 'done');
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 0);

  f = fixture();
  await f.controller.propose('demo.service', '');
  f.setConnection({ state: 'connected', connectionId: 8, fingerprint: 'SHA256:synthetic' });
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 0, 'reconnect invalidates confirmation');

  f = fixture();
  await f.controller.propose('demo.service', '');
  f.controller.snapshot().expiresAt = Date.now() - 1;
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 0, 'expired confirmation rejected');

  f = fixture({ storageFails: true });
  await f.controller.propose('demo.service', '');
  await f.controller.confirm();
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 0, 'storage failure cannot dispatch');

  f = fixture({ execute: () => new Promise(resolve => { release = resolve; }) });
  await f.controller.propose('demo.service', '');
  const interrupted = f.controller.confirm();
  await new Promise(resolve => setImmediate(resolve));
  f.setConnection({ state: 'idle', connectionId: 7, fingerprint: 'SHA256:synthetic' });
  release();
  await interrupted;
  assert.match(f.records.at(-1).outcome, /待核实/);
  const pending = f.records.at(-1);
  f.setConnection({ state: 'connected', connectionId: 7, fingerprint: 'SHA256:synthetic' });
  await f.controller.recheck(pending);
  assert.equal(f.calls.filter(x => x[0] === 'recover').length, 1, 'recheck must never replay');
  console.log('PASS recovery: cancel, once, expiry, connection fence, journal, health, interruption and read-only recheck');
})().catch(error => { console.error(error); process.exitCode = 1; });
