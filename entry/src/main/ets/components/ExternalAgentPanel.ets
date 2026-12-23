import { common } from '@kit.AbilityKit';
import { OpsEvidence } from '../ops/AssistantTypes';
import { AgentJournalStore } from '../ops/AgentJournalStore';
import { ExternalAgentEngine } from '../ops/ExternalAgentEngine';
import { ExternalAgentHttp, validAgentConfig } from '../ops/ExternalAgentHttp';
import { ExternalAgentTools } from '../ops/ExternalAgentTools';
import { AgentGrant, AgentUpdate, AgentRecord } from '../ops/ExternalAgentTypes';
import { RecoveryController, validHealthUrl, validRecoveryService } from '../ops/RecoveryController';

let sequence: number = 0;

@Component
export struct ExternalAgentPanel {
  @Prop desktop: boolean = false;
  @Prop connectionId: number = 0;
  @Prop host: string = '';
  @Prop fingerprint: string = '';
  @Prop suggestedService: string = '';
  controller: RecoveryController | undefined = undefined;
  onBusy: (busy: boolean) => void = () => {};
  @State private endpoint: string = '';
  @State private token: string = '';
  @State private service: string = '';
  @State private health: string = '';
  @State private question: string = '';
  @State private reviewing: boolean = false;
  @State private running: boolean = false;
  @State private ready: boolean = false;
  @State private message: string = '正在读取本机任务记录…';
  @State private evidence: OpsEvidence[] = [];
  @State private records: AgentRecord[] = [];
  @State private expanded: string = '';
  private journal: AgentJournalStore | undefined = undefined;
  private engine: ExternalAgentEngine | undefined = undefined;
  private alive: boolean = false;

  aboutToAppear(): void {
    this.alive = true;
    this.service = this.suggestedService;
    this.load();
  }

  aboutToDisappear(): void {
    this.alive = false;
    this.token = '';
    this.engine?.cancel();
  }

  private history(): void {
    this.records = this.journal?.list().filter((item: AgentRecord) =>
      item.host === this.host && item.fingerprint === this.fingerprint) ?? [];
  }

  private async load(): Promise<void> {
    try {
      const journal = await AgentJournalStore.open(this.getUIContext().getHostContext() as common.UIAbilityContext);
      if (!this.alive || !this.controller) return;
      this.journal = journal;
      this.history();
      this.engine = new ExternalAgentEngine(new ExternalAgentHttp(), new ExternalAgentTools(), this.controller, journal);
      this.message = '填写任务后先核对授权范围。仅在确认后联系 Agent。';
      this.ready = true;
    } catch {
      if (this.alive) this.message = '无法读取本机任务记录，请检查存储后重新进入。';
    }
  }

  private review(): void {
    this.endpoint = this.endpoint.trim();
    this.service = this.service.trim();
    this.health = this.health.trim();
    if (!validAgentConfig({ endpoint: this.endpoint, token: this.token })) {
      this.message = '请检查以 /v1 结尾的 HTTPS 地址及 24–4096 字符的 Agent 访问令牌。';
    } else if (!validRecoveryService(this.service) || !validHealthUrl(this.health)) {
      this.message = '请填写有效的 .service 单元名。健康地址可留空，或使用 http://127.0.0.1:端口/路径。';
    } else if (!this.question.trim()) {
      this.message = '请描述要调查的问题。';
    } else {
      this.reviewing = true;
      this.message = '尚未授权，请核对左侧或上方的任务信息。';
      this.evidence = [];
    }
  }

  private async authorize(): Promise<void> {
    if (!this.engine || !this.reviewing || this.running || !this.alive) return;
    const grant: AgentGrant = {
      id: this.connectionId + '-' + Date.now() + '-' + (++sequence),
      connectionId: this.connectionId, host: this.host, fingerprint: this.fingerprint,
      service: this.service, healthUrl: this.health, expiresAt: Date.now() + 115000, maxStarts: 1
    };
    this.reviewing = false;
    this.running = true;
    this.onBusy(true);
    this.message = '正在保存授权并发起调查…';
    try {
      await this.engine.run(grant, this.question.trim(), { endpoint: this.endpoint, token: this.token },
        (update: AgentUpdate) => {
          if (!this.alive) return;
          this.message = update.summary;
          this.evidence = update.evidence.slice();
        });
    } catch {
      if (this.alive) this.message = '任务未能启动，请重新核对 SSH 连接和授权范围。';
    } finally {
      if (this.alive) {
        this.token = '';
        this.history();
        this.running = false;
        this.onBusy(false);
      }
    }
  }

