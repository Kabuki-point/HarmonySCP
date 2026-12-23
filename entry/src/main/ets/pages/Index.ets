import ssh from 'libentry.so';
import { SftpPanel } from '../components/SftpPanel';
import { KeyAuthPanel, KeyMaterial } from '../components/KeyAuthPanel';
import { TerminalPage } from './TerminalPage';
import { MonitorPanel } from '../components/MonitorPanel';
import { AssistantPanel } from '../components/AssistantPanel';
import { RecoveryPanel } from '../components/RecoveryPanel';
import { monitorStore } from '../ops/MonitorStore';
import { OPS_VERSION } from '../ops/OpsRelease';
import { common } from '@kit.AbilityKit';
import { TrustedServer, TrustedMatch, findTrusted, matchTrusted, validTrustedFingerprint }
  from '../trusted/TrustedRegistry';
import { loadTrustedServers, saveTrustedServer, removeTrustedServer } from '../trusted/TrustedStore';

type AuthMode = 'password' | 'key';

@Entry
@Component
struct Index {
  @State nativeAvailable: boolean = false;
  @State host: string = '';
  @State port: string = '22';
  @State username: string = '';
  @State password: string = '';
  @State state: string = 'idle';
  @State message: string = '填写服务器信息，开始安全连接';
  @State fingerprint: string = '';
  @State cancelling: boolean = false;
  @State authMode: AuthMode = 'password';
  @State keyReady: boolean = false;
  @State keyResetToken: number = 0;
  @State private terminalConnectionId: number = 0;
  @State private connectionId: number = 0;
  @State private wide: boolean = false;
  @State private expanded: boolean = false;
  @State private opsView: string = 'files';
  @State private agentBusy: boolean = false;
  @State private suggestedService: string = '';
  @State private trustedServers: TrustedServer[] = [];
  @State private trustedAlias: string = '';
  @State private trustedMessage: string = '';
  @State private trustedBusy: boolean = false;
  @State private showTrusted: boolean = false;
  private timer: number = -1;
  private lastNativeMessage: string = '';
  // The key bytes stay out of responsive state and are cleared once the call returns.
  private keyMaterial: KeyMaterial | undefined = undefined;
  private keyPassphrase: string = '';

  aboutToAppear(): void {
    this.loadTrusted();
    this.refresh();
    this.timer = setInterval(() => this.refresh(), 200);
  }

  aboutToDisappear(): void {
    clearInterval(this.timer);
    monitorStore.stop();
    monitorStore.setContext(0, '', '');
    ssh.disconnect();
    this.password = '';
    this.dropKey();
  }

  onPageHide(): void {
    this.cancel();
  }

  onBackPress(): boolean {
    if (this.agentBusy) return true;
    if (this.terminalConnectionId !== 0) {
      this.closeTerminal();
      return true;
    }
    if (this.opsView !== 'files') {
      monitorStore.stop();
      this.opsView = 'files';
      return true;
    }
    return false;
  }

  private openTerminal(): void {
    const snapshot = ssh.status();
    if (snapshot.state !== 'connected' || this.cancelling || this.terminalConnectionId !== 0) return;
    if (!ssh.terminalCommand('open', '', 80, 24, snapshot.connectionId)) {
      this.message = '终端暂不可用，请等待当前文件操作或终端关闭后重试';
      return;
    }
    this.message = snapshot.message;
    this.terminalConnectionId = snapshot.connectionId;
  }

  private closeTerminal(): void {
    ssh.terminalCommand('close', '', 0, 0, this.terminalConnectionId);
    this.terminalConnectionId = 0;
  }

