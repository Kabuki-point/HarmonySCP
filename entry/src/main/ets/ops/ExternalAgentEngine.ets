import { OpsContext, OpsEvidence, ToolRunner } from './AssistantTypes';
import { AgentAction, AgentClient, AgentConfig, AgentGrant, AgentJournal, AgentRecord, AgentReply,
  AgentResult, AgentUpdate } from './ExternalAgentTypes';
import { RecoveryController, serviceProperty, validHealthUrl, validRecoveryService } from './RecoveryController';
import { parseToolArguments } from './AssistantEngine';
import { redact } from './Redact';

/** Independent local enforcement: an external planner can request only this explicit grant's tools. */
export function validateAgentAction(action: AgentAction, grant: AgentGrant): void {
  if (!action || typeof action.id !== 'string' || !/^A([1-9]|10)$/.test(action.id) ||
    typeof action.name !== 'string' || !action.arguments || typeof action.arguments !== 'object' ||
    Array.isArray(action.arguments)) throw new Error('Agent 动作格式无效');
  const keys = Object.keys(action.arguments);
  if (action.name === 'recover_service') {
    if (keys.length !== 1 || action.arguments.service !== grant.service) throw new Error('Agent 请求超出授权服务');
  } else if (action.name === 'health_check') {
    if (keys.length !== 0 || !grant.healthUrl) throw new Error('健康检查不在授权范围');
  } else {
    parseToolArguments(action.name, JSON.stringify(action.arguments));
    if ((action.name === 'service_status' || action.name === 'recent_logs') &&
      action.arguments.service !== grant.service) throw new Error('Agent 请求超出授权服务');
  }
}

export interface AgentLocalTools extends ToolRunner {
  sample(context: OpsContext): Promise<void>;
  health(url: string, context: OpsContext): Promise<OpsEvidence>;
}

export class ExternalAgentEngine {
  private generation: number = 0;
  private running: boolean = false;
  private runId: string = '';
  private config: AgentConfig | undefined = undefined;
  private grant: AgentGrant | undefined = undefined;
  private startConsumed: boolean = false;
  private lastService: OpsEvidence | undefined = undefined;
  private lastHealth: OpsEvidence | undefined = undefined;
  private evidence: OpsEvidence[] = [];
  private client: AgentClient;
  private tools: AgentLocalTools;
  private recovery: RecoveryController;
  private journal: AgentJournal;

  constructor(client: AgentClient, tools: AgentLocalTools, recovery: RecoveryController, journal: AgentJournal) {
    this.client = client;
    this.tools = tools;
    this.recovery = recovery;
    this.journal = journal;
  }

  cancel(): void {
    ++this.generation;
    this.client.cancel();
    if (this.running && this.grant) {
      this.tools.cancel(this.grant.connectionId);
      this.recovery.stopAuthorized();
    }
    if (this.runId && this.config) this.client.cancelRun(this.runId, this.config);
  }

  private current(grant: AgentGrant, generation: number): boolean {
    return this.running && this.generation === generation && Date.now() < grant.expiresAt &&
      this.tools.current(grant.connectionId, grant.fingerprint);
  }

  // execute() refreshes the evidence asynchronously after run() clears the previous task.
  private checkOutcome(reply: AgentReply): void {
    const active = this.lastService !== undefined && this.lastService.ok &&
      serviceProperty(this.lastService.summary, 'ActiveState') === 'active' &&
      Date.now() - this.lastService.observedAt <= 30000;
    const healthy = this.lastHealth !== undefined && this.lastHealth.ok &&
      /^2[0-9]{2}$/.test(this.lastHealth.summary.trim());
    if (['recovered', 'already_active', 'service_active', 'health_failed', 'not_recovered', 'not_executed'].indexOf(reply.outcome || '') < 0 ||
      ((reply.outcome === 'recovered' || reply.outcome === 'already_active') && (!active || !healthy)) ||
      (reply.outcome === 'service_active' && !active)) throw new Error('Agent 结论缺少本机复查证据');
  }