  @Builder
  facts(items: OpsEvidence[]) {
    ForEach(items, (item: OpsEvidence) => {
      Column({ space: 5 }) {
        Text(item.tool + (item.ok ? ' · 已观测' : ' · 受限')).fontWeight(FontWeight.Medium)
        Text(new Date(item.observedAt).toLocaleString()).fontSize(12).fontColor('#526580')
        Text(item.summary).fontFamily('monospace').fontSize(13).copyOption(CopyOptions.InApp)
      }.width('100%').alignItems(HorizontalAlign.Start).padding(12).backgroundColor('#EFF5FF').borderRadius(10)
    })
  }

  @Builder
  task() {
    Column({ space: 12 }) {
      Text('外部 Agent · 服务调查与恢复').fontSize(20).fontWeight(FontWeight.Bold)
      Text(this.host).fontColor('#405575')
      if (this.reviewing || this.running) {
        Text(this.fingerprint).fontFamily('monospace').fontSize(13).copyOption(CopyOptions.InApp)
        Text('目标服务　' + this.service + '\n健康检查　' + (this.health || '未配置') +
          '\nAgent　' + this.endpoint + '\n问题　' + this.question).lineHeight(24)
        Text('确认后 115 秒内，仅允许以当前账号对上述服务执行最多一次 start，不提权。问题、主机标识和脱敏证据会发送至 Agent 和模型。取消无法撤回已提交的启动。')
          .lineHeight(22).fontSize(14).padding(14).backgroundColor('#FFF5DF').borderRadius(12)
        if (this.reviewing) {
          Button('确认并授权一次').width('100%').onClick(() => this.authorize())
          Button('取消授权').width('100%').backgroundColor('#526580').onClick(() => {
            this.reviewing = false;
            this.token = '';
            this.message = '已取消，未创建任务。';
          })
        } else {
          Button('取消任务').width('100%').backgroundColor('#B93832').onClick(() => {
            this.engine?.cancel();
            this.token = '';
            this.message = '已请求取消，请等待清理完成并复查服务状态。';
          })
        }
      } else {
        Text('Agent 服务').fontWeight(FontWeight.Medium)
        TextInput({ text: this.endpoint, placeholder: 'https://agent.example.com/v1' })
          .onChange((value: string) => this.endpoint = value)
        TextInput({ text: this.token, placeholder: 'Agent 访问令牌，仅本次使用' }).type(InputType.Password)
          .enableAutoFill(false).showPasswordIcon(false).onChange((value: string) => this.token = value)
        Text('调查范围').fontWeight(FontWeight.Medium)
        TextInput({ text: this.service, placeholder: '允许恢复的服务，如 nginx.service' })
          .onChange((value: string) => this.service = value)
        TextInput({ text: this.health, placeholder: '可选 · http://127.0.0.1:8080/health' })
          .onChange((value: string) => this.health = value)
        TextArea({ text: this.question, placeholder: '描述故障，请勿填写密码、密钥或令牌' })
          .height(96).maxLength(2000).onChange((value: string) => this.question = value)
        Button('核对授权范围').width('100%').enabled(this.ready).onClick(() => this.review())
      }
      Text(this.message).fontSize(14).lineHeight(22).fontColor('#405575')
    }.width('100%').alignItems(HorizontalAlign.Start)
  }

  build() {
    GridRow({ columns: 12, gutter: { x: 20, y: 18 } }) {
      GridCol({ span: this.desktop ? 6 : 12 }) {
        this.task()
      }
      GridCol({ span: this.desktop ? 6 : 12 }) {
        Column({ space: 12 }) {
          Text('调查证据').fontSize(18).fontWeight(FontWeight.Bold)
          if (this.evidence.length === 0) {
            Text('暂无本次证据').fontColor('#64748B')
          }
          this.facts(this.evidence)
          Divider()
          Text('当前主机的任务记录').fontSize(18).fontWeight(FontWeight.Bold)
          Text('点按记录查看证据。中断的任务不会重放，请在服务恢复页仅复查状态。').fontSize(13).fontColor('#526580')
          ForEach(this.records, (item: AgentRecord) => {
            Column({ space: 6 }) {
              Text(item.service + ' · ' + item.outcome).fontWeight(FontWeight.Medium)
              Text(new Date(item.time).toLocaleString()).fontSize(12)
              Text(item.summary).fontSize(14).lineHeight(21)
              if (this.expanded === item.id) {
                this.facts(item.evidence)
              }
            }.width('100%').alignItems(HorizontalAlign.Start).padding(14).backgroundColor('#F5F8FD')
              .borderRadius(12).onClick(() => this.expanded = this.expanded === item.id ? '' : item.id)
          }, (item: AgentRecord) => item.id + item.state)
        }.width('100%').alignItems(HorizontalAlign.Start)
      }
    }.width('100%').padding(18).backgroundColor(Color.White).borderRadius(16)
  }
}
