import { OpsContext, OpsEvidence } from './AssistantTypes';
import { OpsTools } from './OpsTools';
import { monitorStore } from './MonitorStore';
import { opsTransport } from './OpsTransport';
import { validHealthUrl } from './RecoveryController';
import { AgentLocalTools } from './ExternalAgentEngine';

export class ExternalAgentTools extends OpsTools implements AgentLocalTools {
  async sample(context: OpsContext): Promise<void> {
    monitorStore.stop();
    if (!this.current(context.connectionId, context.fingerprint)) throw new Error('SSH 连接已改变');
    await monitorStore.sampleNow();
    if (monitorStore.snapshot().cpuPercent === undefined && this.current(context.connectionId, context.fingerprint)) {
      await new Promise<void>((resolve: () => void): void => { setTimeout(resolve, 1000); });
      if (this.current(context.connectionId, context.fingerprint)) await monitorStore.sampleNow();
    }
  }

  async health(url: string, context: OpsContext): Promise<OpsEvidence> {
    if (!url || !validHealthUrl(url) || !this.current(context.connectionId, context.fingerprint)) throw new Error('健康检查未获授权');
    const result = await opsTransport.exec('health', url, context.connectionId);
    if (!this.current(context.connectionId, context.fingerprint)) throw new Error('SSH 连接已改变');
    return { id: 'H' + Date.now(), host: context.host, connectionId: context.connectionId, observedAt: result.sampledAt || Date.now(),
      tool: 'health_check', summary: result.output.trim(), ok: result.state === 'done' && result.exitCode === 0 };
  }
}
