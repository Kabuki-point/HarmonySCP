const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const file = path.resolve(__dirname, '../../entry/src/main/ets/ops/OpsTransport.ets');

async function main() {
  let now = 1700000000000;
  let request = 0;
  let connection = 12;
  let fingerprint = 'SHA256:synthetic';
  let mode = 'done';
  let accepted = true;
  let resultReads = 0;
  let cancellation = [];
  const ssh = {
    status: () => ({ state: 'connected', connectionId: connection, fingerprint }),
    startExec: (_kind, _argument, id) => { request = id; resultReads = 0; return accepted; },
    startRecovery: (_token, id) => { request = id; resultReads = 0; return accepted; },
    cancelExec: (id, connectionId) => { cancellation.push([id, connectionId]); },
    execStatus: () => {
      resultReads++;
      if (mode === 'switch') fingerprint = 'SHA256:changed';
      return { requestId: mode === 'old-id' ? request - 1 : request, connectionId: connection,
        state: mode === 'done' || mode === 'cancelled' ? mode : 'running',
        output: 'synthetic', exitCode: 0, sampledAt: now, message: '' };
    }
  };
  class FakeDate extends Date { static now() { return now; } }
  const transport = createLoader({ stubs: { 'libentry.so': { default: ssh } },
    globals: { Date: FakeDate, setTimeout: callback => { now += 1000; queueMicrotask(callback); return 1; } }
  })(file).opsTransport;
  const first = await transport.exec('monitor', '', connection);
  assert.equal(first.requestId, 1);
  assert.equal(transport.busy(), false);
  const recovered = await transport.recover('synthetic-confirmation', connection);
  assert.equal(recovered.requestId, 2, 'recovery shares the same request sequence');
  accepted = false;
  await assert.rejects(transport.exec('monitor', '', connection), /当前 SSH 忙/);
  assert.equal(transport.busy(), false);
  accepted = true;
  mode = 'switch';
  await assert.rejects(transport.exec('monitor', '', connection), /旧结果已丢弃/);
  assert.equal(cancellation.length, 1, 'changed fingerprint cancels the old request');
  mode = 'old-id';
  await assert.rejects(transport.exec('monitor', '', connection), /超时/);
  assert.ok(resultReads > 1, 'a stale request id is never accepted as the new result');
  assert.equal(cancellation.length, 2);
  assert.equal(transport.busy(), false);
  mode = 'cancelled';
  assert.equal((await transport.exec('monitor', '', connection)).state, 'cancelled');
  console.log('PASS transport: request ownership, recovery arbitration, fingerprint fencing, stale-result timeout');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
