const assert = require('node:assert/strict');
const path = require('node:path');
const { createLoader } = require('./loader.cjs');
const registry = createLoader()(path.resolve(__dirname, '../../entry/src/main/ets/trusted/TrustedRegistry.ets'));

const FP_A = 'SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA';
const FP_B = 'SHA256:BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB';

async function main() {
  assert.equal(registry.matchTrusted([], '192.0.2.1', 22, FP_A), 'none');
  assert.equal(registry.validTrustedFingerprint(FP_A), true);
  assert.equal(registry.validTrustedFingerprint('SHA256:'), false);
  assert.equal(registry.validTrustedFingerprint('md5:abc'), false);
  assert.equal(registry.validTrustedTarget('', 22), false);
  assert.equal(registry.validTrustedTarget('192.0.2.1', 0), false);
  assert.equal(registry.validTrustedTarget('192.0.2.1', 65536), false);

  let entries = [];
  entries = registry.withTrustedEntry(entries, ' 192.0.2.1 ', 22, FP_A, ' 实验室 ', 1000);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].alias, '实验室');
  assert.equal(entries[0].host, '192.0.2.1');
  assert.equal(entries[0].port, 22);
  assert.equal(entries[0].fingerprint, FP_A);
  assert.equal(entries[0].confirmedAt, 1000);
  assert.equal(registry.matchTrusted(entries, '192.0.2.1', 22, FP_A), 'match');
  assert.equal(registry.matchTrusted(entries, '192.0.2.1', 2222, FP_A), 'none', 'port is part of the key');
  assert.equal(registry.matchTrusted(entries, '192.0.2.2', 22, FP_A), 'none');
  assert.equal(registry.matchTrusted(entries, '192.0.2.1', 22, FP_B), 'mismatch');

  // Empty alias falls back to host:port; replacing a fingerprint keeps the old alias.
  entries = registry.withTrustedEntry(entries, '192.0.2.1', 22, FP_B, '', 2000);
  assert.equal(entries.length, 1, 'same host and port replaces the entry instead of duplicating');
  assert.equal(entries[0].fingerprint, FP_B);
  assert.equal(entries[0].alias, '实验室');
  assert.equal(entries[0].confirmedAt, 2000);

  entries = registry.withTrustedEntry(entries, '192.0.2.3', 2222, FP_A, '', 0);
  assert.equal(entries[0].alias, '192.0.2.3:2222', 'empty alias defaults to address:port');
  assert.equal(entries[1].host, '192.0.2.1', 'newest entry comes first');
  assert.equal(entries[1].alias, '实验室');

  // Invalid input is rejected without dropping existing entries.
  const unchanged = registry.withTrustedEntry(entries, '192.0.2.4', 22, 'bad', 'x', 1);
  assert.equal(unchanged.length, entries.length);
  assert.equal(registry.withTrustedEntry(entries, '', 22, FP_A, 'x', 1).length, entries.length);

  // Long alias is bounded.
  const longAlias = 'x'.repeat(200);
  const bounded = registry.withTrustedEntry([], '192.0.2.5', 22, FP_A, longAlias, 5);
  assert.equal(bounded[0].alias.length, 64);

  // Removing one entry keeps the others and is idempotent.
  const removed = registry.withoutTrustedEntry(entries, '192.0.2.1', 22);
  assert.equal(removed.length, 1);
  assert.equal(removed[0].host, '192.0.2.3');
  assert.equal(registry.withoutTrustedEntry(removed, '192.0.2.1', 22).length, 1);

  // Persistence round-trip and corrupt-data handling.
  const raw = registry.serializeTrustedServers(entries);
  const roundTrip = registry.parseTrustedServers(raw);
  assert.equal(roundTrip.length, entries.length);
  assert.equal(JSON.stringify(roundTrip), JSON.stringify(entries));
  assert.equal(registry.parseTrustedServers('not json').length, 0);
  assert.equal(registry.parseTrustedServers('{}').length, 0);
  assert.equal(registry.parseTrustedServers('null').length, 0);
  const messy = JSON.stringify([
    null, 123, { host: '192.0.2.9', port: 22, fingerprint: 'bad' },
    { host: '192.0.2.9', port: 22, fingerprint: FP_A, alias: 'ok', confirmedAt: 7 },
    { host: '192.0.2.9', port: 22, fingerprint: FP_B, alias: 'duplicate' }
  ]);
  const cleaned = registry.parseTrustedServers(messy);
  assert.equal(cleaned.length, 1, 'invalid and duplicate entries are dropped');
  assert.equal(cleaned[0].alias, 'ok');

  // Registry never stores credential fields even if a persisted blob contains them.
  const withSecrets = JSON.stringify([{ host: '192.0.2.6', port: 22, fingerprint: FP_A, alias: 'a',
    confirmedAt: 1, password: 'secret', privateKey: 'key' }]);
  const scrubbed = registry.parseTrustedServers(withSecrets);
  assert.equal(Object.keys(scrubbed[0]).sort().join(','), 'alias,confirmedAt,fingerprint,host,port');

  console.log('PASS trusted registry: match/mismatch, normalization, replace, bound, corrupt data, no credentials');
}

main().catch(error => { console.error(error); process.exit(1); });
