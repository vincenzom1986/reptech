import { useEffect, useState } from "react";
import { Me, Member, Invitation, listMembers, invite, listInvitations, revokeInvitation, setMemberRole, removeMember } from "@/api";
import { Button, Card, CardContent, CardHeader, InlineMessage, NativeSelect, TextInput, typography } from "@/design-system";

export function MembersSection({ me }: { me: Me }) {
  const [members, setMembers] = useState<Member[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState<"admin" | "member">("member");
  const [inviteDevLink, setInviteDevLink] = useState<string | null>(null);
  const [memberError, setMemberError] = useState<string | null>(null);
  const [inviteError, setInviteError] = useState<string | null>(null);
  const [inviteLoading, setInviteLoading] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    listMembers()
      .then(setMembers)
      .catch(() => {});
    listInvitations()
      .then((inv) => setInvitations(inv.filter((i) => i.status === "pending")))
      .catch(() => {});
  }, [reload]);

  async function handleInvite(e: React.FormEvent) {
    e.preventDefault();
    setInviteError(null);
    setInviteDevLink(null);
    setInviteLoading(true);
    try {
      const res = await invite(inviteEmail, inviteRole);
      setInviteDevLink(res.dev_link ?? null);
      setInviteEmail("");
      setReload((n) => n + 1);
    } catch {
      setInviteError("Invito fallito. Riprova.");
    } finally {
      setInviteLoading(false);
    }
  }

  async function handleRoleChange(memberId: number, role: "owner" | "admin" | "member") {
    setMemberError(null);
    try {
      await setMemberRole(memberId, role);
      setReload((n) => n + 1);
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      if (status === 400) setMemberError("Non puoi retrocedere l'ultimo owner.");
      else setMemberError("Errore nel cambio ruolo.");
    }
  }

  async function handleRemove(memberId: number) {
    setMemberError(null);
    try {
      await removeMember(memberId);
      setReload((n) => n + 1);
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      if (status === 400) setMemberError("Non puoi rimuovere l'ultimo owner.");
      else setMemberError("Errore nella rimozione.");
    }
  }

  async function handleRevoke(invitationId: number) {
    try {
      await revokeInvitation(invitationId);
      setReload((n) => n + 1);
    } catch {
      // silently fail
    }
  }

  const roleLabel: Record<string, string> = { owner: "Titolare", admin: "Amministratore", member: "Membro" };
  const bankRole: Record<string, string> = { admin: "RepTech Supervisor", member: "RepTech User", none: "Nessun ruolo" };

  return (
    <Card>
      <CardHeader title="Membri" description="Persone dell'organizzazione e loro ruolo." />
      <CardContent className="space-y-4">
        {memberError && <InlineMessage tone="error">{memberError}</InlineMessage>}

        {/* Members list */}
        <div className="space-y-2">
          {members.map((m) => (
            <div key={m.id} className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm">
              <div className="flex-1 min-w-0">
                <p className="truncate font-medium">{m.name || m.email}</p>
                <p className="truncate text-xs text-muted-foreground">{m.email}</p>
              </div>
              {m.source === "bank" ? (
                // RNF-ID-OBB-004: ruolo e presenza degli utenti della Banca arrivano dai file, non si cambiano qui
                <span className="text-right text-xs text-muted-foreground" title="Definito dai file di anagrafica e ruoli trasmessi dalla Banca">
                  {m.active === false ? "Non più in anagrafica" : bankRole[m.role] ?? m.role} · utente della Banca
                </span>
              ) : m.id === me.user.id ? (
                <span className="text-xs text-muted-foreground">{roleLabel[m.role] ?? m.role} (tu)</span>
              ) : (
                <>
                  <NativeSelect
                    value={m.role}
                    aria-label={`Ruolo di ${m.name || m.email}`}
                    onChange={(e) => handleRoleChange(m.id, e.target.value as "owner" | "admin" | "member")}
                    className="h-7 w-auto text-xs"
                  >
                    <option value="owner">Titolare</option>
                    <option value="admin">Amministratore</option>
                    <option value="member">Membro</option>
                  </NativeSelect>
                  <Button variant="ghost" size="sm" className="text-neg" onClick={() => handleRemove(m.id)}>
                    Rimuovi
                  </Button>
                </>
              )}
            </div>
          ))}
        </div>

        {/* Invite form */}
        <div className="border-t border-border pt-4">
          <h4 className={`${typography.subheading} mb-2`}>Invita un membro</h4>
          <form onSubmit={handleInvite} className="flex flex-col gap-2">
            <div className="flex gap-2">
              <TextInput
                type="email"
                aria-label="Email da invitare"
                placeholder="email@esempio.com"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                required
                className="flex-1"
              />
              <NativeSelect
                value={inviteRole}
                aria-label="Ruolo dell'invitato"
                onChange={(e) => setInviteRole(e.target.value as "admin" | "member")}
                className="w-auto"
              >
                <option value="member">Membro</option>
                <option value="admin">Amministratore</option>
              </NativeSelect>
              <Button type="submit" size="sm" className="h-8" disabled={inviteLoading}>
                {inviteLoading ? "Invio…" : "Invita"}
              </Button>
            </div>
            {inviteError && <InlineMessage tone="error">{inviteError}</InlineMessage>}
            {inviteDevLink && (
              <p className="text-xs text-muted-foreground">
                [dev] <a href={inviteDevLink} className="text-primary underline break-all">{inviteDevLink}</a>
              </p>
            )}
          </form>
        </div>

        {/* Pending invitations */}
        {invitations.length > 0 && (
          <div className="border-t border-border pt-4">
            <h4 className={`${typography.subheading} mb-2`}>Inviti in attesa</h4>
            <div className="space-y-1">
              {invitations.map((inv) => (
                <div key={inv.id} className="flex items-center gap-2 rounded-md border border-border px-3 py-2 text-sm">
                  <span className="flex-1 truncate text-muted-foreground">{inv.email}</span>
                  <span className="text-xs">{roleLabel[inv.role] ?? inv.role}</span>
                  <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => handleRevoke(inv.id)}>
                    Revoca
                  </Button>
                </div>
              ))}
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
