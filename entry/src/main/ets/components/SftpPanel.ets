import { common } from '@kit.AbilityKit';
import { fileIo, picker } from '@kit.CoreFileKit';
import ssh, { RemoteEntry } from 'libentry.so';

const DOWNLOAD_FILE: string = '/payload';

@Component
export struct SftpPanel {
  @Prop visiblePage: boolean = true;
  @Prop expanded: boolean = false;
  @Prop connected: boolean = false;
  @State directory: string = '';
  @State pathInput: string = '.';
  @State entries: RemoteEntry[] = [];
  @State selected: RemoteEntry | undefined = undefined;
  @State listing: boolean = false;
  @State listMessage: string = '';
  @State operationMessage: string = '';
  @State editor: string = '';
  @State nameInput: string = '';
  @State hasUpload: boolean = false;
  @State uploadName: string = '';
  @State message: string = '登录后浏览远程文件。上传也可在连接前选好本地文件';
  @State busy: boolean = false;
  @State running: boolean = false;
  @State cancelling: boolean = false;
  @State readyToSave: boolean = false;
  @State bytes: number = 0;
  @State total: number = 0;
  private timer: number = -1;
  private active: boolean = false;
  private uploadUri: string = '';
  private downloadDir: string = '';
  private downloadName: string = '';
  private browserConnection: number = -1;
  private remoteAction: string = '';
  private uploadDirectory: string = '';

  aboutToAppear(): void {
    this.active = true;
    this.timer = setInterval(() => this.refresh(), 200);
  }

  aboutToDisappear(): void {
    this.active = false;
    clearInterval(this.timer);
    if (this.running) ssh.cancelTransfer();
    if (this.downloadDir) this.removeCache(this.downloadDir);
  }

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private async removeCache(directory: string): Promise<void> {
    try {
      await fileIo.rmdir(directory);
    } catch {
      // This directory contains only temporary data under the application's cache.
    }
  }

  private async closeFile(file: fileIo.File | undefined): Promise<void> {
    if (!file) return;
    try {
      await fileIo.close(file);
    } catch {
      // Never retry close, as the descriptor may already have been released.
    }
  }

  private async pickUpload(): Promise<void> {
    this.busy = true;
    let file: fileIo.File | undefined;
    try {
      const result = await new picker.DocumentViewPicker(this.context()).select({ maxSelectNumber: 1 });
      if (!this.active || result.length === 0) return;
      file = await fileIo.open(result[0], fileIo.OpenMode.READ_ONLY);
      if (!this.active) return;
      this.uploadName = file.name;
      this.hasUpload = true;
      this.uploadUri = result[0];
      this.message = '已选择上传文件';
    } catch {
      this.message = '无法选择或打开文件，请重试';
    } finally {
      await this.closeFile(file);
      this.busy = false;
    }
  }

  private childPath(name: string): string {
    return this.directory === '/' ? '/' + name : this.directory + '/' + name;
  }

  private validName(name: string): boolean {
    return name.length > 0 && name !== '.' && name !== '..' && !name.includes('/') && !name.includes('\u0000');
  }

  private blocked(): boolean {
    return this.running || this.busy || this.listing;
  }

  private requestRemote(action: string, path: string, name: string = ''): void {
    if (!this.connected || this.blocked()) return;
    if (!ssh.startRemote(action, path, name, this.browserConnection)) {
      this.operationMessage = '无法开始远端操作，请检查路径、连接状态后重试';
      return;
    }
    this.remoteAction = action;
    this.listing = true;
  }

  private navigate(path: string): void {
    if (path !== '.' && !path.startsWith('/')) {
      this.operationMessage = '请输入以 / 开头的目录路径，或输入 . 返回登录目录';
      return;
    }
    this.editor = '';
    this.operationMessage = '';
    this.requestRemote('list', path);
  }

