import { CpuCounter, NetworkCounter, NetworkRate, DiskMetric, ParsedMonitor } from './MonitorModels';

function natural(value: string): number | undefined {
  if (!/^\d+$/.test(value)) return undefined;
  const number = Number(value);
  return Number.isSafeInteger(number) && number >= 0 ? number : undefined;
}

function section(output: string, marker: string): string[] {
  const lines = output.split('\n');
  const selected: string[] = [];
  let active: boolean = false;
  for (const raw of lines) {
    const line = raw.trim();
    if (/^__[A-Z]+__$/.test(line)) {
      active = line === marker;
    } else if (active && line.length > 0) {
      selected.push(line);
    }
  }
  return selected;
}

function cpuCounter(lines: string[]): CpuCounter | undefined {
  for (const line of lines) {
    const fields = line.split(/\s+/);
    if (fields[0] !== 'cpu' || fields.length < 5) continue;
    const values: number[] = [];
    // Guest counters already belong to user/nice, so include only user through steal.
    for (let i = 1; i < Math.min(9, fields.length); i++) {
      const value = natural(fields[i]);
      if (value === undefined) return undefined;
      values.push(value);
    }
    const total = values.reduce((sum: number, value: number) => sum + value, 0);
    if (!Number.isSafeInteger(total)) return undefined;
    return { total: total, idle: values[3] + (values.length > 4 ? values[4] : 0) };
  }
  return undefined;
}

function memValue(lines: string[], field: string): number | undefined {
  for (const line of lines) {
    const parts = line.split(/\s+/);
    if (parts[0] !== field + ':' || parts.length < 3 || parts[2] !== 'kB') continue;
    const value = natural(parts[1]);
    if (value !== undefined && Number.isSafeInteger(value * 1024)) return value * 1024;
  }
  return undefined;
}

function networkCounters(lines: string[]): NetworkCounter[] {
  const counters: NetworkCounter[] = [];
  for (const line of lines) {
    const separator = line.indexOf(':');
    if (separator <= 0) continue;
    const name = line.substring(0, separator).trim();
    const fields = line.substring(separator + 1).trim().split(/\s+/);
    if (!/^[A-Za-z0-9_.:@-]{1,64}$/.test(name) || fields.length < 16) continue;
    const received = natural(fields[0]);
    const transmitted = natural(fields[8]);
    if (received !== undefined && transmitted !== undefined && counters.length < 128) {
      counters.push({ name: name, received: received, transmitted: transmitted });
    }
  }
  return counters;
}

export function parseMonitor(output: string): ParsedMonitor {
  const cpu = cpuCounter(section(output, '__CPU__'));
  const memory = section(output, '__MEM__');
  const total = memValue(memory, 'MemTotal');
  let available = memValue(memory, 'MemAvailable');
  if (available === undefined) {
    const free = memValue(memory, 'MemFree');
    const buffers = memValue(memory, 'Buffers');
    const cached = memValue(memory, 'Cached');
    if (free !== undefined && buffers !== undefined && cached !== undefined) available = free + buffers + cached;
  }
  if (available !== undefined && !Number.isSafeInteger(available)) available = undefined;
  if (available !== undefined && total !== undefined && available > total) available = undefined;
  const networks = networkCounters(section(output, '__NET__'));
  const errors: string[] = [];
  const linux = section(output, '__OS__').some((line: string) => line === 'Linux');
  if (!linux) errors.push('首版仅支持 Linux /proc 指标，请核对主机系统及 exec 权限');
  if (!cpu) errors.push('无法读取 CPU 计数；其余指标继续更新');
  if (total === undefined || total <= 0 || available === undefined) errors.push('无法读取可用内存或总内存');
  if (networks.length === 0) errors.push('无法读取网络接口计数');
  return {
    linux: linux, cpu: cpu, memoryAvailableBytes: available,
    memoryTotalBytes: total !== undefined && total > 0 ? total : undefined,
    networkCounters: networks, errors: errors
  };
}

export function cpuPercent(previous: CpuCounter | undefined, current: CpuCounter | undefined): number | undefined {
  if (!previous || !current) return undefined;
  const total = current.total - previous.total;
  const idle = current.idle - previous.idle;
  if (total <= 0 || idle < 0 || idle > total) return undefined;
  return (total - idle) / total * 100;
}

export function networkRates(previous: NetworkCounter[], current: NetworkCounter[], elapsedMs: number): NetworkRate[] {
  const rates: NetworkRate[] = [];
  for (const counter of current) {
    const old = previous.find((item: NetworkCounter) => item.name === counter.name);
    let rx: number | undefined = undefined;
    let tx: number | undefined = undefined;
    if (old && elapsedMs > 0 && elapsedMs <= 15000 && counter.received >= old.received &&
      counter.transmitted >= old.transmitted) {
      rx = (counter.received - old.received) * 1000 / elapsedMs;
      tx = (counter.transmitted - old.transmitted) * 1000 / elapsedMs;
    }
    rates.push({ name: counter.name, rxBytesPerSecond: rx, txBytesPerSecond: tx });
  }
  // A disappearing interface remains visible for one sample as a gap.
  for (const old of previous) {
    if (!current.some((item: NetworkCounter) => item.name === old.name)) {
      rates.push({ name: old.name, rxBytesPerSecond: undefined, txBytesPerSecond: undefined });
    }
  }
  return rates;
}

export function parseDisks(output: string): DiskMetric[] {
  const disks: DiskMetric[] = [];
  const lines = section(output, '__DISKS__');
  for (const line of lines) {
    const match = /^(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+(.+)$/.exec(line);
    if (!match) continue;
    const blocks = natural(match[2]);
    const available = natural(match[4]);
    const used = natural(match[5]);
    if (blocks === undefined || available === undefined || used === undefined || blocks === 0 ||
      !Number.isSafeInteger(blocks * 1024) || !Number.isSafeInteger(available * 1024) || available > blocks) continue;
    if (disks.length < 128) disks.push({
      filesystem: match[1].substring(0, 256), mount: match[6].substring(0, 1024),
      totalBytes: blocks * 1024, availableBytes: available * 1024, usedPercent: used
    });
  }
  return disks;
}
