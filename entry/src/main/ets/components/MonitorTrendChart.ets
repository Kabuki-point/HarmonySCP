export interface MonitorChartPoint {
  timestamp: number;
  value: number | undefined;
}

export function monitorTime(at: number): string {
  return at > 0 ? new Date(at).toLocaleTimeString() : '尚未采样';
}

// Reuses the prototype's small Canvas chart; gaps follow actual sampling timestamps.
@Component
export struct MonitorTrendChart {
  @Prop @Watch('draw') points: MonitorChartPoint[] = [];
  @Prop @Watch('draw') from: number = 0;
  @Prop @Watch('draw') to: number = 0;
  @Prop @Watch('draw') maximum: number = 100;
  @Prop @Watch('draw') maxGapMs: number = 10000;
  @Prop color: string = '#2563EB';
  private context: CanvasRenderingContext2D = new CanvasRenderingContext2D(new RenderingContextSettings(true));

  private draw(): void {
    const ctx = this.context;
    const width = ctx.width;
    const height = ctx.height;
    if (width < 4 || height < 4) return;
    ctx.clearRect(0, 0, width, height);
    ctx.strokeStyle = '#E2E8F0';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(0, height - 1);
    ctx.lineTo(width, height - 1);
    ctx.moveTo(0, height / 2);
    ctx.lineTo(width, height / 2);
    ctx.stroke();
    if (this.to < this.from || this.from <= 0) return;
    ctx.strokeStyle = this.color;
    ctx.fillStyle = this.color;
    ctx.lineWidth = 2;
    ctx.beginPath();
    let previous: number = 0;
    for (const point of this.points) {
      if (point.value === undefined || point.timestamp < this.from || point.timestamp > this.to) {
        previous = 0;
        continue;
      }
      const x = 2 + (width - 4) * (point.timestamp - this.from) / Math.max(1, this.to - this.from);
      const fraction = Math.max(0, Math.min(1, point.value / Math.max(1, this.maximum)));
      const y = height - 2 - (height - 4) * fraction;
      if (previous > 0 && point.timestamp - previous <= this.maxGapMs) {
        ctx.lineTo(x, y);
      } else {
        ctx.moveTo(x, y);
        ctx.fillRect(x - 1, y - 1, 2, 2);
      }
      previous = point.timestamp;
    }
    ctx.stroke();
  }

  build() {
    Column({ space: 4 }) {
      Canvas(this.context).width('100%').height(56).backgroundColor('#F8FAFC').borderRadius(6)
        .onReady(() => this.draw()).onAreaChange(() => this.draw())
      Row() {
        Text(monitorTime(this.from)).fontSize(10).fontColor('#64748B')
        Blank()
        Text(monitorTime(this.to)).fontSize(10).fontColor('#64748B')
      }.width('100%')
    }.width('100%')
  }
}
