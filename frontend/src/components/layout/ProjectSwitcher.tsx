import { Check, ChevronsUpDown, Eye, EyeOff, Pencil, Plus, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Project, createProject, deleteProject, renameProject } from "@/api";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { nameMatches } from "@/lib/confirmName";
import { useHiddenProjects } from "@/lib/hiddenProjects";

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
  const [dialogOpen, setDialogOpen] = useState(false);
  const openingDialog = useRef(false);
  const nameInput = useRef<HTMLInputElement>(null);
  const [editing, setEditing] = useState<number | null>(null);
  const [editVal, setEditVal] = useState("");
  const [deleting, setDeleting] = useState<number | null>(null);
  const [confirmVal, setConfirmVal] = useState("");
  const current = projects.find((p) => p.id === projectId);
  const { hidden, toggle, showHidden, setShowHidden } = useHiddenProjects(projects);
  const visible = projects.filter((p) => showHidden || !hidden.has(p.id) || p.id === projectId);
  const hiddenCount = projects.filter((p) => hidden.has(p.id)).length;

  function closeDialog() {
    setDialogOpen(false);
    setName("");
  }
  async function create() {
    if (!name.trim()) return;
    const p = await createProject(name.trim());
    closeDialog();
    onCreated(p);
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
    <>
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="outline" className="w-full justify-between font-normal">
          <span className="truncate">{current?.name ?? "Seleziona progetto"}</span>
          <ChevronsUpDown className="ml-2 h-4 w-4 shrink-0 opacity-50" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        className="w-[260px]"
        align="start"
        onInteractOutside={(e) => { if (editing !== null || deleting !== null) e.preventDefault(); }}
        onPointerDownOutside={(e) => { if (editing !== null || deleting !== null) e.preventDefault(); }}
        // The menu traps focus while open, so the dialog input can only take it once the menu has closed
        onCloseAutoFocus={(e) => {
          if (!openingDialog.current) return;
          e.preventDefault();
          openingDialog.current = false;
          nameInput.current?.focus();
        }}
      >
        {visible.map((p) => {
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
              {p.kind === "reptech" && <span className="ml-1 rounded bg-primary/15 px-1 text-[10px] font-medium text-primary">RepTech</span>}
              <span className="ml-auto flex items-center gap-1 opacity-0 group-hover:opacity-100">
                <button aria-label={hidden.has(p.id) ? "Mostra nel menu" : "Nascondi dal menu"} onClick={(e) => { e.preventDefault(); e.stopPropagation(); toggle(p.id); }}
                  className="text-muted-foreground hover:text-foreground">{hidden.has(p.id) ? <Eye className="h-3.5 w-3.5" /> : <EyeOff className="h-3.5 w-3.5" />}</button>
                <button aria-label="Rinomina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setEditing(p.id); setEditVal(p.name); }}
                  className="text-muted-foreground hover:text-foreground"><Pencil className="h-3.5 w-3.5" /></button>
                <button aria-label="Elimina" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setDeleting(p.id); setConfirmVal(""); }}
                  className="text-muted-foreground hover:text-destructive"><Trash2 className="h-3.5 w-3.5" /></button>
              </span>
            </DropdownMenuItem>
          );
        })}
        {projects.length > 0 && <DropdownMenuSeparator />}
        {hiddenCount > 0 && (
          <DropdownMenuItem onSelect={(e) => { e.preventDefault(); setShowHidden(!showHidden); }}>
            {showHidden ? <EyeOff className="mr-2 h-4 w-4" /> : <Eye className="mr-2 h-4 w-4" />}
            {showHidden ? "Nascondi di nuovo" : `Mostra nascosti (${hiddenCount})`}
          </DropdownMenuItem>
        )}
        <DropdownMenuItem onSelect={() => { openingDialog.current = true; setDialogOpen(true); }}>
          <Plus className="mr-2 h-4 w-4" /> Nuovo progetto
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>

    <Dialog open={dialogOpen} onClose={closeDialog} title="Nuovo progetto">
      <div className="space-y-4">
        <Input
          ref={nameInput}
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") create(); }}
          placeholder="Nome del progetto"
        />
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={closeDialog}>Annulla</Button>
          <Button disabled={!name.trim()} onClick={create}>Crea progetto</Button>
        </div>
      </div>
    </Dialog>
    </>
  );
}