  private refreshBrowser(): void {
    const connection = ssh.status();
    if (!this.connected || connection.state !== 'connected') {
      if (this.browserConnection !== -1) {
        if (this.listing) {
          const result = ssh.remoteStatus();
          this.message = result.state === 'running' ? '连接已断开，请重新连接并刷新目录核对结果' : result.message;
        }
        this.browserConnection = -1;
        this.directory = '';
        this.pathInput = '.';
        this.entries = [];
        this.selected = undefined;
        this.listing = false;
        this.editor = '';
        this.listMessage = '';
        this.operationMessage = '';
      }
      return;
    }
    if (this.browserConnection !== connection.connectionId) {
      if (!this.visiblePage || this.blocked()) return;
      this.browserConnection = connection.connectionId;
      this.navigate('.');
      return;
    }
    if (!this.listing) return;
    const result = ssh.remoteStatus();
    if (result.state === 'running') return;
    this.listing = false;
    if (result.state !== 'succeeded') {
      this.operationMessage = result.message;
      return;
    }
    this.selected = undefined;
    if (this.remoteAction === 'list') {
      this.directory = result.path;
      this.pathInput = result.path;
      this.entries = result.entries;
      this.listMessage = result.message;
    } else {
      this.operationMessage = result.message;
      this.entries = [];
      this.listMessage = '';
      this.requestRemote('list', this.directory);
    }
  }

  private submitEdit(): void {
    const entry = this.selected;
    if (this.editor === 'delete') {
      if (entry) this.requestRemote(entry.kind === 'directory' ? 'rmdir' : 'unlink', this.childPath(entry.name));
    } else {
      if (!this.validName(this.nameInput)) {
        this.operationMessage = '请输入单个有效名称，名称不能包含 /';
        return;
      }
      if (this.editor === 'mkdir') {
        this.requestRemote('mkdir', this.childPath(this.nameInput));
      } else if (entry) {
        if (entry.name === this.nameInput) {
          this.editor = '';
          return;
        }
        this.requestRemote('rename', this.childPath(entry.name), this.nameInput);
      }
    }
    if (this.listing) this.editor = '';
  }

  private fileSize(size: number): string {
    if (size >= 1073741824) return (size / 1073741824).toFixed(1) + ' GiB';
    if (size >= 1048576) return (size / 1048576).toFixed(1) + ' MiB';
    if (size >= 1024) return (size / 1024).toFixed(1) + ' KiB';
    return size.toString() + ' B';
  }

  private entryInfo(entry: RemoteEntry): string {
    let label = entry.kind === 'directory' ? '文件夹' :
      (entry.kind === 'file' ? '文件' : (entry.kind === 'link' ? '符号链接' : '其他类型'));
    if (entry.kind === 'file' && entry.size >= 0) label += ' · ' + entry.size.toString() + ' 字节';
    if (entry.modified >= 0) label += ' · ' + new Date(entry.modified * 1000).toLocaleString();
    return label;
  }

  private async start(upload: boolean, name: string): Promise<void> {
    const connection = ssh.status();
    const path = this.childPath(name);
    if (connection.state !== 'connected' || connection.connectionId !== this.browserConnection) {
      this.message = '请先连接并确认服务器身份';
      return;
    }
    if (!this.directory || !this.validName(name)) {
      this.message = '请确认当前目录和文件名';
      return;
    }
    this.busy = true;
    let file: fileIo.File | undefined;
    let directory: string = '';
    try {
      if (upload) {
        file = await fileIo.open(this.uploadUri, fileIo.OpenMode.READ_ONLY);
      } else {
        directory = await fileIo.mkdtemp(this.context().cacheDir + '/sftp-XXXXXX');
        file = await fileIo.open(directory + DOWNLOAD_FILE, fileIo.OpenMode.WRITE_ONLY | fileIo.OpenMode.CREATE);
      }
      if (!this.active) return;
      if (!ssh.startTransfer(upload, file.fd, path, connection.connectionId)) {
        this.message = '无法开始传输，请检查连接状态和远端路径';
        return;
      }
      this.uploadDirectory = upload ? this.directory : '';
      if (!upload) {
        this.downloadDir = directory;
        this.downloadName = name;
        directory = '';
      }
      this.bytes = 0;
      this.total = 0;
      this.running = true;
    } catch {
      this.message = upload ? '无法打开上传文件，请重新选择' : '无法创建下载缓存，请检查剩余存储空间';
    } finally {
      await this.closeFile(file);
      if (directory) await this.removeCache(directory);
      this.busy = false;
    }
  }

