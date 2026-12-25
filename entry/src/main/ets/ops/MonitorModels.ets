export interface CpuCounter {
  total: number;
  idle: number;
}

export interface NetworkCounter {
  name: string;
  received: number;
  transmitted: number;
}

export interface NetworkRate {
  name: string;
  rxBytesPerSecond: number | undefined;
  txBytesPerSecond: number | undefined;
}

export interface DiskMetric {
  filesystem: string;
  mount: string;
  totalBytes: number;
  availableBytes: number;
  usedPercent: number;
}

export interface ParsedMonitor {
  linux: boolean;
  cpu: CpuCounter | undefined;
  memoryAvailableBytes: number | undefined;
  memoryTotalBytes: number | undefined;
  networkCounters: NetworkCounter[];
  errors: string[];
}

export interface MonitorSample {
  timestamp: number;
  cpuPercent: number | undefined;
  memoryUsedPercent: number | undefined;
  networkRxBytesPerSecond: number | undefined;
  networkTxBytesPerSecond: number | undefined;
  gap: boolean;
}

export interface MonitorTrend {
  from: number;
  to: number;
  availableFrom: number;
  samples: MonitorSample[];
  diskSamples: DiskSample[];
}

export interface DiskSample {
  timestamp: number;
  disks: DiskMetric[];
}

export interface MonitorSnapshot {
  connectionId: number;
  host: string;
  fingerprint: string;
  sampledAt: number;
  cpuPercent: number | undefined;
  memoryAvailableBytes: number | undefined;
  memoryTotalBytes: number | undefined;
  networks: NetworkRate[];
  disks: DiskMetric[];
  diskSampledAt: number;
  message: string;
  errors: string[];
  running: boolean;
}

export function emptySnapshot(connectionId: number = 0, host: string = '', fingerprint: string = ''): MonitorSnapshot {
  return {
    connectionId: connectionId, host: host, fingerprint: fingerprint, sampledAt: 0,
    cpuPercent: undefined, memoryAvailableBytes: undefined, memoryTotalBytes: undefined,
    networks: [], disks: [], diskSampledAt: 0, message: '打开面板后开始 SSH 采样', errors: [], running: false
  };
}

export function gapSample(timestamp: number): MonitorSample {
  return {
    timestamp: timestamp, cpuPercent: undefined, memoryUsedPercent: undefined,
    networkRxBytesPerSecond: undefined, networkTxBytesPerSecond: undefined, gap: true
  };
}
