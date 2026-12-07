export interface OpsContext {
  connectionId: number;
  host: string;
  fingerprint: string;
}

export interface OpsEvidence {
  id: string;
  host: string;
  connectionId: number;
  observedAt: number;
  tool: string;
  target?: string;
  summary: string;
  ok: boolean;
}

export interface ToolArguments {
  minutes?: number;
  service?: string;
}

export interface ToolFunction {
  name: string;
  arguments: string;
}

export interface ToolCall {
  id: string;
  type: string;
  function: ToolFunction;
}

export interface AssistantMessage {
  role: string;
  content: string | null;
  tool_call_id?: string;
  tool_calls?: ToolCall[];
}

export interface ModelConfig {
  endpoint: string;
  model: string;
  apiKey: string;
}

export interface ModelClient {
  complete(messages: AssistantMessage[], config: ModelConfig, timeoutMs: number): Promise<AssistantMessage>;
  cancel(): void;
}

export interface ToolRunner {
  run(name: string, args: ToolArguments, context: OpsContext): Promise<OpsEvidence>;
  cancel(connectionId: number): void;
  current(connectionId: number, fingerprint: string): boolean;
}

export interface AssistantUpdate {
  state: string;
  answer: string;
  evidence: OpsEvidence[];
}
