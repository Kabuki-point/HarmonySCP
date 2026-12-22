import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';
import { AgentJournal, AgentRecord } from './ExternalAgentTypes';

/** Separate from the pre-dispatch RecoveryJournal; both must succeed before a write can be issued. */
export class AgentJournalStore implements AgentJournal {
  private store: preferences.Preferences;
  private records: AgentRecord[];

  private constructor(store: preferences.Preferences, records: AgentRecord[]) {
    this.store = store;
    this.records = records;
  }

  static async open(context: common.Context): Promise<AgentJournalStore> {
    try {
      const store = await preferences.getPreferences(context, { name: 'ops_agent_records' });
      const raw = await store.get('records', '[]');
      const parsed = JSON.parse(raw.toString()) as AgentRecord[];
      if (!Array.isArray(parsed)) throw new Error('invalid_journal');
      const records = parsed.filter((record: AgentRecord) => record !== null && typeof record.id === 'string' &&
        typeof record.host === 'string' && typeof record.fingerprint === 'string' && typeof record.service === 'string' &&
        typeof record.summary === 'string' && Array.isArray(record.evidence)).slice(0, 10);
      for (let i = 0; i < records.length; i++) {
        if (records[i].state === 'running') {
          records[i].state = 'interrupted';
          records[i].outcome = 'unverified';
          records[i].summary = '上次自动任务未完成，结果待核实；仅复查，不自动继续或重放。';
        }
      }
      return new AgentJournalStore(store, records);
    } catch {
      throw new Error('无法读取自动任务记录，本次不允许自动处置');
    }
  }

  list(): AgentRecord[] {
    return JSON.parse(JSON.stringify(this.records)) as AgentRecord[];
  }

  async save(record: AgentRecord): Promise<void> {
    const detached = JSON.parse(JSON.stringify(record)) as AgentRecord;
    const next = [detached].concat(this.records.filter((item: AgentRecord) => item.id !== record.id)).slice(0, 10);
    try {
      await this.store.put('records', JSON.stringify(next));
      await this.store.flush();
    } catch {
      throw new Error('无法保存自动任务记录');
    }
    this.records = next;
  }
}
