import ssh from 'libentry.so';
import { opsTransport } from './OpsTransport';

export interface RecoveryRecord {
  id: string;
  host: string;
  fingerprint: string;
  service: string;
  time: number;
  before: string;
  after: string;
  outcome: string;
}

export interface RecoveryView {
  state: string;
  message: string;
  service: string;
  before: string;
  after: string;
  expiresAt: number;
}

export interface RecoveryJournal {
  save(record: RecoveryRecord): Promise<void>;
}

export function serviceProperty(output: string, key: string): string {
  const line = output.split('\n').find((item: string) => item.startsWith(key + '='));
  return line === undefined ? '' : line.substring(key.length + 1).trim();
}

export function validRecoveryService(service: string): boolean {
  return /^[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service$/.test(service) && !service.includes('..');
}

export function validHealthUrl(url: string): boolean {
  if (url === '') return true;
  const match = /^http:\/\/127\.0\.0\.1:([0-9]{1,5})\/[A-Za-z0-9_./?=&%-]*$/.exec(url);
  return match !== null && Number(match[1]) > 0 && Number(match[1]) <= 65535 && url.length <= 256;
}

// The model has no reference to this controller. Only a user-confirmed plan can
// consume the Native one-shot token. A journal entry is flushed before dispatch.
export class RecoveryController {
  private connectionId: number;
  private host: string;
  private fingerprint: string;
  private journal: RecoveryJournal;
  private changed: (view: RecoveryView) => void;
  private generation: number = 0;
  private token: string = '';
  private healthUrl: string = '';
  private view: RecoveryView = {
    state: 'idle', message: '先指定本次连接允许恢复的服务，再生成处置建议。',
    service: '', before: '', after: '', expiresAt: 0
  };

  constructor(connectionId: number, host: string, fingerprint: string,
    journal: RecoveryJournal, changed: (view: RecoveryView) => void) {
    this.connectionId = connectionId;
    this.host = host;
    this.fingerprint = fingerprint;
    this.journal = journal;
    this.changed = changed;
  }

  snapshot(): RecoveryView { return this.view; }

  private current(generation: number): boolean {
    const status = ssh.status();
    return generation === this.generation && status.state === 'connected' &&
      status.connectionId === this.connectionId && status.fingerprint === this.fingerprint;
  }

  private update(state: string, message: string): void {
    this.view = { state: state, message: message, service: this.view.service,
      before: this.view.before, after: this.view.after, expiresAt: this.view.expiresAt };
    this.changed(this.view);
  }

  async propose(service: string, healthUrl: string): Promise<void> {
    if (this.view.state === 'checking' || this.view.state === 'executing' || this.view.state === 'verifying') return;
    const generation = ++this.generation;
    this.token = '';
    if (!this.current(generation)) { this.update('failed', '连接已改变，请重新登录并核对主机。'); return; }
    if (!validRecoveryService(service) || !validHealthUrl(healthUrl)) {
      this.update('failed', '请输入完整的 .service 名称；健康检查仅支持 http://127.0.0.1:端口/路径。'); return;
    }
    this.healthUrl = healthUrl;
    this.view = { state: 'checking', message: '', service: service, before: '', after: '', expiresAt: 0 };
    this.update('checking', '正在检查服务是否存在、是否已恢复及当前账号可见的启动能力…');
    try {
      const result = await opsTransport.exec('service', service, this.connectionId);
      if (!this.current(generation)) return;
      const load = serviceProperty(result.output, 'LoadState');
      const active = serviceProperty(result.output, 'ActiveState');
      this.view.before = active || '未知';
      if (result.state !== 'done' || load !== 'loaded' || active === '') {
        this.update('failed', '无法预检服务：' + (load === 'not-found' ? '服务不存在' : result.message || '主机不支持 systemd 或账号权限不足'));
        return;
      }
      if (active === 'active') { this.update('done', '服务已在运行，本次无需启动。业务健康状况仍需单独核实。'); return; }
      if (serviceProperty(result.output, 'CanStart') === 'no') {
        this.update('failed', '该服务不允许启动，请检查服务定义和账号权限。'); return;
      }
      if (!ssh.configureRecovery(service, this.connectionId)) {
        this.update('failed', '无法登记该服务，请等待终端或文件操作结束后重试。'); return;
      }
      this.token = ssh.prepareRecovery(service, this.fingerprint, this.connectionId);
      if (this.token === '') { this.update('failed', '无法生成当前连接的确认，请重新预检。'); return; }
      this.view.expiresAt = Date.now() + 60000;
      this.update('confirm', '服务当前为 ' + active + '。建议启动此服务；可能触发依赖服务和应用启动任务。仅使用当前账号权限，不提权。请核对主机和服务后确认。');
    } catch {
      if (this.current(generation)) this.update('failed', '预检未完成，请等待其他操作结束或检查 SSH 连接。');
    }
  }

  cancel(): void {
    if (this.view.state !== 'confirm') return;
    ++this.generation;
    this.token = '';
    this.update('idle', '已取消处置，没有提交启动操作。');
  }

  async confirm(): Promise<void> {
    if (this.view.state !== 'confirm' || this.token === '') return;
    const generation = this.generation;
    if (!this.current(generation) || Date.now() >= this.view.expiresAt) {
      this.token = '';
      this.update('failed', '确认已失效，请重新检查当前连接。'); return;
    }
    const token = this.token;
    this.token = '';
    this.update('executing', '已确认，正在提交一次启动操作…');
    const record: RecoveryRecord = { id: this.connectionId.toString() + '-' + Date.now().toString(),
      host: this.host, fingerprint: this.fingerprint, service: this.view.service, time: Date.now(),
      before: this.view.before, after: '未知', outcome: '执行结果待核实，重连后先查询，禁止自动重放' };
    let recorded: boolean = false;
    try {
      await this.journal.save(record);
      recorded = true;
      if (!this.current(generation)) return;
      const execution = await opsTransport.recover(token, this.connectionId);
      if (!this.current(generation)) return;
      this.update('verifying', '启动请求已结束，正在重新读取服务状态…');
      const result = await opsTransport.exec('service', record.service, this.connectionId);
      if (!this.current(generation)) return;
      const active = serviceProperty(result.output, 'ActiveState');
      record.after = active || '未知';
      this.view.after = record.after;
      if (result.state !== 'done' || active !== 'active') {
        record.outcome = '服务尚未确认恢复：' + record.after + '。' + execution.message;
      } else if (this.healthUrl === '') {
        record.outcome = '服务已启动；未配置健康检查，业务恢复仍待核实。';
      } else {
        const health = await opsTransport.exec('health', this.healthUrl, this.connectionId);
        if (!this.current(generation)) return;
        const status = health.output.trim();
        record.outcome = health.state === 'done' && /^2[0-9]{2}$/.test(status) ?
          '服务已启动，配置的 HTTP 健康检查通过，业务已恢复。' :
          '服务已启动，健康检查未通过，业务恢复仍待核实。';
      }
      await this.journal.save(record);
      if (this.current(generation)) this.update('done', record.outcome);
    } catch {
      if (!recorded) {
        if (this.current(generation)) this.update('failed', '处置记录无法保存，未提交启动操作。');
        return;
      }
      record.outcome = '操作或复查中断，结果待核实。重连后先查询服务，不会自动重放。';
      try { await this.journal.save(record); } catch { /* Keep the UI outcome even if storage fails. */ }
      if (this.current(generation)) this.update('failed', record.outcome);
    }
  }

  async recheck(record: RecoveryRecord): Promise<void> {
    if (this.view.state === 'executing' || this.view.state === 'verifying' || this.view.state === 'checking') return;
    if (record.host !== this.host || record.fingerprint !== this.fingerprint) return;
    const generation = ++this.generation;
    this.token = '';
    this.view.service = record.service;
    this.update('checking', '仅查询上次处置的当前状态，不重新执行启动。');
    try {
      const result = await opsTransport.exec('service', record.service, this.connectionId);
      if (!this.current(generation)) return;
      const state = serviceProperty(result.output, 'ActiveState');
      this.view.after = state || '未知';
      this.update(result.state === 'done' ? 'done' : 'failed',
        '当前服务状态：' + this.view.after + '；业务健康状况仍待核实。');
    } catch {
      if (this.current(generation)) this.update('failed', '复查未完成，请检查连接或等待其他操作结束。');
    }
  }

  dispose(): void {
    ++this.generation;
    this.token = '';
  }
}
