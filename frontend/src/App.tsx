import { useState } from "react";
import { IngestPreview } from "./api";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MappingReview } from "./components/MappingReview";
import { MentionsTable } from "./components/MentionsTable";
import { Dashboard } from "./components/dashboard/Dashboard";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [preview, setPreview] = useState<IngestPreview | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [tab, setTab] = useState<"dati" | "dashboard">("dati");

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel
          selectedId={projectId}
          onSelect={(id) => { setProjectId(id); setPreview(null); setTab("dati"); }}
        />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : (
            <>
              <div className="flex gap-2 border-b">
                {(["dati", "dashboard"] as const).map((t) => (
                  <button key={t}
                    className={`px-3 py-1 -mb-px border-b-2 ${tab === t ? "border-black font-semibold" : "border-transparent text-gray-500"}`}
                    onClick={() => setTab(t)}>
                    {t === "dati" ? "Dati" : "Dashboard"}
                  </button>
                ))}
              </div>
              {tab === "dati" ? (
                preview ? (
                  <MappingReview projectId={projectId} preview={preview}
                    onDone={() => { setPreview(null); setReloadKey((k) => k + 1); }} />
                ) : (
                  <>
                    <UploadPanel projectId={projectId} onPreview={setPreview} />
                    <MentionsTable projectId={projectId} reloadKey={reloadKey} />
                  </>
                )
              ) : (
                <Dashboard projectId={projectId} />
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
