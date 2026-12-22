import { preferences } from '@kit.ArkData';
import { common } from '@kit.AbilityKit';
import { TrustedServer, parseTrustedServers, serializeTrustedServers, withTrustedEntry,
  withoutTrustedEntry } from './TrustedRegistry';

const STORE_NAME: string = 'trusted_servers';
const ENTRY_KEY: string = 'entries';

async function readEntries(store: preferences.Preferences): Promise<TrustedServer[]> {
  try {
    const raw = await store.get(ENTRY_KEY, '[]');
    return parseTrustedServers(raw.toString());
  } catch (error) {
    return [];
  }
}

export async function loadTrustedServers(context: common.Context): Promise<TrustedServer[]> {
  try {
    const store = await preferences.getPreferences(context, { name: STORE_NAME });
    return await readEntries(store);
  } catch (error) {
    return [];
  }
}

/** Register or replace one server after an explicit user action. */
export async function saveTrustedServer(context: common.Context, host: string, port: number,
  fingerprint: string, alias: string): Promise<boolean> {
  try {
    const store = await preferences.getPreferences(context, { name: STORE_NAME });
    const current = await readEntries(store);
    const next = withTrustedEntry(current, host, port, fingerprint, alias, Date.now());
    await store.put(ENTRY_KEY, serializeTrustedServers(next));
    await store.flush();
    return true;
  } catch (error) {
    return false;
  }
}

export async function removeTrustedServer(context: common.Context, host: string, port: number): Promise<boolean> {
  try {
    const store = await preferences.getPreferences(context, { name: STORE_NAME });
    const current = await readEntries(store);
    const next = withoutTrustedEntry(current, host, port);
    await store.put(ENTRY_KEY, serializeTrustedServers(next));
    await store.flush();
    return true;
  } catch (error) {
    return false;
  }
}
