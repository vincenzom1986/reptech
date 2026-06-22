import { useEffect, useState } from "react";
import { Project, createProject, listProjects } from "../api";

export function ProjectsPanel({
  selectedId,
  onSelect,
}: {
  selectedId: number | null;
  onSelect: (id: number) => void;
}) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    try { setProjects(await listProjects()); }
    catch (e) { setError(String(e)); }
  }

  useEffect(() => {
    refresh();
  }, []);

  async function handleCreate() {
    if (loading || !name.trim()) return;
    setLoading(true);
    setError(null);
    try {
      const p = await createProject(name.trim());
      setName("");
      await refresh();
      onSelect(p.id);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="p-4 border rounded-lg">
      <h2 className="font-semibold mb-2">Progetti</h2>
      {error && <p className="text-red-600 mb-2">{error}</p>}
      <div className="flex gap-2 mb-3">
        <input
          className="border px-2 py-1 rounded flex-1"
          placeholder="Nuovo progetto"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className="bg-black text-white px-3 py-1 rounded" onClick={handleCreate} disabled={loading}>
          Crea
        </button>
      </div>
      <ul className="space-y-1">
        {projects.map((p) => (
          <li key={p.id}>
            <button
              className={`w-full text-left px-2 py-1 rounded ${selectedId === p.id ? "bg-blue-100" : "hover:bg-gray-100"}`}
              onClick={() => onSelect(p.id)}
            >
              {p.name}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
