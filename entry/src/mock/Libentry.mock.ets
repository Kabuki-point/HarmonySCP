// Preview has no native SSH transport; never present a simulated login as success.
import { ExecStatus, RemoteStatus, SshStatus, TerminalSnapshot, TransferStatus } from 'libentry.so';
const NativeMock: Record<string, Object> = {
  'connect': (host: string, port: number): boolean => false,
  'authenticate': (user: string, password: string, fingerprint: string): boolean => false,
  'authenticateWithKey': (user: string, keyData: ArrayBuffer, passphrase: string, fingerprint: string): boolean => false,
  'disconnect': (): void => {},
  'startTransfer': (upload: boolean, fd: number, remotePath: string, connectionId: number): boolean => false,
  'cancelTransfer': (): void => {},
  'transferStatus': (): TransferStatus => {
    return { state: 'idle', message: '', bytes: 0, total: 0 };
  },
  'startRemote': (action: string, path: string, newName: string, connectionId: number): boolean => false,
  'remoteStatus': (): RemoteStatus => {
    return { state: 'idle', message: '', path: '', entries: [] };
  },
  'terminalCommand': (action: string, data: string, cols: number, rows: number,
    connectionId: number): boolean => false,
  'readTerminal': (connectionId: number): TerminalSnapshot => {
    return { state: 'closed', message: '预览模式无法打开 SSH 终端', output: new ArrayBuffer(0) };
  },
  'startExec': (kind: string, argument: string, requestId: number, connectionId: number): boolean => false,
  'cancelExec': (requestId: number, connectionId: number): void => {},
  'execStatus': (): ExecStatus => {
    return { state: 'idle', message: '预览模式无法执行 SSH 检查', output: '', exitCode: -1,
      requestId: 0, connectionId: 0, sampledAt: 0 };
  },
  'configureRecovery': (service: string, connectionId: number): boolean => false,
  'prepareRecovery': (service: string, fingerprint: string, connectionId: number): string => '',
  'startRecovery': (token: string, requestId: number, connectionId: number): boolean => false,
  'status': (): SshStatus => {
    return { nativeAvailable: false, state: 'preview', message: '当前为界面预览，无法连接 SSH。请在顶部选择 ARM64 真机或模拟器后运行。', fingerprint: '', connectionId: 0 };
  }
};
export default NativeMock;
