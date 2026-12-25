import { monitorStore, MonitorSnapshot, MonitorTrend, MonitorSample, DiskMetric, NetworkRate } from '../ops/MonitorStore';
import { emptySnapshot, DiskSample } from '../ops/MonitorModels';
import { MonitorTrendChart, MonitorChartPoint, monitorTime } from './MonitorTrendChart';

function bytes(value: number | undefined): string {
  if (value === undefined) return '—';
  if (value >= 1073741824) return (value / 1073741824).toFixed(1) + ' GiB';
  if (value >= 1048576) return (value / 1048576).toFixed(1) + ' MiB';
  if (value >= 1024) return (value / 1024).toFixed(1) + ' KiB';
  return value.toFixed(0) + ' B';
}

@Component
export struct MonitorPanel {
  @Prop wide: boolean = false;
  @State paused: boolean = false;
  @Prop @Watch('sync') connectionId: number = 0;
  @Prop @Watch('sync') host: string = '';
  @Prop @Watch('sync') fingerprint: string = '';
  @Prop @Watch('sync') active: boolean = false;
  @Prop assistantEnabled: boolean = false;
  onAsk: () => void = () => {};
  @State view: MonitorSnapshot = emptySnapshot();
  @State history: MonitorTrend = { from: 0, to: 0, availableFrom: 0, samples: [], diskSamples: [] };
  private timer: number = -1;
  private mounted: boolean = false;

  aboutToAppear(): void {
    this.mounted = true;
    this.sync();
    this.timer = setInterval(() => this.refresh(), 500);
  }

  aboutToDisappear(): void {
    this.mounted = false;
    clearInterval(this.timer);
    monitorStore.stop();
  }

  private sync(): void {
    if (!this.mounted) return;
    monitorStore.setContext(this.connectionId, this.host, this.fingerprint);
    if (!this.paused && this.active && this.connectionId > 0) monitorStore.start();
    else monitorStore.stop();
    this.refresh();
  }

  private refresh(): void {
    const snapshot = monitorStore.snapshot();
    if (snapshot.connectionId !== this.connectionId || snapshot.fingerprint !== this.fingerprint) return;
    if (snapshot.connectionId === this.view.connectionId && snapshot.sampledAt === this.view.sampledAt &&
      snapshot.diskSampledAt === this.view.diskSampledAt && snapshot.running === this.view.running &&
      snapshot.message === this.view.message && snapshot.errors.join('\n') === this.view.errors.join('\n')) return;
    this.view = snapshot;
    this.history = monitorStore.trend(60);
  }

  private cpuLabel(): string {
    if (this.view.cpuPercent !== undefined) return this.view.cpuPercent.toFixed(1) + '%';
    if (this.view.errors.some((message: string) => message.includes('CPU'))) return '暂缺';
    return this.view.sampledAt > 0 || this.view.running ? '采样中' : '—';
  }

  private coverage(): string {
    if (this.history.availableFrom <= 0) return '曲线从第一次实际采样开始，尚无历史数据';
    const minutes = Math.max(0, (this.history.to - this.history.availableFrom) / 60000);
    return '本次会话覆盖 ' + (minutes < 1 ? '不足 1 分钟' : minutes.toFixed(0) + ' 分钟') +
      ' · 最多保留 1 小时 · 空白表示未采样';
  }

  private chartStart(): number {
    return Math.max(this.history.from, this.history.availableFrom);
  }

  private points(kind: string): MonitorChartPoint[] {
    return this.history.samples.map((sample: MonitorSample): MonitorChartPoint => {
      let value: number | undefined = undefined;
      if (!sample.gap) {
        if (kind === 'cpu') value = sample.cpuPercent;
        if (kind === 'memory') value = sample.memoryUsedPercent;
        if (kind === 'network') value = sample.networkRxBytesPerSecond;
      }
      return { timestamp: sample.timestamp, value: value };
    });
  }

  private networkMaximum(): number {
    let maximum = 1;
    for (const sample of this.history.samples) maximum = Math.max(maximum, sample.networkRxBytesPerSecond ?? 0);
    return maximum;
  }

  private diskPoints(mount: string): MonitorChartPoint[] {
    return this.history.diskSamples.map((sample: DiskSample): MonitorChartPoint => {
      const disk = sample.disks.find((item: DiskMetric) => item.mount === mount);
      return { timestamp: sample.timestamp, value: disk?.usedPercent };
    });
  }

  @Builder
  metric(title: string, value: string, subtitle: string) {
    Column({ space: 5 }) {
      Text(title).fontSize(12).fontColor('#64748B').width('100%')
      Text(value).fontSize(23).fontWeight(FontWeight.Bold).fontColor('#0F172A').width('100%')
      Text(subtitle).fontSize(11).fontColor('#64748B').width('100%')
    }.padding(14).layoutWeight(1).backgroundColor('#F1F5F9').borderRadius(12)
  }

  private memoryRatio(): number | undefined {
    if (!this.view.memoryTotalBytes || this.view.memoryAvailableBytes === undefined) return undefined;
    return 100 * (1 - this.view.memoryAvailableBytes / this.view.memoryTotalBytes);
  }

  @Builder
  usage(label: string, value: number | undefined, tint: string) {
    Column({ space: 10 }) {
      Text(label).fontSize(14).fontColor('#405575').maxLines(1)
      Text(value === undefined ? '—' : value.toFixed(1) + '%')
        .fontSize(30).fontWeight(FontWeight.Bold).fontColor('#10233C')
      Progress({ value: value ?? 0, total: 100 }).width('100%').color(tint).backgroundColor('#E6EDF6')
    }.layoutWeight(1).alignItems(HorizontalAlign.Start).padding(18).borderRadius(14)
      .border({ width: 1, color: '#DDE5F1' })
  }