  async run(authorization: AgentGrant, question: string, config: AgentConfig,
    update: (value: AgentUpdate) => void): Promise<void> {
    if (this.running) throw new Error('已有自动处置任务正在执行');
    // Take detached copies: UI edits cannot broaden a running authorization.
    const grant: AgentGrant = { id: authorization.id, connectionId: authorization.connectionId, host: authorization.host,
      fingerprint: authorization.fingerprint, service: authorization.service, healthUrl: authorization.healthUrl,
      expiresAt: authorization.expiresAt, maxStarts: authorization.maxStarts };
    if (!/^[A-Za-z0-9_-]{1,100}$/.test(grant.id) || !Number.isInteger(grant.connectionId) || grant.connectionId <= 0 ||
      !grant.host || !grant.fingerprint.startsWith('SHA256:') || !validRecoveryService(grant.service) ||
      !validHealthUrl(grant.healthUrl) || grant.maxStarts !== 1 || !Number.isFinite(grant.expiresAt) ||
      grant.expiresAt <= Date.now() || grant.expiresAt > Date.now() + 120000 || !question.trim() || question.length > 2000 ||
      !this.tools.current(grant.connectionId, grant.fingerprint)) throw new Error('请重新核对当前主机、服务和 120 秒单次授权');
    this.running = true;
    this.grant = grant;
    this.config = { endpoint: config.endpoint, token: config.token };
    this.runId = '';
    this.startConsumed = false;
    this.lastService = undefined;
    this.lastHealth = undefined;
    this.evidence = [];
    const generation = ++this.generation;
    const context: OpsContext = { connectionId: grant.connectionId, host: grant.host, fingerprint: grant.fingerprint };
    const record: AgentRecord = { id: grant.id, host: grant.host, fingerprint: grant.fingerprint, service: grant.service,
      time: Date.now(), state: 'running', outcome: 'pending', summary: '用户已授权自动调查及最多一次 start；结果待核实。', evidence: [] };
    const ensure = (): void => { if (!this.current(grant, generation)) throw new Error('授权已取消、过期或 SSH 连接改变'); };
    const publish = (state: string, summary: string): void => {
      update({ state: state, summary: summary, evidence: this.evidence.slice() });
    };
    const timer = setTimeout(() => { if (generation === this.generation) this.cancel(); }, Math.max(1, grant.expiresAt - Date.now()));
    const fence = setInterval(() => {
      if (generation === this.generation && !this.tools.current(grant.connectionId, grant.fingerprint)) this.cancel();
    }, 200);
    let recorded = false;
    try {
      await this.journal.save(record);
      recorded = true;
      ensure();
      publish('running', '授权已记录，正在连接外部 Agent…');
      let reply = await this.client.create(grant, redact(question, 2000), this.config);
      if (reply && typeof reply.runId === 'string' && /^[a-f0-9]{32}$/.test(reply.runId)) this.runId = reply.runId;
      ensure();
      let lastAction = 0;
      for (let step = 0; step <= 10; step++) {
        ensure();
        this.validateReply(reply);
        if (reply.state === 'done') {
          if (reply.outcome === 'failed') throw new Error('外部 Agent 已停止调查；请检查服务或模型配置');
          this.checkOutcome(reply);
          record.state = 'done';
          record.outcome = reply.outcome || 'unknown';
          // The model's final prose cannot override observations made on this phone.
          record.summary = this.localOutcome(grant) + '\nAgent 摘要（需结合证据核对）：\n' + redact(reply.summary || '', 6000);
          record.evidence = this.evidence.slice();
          await this.journal.save(record);
          ensure();
          publish('done', record.summary);
          return;
        }
        const action = reply.action as AgentAction;
        validateAgentAction(action, grant);
        const ordinal = Number(action.id.substring(1));
        if (ordinal !== lastAction + 1) throw new Error('Agent 动作重复或顺序无效，已停止，不会重放启动');
        lastAction = ordinal;
        publish('running', '外部 Agent 请求：' + action.name + ' · ' + grant.service);
        const result = await this.execute(action, grant, context, generation);
        ensure();
        this.evidence.push(result.evidence);
        record.evidence = this.evidence.slice();
        record.summary = this.localOutcome(grant) + '\n已完成 ' + action.name + '；任务尚未结束。';
        await this.journal.save(record);
        ensure();
        publish('running', record.summary);
        reply = await this.client.advance(this.runId, result, this.config as AgentConfig);
      }
      throw new Error('Agent 已达到最多 10 次工具调用限制');
    } catch {
      record.state = generation === this.generation ? 'failed' : 'cancelled';
      record.outcome = 'unverified';
      record.summary = recorded ? '自动任务已停止，已有证据保留；已开始的操作结果待核实，请仅复查，不会自动重放。' :
        '无法保存授权记录，未连接 Agent 或提交启动。';
      record.evidence = this.evidence.slice();
      if (recorded) { try { await this.journal.save(record); } catch { /* The pre-dispatch recovery journal remains authoritative. */ } }
      publish(record.state, record.summary);
    } finally {
      clearTimeout(timer);
      clearInterval(fence);
      if (record.state !== 'done' && generation === this.generation) this.recovery.stopAuthorized();
      this.running = false;
      this.cancel();
      this.config = undefined;
      this.grant = undefined;
    }
  }

