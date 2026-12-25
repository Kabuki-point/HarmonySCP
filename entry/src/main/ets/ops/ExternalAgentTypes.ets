import { OpsEvidence, ToolArguments } from './AssistantTypes';

/** Created only by the explicit authorization button; never taken from an Agent response. */
export interface AgentGrant {
  id: string;
  connectionId: number;
  host: string;
  fingerprint: string;
  service: string;
  healthUrl: string;
  expiresAt: number;
  maxStarts: number;
}

export interface AgentConfig { endpoint: string; token: string; }
export interface AgentArguments extends ToolArguments {}
export interface AgentAction { id: string; name: string; arguments: AgentArguments; }
export interface AgentReply {
  runId: string;
  state: string;
  action?: AgentAction;
  outcome?: string;
  summary?: string;
}
export interface AgentResult {
  actionId: string;
  evidence: OpsEvidence;
  activeState: string;
  httpStatus: number;
  recoveryState: string;
}
export interface AgentClient {
  create(grant: AgentGrant, question: string, config: AgentConfig): Promise<AgentReply>;
  advance(runId: string, result: AgentResult, config: AgentConfig): Promise<AgentReply>;
  cancel(): void;
  cancelRun(runId: string, config: AgentConfig): Promise<void>;
}
export interface AgentRecord {
  id: string;
  host: string;
  fingerprint: string;
  service: string;
  time: number;
  state: string;
  outcome: string;
  summary: string;
  evidence: OpsEvidence[];
}
export interface AgentJournal { save(record: AgentRecord): Promise<void>; }
export interface AgentUpdate { state: string; summary: string; evidence: OpsEvidence[]; }
