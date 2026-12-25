export interface SshStatus {
  nativeAvailable: boolean;
  state: string;
  message: string;
  fingerprint: string;
  connectionId: number;
}
export interface TransferStatus {
  state: string;
  message: string;
  bytes: number;
  total: number;
}
export const connect: (host: string, port: number) => boolean;
export const authenticate: (user: string, password: string, fingerprint: string) => boolean;
/** Supports OpenSSH and PEM private keys, encrypted or not. Empty passphrase means none.
 *  The caller keeps ownership of keyData and should zero it after this returns. */
export const authenticateWithKey: (user: string, keyData: ArrayBuffer, passphrase: string, fingerprint: string) => boolean;
export const disconnect: () => void;
export const status: () => SshStatus;
/** Duplicates fd before returning. The caller retains ownership of the original. */
export const startTransfer: (upload: boolean, fd: number, remotePath: string, connectionId: number) => boolean;
export const cancelTransfer: () => void;
export const transferStatus: () => TransferStatus;

export interface RemoteEntry {
  name: string;
  kind: string;
  size: number;
  modified: number;
}
export interface RemoteStatus {
  state: string;
  message: string;
  path: string;
  entries: RemoteEntry[];
}
export const startRemote: (action: string, path: string, newName: string, connectionId: number) => boolean;
export const remoteStatus: () => RemoteStatus;

export interface TerminalSnapshot {
  state: string;
  message: string;
  output: ArrayBuffer;
}
/** Commands: open, resize, write and close. Unused arguments are empty or zero. */
export const terminalCommand: (action: string, data: string, cols: number, rows: number,
  connectionId: number) => boolean;
/** Drains the queued bytes for this connection. */
export const readTerminal: (connectionId: number) => TerminalSnapshot;

export interface ExecStatus {
  state: string;
  message: string;
  output: string;
  exitCode: number;
  requestId: number;
  connectionId: number;
  /** Phone receipt time in milliseconds since the Unix epoch. */
  sampledAt: number;
}
/** Fixed tools: monitor, disks, processes (cpu/memory), service, logs and loopback health. */
export const startExec: (kind: string, argument: string, requestId: number, connectionId: number) => boolean;
export const cancelExec: (requestId: number, connectionId: number) => void;
export const execStatus: () => ExecStatus;
/** Explicit user allowlist, scoped to this authenticated connection. Empty service revokes it. */
export const configureRecovery: (service: string, connectionId: number) => boolean;
/** A 60-second, single-use token bound to the verified fingerprint, connection and allowlisted service. */
export const prepareRecovery: (service: string, fingerprint: string, connectionId: number) => string;
/** Fixed systemctl start after worker-side state precheck; no sudo or automatic replay. */
export const startRecovery: (token: string, requestId: number, connectionId: number) => boolean;