  isRunning(): boolean { return this.running; }

  private validateReply(reply: AgentReply): void {
    if (!reply || reply.runId !== this.runId || !/^[a-f0-9]{32}$/.test(reply.runId) ||
      (reply.state !== 'tool' && reply.state !== 'done') ||
      (reply.state === 'done' && (typeof reply.summary !== 'string' || reply.summary.length > 8000 ||
        typeof reply.outcome !== 'string' || reply.outcome.length > 64))) throw new Error('Agent 响应格式无效');
  }

  private async execute(action: AgentAction, grant: AgentGrant, context: OpsContext, generation: number): Promise<AgentResult> {
    let evidence: OpsEvidence;
    let recoveryState = '';
    if (action.name === 'recover_service') {
      if (this.startConsumed || !this.lastService || !this.lastService.ok ||
        !/^(inactive|failed)$/.test(serviceProperty(this.lastService.summary, 'ActiveState')) ||
        Date.now() - this.lastService.observedAt > 30000) throw new Error('缺少近期服务停止证据或启动授权已消费');
      this.startConsumed = true;
      this.lastService = undefined;
      this.lastHealth = undefined;
      const view = await this.recovery.recoverAuthorized(grant, (): boolean => this.current(grant, generation));
      recoveryState = view.state === 'done' ? 'done' : 'failed';
      evidence = { id: 'R' + action.id, host: grant.host, connectionId: grant.connectionId, observedAt: Date.now(),
        tool: 'recover_service', target: grant.service, summary: redact(view.message), ok: view.state === 'done' };
    } else if (action.name === 'health_check') {
      if (!this.lastService || !this.lastService.ok || serviceProperty(this.lastService.summary, 'ActiveState') !== 'active' ||
        Date.now() - this.lastService.observedAt > 30000) throw new Error('尚未取得运行状态，不能确认业务恢复');
      evidence = await this.tools.health(grant.healthUrl, context);
      this.lastHealth = evidence;
    } else {
      if (action.name === 'current_metrics') {
        await this.tools.sample(context);
        if (!this.current(grant, generation)) throw new Error('授权已失效');
      }
      evidence = await this.tools.run(action.name, action.arguments, context);
      if (action.name === 'service_status') this.lastService = evidence;
    }
    // Six thousand characters also fit the 32 KiB HTTP body cap for UTF-8 Chinese logs.
    evidence.summary = redact(evidence.summary, 6000);
    return { actionId: action.id, evidence: evidence,
      activeState: action.name === 'service_status' ? (serviceProperty(evidence.summary, 'ActiveState') || 'unknown') : '',
      httpStatus: action.name === 'health_check' && /^[0-9]{3}$/.test(evidence.summary.trim()) ? Number(evidence.summary.trim()) : 0,
      recoveryState: recoveryState };
  }

  private localOutcome(grant: AgentGrant): string {
    if (!this.lastService || !this.lastService.ok || serviceProperty(this.lastService.summary, 'ActiveState') !== 'active') {
      return this.startConsumed ? '本机核验：已消费一次启动授权，服务恢复仍待复查。' : '本机核验：未提交启动；服务尚未确认运行。';
    }
    if (!grant.healthUrl) return '本机核验：服务为 active，未配置健康检查，业务恢复仍待核实。';
    if (!this.lastHealth || !this.lastHealth.ok || !/^2[0-9]{2}$/.test(this.lastHealth.summary.trim())) {
      return '本机核验：服务为 active，配置的 HTTP 健康检查尚未通过。';
    }
    return '本机核验：服务为 active，配置的 HTTP 健康检查通过。' + (this.startConsumed ? '本次最多提交一次启动。' : '服务已运行，未提交启动。');
  }
}
