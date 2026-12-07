import ssh from 'libentry.so';
import { opsTransport } from './OpsTransport';
import { CpuCounter, NetworkCounter, NetworkRate, DiskMetric, DiskSample, MonitorSnapshot, MonitorSample, MonitorTrend,
  emptySnapshot, gapSample } from './MonitorModels';
import { parseMonitor, parseDisks, cpuPercent, networkRates } from './MonitorParser';

export { MonitorSnapshot, MonitorSample, MonitorTrend, NetworkRate, DiskMetric } from './MonitorModels';

class MonitorStore {
  private current: MonitorSnapshot = emptySnapshot();
  private samples: MonitorSample[] = [];
  private diskSamples: DiskSample[] = [];
  private cpu: CpuCounter | undefined = undefined;
  private network: NetworkCounter[] = [];
  private counterAt: number = 0;
  private timer: number = -1;
  private inFlight: boolean = false;
  private generation: number = 0;
  private visible: boolean = false;
  private lastDiskAttempt: number = 0;
  private diskError: string = '';

  setContext(connectionId: number, host: string, fingerprint: string): void {
    if (this.current.connectionId === connectionId && this.current.host === host &&
      this.current.fingerprint === fingerprint) return;
    this.stop();
    this.generation++;
    this.current = emptySnapshot(connectionId, host, fingerprint);
    this.samples = [];
    this.diskSamples = [];
    this.cpu = undefined;
    this.network = [];
    this.counterAt = 0;
    this.lastDiskAttempt = 0;
    this.diskError = '';
  }

  snapshot(): MonitorSnapshot {
    // Callers receive a detached view, so tools cannot mutate the session evidence.
    return {
      connectionId: this.current.connectionId, host: this.current.host, fingerprint: this.current.fingerprint,
      sampledAt: this.current.sampledAt, cpuPercent: this.current.cpuPercent,
      memoryAvailableBytes: this.current.memoryAvailableBytes, memoryTotalBytes: this.current.memoryTotalBytes,
      networks: this.current.networks.map((item: NetworkRate): NetworkRate => ({ name: item.name,
        rxBytesPerSecond: item.rxBytesPerSecond, txBytesPerSecond: item.txBytesPerSecond })),
      disks: this.current.disks.map((item: DiskMetric): DiskMetric => ({ filesystem: item.filesystem, mount: item.mount,
        totalBytes: item.totalBytes, availableBytes: item.availableBytes, usedPercent: item.usedPercent })),
      diskSampledAt: this.current.diskSampledAt, message: this.current.message,
      errors: this.current.errors.slice(), running: this.current.running
    };
  }

  trend(minutes: number): MonitorTrend {
    const to = Date.now();
    const from = to - Math.max(1, Math.min(60, minutes)) * 60000;
    this.trim(to);
    return {
      from: from, to: to, availableFrom: this.samples.length > 0 ? this.samples[0].timestamp : 0,
      samples: this.samples.filter((sample: MonitorSample) => sample.timestamp >= from).map((sample: MonitorSample): MonitorSample => ({
        timestamp: sample.timestamp, cpuPercent: sample.cpuPercent, memoryUsedPercent: sample.memoryUsedPercent,
        networkRxBytesPerSecond: sample.networkRxBytesPerSecond,
        networkTxBytesPerSecond: sample.networkTxBytesPerSecond, gap: sample.gap
      })),
      diskSamples: this.diskSamples.filter((sample: DiskSample) => sample.timestamp >= from)
        .map((sample: DiskSample): DiskSample => ({ timestamp: sample.timestamp,
          disks: sample.disks.map((disk: DiskMetric): DiskMetric => ({ filesystem: disk.filesystem,
            mount: disk.mount, totalBytes: disk.totalBytes, availableBytes: disk.availableBytes,
            usedPercent: disk.usedPercent })) }))
    };
  }

  start(): void {
    if (this.visible) return;
    this.visible = true;
    this.sampleNow();
    this.timer = setInterval(() => { this.sampleNow(); }, 5000);
  }

  stop(): void {
    this.visible = false;
    if (this.timer !== -1) clearInterval(this.timer);
    this.timer = -1;
    if (this.inFlight) opsTransport.cancel(this.current.connectionId);
    this.current.running = false;
  }

  cancel(): void {
    this.stop();
  }

  private valid(connectionId: number, generation: number): boolean {
    const connection = ssh.status();
    return generation === this.generation && connection.state === 'connected' &&
      connection.connectionId === connectionId && connection.fingerprint === this.current.fingerprint;
  }

  private trim(now: number): void {
    const cutoff = now - 3600000;
    this.samples = this.samples.filter((sample: MonitorSample) => sample.timestamp >= cutoff);
    if (this.samples.length > 721) this.samples.splice(0, this.samples.length - 721);
    this.diskSamples = this.diskSamples.filter((sample: DiskSample) => sample.timestamp >= cutoff);
    if (this.diskSamples.length > 121) this.diskSamples.splice(0, this.diskSamples.length - 121);
  }