  private refresh(): void {
    this.refreshBrowser();
    if (!this.running || this.busy) return;
    const snapshot = ssh.transferStatus();
    if (this.bytes !== snapshot.bytes) this.bytes = snapshot.bytes;
    if (this.total !== snapshot.total) this.total = snapshot.total;
    const message = this.cancelling && snapshot.state === 'running' ? '正在取消传输…' : snapshot.message;
    if (this.message !== message) this.message = message;
    if (snapshot.state === 'running') return;
    this.running = false;
    this.cancelling = false;
    if (snapshot.state === 'succeeded' && this.uploadDirectory === this.directory && this.uploadDirectory) {
      this.requestRemote('list', this.directory);
    }
    this.uploadDirectory = '';
    if (this.downloadDir && !this.readyToSave) {
      if (snapshot.state === 'succeeded') {
        this.readyToSave = true;
      } else {
        this.removeCache(this.downloadDir);
        this.downloadDir = '';
      }
    }
  }

  private discardDownload(): void {
    const directory = this.downloadDir;
    this.downloadDir = '';
    this.readyToSave = false;
    this.removeCache(directory);
  }

  private async saveDownload(): Promise<void> {
    this.busy = true;
    let target: fileIo.File | undefined;
    try {
      const result = await new picker.DocumentViewPicker(this.context()).save({ newFileNames: [this.downloadName] });
      if (!this.active || result.length === 0) return;
      target = await fileIo.open(result[0], fileIo.OpenMode.WRITE_ONLY | fileIo.OpenMode.TRUNC);
      await fileIo.copyFile(this.downloadDir + DOWNLOAD_FILE, target.fd);
      const completedFile = target;
      target = undefined;
      await fileIo.close(completedFile);
      this.discardDownload();
      this.message = '文件已保存到设备';
    } catch {
      this.message = '导出失败，可重试。所选位置可能已有部分文件';
    } finally {
      await this.closeFile(target);
      this.busy = false;
    }
  }

  @Builder
  actions() {
    Column({ space: 12 }) {
      if (this.expanded) {
        Text('文件详情').fontSize(18).fontWeight(FontWeight.Bold).width('100%')
        if (!this.selected && !this.editor) {
          Text('选择文件或文件夹查看详情').fontSize(14).fontColor('#64748B')
        }
      }
      if (this.selected && (this.selected.kind === 'file' || this.selected.kind === 'directory')) {
        if (this.expanded) {
          Image(this.selected.kind === 'directory' ? $r('app.media.nav_files') : $r('app.media.file_document'))
            .width(72).height(72).margin({ top: 12, bottom: 8 })
        }
        Text(this.selected.name).width('100%').maxLines(2).textOverflow({ overflow: TextOverflow.Ellipsis })
        Text(this.entryInfo(this.selected)).fontSize(13).fontColor('#526580').width('100%')
        Flex({ direction: this.expanded ? FlexDirection.Column : FlexDirection.Row }) {
          if (this.selected.kind === 'file') {
            Button('下载文件').width(this.expanded ? '100%' : '33%').margin({ bottom: 8 }).enabled(!this.blocked() && !this.editor && !this.readyToSave)
              .onClick(() => { if (this.selected) this.start(false, this.selected.name); })
          } else {
            Button('打开文件夹').width(this.expanded ? '100%' : '33%').margin({ bottom: 8 }).enabled(!this.blocked() && !this.editor)
              .onClick(() => { if (this.selected) this.navigate(this.childPath(this.selected.name)); })
          }
          Button('重命名').fontColor('#214879').backgroundColor('#E2EDFF').width(this.expanded ? '100%' : '33%').margin({ bottom: 8 }).enabled(!this.blocked() && !this.editor)
            .onClick(() => { this.nameInput = this.selected?.name ?? ''; this.editor = 'rename'; })
          Button('删除').backgroundColor('#FFF0EF').fontColor('#BD2535').width(this.expanded ? '100%' : '33%').margin({ bottom: 8 }).enabled(!this.blocked() && !this.editor)
            .onClick(() => { this.editor = 'delete'; })
        }.width('100%')
      }
      if (this.editor) {
        if (this.editor === 'delete') {
          Text(this.selected?.kind === 'directory' ?
            '删除空文件夹「' + this.selected.name + '」？' :
            '删除文件「' + (this.selected?.name ?? '') + '」？').width('100%')
        } else {
          TextInput({ placeholder: '输入名称', text: this.nameInput })
            .onChange((value: string) => this.nameInput = value)
        }
        Row({ space: 6 }) {
          Button(this.editor === 'delete' ? '确认删除' : '确认').layoutWeight(1)
            .enabled(!this.blocked()).onClick(() => this.submitEdit())
          Button('取消').layoutWeight(1).onClick(() => { this.editor = ''; })
        }.width('100%')
      }
    }.width('100%')
  }

