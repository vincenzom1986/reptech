import { Check, ChevronsUpDown, Pencil, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import { Project, createProject, deleteProject, renameProject } from "@/api";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { nameMatches } from "@/lib/confirmName";

export function ProjectSwitcher({
  projectId, projects, onSelect, onCreated, onChanged,
}: {
  projectId: number | null;
  projects: Project[];
  onSelect: (id: number) => void;
  onCreated: (p: Project) => void;
  onChanged: () => void;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [editVal, setEditVal] = useState("");
  const [deleting, setDeleting] = useState<number | null>(null);
  const [confirmVal, setConfirmVal] = useState("");
  const current = projects.find((p) => p.id === projectId);

  async function create() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    setName(""); setCreating(false); onCreated(p);
  }
  async function rename(id: number) {
    if (!editVal.trim()) return;
    await renameProject(id, editVal.trim());
    setEditing(null); onChanged();
  }
  async function remove(id: number) {
    await deleteProject(id);
    setDeleting(null); setConfirmVal(""); onChanged();
  }

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{current?.name ?? "Seleziona progetto"}</span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent className="w-[260px]" align="start">
        {projects.map((p) => {
          if (editing === p.id) {
            return (
              <div key={p.id} className="flex gap-1 p-1" onKeyDown={(e) => { if (e.key === "Enter") rename(p.id); }}>
                <Input autoFocus value={editVal} onChange={(e) => setEditVal(e.target.value)} className="h-8" />
                <Button size="sm" className="h-8" onClick={() => rename(p.id)}>OK</Button>
                <Button size="sm" variant="outline" className="h-8" onClick={() => setEditing(null)}>×</Button>
              </div>
            );
          }
          if (deleting === p.id) {
            return (
              <div key={p.id} className="space-y-1 p-1">
                <p className="text-xs text-muted-foreground">Digita «{p.name}» per confermare</p>
                <div className="flex gap-1">
                  <Input autoFocus value={confirmVal} onChange={(e) => setConfirmVal(e.target.value)} className="h-8" placeholder={p.name} />
                  <Button size="sm" variant="destructive" className="h-8" disabled={!nameMatches(confirmVal, p.name)} onClick={() => remove(p.id)}>Elimina</Button>
                  <Button size="sm" variant="outline" className="h-8" onClick={() => { setDeleting(null); setConfirmVal(""); }}>×</Button>
                </div>
              </div>
            );
          }
          return (
            <DropdownMenuItem key={p.id} onSelect={() => onSelect(p.id)} className="group">
              <Check className={`mr-2 h-4 w-4 ${p.id === projectId ? "opacity-100" : "opacity-0"}`} />
              <span className="truncate">{p.name}</span>
              <span className="ml-auto flex items-center gap-1 opacity-0 group-hover:opacity-100">
                <button aria-label="Rinomina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setEditing(p.id); setEditVal(p.name); }}
                  className="text-muted-foreground hover:text-foreground"><Pencil className="h-3.5 w-3.5" /></button>
                <button aria-label="Elimina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setDeleting(p.id); setConfirmVal(""); }}
                  className="text-muted-foreground hover:text-destructive"><Trash2 className="h-3.5 w-3.5" /></button>
              </span>
            </DropdownMenuItem>
          );
        })}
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
