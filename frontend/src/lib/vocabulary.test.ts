import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { buildConnections } from "./connections";
import { stoppedText } from "./aiStatus";

// Fixed vocabulary: never «LLM», «intelligenza artificiale» or «provider» in user-visible text.
const FILES = [
  "components/AgeRefineCard.tsx", "components/SentimentEnrichCard.tsx", "components/settings/SettingsPanel.tsx",
  "components/ask/AskPanel.tsx", "components/report/InsightPanel.tsx", "components/themes/ThemesPanel.tsx",
  "components/ai/ModelSelect.tsx", "components/reptech/monitor/Models.tsx",
  "components/settings/ProviderKeyRow.tsx", "components/connections/AiKeysManager.tsx", "components/connections/AiPricesEditor.tsx",
  "components/connections/AiUsagePanel.tsx", "components/connections/ConnectionsPage.tsx", "lib/keyStatus.ts", "lib/connections.ts",
];
// string literals and JSX text only (identifiers such as listLlmKeys / provider props are internal and stay)
function visibleStrings(src: string): string[] {
  const out: string[] = [];
  for (const m of src.matchAll(/"((?:[^"\\\n]|\\.)*)"|`((?:[^`\\]|\\.)*)`/g)) out.push(m[1] ?? m[2]);
  for (const m of src.matchAll(/>([^<>{}\n]+)</g)) out.push(m[1]);
  return out;
}
const BAD = /\bLLM\b|LiteLLM|intelligenza artificiale|\bprovider\b/i;

describe("AI vocabulary", () => {
  for (const f of FILES) {
    it(`${f}: no forbidden words in visible strings`, () => {
      const src = readFileSync(new URL(`../${f}`, import.meta.url), "utf8");
      const bad = visibleStrings(src).filter((s) => BAD.test(s) && !/^(@\/|\.\/|[a-z_]+$)/.test(s));
      expect(bad).toEqual([]);
    });
  }
  it("connections and job texts", () => {
    const all = JSON.stringify(buildConnections({ bwToken: false, bwSync: null, sources: [], llmKeys: [], defaultModel: null }, true)) + stoppedText("no_provider");
    expect(all).not.toMatch(BAD);
  });
});
