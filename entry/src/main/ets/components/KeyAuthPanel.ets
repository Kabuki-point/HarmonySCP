import { common } from '@kit.AbilityKit';
import { fileIo, picker } from '@kit.CoreFileKit';

/** Upper bound mirrors the Native check so oversized files fail before the call. */
const MAX_KEY_BYTES: number = 64 * 1024;

export interface KeyMaterial {
  data: ArrayBuffer;
  name: string;
  format: string;
  encrypted: boolean;
}

/** Recognise the key container from its PEM-style header. */
function detectFormat(head: string): string {
  if (head.indexOf('-----BEGIN OPENSSH PRIVATE KEY-----') === 0) return 'OpenSSH';
  if (head.indexOf('-----BEGIN RSA PRIVATE KEY-----') === 0) return 'PEM RSA';
  if (head.indexOf('-----BEGIN EC PRIVATE KEY-----') === 0) return 'PEM EC';
  if (head.indexOf('-----BEGIN DSA PRIVATE KEY-----') === 0) return 'PEM DSA';
  if (head.indexOf('-----BEGIN ENCRYPTED PRIVATE KEY-----') === 0) return 'PKCS#8';
  if (head.indexOf('-----BEGIN PRIVATE KEY-----') === 0) return 'PKCS#8';
  if (head.indexOf('PuTTY-User-Key-File') >= 0) return 'PuTTY';
  return '';
}

/**
 * Read the cipher name from an OpenSSH private key so the passphrase field only
 * appears when it is actually needed. Returns true when the key is encrypted and
 * false when it is clearly unencrypted; callers keep the field visible on doubt.
 */
function opensshEncrypted(bytes: Uint8Array): boolean | undefined {
  const magic = 'openssh-key-v1\u0000';
  if (bytes.length < magic.length + 4) return undefined;
  for (let i = 0; i < magic.length; i++) {
    if (String.fromCharCode(bytes[i]) !== magic.charAt(i)) return undefined;
  }
  let offset = magic.length;
  const length = (bytes[offset] << 24) | (bytes[offset + 1] << 16) | (bytes[offset + 2] << 8) | bytes[offset + 3];
  offset += 4;
  if (length <= 0 || length > 64 || offset + length > bytes.length) return undefined;
  let cipher = '';
  for (let i = 0; i < length; i++) cipher += String.fromCharCode(bytes[offset + i]);
  return cipher !== 'none';
}

function base64Decode(text: string): Uint8Array {
  const table: string = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/';
  const clean: string = text.replace(/[^A-Za-z0-9+/]/g, '');
  const size: number = (clean.length * 3) >> 2;
  const out: Uint8Array = new Uint8Array(size);
  let bits: number = 0;
  let count: number = 0;
  let index: number = 0;
  for (let i = 0; i < clean.length; i++) {
    const value: number = table.indexOf(clean.charAt(i));
    if (value < 0) continue;
    bits = (bits << 6) | value;
    count += 6;
    if (count >= 8) {
      count -= 8;
      out[index] = (bits >> count) & 0xff;
      index++;
    }
  }
  return out;
}

/** The key bytes live here, never in responsive state, and are dropped on reset. */
function wipe(buffer: ArrayBuffer | undefined): void {
  if (!buffer) return;
  const view = new Uint8Array(buffer);
  for (let i = 0; i < view.length; i++) view[i] = 0;
}

@Component
export struct KeyAuthPanel {
  // Named `interactive` rather than `enabled` because CustomComponent already defines `enabled`.
  @Prop interactive: boolean = true;
  /** Parent increments this to force a reselect, e.g. after a failed login. */
  @Prop @Watch('onResetRequested') resetToken: number = 0;
  onKeyChanged: (material: KeyMaterial | undefined, passphrase: string) => void = () => {};

  @State keyName: string = '';
  @State keyFormat: string = '';
  @State encrypted: boolean = false;
  @State hasKey: boolean = false;
  @State passphrase: string = '';
  @State notice: string = '支持 OpenSSH 或 PEM 私钥，例如 id_ed25519、id_rsa';
  @State busy: boolean = false;
  private material: KeyMaterial | undefined = undefined;

  private context(): common.UIAbilityContext {
    return this.getUIContext().getHostContext() as common.UIAbilityContext;
  }

  private onResetRequested(): void {
    this.drop();
  }

