import { useEffect, useState } from "react";
import { Me, Member, Invitation, listMembers, invite, listInvitations, revokeInvitation, setMemberRole, removeMember } from "@/api";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { inviteErrorMessage } from "@/lib/errorText";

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
    } catch (err: unknown) {
      setInviteError(inviteErrorMessage(err));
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

  return (
    <Card>
      <CardHeader>
        <CardTitle>Membri</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        {memberError && <p className="text-sm text-red-600">{memberError}</p>}

        {/* Members list */}
        <div className="space-y-2">
          {members.map((m) => (
            <div key={m.id} className="flex items-center gap-2 rounded-md border p-2 text-sm">
              <div className="flex-1 min-w-0">
                <p className="truncate font-medium">{m.name || m.email}</p>
                <p className="truncate text-xs text-muted-foreground">{m.email}</p>
              </div>
              {m.id === me.user.id ? (
                <span className="text-xs text-muted-foreground">{roleLabel[m.role] ?? m.role} (tu)</span>
              ) : (
                <>
                  <select
                    value={m.role}
                    onChange={(e) => handleRoleChange(m.id, e.target.value as "owner" | "admin" | "member")}
                    aria-label={`Ruolo di ${m.name || m.email}`}
                    className="rounded border border-border bg-background px-2 py-1 text-xs"
                  >
                    <option value="owner">Titolare</option>
                    <option value="admin">Amministratore</option>
                    <option value="member">Membro</option>
                  </select>
                  <Button variant="ghost" size="sm" className="text-red-600 hover:text-red-700" onClick={() => handleRemove(m.id)} aria-label={`Rimuovi ${m.name || m.email}`}>
                    Rimuovi
                  </Button>
                </>
              )}
            </div>
          ))}
        </div>

        {/* Invite form */}
        <div className="border-t pt-4">
          <p className="mb-2 text-sm font-medium">Invita un membro</p>
          <form onSubmit={handleInvite} className="flex flex-col gap-2">
            <div className="flex gap-2">
              <Input
                type="email"
                placeholder="email@esempio.com"
                aria-label="E-mail della persona da invitare"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                required
                className="flex-1"
              />
              <select
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value as "admin" | "member")}
                aria-label="Ruolo della persona invitata"
                className="rounded border border-border bg-background px-2 py-1 text-sm"
              >
                <option value="member">Membro</option>
                <option value="admin">Amministratore</option>
              </select>
              <Button type="submit" disabled={inviteLoading}>
                {inviteLoading ? "Invio…" : "Invita"}
              </Button>
            </div>
            {inviteError && <p className="text-sm text-red-600">{inviteError}</p>}
            {inviteDevLink && (
              <p className="text-xs text-muted-foreground">
                [dev] <a href={inviteDevLink} className="text-primary underline break-all">{inviteDevLink}</a>
              </p>
            )}
          </form>
        </div>

        {/* Pending invitations */}
        {invitations.length > 0 && (
          <div className="border-t pt-4">
            <p className="mb-2 text-sm font-medium">Inviti in attesa</p>
            <div className="space-y-1">
              {invitations.map((inv) => (
                <div key={inv.id} className="flex items-center gap-2 rounded-md border p-2 text-sm">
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
