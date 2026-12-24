import { ExternalAgentPanel } from './ExternalAgentPanel';
import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';
import { RecoveryController, RecoveryJournal, RecoveryRecord, RecoveryView } from '../ops/RecoveryController';

class LocalRecoveryJournal implements RecoveryJournal {
  private store: preferences.Preferences;
  private changed: (records: RecoveryRecord[]) => void;
  records: RecoveryRecord[];

  constructor(store: preferences.Preferences, records: RecoveryRecord[], changed: (records: RecoveryRecord[]) => void) {
    this.store = store;
    this.records = records;
    this.changed = changed;
  }

  async save(record: RecoveryRecord): Promise<void> {
    const records = this.records.filter((item: RecoveryRecord) => item.id !== record.id);
    records.unshift(record);
    this.records = records.slice(0, 30);
    try {
      await this.store.put('records', JSON.stringify(this.records));
      await this.store.flush();
    } catch {
      throw new Error('无法保存本机处置记录');
    }
    this.changed(this.records.slice());
  }
}

@Component
export struct RecoveryPanel {
  @Prop automatic: boolean = false;
  onBusy: (busy: boolean) => void = () => {};
  @Prop desktop: boolean = false;
  @Prop connectionId: number = 0;
  @Prop host: string = '';
  @Prop fingerprint: string = '';
  @Prop suggestedService: string = '';
  @State service: string = '';
  @State healthUrl: string = '';
  @State view: RecoveryView = { state: 'idle', message: '正在读取本机处置记录…',
    service: '', before: '', after: '', expiresAt: 0 };
  @State records: RecoveryRecord[] = [];
  private controller: RecoveryController | undefined = undefined;
  private alive: boolean = false;
  @State private ready: boolean = false;

  aboutToAppear(): void {
    this.alive = true;
    this.service = this.suggestedService;
    this.load();
  }

  aboutToDisappear(): void {
    this.alive = false;
    this.ready = false;
    this.controller?.dispose();
    this.controller = undefined;
  }

  private async load(): Promise<void> {
    try {
      const store = await preferences.getPreferences(this.getUIContext().getHostContext() as common.UIAbilityContext,
        { name: 'ops_recovery_records' });
      const saved = await store.get('records', '[]');
      const records = JSON.parse(saved.toString()) as RecoveryRecord[];
      if (!this.alive) return;
      this.records = records.filter((record: RecoveryRecord) => typeof record.id === 'string' &&
        typeof record.host === 'string' && typeof record.service === 'string').slice(0, 30);
      const journal = new LocalRecoveryJournal(store, this.records, (items: RecoveryRecord[]) => {
        if (this.alive) this.records = items;
      });
      this.controller = new RecoveryController(this.connectionId, this.host, this.fingerprint, journal,
        (view: RecoveryView) => { if (this.alive) this.view = view; });
      this.view = this.controller.snapshot();
      this.ready = true;
    } catch {
      this.ready = false;
      if (this.alive) this.view = { state: 'failed', message: '无法读取处置记录。为保留执行记录，本次不允许提交操作。',
        service: '', before: '', after: '', expiresAt: 0 };
    }
  }

  private busy(): boolean {
    return this.view.state === 'checking' || this.view.state === 'executing' || this.view.state === 'verifying';
  }

  build() {
    Column() {
      if (this.automatic) {
        if (this.ready) {
          ExternalAgentPanel({ desktop: this.desktop, controller: this.controller,
            connectionId: this.connectionId, host: this.host, fingerprint: this.fingerprint,
            suggestedService: this.suggestedService, onBusy: this.onBusy })
        } else {
          Text(this.view.message).padding(18)
        }
      } else {
        this.manual()
      }
    }.width('100%')
  }

  @Builder
  manual() {
    Column({ space: 12 }) {
      GridRow({ columns: 12, gutter: { x: 20, y: 16 } }) {
        GridCol({ span: this.desktop ? 6 : 12 }) {
          Column({ space: 12 }) {
            Text('服务恢复').fontSize(20).fontWeight(FontWeight.Bold).width('100%')
            Text('固定手册：恢复一个 systemd 服务').fontSize(15).width('100%')
            Text('只使用当前 SSH 账号已有权限。先预检、再确认、只提交一次启动操作。')
              .fontSize(13).fontColor('#64748B').width('100%')
            Text(this.host + '\n' + this.fingerprint).fontSize(12).fontFamily('monospace').width('100%')
            TextInput({ text: this.service, placeholder: '允许恢复的服务，例如 demo.service' })
              .enabled(!this.busy() && this.view.state !== 'confirm')
              .onChange((value: string) => this.service = value.trim())
            TextInput({ text: this.healthUrl, placeholder: '可选：http://127.0.0.1:8080/health' })
              .enabled(!this.busy() && this.view.state !== 'confirm')
              .onChange((value: string) => this.healthUrl = value.trim())
            Text('健康检查从服务器本机发起。未配置时仅确认服务状态。').fontSize(12).fontColor('#64748B')
            Button('指定该服务并生成恢复建议').width('100%').enabled(this.ready && !this.busy())
              .onClick(() => this.controller?.propose(this.service, this.healthUrl))
            Text(this.view.message).fontSize(14).lineHeight(22).width('100%')
            if (this.view.before !== '') {
              Text('执行前：' + this.view.before + (this.view.after === '' ? '' : ' → 复查：' + this.view.after))
                .fontSize(13).width('100%')
            }
            if (this.view.state === 'confirm') {
              Column({ space: 10 }) {
                Text('确认目标：' + this.host + '\n服务：' + this.view.service + '\n动作：start（不提权）\n确认在 60 秒后失效')
                  .fontSize(14).fontWeight(FontWeight.Bold).width('100%')
                Button('确认在此主机启动此服务').width('100%').backgroundColor('#B45309')
                  .onClick(() => this.controller?.confirm())
                Button('取消').width('100%').backgroundColor('#64748B').onClick(() => this.controller?.cancel())
              }.padding(12).backgroundColor('#FFFBEB').borderRadius(12)
            }
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
        GridCol({ span: this.desktop ? 6 : 12 }) {
          Column({ space: 12 }) {
            Text('本机最近处置记录（最多 30 条）').fontSize(15).fontWeight(FontWeight.Bold).width('100%')
            ForEach(this.records.filter((record: RecoveryRecord) => record.host === this.host &&
              record.fingerprint === this.fingerprint), (record: RecoveryRecord) => {
              Column({ space: 6 }) {
                Text(new Date(record.time).toLocaleString() + ' · ' + record.service).fontSize(13).width('100%')
                Text(record.before + ' → ' + record.after + '\n' + record.outcome).fontSize(12).width('100%')
                Button('仅复查当前状态').height(32).enabled(!this.busy())
                  .onClick(() => this.controller?.recheck(record))
              }.padding(12).backgroundColor('#F1F5F9').borderRadius(10).width('100%')
            }, (record: RecoveryRecord) => record.id + '|' + record.after + '|' + record.outcome)
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
      }.width('100%')
    }.width('100%').padding(18).backgroundColor(Color.White).borderRadius(16)
  }
}
