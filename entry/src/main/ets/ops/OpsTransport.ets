import ssh, { ExecStatus } from 'libentry.so';

// All tools share one request slot. Native remains the final authority for busy/session checks.
class OpsTransport {
  private sequence: number = 0;
  private activeRequest: number = 0;
  private activeConnection: number = 0;

  busy(): boolean {
    return this.activeRequest !== 0;
  }

  cancel(connectionId: number): void {
    if (this.activeRequest !== 0 && connectionId === this.activeConnection) {
      ssh.cancelExec(this.activeRequest, connectionId);
    }
  }

  async exec(kind: string, argument: string, connectionId: number): Promise<ExecStatus> {
    return this.run(connectionId, (requestId: number): boolean =>
      ssh.startExec(kind, argument, requestId, connectionId));
  }

  async recover(token: string, connectionId: number): Promise<ExecStatus> {
    return this.run(connectionId, (requestId: number): boolean =>
      ssh.startRecovery(token, requestId, connectionId));
  }

  private async run(connectionId: number, start: (requestId: number) => boolean): Promise<ExecStatus> {
    if (this.busy()) throw new Error('SSH 正在检查，请稍后重试');
    const before = ssh.status();
    if (before.state !== 'connected' || before.connectionId !== connectionId) {
      throw new Error('连接已改变，请重新登录后检查');
    }
    this.sequence = this.sequence >= 2000000000 ? 1 : this.sequence + 1;
    const requestId = this.sequence;
    if (!start(requestId)) throw new Error('当前 SSH 忙、参数受限或账号无 exec 权限，请结束终端或文件操作后重试');
    this.activeRequest = requestId;
    this.activeConnection = connectionId;
    const deadline = Date.now() + 9000;
    try {
      while (Date.now() < deadline) {
        const connection = ssh.status();
        if (connection.state !== 'connected' || connection.connectionId !== connectionId ||
          connection.fingerprint !== before.fingerprint) {
          ssh.cancelExec(requestId, connectionId);
          throw new Error('检查期间连接中断或主机已改变，旧结果已丢弃');
        }
        const result = ssh.execStatus();
        if (result.requestId === requestId && result.connectionId === connectionId && result.state !== 'running') {
          return result;
        }
        await new Promise<void>((resolve: () => void) => { setTimeout(resolve, 100); });
      }
      ssh.cancelExec(requestId, connectionId);
      throw new Error('SSH 检查超时；可重试，处置动作不会自动重放');
    } finally {
      if (this.activeRequest === requestId) {
        this.activeRequest = 0;
        this.activeConnection = 0;
      }
    }
  }
}

export const opsTransport: OpsTransport = new OpsTransport();
