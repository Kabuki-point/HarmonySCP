/** Remote output is untrusted data. Only redacted, bounded summaries leave the phone. */
export function redact(value: string, limit: number = 12000): string {
  const cleaned = value
    .replace(/-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(-----END [A-Z ]*PRIVATE KEY-----|$)/g,
      '[已隐藏私钥]')
    .replace(/\b(?:ssh-rsa|ssh-ed25519|ecdsa-sha2-[^\s]+)\s+[A-Za-z0-9+/=]+/g, '[已隐藏公钥]')
    .replace(/\bBearer\s+[^\s"',;]+/gi, 'Bearer [已隐藏]')
    .replace(/\b(?:sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9_]{12,})\b/g, '[已隐藏令牌]')
    .replace(/\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\b/g, '[已隐藏令牌]')
    .replace(/((?:password|passwd|pwd|passphrase|secret|token|api[_-]?key|authorization|access[_-]?key|密码|密钥|令牌)["']?\s*[:=]\s*)("[^"]*"|'[^']*'|[^\s,;&}]+)/gi,
      '$1[已隐藏]')
    .replace(/(https?:\/\/)[^\s/@]+:[^\s/@]+@/gi, '$1[已隐藏]@')
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/g, '');
  return cleaned.length > limit ? cleaned.slice(0, limit) + '\n[内容已截断]' : cleaned;
}

export function validService(service: string): boolean {
  return /^[A-Za-z0-9][A-Za-z0-9_.@-]{0,127}\.service$/.test(service) &&
    service.indexOf('..') < 0;
}
