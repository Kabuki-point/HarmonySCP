  private exportTrace(sequence: number, phase: string, started: number, code: number = 0): void {
    hilog.info(0x0000, 'SftpRetest', 'seq=%{public}d phase=%{public}s elapsed_ms=%{public}d code=%{public}d',
      sequence, phase, Date.now() - started, code);
  }

  private exportTargetSize(file: fileIo.File): number {
    try { return fileIo.statSync(file.fd).size; } catch { return -1; }
  }

  private async exportDigest(sequence: number, kind: string, path: string, started: number): Promise<void> {
    let file: fileIo.File | undefined;
    try {
      file = await fileIo.open(path, fileIo.OpenMode.READ_ONLY);
      const size: number = fileIo.statSync(file.fd).size;
      const md = cryptoFramework.createMd('SHA256');
      const buffer: ArrayBuffer = new ArrayBuffer(1024 * 1024);
      let bytes: number = 0;
      while (bytes < size) {
        fileIo.lseek(file.fd, bytes, fileIo.WhenceType.SEEK_SET);
        const count: number = await fileIo.read(file.fd, buffer, { length: Math.min(buffer.byteLength, size - bytes) });
        if (count <= 0) break;
        await md.update({ data: new Uint8Array(buffer.slice(0, count)) });
        bytes += count;
      }
      const digest = await md.digest();
      let hex: string = '';
      for (let i: number = 0; i < digest.data.length; i++) hex += digest.data[i].toString(16).padStart(2, '0');
      hilog.info(0x0000, 'SftpRetest', 'seq=%{public}d digest_kind=%{public}s bytes=%{public}d sha256=%{public}s',
        sequence, kind, bytes, hex);
      this.exportTrace(sequence, kind + '_hashed', started);
    } catch (error) {
      this.exportTrace(sequence, kind + '_hash_failed', started, (error as BusinessError).code ?? -1);
    } finally {
      await this.closeFile(file);
    }
  }

  private async saveDownload(): Promise<void> {
    this.busy = true;
    const sequence: number = ++this.exportSequence;
    const started: number = Date.now();
    this.exportTrace(sequence, 'requested', started);
    let target: fileIo.File | undefined;
    try {
      await this.exportDigest(sequence, 'cache', this.downloadDir + DOWNLOAD_FILE, started);
      const result = await new picker.DocumentViewPicker(this.context()).save({ newFileNames: [this.downloadName] });
      this.exportTrace(sequence, 'picker_returned', started);
      if (!this.active || result.length === 0) {
        this.exportTrace(sequence, this.active ? 'cancelled' : 'inactive', started);
        return;
      }
      target = await fileIo.open(result[0], fileIo.OpenMode.WRITE_ONLY | fileIo.OpenMode.TRUNC);
      this.exportTrace(sequence, 'opened', started);
      const safeName: string = target.name.startsWith('hscp-') ? target.name : '[not-a-test-name]';
      const directoryKind: string = result[0].includes('/Download/') ? 'download' : 'other';
      hilog.info(0x0000, 'SftpRetest', 'seq=%{public}d target_name=%{public}s directory_kind=%{public}s',
        sequence, safeName, directoryKind);
      await fileIo.copyFile(this.downloadDir + DOWNLOAD_FILE, target.fd);
      this.exportTrace(sequence, 'copied', started);
      hilog.info(0x0000, 'SftpRetest', 'seq=%{public}d target_bytes=%{public}d', sequence, this.exportTargetSize(target));
      const completedFile = target;
      target = undefined;
      await fileIo.close(completedFile);
      this.exportTrace(sequence, 'closed', started);
      await this.exportDigest(sequence, 'target', result[0], started);
      this.discardDownload();
      this.message = '文件已保存到设备';
    } catch (error) {
      this.exportTrace(sequence, 'failed', started, (error as BusinessError).code ?? -1);
      this.message = '导出失败，可重试。所选位置可能已有部分文件';
    } finally {
      await this.closeFile(target);
      this.busy = false;
      this.exportTrace(sequence, 'finished', started);
    }
  }
