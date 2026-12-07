import ssh from 'libentry.so';
import { monitorStore } from './MonitorStore';
import { opsTransport } from './OpsTransport';
import { OpsContext, OpsEvidence, ToolArguments, ToolRunner } from './AssistantTypes';
import { parseToolArguments } from './AssistantEngine';
import { redact } from './Redact';
import { summarizeTrend } from './OpsToolsTrend';

interface MetricEvidence {
  sampledAt: number;
  diskSampledAt: number;
  cpuPercent: number | undefined;
  memoryAvailableBytes: number | undefined;
  memoryTotalBytes: number | undefined;
  disks: string;
  networks: string;
  errors: string[];
  note: string;
}

export class OpsTools implements ToolRunner {
  private nextEvidence: number = 0;

  current(connectionId: number, fingerprint: string): boolean {
    const status = ssh.status();
    return status.state === 'connected' && status.connectionId === connectionId && status.fingerprint === fingerprint;
  }

  cancel(connectionId: number): void { opsTransport.cancel(connectionId); }

  async run(name: string, args: ToolArguments, context: OpsContext): Promise<OpsEvidence> {
    parseToolArguments(name, JSON.stringify(args));
    if (!this.current(context.connectionId, context.fingerprint)) throw new Error('SSH 连接已改变');
    let observedAt = Date.now();
    let summary = '';
    let ok = true;
    if (name === 'current_metrics') {
      const snapshot = monitorStore.snapshot();
      if (snapshot.connectionId !== context.connectionId || !snapshot.sampledAt) {
        ok = false;
        summary = '本次会话尚无监控样本。请打开主机监控或点击检查主机。';
      } else {
        observedAt = snapshot.sampledAt;
        const metrics: MetricEvidence = { sampledAt: snapshot.sampledAt, diskSampledAt: snapshot.diskSampledAt,
          cpuPercent: snapshot.cpuPercent,
          memoryAvailableBytes: snapshot.memoryAvailableBytes, memoryTotalBytes: snapshot.memoryTotalBytes,
          disks: JSON.stringify(snapshot.disks), networks: JSON.stringify(snapshot.networks), errors: snapshot.errors,
          note: '缓存数据，仅代表所列采样时间；CPU 首样本为采样中。磁盘容量有独立低频刷新时间。' };
        summary = JSON.stringify(metrics);
      }
    } else if (name === 'session_trend') {
      const snapshot = monitorStore.snapshot();
      if (snapshot.connectionId !== context.connectionId) throw new Error('缓存所属连接已改变');
      summary = summarizeTrend(monitorStore.trend(args.minutes === undefined ? 10 : args.minutes));
    } else {
      const kind = name === 'service_status' ? 'service' : (name === 'recent_logs' ? 'logs' : 'processes');
      const result = await opsTransport.exec(kind, args.service === undefined ? '' : args.service, context.connectionId);
      if (!this.current(context.connectionId, context.fingerprint) || result.connectionId !== context.connectionId) {
        throw new Error('SSH 连接已改变，旧结果已丢弃');
      }
      observedAt = result.sampledAt || Date.now();
      ok = result.state === 'done' && result.exitCode === 0;
      summary = result.message + '\n' + result.output;
      if (kind === 'processes') summary = 'ps 进程现场快照：%CPU 为进程存活期间平均值，%MEM 为物理内存比例。\n' + summary;
      if (kind === 'service' && /LoadState=not-found/.test(result.output)) {
        ok = false;
        summary = '服务不存在。\n' + summary;
      } else if (kind === 'service' && /ActiveState=(inactive|failed)/.test(result.output)) {
        summary = '服务未运行或已失败。\n' + summary;
      }
      if (/not been booted with systemd|command not found|systemctl: not found|__NO_SYSTEMD__|HARMONY_UNSUPPORTED_SYSTEMD/.test(result.output)) {
        ok = false;
        summary = '主机不支持 systemd 或未提供相应工具。\n' + summary;
      } else if (/Permission denied|not seeing messages|Insufficient permissions|Access denied|__NO_LOG_PERMISSION__/i.test(result.output)) {
        ok = false;
        summary = '当前账号权限不足，日志可能不完整。\n' + summary;
      }
    }
    return { id: 'E' + (++this.nextEvidence), host: context.host, connectionId: context.connectionId,
      observedAt: observedAt, tool: name, target: args.service, summary: redact(summary), ok: ok };
  }
}