  private refresh(): void {
    const snapshot = ssh.status();
    const stateChanged = this.state !== snapshot.state;
    const wasCancelling = this.cancelling;
    this.nativeAvailable = snapshot.nativeAvailable;
    this.state = snapshot.state;
    this.fingerprint = snapshot.fingerprint;
    if (snapshot.state === 'connected' && !this.cancelling) {
      if (this.connectionId === 0 && this.wide) this.opsView = 'monitor';
      this.connectionId = snapshot.connectionId;
      monitorStore.setContext(snapshot.connectionId, this.opsHost(), snapshot.fingerprint);
    } else if (this.connectionId !== 0) {
      this.connectionId = 0;
      this.agentBusy = false;
      this.terminalConnectionId = 0;
      this.opsView = 'files';
      this.suggestedService = '';
      monitorStore.stop();
      monitorStore.setContext(0, '', '');
    }
    if (this.state === 'idle' || this.state === 'error' || this.state === 'preview') {
      this.cancelling = false;
    }
    if ((stateChanged || snapshot.message !== this.lastNativeMessage || wasCancelling !== this.cancelling) &&
      !this.cancelling) {
      this.message = snapshot.message;
    }
    if (stateChanged && this.state === 'verify' && !this.cancelling) {
      this.trustedAlias = '';
      this.trustedMessage = '';
      this.loadTrusted();
    }
    this.lastNativeMessage = snapshot.message;
    // Clear credentials once when a connection ends, so retry input survives later polls.
    // A failed key login also drops the selected key: silently reusing it is worse than
    // asking the user to pick the file again.
    if (stateChanged && (this.state === 'connected' || this.state === 'error' || this.state === 'idle')) {
      this.password = '';
      if (this.authMode === 'key' && this.keyReady) {
        this.dropKey();
      }
    }
  }

  /** Zero the key buffer and ask the panel to forget its selection. */
  private dropKey(): void {
    if (this.keyMaterial) {
      const view = new Uint8Array(this.keyMaterial.data);
      for (let i = 0; i < view.length; i++) {
        view[i] = 0;
      }
      this.keyMaterial = undefined;
    }
    this.keyPassphrase = '';
    this.keyReady = false;
    this.keyResetToken = this.keyResetToken + 1;
  }

  private busy(): boolean {
    return this.nativeAvailable && this.state !== 'idle' && this.state !== 'error';
  }

  private opsHost(): string {
    const address = this.host.includes(':') ? '[' + this.host.trim() + ']' : this.host.trim();
    return this.username.trim() + '@' + address + ':' + this.port;
  }

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private async loadTrusted(): Promise<void> {
    this.trustedServers = await loadTrustedServers(this.context());
  }

