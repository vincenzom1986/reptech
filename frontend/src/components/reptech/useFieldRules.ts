import { useEffect, useState } from "react";
import { getFieldRules } from "@/api";
import { checkField, FieldRuleRow } from "@/lib/fieldRules";

const cache = new Map<number, Promise<FieldRuleRow[]>>();

/** Le regole cambiate dal Supervisor valgono subito anche nelle altre schermate aperte. */
export function invalidateFieldRules(projectId: number): void {
  cache.delete(projectId);
}

/** Controllo dei campi prima dell'invio (RNF-ACC-OBB-005): `check(campo, valore)` → messaggio o null.
 *  Finché le regole non sono arrivate non blocca nulla: il server ricontrolla comunque. */
export function useFieldRules(projectId: number) {
  const [rules, setRules] = useState<Record<string, FieldRuleRow>>({});
  useEffect(() => {
    let alive = true;
    if (!cache.has(projectId)) cache.set(projectId, getFieldRules(projectId).catch(() => []));
    cache.get(projectId)!.then((rows) => { if (alive) setRules(Object.fromEntries(rows.map((r) => [r.field, r]))); });
    return () => { alive = false; };
  }, [projectId]);
  return (field: string, value: unknown): string | null => (rules[field] ? checkField(rules[field], value) : null);
}