  /** Discard the selected key and any passphrase; called on reset and on disappear. */
  drop(): void {
    wipe(this.material?.data);
    this.material = undefined;
    this.hasKey = false;
    this.keyName = '';
    this.keyFormat = '';
    this.encrypted = false;
    this.passphrase = '';
    this.notice = '支持 OpenSSH 或 PEM 私钥，例如 id_ed25519、id_rsa';
    this.onKeyChanged(undefined, '');
  }

  aboutToDisappear(): void {
    wipe(this.material?.data);
    this.material = undefined;
  }

  private async pick(): Promise<void> {
    if (!this.interactive || this.busy) return;
    this.busy = true;
    let file: fileIo.File | undefined;
    try {
      const result = await new picker.DocumentViewPicker(this.context()).select({ maxSelectNumber: 1 });
      if (result.length === 0) return;
      file = await fileIo.open(result[0], fileIo.OpenMode.READ_ONLY);
      const stat: fileIo.Stat = await fileIo.stat(file.fd);
      if (stat.size <= 0) {
        this.notice = '所选文件为空，请重新选择';
        return;
      }
      if (stat.size > MAX_KEY_BYTES) {
        this.notice = '私钥文件超过 64 KB，请确认所选文件';
        return;
      }
      const buffer = new ArrayBuffer(stat.size);
      const read = await fileIo.read(file.fd, buffer);
      const material: KeyMaterial = {
        data: read === stat.size ? buffer : buffer.slice(0, read),
        name: file.name,
        format: '',
        encrypted: false,
      };
      const bytes = new Uint8Array(material.data);
      let head = '';
      const sniff = Math.min(bytes.length, 64);
      for (let i = 0; i < sniff; i++) head += String.fromCharCode(bytes[i]);
      material.format = detectFormat(head);
      if (material.format === 'PuTTY') {
        wipe(material.data);
        this.notice = '不支持 PuTTY 格式，请先转换为 OpenSSH 私钥';
        return;
      }
      if (material.format.length === 0) {
        wipe(material.data);
        this.notice = '无法识别该私钥格式，支持 OpenSSH 与 PEM';
        return;
      }
      let text = '';
      for (let i = 0; i < bytes.length; i++) text += String.fromCharCode(bytes[i]);
      const looksEncrypted = text.indexOf('Proc-Type: 4,ENCRYPTED') >= 0 || text.indexOf('DEK-Info:') >= 0;
      const body = text.substring(text.indexOf('\n') + 1, text.lastIndexOf('-----END'));
      const binary = base64Decode(body);
      const sshVerdict = material.format === 'OpenSSH' ? opensshEncrypted(binary) : undefined;
      material.encrypted = looksEncrypted || sshVerdict === true || material.format === 'PKCS#8' &&
        head.indexOf('ENCRYPTED') >= 0;
      wipe(this.material?.data);
      this.material = material;
      this.hasKey = true;
      this.keyName = material.name;
      this.keyFormat = material.format;
      this.encrypted = material.encrypted;
      this.passphrase = '';
      this.notice = material.encrypted ? '该私钥已加密，请填写口令' : '私钥已读入，认证后立即清除';
      this.onKeyChanged(material, this.passphrase);
    } catch {
      this.notice = '无法读取所选文件，请重试';
    } finally {
      if (file) {
        try {
          await fileIo.close(file);
        } catch {
          // The descriptor may already be released; never retry a close.
        }
      }
      this.busy = false;
    }
  }

  build() {
    Column({ space: 8 }) {
      Button(this.hasKey ? '重新选择私钥' : '选择私钥文件').width('100%').height(44).borderRadius(10)
        .backgroundColor('#E2E8F0').fontColor('#334155')
        .enabled(this.interactive && !this.busy)
        .onClick(() => {
          this.pick();
        })
      if (this.hasKey) {
        Row({ space: 6 }) {
          Text(this.keyName).fontSize(13).fontColor('#0F172A').layoutWeight(1)
            .maxLines(1).textOverflow({ overflow: TextOverflow.Ellipsis })
          Text(this.keyFormat).fontSize(11).fontColor('#2563EB')
        }.width('100%')
      }
      if (this.hasKey && this.encrypted) {
        TextInput({ placeholder: '私钥口令', text: this.passphrase }).type(InputType.Password)
          .height(44).borderRadius(10).backgroundColor('#F1F5F9')
          .enabled(this.interactive && !this.busy)
          .onChange((value: string) => {
            this.passphrase = value;
            this.onKeyChanged(this.material, value);
          })
      }
      Text(this.notice).fontSize(11).lineHeight(17).fontColor('#64748B').width('100%')
    }.width('100%')
  }
}
