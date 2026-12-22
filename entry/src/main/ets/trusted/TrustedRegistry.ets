// Trusted server registry entries only hold identity data: alias, address, port,
// host fingerprint digest and the last confirmed time. Never store credentials.
export interface TrustedServer {
  alias: string;
  host: string;
  port: number;
  fingerprint: string;
  confirmedAt: number;
}

export type TrustedMatch = 'none' | 'match' | 'mismatch';

const MAX_ENTRIES: number = 50;
const MAX_ALIAS: number = 64;
const MAX_HOST: number = 255;
const MAX_FINGERPRINT: number = 128;

export function normalizeHost(host: string): string {
  return host.trim().toLowerCase();
}

export function validTrustedTarget(host: string, port: number): boolean {
  const normalized = normalizeHost(host);
  return normalized.length > 0 && normalized.length <= MAX_HOST && Number.isInteger(port) &&
    port >= 1 && port <= 65535;
}

export function validTrustedFingerprint(fingerprint: string): boolean {
  const value = fingerprint.trim();
  return value.startsWith('SHA256:') && value.length > 'SHA256:'.length && value.length <= MAX_FINGERPRINT;
}

export function trustedKey(host: string, port: number): string {
  return normalizeHost(host) + ':' + port;
}

export function findTrusted(entries: TrustedServer[], host: string, port: number): TrustedServer | undefined {
  const normalized = normalizeHost(host);
  for (let i = 0; i < entries.length; i++) {
    if (entries[i].host === normalized && entries[i].port === port) {
      return entries[i];
    }
  }
  return undefined;
}

export function matchTrusted(entries: TrustedServer[], host: string, port: number, fingerprint: string): TrustedMatch {
  const entry = findTrusted(entries, host, port);
  if (entry === undefined) {
    return 'none';
  }
  return entry.fingerprint === fingerprint.trim() ? 'match' : 'mismatch';
}

function cleanAlias(alias: string, host: string, port: number): string {
  const trimmed = alias.trim();
  if (trimmed.length === 0) {
    return host + ':' + port;
  }
  return trimmed.length > MAX_ALIAS ? trimmed.substring(0, MAX_ALIAS) : trimmed;
}

// Callers must only invoke this after the user explicitly chose to register the server
// or explicitly confirmed replacing a changed fingerprint.
export function withTrustedEntry(entries: TrustedServer[], host: string, port: number, fingerprint: string,
  alias: string, confirmedAt: number): TrustedServer[] {
  const normalizedHost = normalizeHost(host);
  const value = fingerprint.trim();
  if (!validTrustedTarget(normalizedHost, port) || !validTrustedFingerprint(value)) {
    return entries.slice();
  }
  const existing = findTrusted(entries, normalizedHost, port);
  let finalAlias = normalizedHost + ':' + port;
  if (alias.trim().length > 0) {
    finalAlias = cleanAlias(alias, normalizedHost, port);
  } else if (existing !== undefined) {
    finalAlias = existing.alias;
  }
  const next: TrustedServer[] = [];
  next.push({
    alias: finalAlias, host: normalizedHost, port: port, fingerprint: value,
    confirmedAt: Number.isFinite(confirmedAt) && confirmedAt > 0 ? confirmedAt : 0
  });
  for (let i = 0; i < entries.length; i++) {
    const item = entries[i];
    if (item.host === normalizedHost && item.port === port) {
      continue;
    }
    next.push(item);
  }
  return next.slice(0, MAX_ENTRIES);
}

export function withoutTrustedEntry(entries: TrustedServer[], host: string, port: number): TrustedServer[] {
  const normalizedHost = normalizeHost(host);
  const next: TrustedServer[] = [];
  for (let i = 0; i < entries.length; i++) {
    const item = entries[i];
    if (item.host === normalizedHost && item.port === port) {
      continue;
    }
    next.push(item);
  }
  return next;
}

interface ParsedTrustedServer {
  alias?: string;
  host?: string;
  port?: number;
  fingerprint?: string;
  confirmedAt?: number;
}

// Invalid or corrupt entries are dropped instead of blocking connection attempts.
export function parseTrustedServers(raw: string): TrustedServer[] {
  let parsed: ParsedTrustedServer[] = [];
  try {
    parsed = JSON.parse(raw) as ParsedTrustedServer[];
  } catch (error) {
    return [];
  }
  if (!Array.isArray(parsed)) {
    return [];
  }
  const entries: TrustedServer[] = [];
  for (let i = 0; i < parsed.length; i++) {
    const item = parsed[i];
    if (item === undefined || item === null || typeof item !== 'object') {
      continue;
    }
    const host = typeof item.host === 'string' ? normalizeHost(item.host) : '';
    const port = typeof item.port === 'number' ? item.port : 0;
    const fingerprint = typeof item.fingerprint === 'string' ? item.fingerprint.trim() : '';
    const alias = typeof item.alias === 'string' ? item.alias : '';
    const confirmedAt = typeof item.confirmedAt === 'number' && Number.isFinite(item.confirmedAt) ?
      item.confirmedAt : 0;
    if (!validTrustedTarget(host, port) || !validTrustedFingerprint(fingerprint)) {
      continue;
    }
    if (findTrusted(entries, host, port) !== undefined) {
      continue;
    }
    entries.push({
      alias: cleanAlias(alias, host, port), host: host, port: port, fingerprint: fingerprint,
      confirmedAt: confirmedAt > 0 ? confirmedAt : 0
    });
    if (entries.length >= MAX_ENTRIES) {
      break;
    }
  }
  return entries;
}

export function serializeTrustedServers(entries: TrustedServer[]): string {
  return JSON.stringify(entries);
}
