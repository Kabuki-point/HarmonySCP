import { AssistantEngine } from '../ops/AssistantEngine';
import { AssistantHttpModel } from '../ops/AssistantModel';
import { AssistantUpdate, ModelConfig, OpsContext, OpsEvidence, ToolArguments } from '../ops/AssistantTypes';
import { OpsTools } from '../ops/OpsTools';
import { monitorStore } from '../ops/MonitorStore';
import { validService } from '../ops/Redact';
import { runbooks, OpsRunbook } from '../ops/Runbooks';

@Component
export struct AssistantPanel {
  @Prop desktop: boolean = false;
  @Prop @Watch('contextChanged') connectionId: number = 0;
  @Prop host: string = '';
  @Prop fingerprint: string = '';
  @Prop allowRecovery: boolean = false;
  onAgent: (service: string) => void = () => {};
  onRecoverySuggested: (service: string) => void = (_service: string): void => {};
  @State private question: string = '这台机器为什么卡？';
  @State private service: string = '';
  @State private endpoint: string = 'https://api.deepseek.com/chat/completions';
  @State private modelName: string = 'deepseek-flash';
  @State private apiKey: string = '';
  @State private showConfig: boolean = false;
  @State private busy: boolean = false;
  @State private answer: string = '无需模型即可手动检查。中文问答会将所需证据发送给你配置的模型服务。';
  @State private evidence: OpsEvidence[] = [];
  @State private selectedEvidence: string = '';
  @State private recoveryService: string = '';
  private tools: OpsTools = new OpsTools();
  private engine: AssistantEngine = new AssistantEngine(new AssistantHttpModel(), this.tools);
  private generation: number = 0;

  aboutToDisappear(): void {
    this.stop();
    this.apiKey = '';
  }

  private contextChanged(): void {
    this.stop();
    this.evidence = [];
    this.selectedEvidence = '';
    this.recoveryService = '';
    this.apiKey = '';
    this.answer = '连接已改变，旧调查已清除。';
  }

  private context(): OpsContext {
    return { connectionId: this.connectionId, host: this.host, fingerprint: this.fingerprint };
  }

  private stop(): void {
    this.generation++;
    if (this.busy) {
      monitorStore.stop();
      this.tools.cancel(this.connectionId);
    }
    this.engine.cancel();
    this.busy = false;
  }

  private accept(value: AssistantUpdate): void {
    this.answer = value.answer;
    this.evidence = value.evidence;
    this.busy = value.state === 'running';
    this.updateRecovery();
  }

  private updateRecovery(): void {
    this.recoveryService = '';
    for (let i = 0; i < this.evidence.length; i++) {
      const item = this.evidence[i];
      if (item.tool === 'service_status' && /ActiveState=(inactive|failed)/.test(item.summary) &&
        item.target !== undefined && validService(item.target)) {
        this.recoveryService = item.target;
      }
    }
  }

  private async ask(): Promise<void> {
    if (this.busy) return;
    const generation = ++this.generation;
    const config: ModelConfig = { endpoint: this.endpoint.trim(), model: this.modelName.trim(), apiKey: this.apiKey };
    this.busy = true;
    this.evidence = [];
    this.recoveryService = '';
    const started = Date.now();
    const context = this.context();
    const timer = setTimeout(() => {
      if (generation === this.generation) {
        this.stop();
        this.answer = '调查已达到 45 秒时限，已取得的检查结果保留。';
      }
    }, 45000);
    try {
      this.answer = '正在获取本次 SSH 会话的当前指标…';
      await this.ensureCurrentMetrics(context, generation);
      if (generation !== this.generation || !this.tools.current(context.connectionId, context.fingerprint)) return;
      await this.engine.investigate(this.question, context, config, (value: AssistantUpdate): void => {
        if (generation === this.generation) this.accept(value);
      }, Math.max(1, 45000 - (Date.now() - started)));
    } catch (error) {
      if (generation === this.generation) this.answer = (error as Error).message;
    } finally {
      clearTimeout(timer);
      if (generation === this.generation) this.busy = false;
    }
  }

  private async ensureCurrentMetrics(context: OpsContext, generation: number): Promise<void> {
    await monitorStore.sampleNow();
    if (generation !== this.generation || !this.tools.current(context.connectionId, context.fingerprint)) return;
    if (monitorStore.snapshot().cpuPercent === undefined) {
      await new Promise<void>((resolve: () => void): void => { setTimeout(resolve, 1000); });
      if (generation !== this.generation || !this.tools.current(context.connectionId, context.fingerprint)) return;
      await monitorStore.sampleNow();
    }
  }

  private async manual(name: string): Promise<void> {
    if (this.busy) return;
    if ((name === 'service_status' || name === 'recent_logs') && !validService(this.service.trim())) {
      this.answer = '请输入具体的服务单元名，例如 nginx.service。';
      return;
    }
    const generation = ++this.generation;
    const context = this.context();
    this.busy = true;
    this.answer = '正在执行只读检查…';
    try {
      if (name === 'current_metrics') await this.ensureCurrentMetrics(context, generation);
      if (generation !== this.generation || !this.tools.current(context.connectionId, context.fingerprint)) return;
      const args: ToolArguments = name === 'service_status' || name === 'recent_logs' ? { service: this.service.trim() } : {};
      const result = await this.tools.run(name, args, context);
      if (generation !== this.generation || !this.tools.current(context.connectionId, context.fingerprint)) return;
      this.evidence = this.evidence.concat([result]).slice(-12);
      this.selectedEvidence = result.id;
      this.answer = '检查完成，点击证据查看时间、指标与输出。';
      this.updateRecovery();
    } catch (error) {
      if (generation === this.generation) this.answer = '检查未完成：' + (error as Error).message;
    } finally {
      if (generation === this.generation) this.busy = false;
    }
  }

