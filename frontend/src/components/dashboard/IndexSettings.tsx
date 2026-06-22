import { useEffect, useState } from "react";
import { IndexConfigData, getIndexConfig, updateIndexConfig } from "../../api";

export function IndexSettings({ projectId, onSaved }: { projectId: number; onSaved: () => void }) {
  const [config, setConfig] = useState<IndexConfigData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getIndexConfig(projectId).then(setConfig).catch((e) => setError(String(e)));
  }, [projectId]);

  if (!config) return <div className="p-4 border rounded-lg text-sm text-gray-500">Caricamento impostazioni…</div>;

  function setWeight(key: keyof IndexConfigData["visibility_weights"], v: number) {
    setConfig((c) => c && ({ ...c, visibility_weights: { ...c.visibility_weights, [key]: v } }));
  }

  async function save() {
    if (!config) return;
    setError(null);
    try {
      await updateIndexConfig(projectId, config);
      onSaved();
    } catch (e) {
      setError("Salvataggio fallito: i pesi devono sommare a 1.0");
    }
  }

  const total = Object.values(config.visibility_weights).reduce((a, b) => a + b, 0);

  return (
    <div className="p-4 border rounded-lg">
      <h3 className="font-semibold mb-2 text-sm">Impostazioni indici</h3>
      <div className="grid grid-cols-2 gap-2 text-sm">
        {(["reach", "volume", "audience", "amplification"] as const).map((k) => (
          <label key={k} className="flex justify-between gap-2">
            {k}
            <input type="number" step="0.05" min="0" max="1" className="border rounded px-1 w-20"
              value={config.visibility_weights[k]}
              onChange={(e) => setWeight(k, Number(e.target.value))} />
          </label>
        ))}
      </div>
      <p className={`text-xs mt-1 ${Math.abs(total - 1) > 0.01 ? "text-red-600" : "text-gray-500"}`}>
        Somma pesi: {total.toFixed(2)}
      </p>
      <label className="flex items-center gap-2 text-sm mt-2">
        <input type="checkbox" checked={config.authority_weighting}
          onChange={(e) => setConfig((c) => c && ({ ...c, authority_weighting: e.target.checked }))} />
        Pesa per authority (follower)
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={config.use_engagement_fallback}
          onChange={(e) => setConfig((c) => c && ({ ...c, use_engagement_fallback: e.target.checked }))} />
        Usa engagement se reach manca
      </label>
      {error && <p className="text-red-600 text-xs mt-1">{error}</p>}
      <button className="bg-black text-white px-3 py-1 rounded mt-2 text-sm" onClick={save}>
        Salva e ricalcola
      </button>
    </div>
  );
}