  private gap(message: string): void {
    const now = Date.now();
    this.current.message = message;
    this.current.cpuPercent = undefined;
    this.current.networks = [];
    this.current.memoryAvailableBytes = undefined;
    this.current.memoryTotalBytes = undefined;
    this.cpu = undefined;
    this.network = [];
    this.counterAt = 0;
    // Keep gaps at their real time; never fill an interruption with zeroes.
    this.samples.push(gapSample(now));
    this.trim(now);
  }

  async sampleNow(): Promise<void> {
    if (this.inFlight) return;
    const connectionId = this.current.connectionId;
    const generation = this.generation;
    if (!this.valid(connectionId, generation)) {
      this.stop();
      this.current.message = 'SSH 已断开，采样已停止；重连将建立新的会话曲线';
      return;
    }
    if (opsTransport.busy()) {
      this.gap('SSH 正在调查或处置，本次监控采样已跳过');
      return;
    }
    this.inFlight = true;
    this.current.running = true;
    try {
      const result = await opsTransport.exec('monitor', '', connectionId);
      if (!this.valid(connectionId, generation)) return;
      if (result.state !== 'done') {
        this.gap(result.message || '无法采样：账号可能仅允许 SFTP，或不允许 exec / 读取 /proc');
        return;
      }
      const parsed = parseMonitor(result.output);
      const now = result.sampledAt > 0 ? result.sampledAt : Date.now();
      const elapsed = now - this.counterAt;
      const continuous = this.counterAt > 0 && elapsed > 0 && elapsed <= 10000;
      const cpu = continuous ? cpuPercent(this.cpu, parsed.cpu) : undefined;
      const networks = networkRates(continuous ? this.network : [], parsed.networkCounters, elapsed);
      if (this.counterAt > 0 && !continuous) this.samples.push(gapSample(this.counterAt + 1));
      this.current.sampledAt = now;
      this.current.cpuPercent = cpu;
      this.current.memoryAvailableBytes = parsed.memoryAvailableBytes;
      this.current.memoryTotalBytes = parsed.memoryTotalBytes;
      this.current.networks = networks;
      this.current.errors = parsed.errors;
      if (this.diskError) this.current.errors.push(this.diskError);
      this.current.message = parsed.linux ? '通过当前 SSH 账号采样 · 仅保存本次会话最近一小时' : '当前主机不支持 Linux 指标';
      let rx: number | undefined = undefined;
      let tx: number | undefined = undefined;
      for (const network of networks) {
        if (network.name === 'lo') continue;
        if (network.rxBytesPerSecond !== undefined && network.txBytesPerSecond !== undefined) {
          rx = (rx ?? 0) + network.rxBytesPerSecond;
          tx = (tx ?? 0) + network.txBytesPerSecond;
        }
      }
      const total = parsed.memoryTotalBytes;
      const available = parsed.memoryAvailableBytes;
      this.samples.push({
        timestamp: now, cpuPercent: cpu,
        memoryUsedPercent: total !== undefined && available !== undefined ? (total - available) / total * 100 : undefined,
        networkRxBytesPerSecond: rx, networkTxBytesPerSecond: tx,
        gap: parsed.cpu === undefined && total === undefined && parsed.networkCounters.length === 0
      });
      this.trim(now);
      this.cpu = parsed.cpu;
      this.network = parsed.networkCounters;
      this.counterAt = now;
      if (now - this.lastDiskAttempt >= 30000 && parsed.linux) {
        this.lastDiskAttempt = now;
        const disks = await opsTransport.exec('disks', '', connectionId);
        if (!this.valid(connectionId, generation)) return;
        if (disks.state === 'done') {
          this.current.disks = parseDisks(disks.output);
          this.current.diskSampledAt = disks.sampledAt;
          this.diskSamples.push({ timestamp: disks.sampledAt, disks: this.current.disks.slice() });
          this.trim(now);
          this.diskError = this.current.disks.length === 0 ? '无法解析挂载点容量，CPU / 内存 / 网络仍会更新' : '';
        } else {
          this.diskError = disks.message || '磁盘容量读取失败，其余指标继续更新';
        }
        this.current.errors = parsed.errors.slice();
        if (this.diskError) this.current.errors.push(this.diskError);
      }
    } catch (error) {
      if (this.valid(connectionId, generation)) {
        this.gap(error instanceof Error ? error.message : 'SSH 正忙或采样失败，本次数据留空');
      }
    } finally {
      this.inFlight = false;
      if (generation === this.generation) this.current.running = false;
    }
  }
}

export const monitorStore: MonitorStore = new MonitorStore();