  @Builder
  remoteBrowser() {
    Column({ space: 8 }) {
      GridRow({ columns: 12, gutter: { x: 8, y: 8 } }) {
        GridCol({ span: this.expanded ? 7 : 12 }) {
          TextInput({ placeholder: '远端目录路径，或 .', text: this.pathInput })
            .enabled(!this.blocked() && !this.editor)
            .onChange((value: string) => this.pathInput = value)
            .onSubmit(() => this.navigate(this.pathInput))
        }
        GridCol({ span: this.expanded ? 5 : 12 }) {
          Row({ space: 6 }) {
            Button('前往').layoutWeight(1).enabled(!this.blocked() && !this.editor)
              .onClick(() => this.navigate(this.pathInput))
            Button('上一级').layoutWeight(1).fontColor('#214879').backgroundColor('#E8F1FF')
              .enabled(!this.blocked() && !this.editor && this.directory.length > 1)
              .onClick(() => this.navigate(this.directory.substring(0, this.directory.lastIndexOf('/')) || '/'))
            Button('刷新').layoutWeight(1).fontColor('#214879').backgroundColor('#E8F1FF')
              .enabled(!this.blocked() && !this.editor).onClick(() => this.navigate(this.directory || this.pathInput))
          }.width('100%')
        }
      }.width('100%')
      if (this.directory) {
        Text(this.directory).width('100%').fontWeight(FontWeight.Medium).copyOption(CopyOptions.InApp)
        if (this.entries.length > 0) {
          if (this.expanded) {
            Row({ space: 10 }) {
              Text('名称').layoutWeight(1)
              Text('大小').width(100)
              Text('修改时间').width(142)
            }.width('100%').padding(8).backgroundColor('#EFF4FB').borderRadius(8)
          }
          List({ space: 3 }) {
            ForEach(this.entries, (entry: RemoteEntry) => {
              ListItem() {
                Row({ space: 10 }) {
                  Image(entry.kind === 'directory' ? $r('app.media.nav_files') : $r('app.media.file_document'))
                    .width(22).height(22)
                  Column({ space: 4 }) {
                    Text(entry.name).fontSize(15).maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
                    if (!this.expanded) {
                      Text(this.entryInfo(entry)).fontSize(11).fontColor('#64748B')
                    }
                  }.layoutWeight(1).alignItems(HorizontalAlign.Start)
                  if (this.expanded) {
                    Text(entry.kind === 'file' && entry.size >= 0 ? this.fileSize(entry.size) : '—')
                      .fontSize(12).width(100).fontColor('#475569')
                    Text(entry.modified >= 0 ? new Date(entry.modified * 1000).toLocaleString() : '—')
                      .fontSize(12).width(142).fontColor('#475569')
                  }
                }.width('100%').padding(8).constraintSize({ minHeight: 50 })
                  .backgroundColor(this.selected?.name === entry.name ? '#DBEAFE' : '#F8FAFC')
                  .borderRadius(8)
                  .onClick(() => {
                    if (!this.blocked() && !this.editor) this.selected = entry;
                  })
                }
            }, (entry: RemoteEntry) => entry.name + '|' + entry.kind + '|' + entry.size + '|' + entry.modified)
          }.width('100%').height(Math.min(this.expanded ? 440 : 300, this.entries.length * 58))
            .nestedScroll({ scrollForward: NestedScrollMode.SELF_FIRST, scrollBackward: NestedScrollMode.SELF_FIRST })
        }
        Button('新建文件夹').width('100%').visibility(this.expanded ? Visibility.None : Visibility.Visible).enabled(!this.blocked() && !this.editor)
          .onClick(() => { this.nameInput = ''; this.editor = 'mkdir'; })
        if (!this.expanded) this.actions()
      }
      if (this.listing || this.listMessage) {
        Text(this.listing ? '正在处理远端请求…' : this.listMessage).fontSize(12).width('100%')
      }
      if (this.operationMessage) Text(this.operationMessage).fontSize(13).width('100%')
    }.width('100%')
  }

