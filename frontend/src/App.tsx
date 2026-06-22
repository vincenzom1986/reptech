import { useState } from "react";
import { ProjectsPanel } from "./components/ProjectsPanel";
import { UploadPanel } from "./components/UploadPanel";
import { MentionsTable } from "./components/MentionsTable";

export default function App() {
  const [projectId, setProjectId] = useState<number | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-4">
      <h1 className="text-2xl font-bold">Research.Insight</h1>
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <ProjectsPanel selectedId={projectId} onSelect={setProjectId} />
        <div className="md:col-span-2 space-y-4">
          {projectId === null ? (
            <p className="text-gray-500">Seleziona o crea un progetto per iniziare.</p>
          ) : (
            <>
              <UploadPanel projectId={projectId} onIngested={() => setReloadKey((k) => k + 1)} />
              <MentionsTable projectId={projectId} reloadKey={reloadKey} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
