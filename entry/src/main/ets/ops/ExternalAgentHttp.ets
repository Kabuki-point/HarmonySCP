import { http } from '@kit.NetworkKit';
import { AgentClient, AgentConfig, AgentGrant, AgentReply, AgentResult } from './ExternalAgentTypes';

interface CreateRun { grant: AgentGrant; question: string; }

export function validAgentConfig(config: AgentConfig): boolean {
  const match = /^(https:\/\/[A-Za-z0-9.-]+|http:\/\/127\.0\.0\.1)(?::([0-9]{1,5}))?\/v1$/.exec(config.endpoint);
  return match !== null && (match[2] === undefined || (Number(match[2]) > 0 && Number(match[2]) <= 65535)) &&
    config.token.length >= 24 && config.token.length <= 4096 && !/[\r\n]/.test(config.token);
}

/** No redirects, automatic retries, persistence or provider keys on the phone. */
export class ExternalAgentHttp implements AgentClient {
  private active: http.HttpRequest | undefined = undefined;

  cancel(): void {
    const request = this.active;
    this.active = undefined;
    request?.destroy();
  }

  async cancelRun(runId: string, config: AgentConfig): Promise<void> {
    if (!/^[a-f0-9]{32}$/.test(runId) || !validAgentConfig(config)) return;
    const request = http.createHttp();
    try {
      await request.request(config.endpoint + '/runs/' + runId + '/cancel', {
        method: http.RequestMethod.POST, header: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + config.token },
        extraData: '{}', usingCache: false, maxRedirects: 0, maxLimit: 4096, connectTimeout: 2000, readTimeout: 2000
      });
    } catch { /* Local revocation is immediate even when the Agent is unreachable. */ }
    finally { request.destroy(); }
  }

  async create(grant: AgentGrant, question: string, config: AgentConfig): Promise<AgentReply> {
    const payload: CreateRun = { grant: grant, question: question };
    return this.post('/runs', JSON.stringify(payload), config);
  }

  async advance(runId: string, result: AgentResult, config: AgentConfig): Promise<AgentReply> {
    if (!/^[a-f0-9]{32}$/.test(runId)) throw new Error('Agent 任务编号无效');
    return this.post('/runs/' + runId + '/advance', JSON.stringify(result), config);
  }

  private async post(path: string, body: string, config: AgentConfig): Promise<AgentReply> {
    if (!validAgentConfig(config) || this.active !== undefined) throw new Error('请检查 Agent 地址、访问令牌或进行中的请求');
    const request = http.createHttp();
    this.active = request;
    try {
      const response = await request.request(config.endpoint + path, {
        method: http.RequestMethod.POST, header: { 'Content-Type': 'application/json', 'Authorization': 'Bearer ' + config.token },
        extraData: body, expectDataType: http.HttpDataType.STRING, usingCache: false,
        maxRedirects: 0, maxLimit: 32768, connectTimeout: 10000, readTimeout: 20000
      });
      if (this.active !== request || response.responseCode !== 200 || typeof response.result !== 'string' ||
        response.result.length > 32768) throw new Error('invalid_response');
      return JSON.parse(response.result) as AgentReply;
    } catch {
      // Never expose server/provider bodies, token headers, or raw network exceptions.
      throw new Error('外部 Agent 不可用或响应无效；已停止后续动作，请检查服务配置并复查可能已开始的操作');
    } finally {
      if (this.active === request) this.active = undefined;
      request.destroy();
    }
  }
}
