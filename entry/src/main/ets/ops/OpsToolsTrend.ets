import { DiskMetric, MonitorSample, MonitorTrend } from './MonitorModels';

interface PeakMetric {
  value: number;
  observedAt: number;
}
interface DiskChange {
  mount: string;
  filesystem: string;
  from: number;
  to: number;
  beforeUsedPercent: number | undefined;
  afterUsedPercent: number;
  changePercentagePoints: number | undefined;
  beforeAvailableBytes: number | undefined;
  changeUsedBytes: number | undefined;
  availableBytes: number;
}
interface TrendSummary {
  requestedFrom: number;
  requestedTo: number;
  availableFrom: number;
  actualFrom: number;
  actualTo: number;
  sampleCount: number;
  gapCount: number;
  gapTimes: number[];
  cpuPeak: PeakMetric | undefined;
  cpuAveragePercent: number | undefined;
  memoryUsedPeak: PeakMetric | undefined;
  latest: MonitorSample | undefined;
  diskChanges: DiskChange[];
  diskMountCount: number;
  note: string;
}

/** Reduce model payload size while preserving peaks, their times, gaps and per-mount disk evidence. */
export function summarizeTrend(trend: MonitorTrend): string {
  let cpuPeak: PeakMetric | undefined = undefined;
  let memoryPeak: PeakMetric | undefined = undefined;
  let cpuSum = 0;
  let cpuCount = 0;
  const gaps: number[] = [];
  for (const sample of trend.samples) {
    if (sample.gap) { gaps.push(sample.timestamp); continue; }
    if (sample.cpuPercent !== undefined) {
      cpuSum += sample.cpuPercent;
      cpuCount++;
      if (cpuPeak === undefined || sample.cpuPercent > cpuPeak.value) {
        cpuPeak = { value: sample.cpuPercent, observedAt: sample.timestamp };
      }
    }
    if (sample.memoryUsedPercent !== undefined && (memoryPeak === undefined || sample.memoryUsedPercent > memoryPeak.value)) {
      memoryPeak = { value: sample.memoryUsedPercent, observedAt: sample.timestamp };
    }
  }
  const diskChanges: DiskChange[] = [];
  let mounts = 0;
  if (trend.diskSamples.length > 0) {
    const last = trend.diskSamples[trend.diskSamples.length - 1];
    mounts = last.disks.length;
    for (const disk of last.disks.slice(0, 20)) {
      let before: DiskMetric | undefined = undefined;
      let beforeAt = last.timestamp;
      for (const sample of trend.diskSamples) {
        const match = sample.disks.find((candidate: DiskMetric): boolean => candidate.mount === disk.mount &&
          candidate.filesystem === disk.filesystem && candidate.totalBytes === disk.totalBytes);
        if (match) { before = match; beforeAt = sample.timestamp; break; }
      }
      const hasHistory = before !== undefined && beforeAt < last.timestamp;
      diskChanges.push({ mount: disk.mount, filesystem: disk.filesystem, from: beforeAt, to: last.timestamp,
        beforeUsedPercent: hasHistory && before ? before.usedPercent : undefined,
        afterUsedPercent: disk.usedPercent,
        changePercentagePoints: hasHistory && before ? disk.usedPercent - before.usedPercent : undefined,
        beforeAvailableBytes: hasHistory && before ? before.availableBytes : undefined,
        changeUsedBytes: hasHistory && before ? before.availableBytes - disk.availableBytes : undefined,
        availableBytes: disk.availableBytes });
    }
  }
  const result: TrendSummary = {
    requestedFrom: trend.from, requestedTo: trend.to, availableFrom: trend.availableFrom,
    actualFrom: trend.samples.length > 0 ? trend.samples[0].timestamp : 0,
    actualTo: trend.samples.length > 0 ? trend.samples[trend.samples.length - 1].timestamp : 0,
    sampleCount: trend.samples.length, gapCount: gaps.length, gapTimes: gaps.slice(-24),
    cpuPeak: cpuPeak, cpuAveragePercent: cpuCount > 0 ? cpuSum / cpuCount : undefined,
    memoryUsedPeak: memoryPeak, latest: trend.samples.length > 0 ? trend.samples[trend.samples.length - 1] : undefined,
    diskChanges: diskChanges, diskMountCount: mounts,
    note: '仅本次 SSH 实际采样。峰值和平均值只统计有效样本，平均值为样本算术平均；缺口不是空闲。' +
      '没有历史进程样本，无法定位已过去峰值的进程。磁盘最多列20个挂载点，变化只比较相同文件系统、总量和挂载点的已有样本；无前值不能推断增长。'
  };
  return JSON.stringify(result);
}
