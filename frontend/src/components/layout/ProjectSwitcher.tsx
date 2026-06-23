import { Check, ChevronsUpDown, Plus } from "lucide-react";
import { useState } from "react";
import { Project, createProject } from "@/api";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";

export function ProjectSwitcher({
  projectId, projects, onSelect, onCreated,
}: {
  projectId: number | null;
  projects: Project[];
  onSelect: (id: number) => void;
  onCreated: (p: Project) => void;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const current = projects.find((p) => p.id === projectId);

  async function create() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    setName(""); setCreating(false); onCreated(p);
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{current?.name ?? "Seleziona progetto"}</span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[230px]" align="start">
        {projects.map((p) => (
          <DropdownMenuItem key={p.id} onSelect={() => onSelect(p.id)}>
            <Check className={`mr-2 h-4 w-4 ${p.id === projectId ? "opacity-100" : "opacity-0"}`} />
            <span className="truncate">{p.name}</span>
          </DropdownMenuItem>
        ))}
        {projects.length > 0 && <DropdownMenuSeparator />}
        {creating ? (
          <div className="flex gap-1 p-1" onKeyDown={(e) => { if (e.key === "Enter") create(); }}>
            <Input autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Nome progetto" className="h-8" />
            <Button size="sm" className="h-8" onClick={create}>OK</Button>
          </div>
        ) : (
          <DropdownMenuItem onSelect={(e) => { e.preventDefault(); setCreating(true); }}>
            <Plus className="mr-2 h-4 w-4" /> Nuovo progetto
          </DropdownMenuItem>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