  build() {
    Column({ space: 10 }) {
      Row({ space: 12 }) {
        Text('SFTP 远程文件').fontSize(19).fontWeight(FontWeight.Bold).layoutWeight(1)
        if (this.expanded && this.connected && this.directory) {
          Button('新建文件夹').fontColor('#214879').backgroundColor('#E8F1FF')
            .enabled(!this.blocked() && !this.editor).onClick(() => { this.nameInput = ''; this.editor = 'mkdir'; })
        }
        if (this.expanded) {
          Button(this.hasUpload ? '重新选择上传文件' : '选择上传文件')
            .enabled(!this.blocked() && !this.editor)
            .onClick(() => { this.pickUpload(); })
        }
      }.width('100%')
      if (!this.expanded) {
        Button(this.hasUpload ? '重新选择上传文件' : '选择上传文件')
          .width('100%').enabled(!this.blocked() && !this.editor)
          .onClick(() => { this.pickUpload(); })
      }
      if (this.connected) {
        Row({ space: 20 }) {
          Column() {
            this.remoteBrowser()
          }.layoutWeight(1)
          if (this.expanded) {
            Column() {
              this.actions()
            }.width(248).padding(16).backgroundColor('#F5F8FE').borderRadius(14)
          }
        }.alignItems(VerticalAlign.Top).width('100%')
      }
      if (this.hasUpload) {
        TextInput({ placeholder: '上传文件名', text: this.uploadName })
          .enabled(!this.blocked() && !this.editor)
          .onChange((value: string) => this.uploadName = value)
        if (this.connected && this.directory) {
          Button('上传到当前目录').width('100%').enabled(!this.blocked() && !this.editor)
            .onClick(() => { this.start(true, this.uploadName); })
        }
      }
      if (this.running) {
        if (this.total > 0) {
          Progress({ value: this.bytes / this.total * 100, total: 100 }).width('100%')
          Text(`${this.bytes} / ${this.total} 字节`).fontSize(12).width('100%')
        }
        Button('取消传输').width('100%').enabled(!this.cancelling).onClick(() => {
          this.cancelling = true;
          ssh.cancelTransfer();
          this.refresh();
        })
      }
      if (this.readyToSave) {
        Text(this.downloadName).fontSize(13).width('100%')
        Row({ space: 8 }) {
          Button('保存下载文件').layoutWeight(1).enabled(!this.busy && !this.running)
            .onClick(() => { this.saveDownload(); })
          Button('丢弃下载').layoutWeight(1).enabled(!this.busy && !this.running).onClick(() => {
            this.discardDownload();
            this.message = '已丢弃下载文件';
          })
        }.width('100%')
      }
      Text(this.connected && this.message.startsWith('登录后浏览') ? '' : this.message).fontSize(13).lineHeight(21).fontColor('#64748B').width('100%')
    }.padding(22).width('100%').backgroundColor(Color.White).borderRadius(20).margin({ top: 16 })
  }
}