  build() {
    Column({ space: 12 }) {
      GridRow({ columns: 12, gutter: { x: 20, y: 16 } }) {
        GridCol({ span: this.desktop ? 6 : 12 }) {
          Column({ space: 12 }) {
            Text('只读运维助手').fontSize(21).fontWeight(FontWeight.Bold).width('100%')
            Text(this.host + ' · 当前账号权限').fontSize(12).fontColor('#64748B').width('100%')
            Text(this.desktop ? '使用当前 SSH 会话，检查结果按权限显示。' : '手动检查无需模型。AI 仅接收问题、所需指标、进程名及脱敏日志摘要；SSH 密码、私钥和终端缓冲不发送。日志脱敏按常见凭据格式处理，请勿在问题中填写秘密。')
              .fontSize(12).fontColor('#64748B').width('100%')
            Row({ space: 8 }) {
              Button('检查主机').fontSize(13).layoutWeight(1).enabled(!this.busy).onClick(() => { this.manual('current_metrics'); })
              Button('高占用进程').fontSize(13).layoutWeight(1).enabled(!this.busy).onClick(() => { this.manual('processes'); })
            }.width('100%')
            TextInput({ text: this.service, placeholder: '服务名，如 nginx.service' })
              .enabled(!this.busy).onChange((value: string) => { this.service = value; this.recoveryService = ''; })
            Row({ space: 8 }) {
              Button('检查服务').fontSize(13).layoutWeight(1).enabled(!this.busy).onClick(() => { this.manual('service_status'); })
              Button('近期日志').fontSize(13).layoutWeight(1).enabled(!this.busy).onClick(() => { this.manual('recent_logs'); })
            }.width('100%')
            if (this.allowRecovery) {
              Button('外部 Agent 调查与恢复').width('100%').enabled(!this.busy)
                .backgroundColor('#E0EDFF').fontColor('#1552B5').onClick(() => this.onAgent(this.service.trim()))
            }
            if (!this.desktop) {
              Button(this.showConfig ? '收起模型配置' : '配置 AI 问答').fontSize(13).backgroundColor('#475569')
                .onClick(() => { this.showConfig = !this.showConfig; })
              if (this.showConfig) {
                TextInput({ text: this.endpoint, placeholder: 'HTTPS Chat Completions 完整地址' })
                  .enabled(!this.busy).onChange((value: string) => this.endpoint = value)
                TextInput({ text: this.modelName, placeholder: '模型名' }).enabled(!this.busy)
                  .onChange((value: string) => this.modelName = value)
                TextInput({ text: this.apiKey, placeholder: '模型密钥，仅用于当前页面' }).type(InputType.Password)
                  .enabled(!this.busy).onChange((value: string) => this.apiKey = value)
              }
              TextArea({ text: this.question, placeholder: '用中文描述需要调查的问题' }).height(90).enabled(!this.busy)
                .onChange((value: string) => this.question = value)
              Button(this.busy ? '取消调查' : '向模型提问').width('100%')
                .onClick(() => {
                  if (this.busy) { this.stop(); this.answer = '调查已取消，已取得的检查结果保留。'; }
                  else this.ask();
                })
            }
            Text(this.desktop && this.answer.startsWith('无需模型') ? '选择上方检查项查看证据。' : this.answer).fontSize(14).lineHeight(22).width('100%').copyOption(CopyOptions.InApp)
            if (this.allowRecovery && this.recoveryService.length > 0) {
              Button('查看 ' + this.recoveryService + ' 的恢复建议').fontSize(13).enabled(!this.busy)
                .onClick(() => this.onRecoverySuggested(this.recoveryService))
            }
            ForEach(this.evidence, (item: OpsEvidence) => {
              Column({ space: 6 }) {
                Text(item.id + ' · ' + item.tool + ' · ' + (item.ok ? '已观测' : '受限'))
                  .fontSize(14).fontWeight(FontWeight.Medium).width('100%')
                Text(item.host + ' · ' + new Date(item.observedAt).toLocaleString()).fontSize(11).fontColor('#64748B').width('100%')
                if (this.selectedEvidence === item.id) {
                  Text(item.summary).fontSize(12).fontFamily('monospace').width('100%').copyOption(CopyOptions.InApp)
                }
              }.width('100%').padding(12).borderRadius(10).backgroundColor('#F1F5F9')
                .onClick(() => { this.selectedEvidence = this.selectedEvidence === item.id ? '' : item.id; })
            }, (item: OpsEvidence) => item.id)
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
        GridCol({ span: this.desktop ? 6 : 12 }) {
          Column({ space: 12 }) {
            Text('本地排障手册').fontSize(15).fontWeight(FontWeight.Medium).width('100%')
            ForEach(runbooks, (book: OpsRunbook) => {
              Column({ space: 4 }) {
                Text(book.title).fontSize(13).fontWeight(FontWeight.Medium).width('100%')
                Text(book.text).fontSize(12).fontColor('#64748B').width('100%')
              }.width('100%')
            }, (book: OpsRunbook) => book.id)
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
      }.width('100%')
    }.width('100%').padding(18).backgroundColor(Color.White).borderRadius(16)
  }
}