  private trustedMatch(): TrustedMatch {
    const port = Number(this.port);
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      return 'none';
    }
    return matchTrusted(this.trustedServers, this.host.trim(), port, this.fingerprint);
  }

  private trustedEntry(): TrustedServer | undefined {
    return findTrusted(this.trustedServers, this.host.trim(), Number(this.port));
  }

  /** Only called from an explicit button click on the fingerprint card. */
  private async registerTrusted(): Promise<void> {
    if (this.trustedBusy) return;
    const port = Number(this.port);
    if (!Number.isInteger(port) || !validTrustedFingerprint(this.fingerprint)) {
      this.trustedMessage = '当前指纹无效，无法登记';
      return;
    }
    this.trustedBusy = true;
    const saved = await saveTrustedServer(this.context(), this.host.trim(), port, this.fingerprint,
      this.trustedAlias);
    await this.loadTrusted();
    this.trustedBusy = false;
    if (saved) {
      this.trustedMessage = '已加入可信服务器列表，下次连接且指纹一致时会标注可信来源';
      this.trustedAlias = '';
    } else {
      this.trustedMessage = '无法保存可信服务器列表，请重试';
    }
  }

  private async forgetTrusted(host: string, port: number): Promise<void> {
    if (this.trustedBusy) return;
    this.trustedBusy = true;
    const saved = await removeTrustedServer(this.context(), host, port);
    await this.loadTrusted();
    this.trustedBusy = false;
    this.trustedMessage = saved ? '已从可信服务器列表移除' : '无法保存可信服务器列表，请重试';
  }

  private connect(): void {
    if (!this.nativeAvailable) return;
    const numericPort = Number(this.port);
    if (!/^\d+$/.test(this.port) || numericPort < 1 || numericPort > 65535) {
      this.message = '端口应为 1–65535 的整数';
      return;
    }
    if (this.username.trim().length === 0) {
      this.message = '请输入用户名';
      return;
    }
    if (this.authMode === 'password' && this.password.length === 0) {
      this.message = '请输入密码';
      return;
    }
    if (this.authMode === 'key' && !this.keyMaterial) {
      this.message = '请选择私钥文件';
      return;
    }
    if (!ssh.connect(this.host.trim(), numericPort)) {
      this.message = '请输入有效的 IPv4 / IPv6 地址，或等待上次连接结束';
      return;
    }
    this.cancelling = false;
    this.refresh();
  }

  /** Send credentials for the confirmed fingerprint, using the selected method. */
  private login(): void {
    if (this.authMode === 'password') {
      if (ssh.authenticate(this.username.trim(), this.password, this.fingerprint)) {
        this.password = '';
        this.state = 'authenticating';
        this.message = '正在验证用户名和密码…';
      } else {
        this.cancel();
      }
      return;
    }
    const material = this.keyMaterial;
    if (!material) {
      this.message = '请先选择私钥文件';
      return;
    }
    if (ssh.authenticateWithKey(this.username.trim(), material.data, this.keyPassphrase, this.fingerprint)) {
      this.keyPassphrase = '';
      this.state = 'authenticating';
      this.message = '正在验证私钥…';
    } else {
      this.message = '无法使用该私钥，请重新选择';
    }
  }

  private cancel(): void {
    if (!this.nativeAvailable) return;
    ssh.disconnect();
    monitorStore.stop();
    this.opsView = 'files';
    this.password = '';
    this.cancelling = true;
    this.agentBusy = false;
    this.message = '正在断开连接…';
  }

  private title(): string {
    if (this.cancelling) return '正在断开';
    switch (this.state) {
      case 'preview': return '预览模式';
      case 'connecting': return '正在连接';
      case 'handshaking': return '安全握手';
      case 'verify': return '核对服务器身份';
      case 'authenticating': return '正在登录';
      case 'connected': return '已安全连接';
      case 'error': return '连接失败';
      default: return '准备连接';
    }
  }

  @Builder
  fieldLabel(text: string) {
    Text(text).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#475569')
      .width('100%').margin({ top: 18, bottom: 8 })
  }

  @Builder
  connectionView() {
    Column({ space: 0 }) {
      Row() {
        Text('H').fontSize(22).fontWeight(FontWeight.Bold).fontColor(Color.White)
          .width(44).height(44).textAlign(TextAlign.Center).backgroundColor('#2563EB').borderRadius(14)
        Column({ space: 3 }) {
          Text(this.wide ? '连接管理' : 'HarmonySCP').fontSize(23).fontWeight(FontWeight.Bold).fontColor('#0F172A')
          Text('安全连接，从这里开始').fontSize(12).fontColor('#64748B')
        }.alignItems(HorizontalAlign.Start).margin({ left: 12 })
        Blank()
        Text('SSH').fontSize(10).fontWeight(FontWeight.Bold).fontColor('#2563EB')
      }.width('100%').margin({ bottom: 28 })

      Column({ space: 8 }) {
        Row({ space: 8 }) {
          Text('●').fontColor(this.state === 'connected' ? '#16A34A' : '#2563EB').fontSize(12)
          Text(this.title()).fontSize(17).fontWeight(FontWeight.Bold).fontColor('#0F172A')
        }.width('100%')
        Text(this.message).fontSize(13).lineHeight(21).fontColor('#64748B').width('100%')
      }.padding(20).width('100%').backgroundColor('#EFF6FF').borderRadius(18).margin({ bottom: 20 })

      GridRow({ columns: 12, gutter: { x: 20, y: 16 } }) {
        GridCol({ span: this.expanded ? 6 : 12 }) {
          Column({ space: 12 }) {
            Column() {
              Row() {
                Text('服务器信息').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#0F172A')
                Blank()
                Text('SSH / ' + (this.authMode === 'password' ? '密码认证' : '私钥认证')).fontSize(11).fontColor('#64748B')
              }.width('100%')
              this.fieldLabel('服务器 IP 地址')
              TextInput({ placeholder: '例如 192.168.1.10 或 ::1', text: this.host })
                .height(48).borderRadius(10).backgroundColor('#F1F5F9').enabled(this.nativeAvailable && !this.busy())
                .onChange((value: string) => this.host = value)
              this.fieldLabel('端口')
              TextInput({ placeholder: '22', text: this.port }).type(InputType.Number)
                .height(48).borderRadius(10).backgroundColor('#F1F5F9').enabled(this.nativeAvailable && !this.busy())
                .onChange((value: string) => this.port = value)
              this.fieldLabel('用户名')
              TextInput({ placeholder: '输入 SSH 用户名', text: this.username })
                .height(48).borderRadius(10).backgroundColor('#F1F5F9').enabled(this.nativeAvailable && !this.busy())
                .onChange((value: string) => this.username = value)
              this.fieldLabel('认证方式')
              Row({ space: 8 }) {
                Button('密码').layoutWeight(1).height(40).borderRadius(10)
                  .backgroundColor(this.authMode === 'password' ? '#2563EB' : '#E2E8F0')
                  .fontColor(this.authMode === 'password' ? Color.White : '#334155')
                  .enabled(!this.busy())
                  .onClick(() => {
                    if (this.authMode === 'password') return;
                    this.authMode = 'password';
                    this.dropKey();
                  })
                Button('私钥').layoutWeight(1).height(40).borderRadius(10)
                  .backgroundColor(this.authMode === 'key' ? '#2563EB' : '#E2E8F0')
                  .fontColor(this.authMode === 'key' ? Color.White : '#334155')
                  .enabled(!this.busy())
                  .onClick(() => {
                    if (this.authMode === 'key') return;
                    this.authMode = 'key';
                    this.password = '';
                  })
              }.width('100%').margin({ top: 4 })
              if (this.authMode === 'password') {
                this.fieldLabel('密码')
                TextInput({ placeholder: '密码仅用于本次连接', text: this.password }).type(InputType.Password)
                  .height(48).borderRadius(10).backgroundColor('#F1F5F9').enabled(this.nativeAvailable && !this.busy())
                  .onChange((value: string) => this.password = value)
              } else {
                this.fieldLabel('私钥文件')
                KeyAuthPanel({
                  interactive: this.nativeAvailable && !this.busy(),
                  resetToken: this.keyResetToken,
                  onKeyChanged: (material: KeyMaterial | undefined, passphrase: string) => {
                    this.keyMaterial = material;
                    this.keyPassphrase = passphrase;
                    this.keyReady = material !== undefined;
                  },
                })
              }
              if (!this.busy()) {
                Button(this.nativeAvailable ? '连接服务器' : '请在真机或模拟器上运行').width('100%').height(48).borderRadius(12)
                  .backgroundColor('#2563EB').enabled(this.nativeAvailable)
                  .margin({ top: 24 }).onClick(() => this.connect())
              } else {
                Button(this.state === 'connected' ? '断开连接' : '取消连接')
                  .width('100%').height(48).borderRadius(12).backgroundColor('#475569')
                  .enabled(!this.cancelling).margin({ top: 24 }).onClick(() => this.cancel())
              }
            }.width('100%').padding(22).backgroundColor(Color.White).borderRadius(20)

          }.width('100%').alignItems(HorizontalAlign.Start)
        }
        GridCol({ span: this.expanded ? 6 : 12 }) {
          Column({ space: 12 }) {
            if (this.state === 'verify' && !this.cancelling) {
              Column({ space: 12 }) {
                Text('确认服务器指纹').fontSize(17).fontWeight(FontWeight.Bold).fontColor('#0F172A').width('100%')
                if (this.trustedMatch() === 'match') {
                  Text('已匹配可信服务器：' + (this.trustedEntry()?.alias ?? '') + '。仍请确认本次指纹未发生变化。')
                    .fontSize(13).fontColor('#15803D').lineHeight(21).width('100%')
                } else if (this.trustedMatch() === 'mismatch') {
                  Text('警告：当前指纹与可信记录不一致。可信记录不会被自动更新，请重新通过可信渠道核对后再确认。')
                    .fontSize(13).fontColor('#B45309').lineHeight(21).width('100%')
                } else {
                  Text('请向服务器管理员核对下方 SHA256 指纹。每次连接都需要确认。')
                    .fontSize(13).fontColor('#64748B').lineHeight(21).width('100%')
                }
                Text(this.fingerprint).fontSize(13).fontFamily('monospace').fontColor('#1D4ED8')
                  .copyOption(CopyOptions.InApp).width('100%')
                TextInput({ placeholder: '可信别名（可选），如实验室服务器', text: this.trustedAlias })
                  .height(44).borderRadius(10).backgroundColor('#F1F5F9').enabled(!this.trustedBusy)
                  .onChange((value: string) => this.trustedAlias = value)
                Button('指纹一致，确认并登录').width('100%').backgroundColor('#2563EB')
                  .onClick(() => this.login())
                if (this.trustedMatch() === 'match') {
                  if (this.trustedAlias.trim().length > 0) {
                    Button('更新可信别名').width('100%').backgroundColor('#E2E8F0').fontColor('#334155')
                      .enabled(!this.trustedBusy).onClick(() => this.registerTrusted())
                  }
                } else if (this.trustedMatch() === 'mismatch') {
                  Button('指纹已核对，更新可信记录').width('100%').backgroundColor('#E2E8F0').fontColor('#334155')
                    .enabled(!this.trustedBusy).onClick(() => this.registerTrusted())
                } else {
                  Button('加入可信服务器列表').width('100%').backgroundColor('#E2E8F0').fontColor('#334155')
                    .enabled(!this.trustedBusy).onClick(() => this.registerTrusted())
                }
                Button('拒绝并断开').width('100%').backgroundColor('#E2E8F0').fontColor('#334155')
                  .onClick(() => this.cancel())
                if (this.trustedMessage.length > 0) {
                  Text(this.trustedMessage).fontSize(12).fontColor('#475569').width('100%')
                }
              }.padding(22).width('100%').backgroundColor(Color.White).borderRadius(20).margin({ top: 16 })
            }
            if (this.expanded && this.state !== 'verify') {
              Column({ space: 10 }) {
                Text('服务器身份核对').fontSize(18).fontWeight(FontWeight.Bold).fontColor('#10233C')
                Text('建立连接后，请与管理员提供的 SHA256 指纹逐一核对。确认一致后才会发送认证信息。')
                  .fontSize(14).lineHeight(23).fontColor('#405575')
              }.width('100%').alignItems(HorizontalAlign.Start).padding(22).backgroundColor('#E8F2FF').borderRadius(18)
            }
            if (this.expanded || !this.busy() || this.showTrusted) {
              Column({ space: 10 }) {
                Row() {
                  Text('可信服务器（' + this.trustedServers.length + '）').fontSize(15).fontWeight(FontWeight.Bold)
                    .fontColor('#0F172A')
                  Blank()
                  Button(this.showTrusted ? '收起' : '管理').height(32).fontSize(12).backgroundColor('#E2E8F0')
                    .fontColor('#334155').onClick(() => this.showTrusted = !this.showTrusted)
                }.width('100%')
                if (this.showTrusted) {
                  if (this.trustedServers.length === 0) {
                    Text('暂无可信服务器。请在指纹确认卡片中核对后加入。').fontSize(12).fontColor('#64748B').width('100%')
                  } else {
                    ForEach(this.trustedServers, (item: TrustedServer) => {
                      Column({ space: 4 }) {
                        Text(item.alias).fontSize(13).fontWeight(FontWeight.Medium).fontColor('#0F172A').width('100%')
                        Text(item.host + ':' + item.port).fontSize(12).fontColor('#475569').width('100%')
                        Text(item.fingerprint).fontSize(11).fontFamily('monospace').fontColor('#1D4ED8').width('100%')
                        Text('最近确认：' + (item.confirmedAt > 0 ? new Date(item.confirmedAt).toLocaleString() : '未知'))
                          .fontSize(11).fontColor('#64748B').width('100%')
                        Button('移除').height(30).fontSize(12).backgroundColor('#FEE2E2').fontColor('#B91C1C')
                          .enabled(!this.trustedBusy).onClick(() => this.forgetTrusted(item.host, item.port))
                      }.padding(10).width('100%').backgroundColor('#F8FAFC').borderRadius(10)
                    }, (item: TrustedServer) => item.host + ':' + item.port)
                  }
                  if (this.trustedMessage.length > 0) {
                    Text(this.trustedMessage).fontSize(12).fontColor('#475569').width('100%')
                  }
                }
              }.width('100%').padding(18).backgroundColor(Color.White).borderRadius(18).margin({ top: 16 })
            }
          }.width('100%').alignItems(HorizontalAlign.Start)
        }
      }.width('100%')
      if (!this.wide && this.state === 'connected' && !this.cancelling) {
        Button('打开终端').width('100%').margin({ top: 16 }).onClick(() => this.openTerminal())
        Button('主机监控').width('100%').margin({ top: 12 }).onClick(() => this.opsView = 'monitor')
        if (OPS_VERSION >= 2) {
          Button('问运维助手').width('100%').margin({ top: 12 }).onClick(() => this.opsView = 'assistant')
        }
      }
      Text('SSH 登录与 SFTP 远程文件管理\n支持 IPv4 / IPv6 · 不保存密码或私钥 · 指纹确认限时 2 分钟')
        .fontSize(11).lineHeight(19).fontColor('#64748B').textAlign(TextAlign.Center).margin({ top: 24, bottom: 24 })
    }.constraintSize({ maxWidth: this.expanded ? 1100 : 640 }).width('100%').padding({ left: 20, right: 20, top: 28 })
  }

  private switchPage(page: string): void {
    if (this.terminalConnectionId !== 0) this.closeTerminal();
    if (page === 'terminal') {
      monitorStore.stop();
      this.openTerminal();
      if (this.terminalConnectionId === 0) this.opsView = 'connection';
      else this.opsView = 'files';
      return;
    }
    if (page !== 'monitor') monitorStore.stop();
    this.opsView = page;
  }

  @Builder
  destination(page: string, label: string, icon: Resource) {
    Row({ space: 14 }) {
      Image(icon).width(21).height(21)
      Text(label).fontSize(16).fontWeight(FontWeight.Medium).fontColor('#152D4A')
    }.height(50).width('100%').padding({ left: 16 }).borderRadius(12)
      .backgroundColor((this.terminalConnectionId !== 0 ? 'terminal' :
        (this.connectionId === 0 && this.opsView === 'files' ? 'connection' : (this.opsView === 'agent' ? 'assistant' : this.opsView))) === page ?
        '#CDDEFF' : Color.Transparent)
      .opacity(this.connectionId !== 0 || page === 'connection' ? 1 : 0.45)
      .enabled(!this.agentBusy && !this.cancelling && (this.connectionId !== 0 || page === 'connection'))
      .focusable(true).accessibilityText(label)
      .onClick(() => {
        if (page !== 'terminal' || this.terminalConnectionId === 0) this.switchPage(page);
      })
  }

  @Builder
  sidebar() {
    Scroll() {
      Column({ space: 6 }) {
        Row({ space: 10 }) {
          Text('H').width(36).height(36).textAlign(TextAlign.Center).fontSize(22)
            .fontWeight(FontWeight.Bold).fontColor(Color.White).backgroundColor('#1763F5').borderRadius(10)
          Text('HarmonySCP').fontSize(20).fontWeight(FontWeight.Bold).fontColor('#10233C')
        }.width('100%').padding({ left: 8, bottom: 24 })
        Text(this.connectionId ? this.username.trim() : '尚未连接服务器').maxLines(1)
          .textOverflow({ overflow: TextOverflow.Ellipsis }).fontSize(14).fontColor('#324966').width('92%')
        if (this.connectionId !== 0) {
          Text(this.host.trim() + '  ·  ' + this.port).fontSize(13).fontColor('#405575').width('92%')
        }
        Text(this.title()).fontSize(13).fontColor(this.connectionId ? '#087956' : '#456080').width('92%')
        Divider().color('#D0DFF5').margin({ top: 14, bottom: 14 })
        this.destination('connection', '连接管理', $r('app.media.nav_connect'))
        this.destination('monitor', '主机监控', $r('app.media.nav_monitor'))
        this.destination('terminal', 'SSH 终端', $r('app.media.nav_shell'))
        this.destination('files', 'SFTP 文件', $r('app.media.nav_files'))
        if (OPS_VERSION >= 2) {
          this.destination('assistant', '运维助手', $r('app.media.nav_assist'))
        }
        if (OPS_VERSION >= 3) {
          this.destination('recovery', '服务恢复', $r('app.media.nav_restore'))
        }
      }.width('100%').padding(14)
    }.width(this.expanded ? 240 : 210).height('100%').align(Alignment.Top).backgroundColor('#EAF2FF')
  }

  build() {
    Row() {
      if (this.wide) {
        Column() {
          Column() {
            this.sidebar()
          }.layoutWeight(1)
          if (this.connectionId !== 0) {
            Button('断开连接').fontColor('#354962').backgroundColor('#DBE8FC').width('85%')
              .margin({ bottom: 18 }).onClick(() => this.cancel())
          }
        }.width(this.expanded ? 240 : 210).height('100%').backgroundColor('#EAF2FF')
      }
      Stack() {
        // Preserve file selection and pending exports across navigation and resize.
        Scroll() {
          Column() {
            Column() {
              this.connectionView()
            }.width('100%').visibility(!this.wide || !this.connectionId || this.opsView === 'connection' ?
              Visibility.Visible : Visibility.None)
            if (this.nativeAvailable) {
              SftpPanel({ visiblePage: !this.wide || (this.opsView === 'files' && this.terminalConnectionId === 0),
                connected: this.state === 'connected' && !this.cancelling, expanded: this.expanded })
                .visibility(!this.wide || !this.connectionId || this.opsView === 'files' ?
                  Visibility.Visible : Visibility.None)
            }
          }.width('100%').padding({ left: 16, right: 16, bottom: 24 })
        }.width('100%').height('100%').align(Alignment.Top)
          .visibility(this.terminalConnectionId === 0 && (this.opsView === 'files' || this.opsView === 'connection') ?
            Visibility.Visible : Visibility.None)
        if (this.connectionId !== 0 && this.opsView !== 'files' && this.opsView !== 'connection') {
          Scroll() {
            Column({ space: 14 }) {
              if (!this.wide && !this.agentBusy) {
                Button('返回终端与文件').width('100%').onClick(() => this.switchPage('files'))
                Row({ space: 8 }) {
                  Button('监控').layoutWeight(1).onClick(() => this.switchPage('monitor'))
                  if (OPS_VERSION >= 2) {
                    Button('运维助手').layoutWeight(1).onClick(() => this.switchPage('assistant'))
                  }
                  if (OPS_VERSION >= 3) {
                    Button('故障处置').layoutWeight(1).onClick(() => this.switchPage('recovery'))
                  }
                }.width('100%')
              }
              if (this.opsView === 'monitor') {
                MonitorPanel({ wide: this.wide, connectionId: this.connectionId, host: this.opsHost(),
                  fingerprint: this.fingerprint, active: true, assistantEnabled: OPS_VERSION >= 2,
                  onAsk: () => this.opsView = 'assistant' })
              } else if (this.opsView === 'assistant' && OPS_VERSION >= 2) {
                AssistantPanel({ desktop: this.wide, connectionId: this.connectionId, host: this.opsHost(), fingerprint: this.fingerprint,
                  allowRecovery: OPS_VERSION >= 3,
                  onAgent: (service: string) => {
                    this.suggestedService = service;
                    this.opsView = 'agent';
                  },
                  onRecoverySuggested: (service: string) => {
                    if (OPS_VERSION < 3) return;
                    this.suggestedService = service;
                    this.opsView = 'recovery';
                  } })
              } else if (this.opsView === 'agent' && OPS_VERSION >= 3) {
                RecoveryPanel({ automatic: true, desktop: this.expanded, connectionId: this.connectionId,
                  host: this.opsHost(), fingerprint: this.fingerprint, suggestedService: this.suggestedService,
                  onBusy: (busy: boolean) => { this.agentBusy = busy; } })
              } else if (this.opsView === 'recovery' && OPS_VERSION >= 3) {
                RecoveryPanel({ desktop: this.expanded, connectionId: this.connectionId, host: this.opsHost(), fingerprint: this.fingerprint,
                  suggestedService: this.suggestedService })
              }
            }.width('100%').padding(16)
          }.width('100%').height('100%').backgroundColor('#F8FAFC')
        }

        if (this.terminalConnectionId !== 0) {
          TerminalPage({
            connectionId: this.terminalConnectionId,
            onReturn: () => this.closeTerminal()
          })
        }
      }.layoutWeight(1).height('100%').backgroundColor('#F6F8FC')
    }.width('100%').height('100%').onAreaChange((_old: Area, area: Area) => {
      const width = Number(area.width);
      this.wide = width >= 840;
      this.expanded = width >= 1100;
    })
  }
}
