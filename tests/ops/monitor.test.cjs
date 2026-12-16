const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const source = name => path.resolve(__dirname, '../../entry/src/main/ets/ops/' + name + '.ets');
const parser = createLoader()(source('MonitorParser'));

function raw(tick = 0, memory = 'MemTotal: 1000 kB\nMemAvailable: 600 kB\nMemFree: 20 kB') {
  return '__OS__\nLinux\n__CPU__\ncpu ' + (100 + tick) + ' 0 100 ' + (800 + tick) +
    ' 0 0 0 0 100 0\n__MEM__\n' + memory + '\n__NET__\n' +
    'Inter-| Receive | Transmit\neth0: ' + (1000 + tick * 10) + ' 0 0 0 0 0 0 0 ' +
    (2000 + tick * 5) + ' 0 0 0 0 0 0 0\n';
}

async function main() {
  const first = parser.parseMonitor(raw());
  const next = parser.parseMonitor(raw(100));
  assert.equal(first.cpu.total, 1000, 'guest counters must not be double counted');
  assert.equal(parser.cpuPercent(undefined, first.cpu), undefined, 'first sample has no CPU percentage');
  assert.equal(parser.cpuPercent(first.cpu, next.cpu), 50);
  assert.equal(parser.cpuPercent(next.cpu, first.cpu), undefined, 'counter reset makes a gap');
  assert.equal(first.memoryAvailableBytes, 614400, 'MemAvailable takes priority over MemFree');
  assert.equal(first.memoryTotalBytes, 1024000);
  const fallback = parser.parseMonitor(raw(0, 'MemTotal: 1000 kB\nMemFree: 20 kB\nBuffers: 30 kB\nCached: 50 kB'));
  assert.equal(fallback.memoryAvailableBytes, 102400);
  const partial = parser.parseMonitor(raw().replace('cpu 100', 'cpu invalid'));
  assert.equal(partial.cpu, undefined);
  assert.equal(partial.memoryAvailableBytes, 614400, 'one metric failure preserves valid cards');
  assert.equal(parser.parseMonitor(raw(0, 'MemTotal: 1000 kB\nMemAvailable: 2000 kB')).memoryAvailableBytes,
    undefined, 'invalid available memory is not plotted');

  const rates = parser.networkRates(first.networkCounters, next.networkCounters, 2500);
  assert.equal(rates[0].rxBytesPerSecond, 400, 'rate uses actual interval');
  assert.equal(rates[0].txBytesPerSecond, 200);
  assert.equal(parser.networkRates(next.networkCounters, first.networkCounters, 5000)[0].rxBytesPerSecond,
    undefined, 'reset is not a negative or huge spike');
  assert.equal(parser.networkRates(first.networkCounters, [], 5000)[0].rxBytesPerSecond, undefined,
    'disappearing interface has a gap');
  assert.equal(parser.networkRates(first.networkCounters, next.networkCounters, 60000)[0].rxBytesPerSecond,
    undefined, 'interruption does not produce a false continuous rate');
  const disks = parser.parseDisks('__DISKS__\nFilesystem 1024-blocks Used Available Capacity Mounted on\n' +
    '/dev/vda1 10000 8000 2000 80% /\n/dev/vdb1 20000 5000 15000 25% /srv/data with spaces\n');
  assert.equal(disks.length, 2);
  assert.equal(disks[1].mount, '/srv/data with spaces');
  assert.equal(disks[1].availableBytes, 15360000);

  let now = 1700000000000;
  let tick = 0;
  let connected = true;
  let context = 7;
  let fail = false;
  let pending = null;
  const native = { status: () => ({ state: connected ? 'connected' : 'idle', connectionId: context,
    fingerprint: 'SHA256:synthetic' }) };
  const transport = {
    busy: () => false, cancel: () => {},
    exec: async kind => {
      if (pending) await pending;
      return { state: fail ? 'failed' : 'done', sampledAt: now, message: fail ? 'exec denied' : '',
        output: kind === 'monitor' ? raw(tick) : '__DISKS__\n/dev/vda1 10000 8000 2000 80% /\n' };
    }
  };
  class FakeDate extends Date { static now() { return now; } }
  const store = createLoader({ stubs: { 'libentry.so': { default: native }, './OpsTransport': { opsTransport: transport } },
    globals: { Date: FakeDate } })(source('MonitorStore')).monitorStore;
  store.setContext(7, 'synthetic-host', 'SHA256:synthetic');
  await store.sampleNow();
  assert.equal(store.snapshot().cpuPercent, undefined);
  assert.equal(store.trend(60).samples.length, 1);
  now += 5000; tick += 100;
  await store.sampleNow();
  assert.equal(store.snapshot().cpuPercent, 50);
  assert.equal(store.trend(60).availableFrom, now - 5000, 'history starts at first actual sample');
  fail = true; now += 5000;
  await store.sampleNow();
  assert.equal(store.trend(60).samples.at(-1).gap, true);
  fail = false; now += 5000; tick += 100;
  await store.sampleNow();
  assert.equal(store.snapshot().cpuPercent, undefined, 'resume establishes fresh baseline');
  for (let i = 0; i < 800; i++) {
    now += 5000; tick += 100;
    await store.sampleNow();
  }
  const trend = store.trend(60);
  assert.ok(trend.samples.length <= 721, 'history has a hard capacity');
  assert.ok(trend.samples.every(item => item.timestamp >= now - 3600000), 'history is at most one hour');
  assert.ok(trend.diskSamples.length <= 121, 'disk history has a hard capacity');
  const detached = store.snapshot();
  detached.disks[0].mount = 'changed';
  assert.equal(store.snapshot().disks[0].mount, '/', 'snapshot does not expose mutable evidence');

  let resolvePending;
  pending = new Promise(resolve => { resolvePending = resolve; });
  const late = store.sampleNow();
  context = 8;
  store.setContext(8, 'other-synthetic-host', 'SHA256:synthetic');
  resolvePending();
  await late;
  assert.equal(store.snapshot().sampledAt, 0, 'old connection result is discarded');
  assert.equal(store.trend(60).samples.length, 0, 'host switch does not inherit old history');
  console.log('PASS monitor: CPU/memory/disks/network, gaps, one-hour capacity, session fencing');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