  build() {
    Column({ space: 14 }) {
      Row() {
        Column({ space: 4 }) {
          Text('主机监控').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#0F172A')
          Text(this.host).fontSize(12).fontColor('#475569')
        }.alignItems(HorizontalAlign.Start)
        Blank()
        if (this.wide || this.paused) {
          Button(this.paused ? '继续采样' : '暂停采样').margin({ right: 12 })
            .onClick(() => {
              this.paused = !this.paused;
              this.sync();
            })
        }
        Text(this.paused ? '已暂停' : this.view.running ? '采样中' : (this.active ? 'SSH 实时' : '已暂停'))
          .fontSize(11).fontColor('#2563EB')
      }.width('100%')
      Text('采样时间：' + monitorTime(this.view.sampledAt)).fontSize(12).fontColor('#64748B').width('100%')
      Text(this.view.message).fontSize(12).lineHeight(19).fontColor('#475569').width('100%')
      if (this.wide) {
        Row({ space: 16 }) {
          this.usage('CPU 使用率', this.view.cpuPercent, '#1763F5')
          this.usage('内存使用率', this.memoryRatio(), '#06A897')
          this.usage(this.view.disks.length ? '磁盘 · ' + this.view.disks[0].mount : '磁盘',
            this.view.disks.length ? this.view.disks[0].usedPercent : undefined, '#8664F6')
        }.width('100%')
        Row() {
          Text('本次会话趋势').fontSize(18).fontWeight(FontWeight.Bold)
          Blank()
          if (this.assistantEnabled) {
            Button('运维助手  ›').fontColor('#1756C1').backgroundColor('#EAF2FF').onClick(() => this.onAsk())
          }
        }.width('100%')
      } else {
        Row({ space: 8 }) {
          this.metric('整机 CPU', this.cpuLabel(), '首个有效样本等待差值')
          this.metric('可用内存', bytes(this.view.memoryAvailableBytes), '总计 ' + bytes(this.view.memoryTotalBytes))
        }.width('100%')
      }
      Text(this.coverage()).fontSize(11).fontColor('#64748B').width('100%')
      Text('CPU 使用率 · 0–100%').fontSize(12).fontColor('#475569').width('100%')
      MonitorTrendChart({ points: this.points('cpu'), from: this.chartStart(), to: this.history.to })
      Text('内存使用率 · 0–100%').fontSize(12).fontColor('#475569').width('100%')
      MonitorTrendChart({ points: this.points('memory'), from: this.chartStart(), to: this.history.to, color: '#7C3AED' })
      Text('网络接口 · 依实际采样间隔计算').fontSize(14).fontWeight(FontWeight.Medium).width('100%')
      ForEach(this.view.networks, (network: NetworkRate) => {
        Column({ space: 4 }) {
          Text(network.name).fontSize(13).fontWeight(FontWeight.Medium).width('100%')
          Text('接收 ' + bytes(network.rxBytesPerSecond) + '/s  ·  发送 ' + bytes(network.txBytesPerSecond) + '/s')
            .fontSize(12).fontColor('#475569').width('100%')
        }.width('100%').padding(10).backgroundColor('#F8FAFC').borderRadius(8)
      }, (network: NetworkRate) => network.name)
      Text('非 lo 接口合计接收 · 纵轴 ' + bytes(this.networkMaximum()) + '/s')
        .fontSize(11).fontColor('#64748B').width('100%')
      MonitorTrendChart({ points: this.points('network'), from: this.chartStart(), to: this.history.to,
        maximum: this.networkMaximum(), color: '#0891B2' })
      Text('挂载点容量 · 约每 30 秒刷新').fontSize(14).fontWeight(FontWeight.Medium).width('100%')
      Text('磁盘采样：' + monitorTime(this.view.diskSampledAt)).fontSize(11).fontColor('#64748B').width('100%')
      ForEach(this.view.disks, (disk: DiskMetric) => {
        Column({ space: 7 }) {
          Text(disk.mount).fontSize(13).fontWeight(FontWeight.Medium).width('100%')
          Text('已用 ' + disk.usedPercent.toFixed(0) + '% · 可用 ' + bytes(disk.availableBytes) +
            ' / 总计 ' + bytes(disk.totalBytes)).fontSize(11).fontColor('#475569').width('100%')
          MonitorTrendChart({ points: this.diskPoints(disk.mount), from: this.chartStart(), to: this.history.to,
            maxGapMs: 45000, color: '#D97706' })
        }.width('100%').padding(10).backgroundColor('#F8FAFC').borderRadius(8)
      }, (disk: DiskMetric) => disk.filesystem + '|' + disk.mount)
      ForEach(this.view.errors, (error: string) => {
        Text(error).fontSize(12).fontColor('#B45309').width('100%')
      }, (error: string) => error)
      Button('立即采样').width('100%').enabled(this.active && !this.paused && !this.view.running)
        .onClick(() => { monitorStore.sampleNow(); })
      if (this.assistantEnabled) {
        Button('问运维助手').width('100%').onClick(() => this.onAsk())
      }
      Text('监控不需要模型。终端、文件传输或调查忙时跳过采样，断线后停止。')
        .fontSize(11).lineHeight(18).fontColor('#64748B').width('100%')
    }.padding(18).width('100%').backgroundColor(Color.White).borderRadius(18).margin({ top: 16 })
  }
}
