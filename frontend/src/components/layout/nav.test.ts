import { describe, expect, it } from "vitest";
import { GROUPS, allowed, groupOf, helpKey, isOrgSection, landing, nextWorkspace, roleLabel, sectionTitle, visibleGroups } from "./nav";

describe("menu RepTech", () => {
  it("ha le tre sezioni del capitolato più Amministrazione, con i nomi fissati", () => {
    expect(GROUPS.map((g) => g.label)).toEqual(["Dashboard", "Monitoraggio dei modelli", "Interscambio Flussi", "Amministrazione"]);
  });

  it("lo User vede solo Dashboard, il Supervisor tutto", () => {
    expect(visibleGroups(false).map((g) => g.id)).toEqual(["dashboard"]);
    expect(visibleGroups(true).map((g) => g.id)).toEqual(["dashboard", "monitor", "inter", "admin"]);
  });

  it("la valutazione su dataset (con Classificazione testi) sta in Monitoraggio, Acquisizione dati e Utenti e ruoli in Amministrazione", () => {
    expect(groupOf("rt-rdi")?.id).toBe("monitor");
    expect(groupOf("dati")?.id).toBe("admin");
    expect(groupOf("settings")?.id).toBe("admin");
    expect(groupOf("rt-home")?.id).toBe("dashboard");
    expect(groupOf("temi")).toBeUndefined();
  });

  it("le analisi sono raggruppate dentro Dashboard", () => {
    const dash = GROUPS[0].items;
    expect(dash.filter((i) => i.sub === "Analisi").map((i) => i.label))
      .toEqual(["Social e interazioni", "News", "Confronto social/news", "Vista annuale"]);
    expect(dash.map((i) => i.label)).toEqual(["Home", "Social e interazioni", "News", "Confronto social/news", "Vista annuale", "Enti vigilati", "Report", "Assistenza"]);
  });

  it("Assistenza è per tutti; flussi, avvisi e Help Desk stanno in Amministrazione e non dipendono dallo spazio di lavoro", () => {
    expect(allowed("rt-support", false, "reptech")).toBe(true);
    for (const s of ["rt-cfg-directory", "rt-cfg-notices", "rt-cfg-helpdesk", "rt-cfg-mail"] as const) {
      expect(groupOf(s)?.id).toBe("admin");
      expect(allowed(s, false, "reptech")).toBe(false);
      expect(allowed(s, true, "reptech")).toBe(true);
      expect(isOrgSection(s)).toBe(true);
      expect(helpKey(s)).toBe("rt-config");
    }
    expect(isOrgSection("rt-support")).toBe(true);
    expect(isOrgSection("rt-home")).toBe(false);
    expect(sectionTitle("rt-cfg-notices", "reptech")).toBe("Amministrazione › Avvisi di manutenzione");
    expect(sectionTitle("rt-cfg-mail", "reptech")).toBe("Amministrazione › Posta in uscita");
  });
});

describe("permessi per ruolo", () => {
  it("nello spazio RepTech lo User apre solo le voci di Dashboard", () => {
    expect(allowed("rt-home", false, "reptech")).toBe(true);
    expect(allowed("rt-report", false, "reptech")).toBe(true);
    for (const s of ["dati", "settings", "ai", "rt-rdi", "rt-mon-play", "rt-inter-up", "rt-cfg-audit"] as const)
      expect(allowed(s, false, "reptech")).toBe(false);
    expect(allowed("rt-cfg-audit", true, "reptech")).toBe(true);
    expect(allowed("temi", true, "reptech")).toBe(false);          // listening nascosto
  });

  it("nei progetti listening resta il menu di prima", () => {
    expect(allowed("temi", false, "listening")).toBe(true);
    expect(allowed("settings", false, "listening")).toBe(true);
    expect(allowed("ai", false, "listening")).toBe(false);
    expect(allowed("rt-home", true, "listening")).toBe(false);
    expect(allowed("rt-rdi", true, "listening")).toBe(true);
  });

  it("pagina d'arrivo: Home in RepTech, Dati nei progetti listening", () => {
    expect(landing("reptech")).toBe("rt-home");
    expect(landing("listening")).toBe("dati");
  });

  it("etichetta del ruolo", () => {
    expect(roleLabel("owner")).toBe("RepTech Supervisor");
    expect(roleLabel("admin")).toBe("RepTech Supervisor");
    expect(roleLabel("member")).toBe("RepTech User");
  });
});

describe("titoli e aiuto", () => {
  it("titolo: nome esteso in Dashboard, «Gruppo › Voce» altrove", () => {
    expect(sectionTitle("rt-social", "reptech")).toBe("Social media e altre interazioni digitali");
    expect(sectionTitle("rt-mon-play", "reptech")).toBe("Monitoraggio dei modelli › Playground");
    expect(sectionTitle("rt-rdi", "reptech")).toBe("Monitoraggio dei modelli › Valutazione su dataset");
    expect(GROUPS[1].items.map((i) => i.label)).toEqual(["Playground", "Valutazione su dataset", "Bias", "Modelli e retraining"]);
    expect(sectionTitle("dati", "reptech")).toBe("Amministrazione › Acquisizione dati");
    expect(sectionTitle("dati", "listening")).toBe("Dati");
    expect(sectionTitle("ai", "listening")).toBe("Impostazioni › Modelli AI");
  });

  it("le nuove voci usano l'aiuto del loro gruppo", () => {
    expect(helpKey("rt-mon-bias")).toBe("rt-monitor");
    expect(helpKey("rt-rdi")).toBe("rt-monitor");
    expect(helpKey("rt-inter-down")).toBe("rt-inter");
    expect(helpKey("rt-cfg-rules")).toBe("rt-config");
    expect(helpKey("rt-home")).toBe("rt-home");
    expect(helpKey("dati")).toBe("dati");
  });
});

describe("spazio di lavoro", () => {
  const list = [{ id: 3, kind: "listening" as const }, { id: 2, kind: "reptech" as const }, { id: 1, kind: "reptech" as const }];

  it("con listening spento si apre il primo progetto RepTech e i listening non contano", () => {
    expect(nextWorkspace(null, list, false)).toBe(2);
    expect(nextWorkspace(3, list, false)).toBe(2);
    expect(nextWorkspace(1, list, false)).toBe(1);
    expect(nextWorkspace(null, [{ id: 3, kind: "listening" }], false)).toBeNull();
    expect(nextWorkspace(null, [{ id: 9 }], false)).toBeNull();       // senza tipo = listening
  });

  it("con listening acceso vale la regola di prima", () => {
    expect(nextWorkspace(null, list, true)).toBe(3);
    expect(nextWorkspace(1, list, true)).toBe(1);
    expect(nextWorkspace(7, list, true)).toBe(3);
  });
});
