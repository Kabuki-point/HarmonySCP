import { describe, it, expect } from '@ohos/hypium';
import ssh from 'libentry.so';

/** This suite fails immediately when a preview mock is loaded. No network credentials. */
export default function nativeContractTest() {
  describe('ActualNativeContract', () => {
    it('loadsActualNativeLibrary', 0, () => {
      expect(ssh.status().nativeAvailable).assertTrue();
    });
    it('rejectsInvalidEndpoints', 0, () => {
      expect(ssh.connect('invalid-ip', 22)).assertFalse();
      expect(ssh.connect('127.0.0.1', 0)).assertFalse();
      expect(ssh.connect('127.0.0.1', 65536)).assertFalse();
      expect(ssh.connect('127.0.0.1', 22.5)).assertFalse();
    });
    it('rejectsAuthenticationWithoutVerifiedSession', 0, () => {
      expect(ssh.authenticate('synthetic', 'synthetic', 'SHA256:test')).assertFalse();
      expect(ssh.authenticateWithKey('synthetic', new ArrayBuffer(0), '', 'SHA256:test')).assertFalse();
      expect(ssh.authenticateWithKey('synthetic', new ArrayBuffer(65537), '', 'SHA256:test')).assertFalse();
      expect(ssh.authenticateWithKey('synthetic', new ArrayBuffer(32), 'x'.repeat(4097), 'SHA256:test')).assertFalse();
    });
    it('rejectsDisconnectedSftpRequests', 0, () => {
      expect(ssh.startRemote('list', '.', '', 0)).assertFalse();
      expect(ssh.startRemote('invalid', '/', '', 0)).assertFalse();
      expect(ssh.startTransfer(true, -1, '/synthetic', 0)).assertFalse();
      expect(ssh.startTransfer(false, 0.5, '/synthetic', 0)).assertFalse();
    });
    it('rejectsDisconnectedTerminalAndExec', 0, () => {
      expect(ssh.terminalCommand('open', '', 80, 24, 0)).assertFalse();
      expect(ssh.startExec('monitor', '', 1, 0)).assertFalse();
      expect(ssh.startExec('shell', 'id', 2, 0)).assertFalse();
    });
    it('rejectsUnscopedRecovery', 0, () => {
      expect(ssh.configureRecovery('demo.service', 0)).assertFalse();
      expect(ssh.prepareRecovery('demo.service', 'SHA256:test', 0)).assertEqual('');
      expect(ssh.startRecovery('synthetic-token', 3, 0)).assertFalse();
    });
    it('allowsIdempotentCancellationAndIdleStatus', 0, () => {
      ssh.cancelExec(0, 0);
      ssh.cancelTransfer();
      ssh.disconnect();
      expect(ssh.status().state).assertEqual('idle');
      expect(ssh.status().nativeAvailable).assertTrue();
    });
  });
}
