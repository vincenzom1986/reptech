"""Tabelle RepTech: dizionari versionati, enti vigilati, arricchimento per mention, interlocuzioni.

Tutte con FK al progetto e cancellate esplicitamente in `delete_project_cascade` (su SQLite le FK
non sono applicate; su Postgres le mention_* cascano anche su mention_id).
"""
from datetime import date, datetime

from sqlalchemy import (JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text,
                        UniqueConstraint, false as sa_false, func)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class DictionaryUpload(Base):
    """Caricamento di un Dizionario Enti o Tematico (RF-WEB-INTER-OBB-002/004).

    `effective_from` = primo giorno del mese da cui la versione si applica (regola del giorno 10).
    Il contenuto originale è conservato per il download dal log."""
    __tablename__ = "dictionary_upload"
    __table_args__ = (Index("ix_dictionary_upload_project_kind", "project_id", "kind", "effective_from"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))                 # "enti" | "tematico"
    filename: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)                    # JSON originale
    note: Mapped[str | None] = mapped_column(String(200), default=None)
    # niente FK verso users: il log dei caricamenti deve sopravvivere alla cancellazione dell'utente
    user_id: Mapped[int | None] = mapped_column(Integer, default=None)
    user_label: Mapped[str | None] = mapped_column(Text, default=None)      # nome/email al caricamento
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    effective_from: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))               # "valid" | "invalid"
    errors: Mapped[list | None] = mapped_column(JSON, default=None)
    applied_now: Mapped[bool] = mapped_column(Boolean, default=False)   # solo demo
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class SupervisedEntity(Base):
    """Ente vigilato di una versione del Dizionario Enti (campi a–e, l di RF-DIZ-OBB-001)."""
    __tablename__ = "supervised_entity"
    __table_args__ = (UniqueConstraint("upload_id", "entity_key", name="uq_supervised_entity_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    upload_id: Mapped[int] = mapped_column(ForeignKey("dictionary_upload.id"), index=True)
    entity_key: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    vat: Mapped[str | None] = mapped_column(Text, default=None)
    abi: Mapped[str | None] = mapped_column(Text, default=None)
    category: Mapped[str | None] = mapped_column(Text, default=None)
    accounts: Mapped[dict] = mapped_column(JSON, default=dict)
    keywords: Mapped[list] = mapped_column(JSON, default=list)


class EntityStats(Base):
    """Dati interni della Banca per ente e anno (campi f–k di RF-DIZ-OBB-001), per la vista annuale."""
    __tablename__ = "entity_stats"
    __table_args__ = (UniqueConstraint("project_id", "entity_key", "year", name="uq_entity_stats_year"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    entity_key: Mapped[str] = mapped_column(Text)
    year: Mapped[int] = mapped_column(Integer)
    reclami: Mapped[float | None] = mapped_column(Float, default=None)
    esposti: Mapped[float | None] = mapped_column(Float, default=None)
    ricorsi_abf: Mapped[float | None] = mapped_column(Float, default=None)
    rapporti: Mapped[float | None] = mapped_column(Float, default=None)
    finanziamenti: Mapped[float | None] = mapped_column(Float, default=None)
    raccolta: Mapped[float | None] = mapped_column(Float, default=None)


class MentionEntity(Base):
    """Ente menzionato in una mention: esplicita (@account) o implicita (nome nel testo).

    È anche la coppia contenuto + ente, unità di valutazione (D1): i campi di valutazione
    (`app.reptech.pairs.EVAL_FIELDS`) hanno lo stesso tipo che su `MentionEnrichment`, che ne tiene una
    copia per l'ente principale (D2). `classified_at` vuoto: coppia da valutare."""
    __tablename__ = "mention_entity"
    __table_args__ = (
        UniqueConstraint("mention_id", "entity_key", name="uq_mention_entity_pair"),
        Index("ix_mention_entity_project_entity", "project_id", "entity_key"),
        Index("ix_mention_entity_project_classified", "project_id", "classified_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), index=True)
    entity_key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))                 # "explicit" | "implicit"
    is_target: Mapped[bool] = mapped_column(Boolean, default=False)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("dictionary_upload.id"), default=None)
    # valutazione della coppia (stessi tipi e significato delle colonne omonime di MentionEnrichment)
    sentiment_class: Mapped[str | None] = mapped_column(String(24), default=None)
    sentiment_score: Mapped[float | None] = mapped_column(Float, default=None)
    sentiment_score_method: Mapped[str | None] = mapped_column(String(16), default=None)
    sentiment_rationale: Mapped[str | None] = mapped_column(Text, default=None)
    sentiment_refined_from: Mapped[str | None] = mapped_column(String(24), default=None)
    is_interlocution: Mapped[bool | None] = mapped_column(Boolean, default=None)
    topic_primary: Mapped[str | None] = mapped_column(Text, default=None)
    topics: Mapped[list | None] = mapped_column(JSON, default=None)
    topic_evidence: Mapped[list | None] = mapped_column(JSON, default=None)
    tone: Mapped[str | None] = mapped_column(String(24), default=None)
    tone_confidence: Mapped[float | None] = mapped_column(Float, default=None)
    tone_evidence: Mapped[list | None] = mapped_column(JSON, default=None)
    tone_source: Mapped[str | None] = mapped_column(String(64), default=None)
    model_versions: Mapped[dict | None] = mapped_column(JSON, default=None)
    classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class MentionEnrichment(Base):
    """Arricchimento RepTech di una mention (una riga per mention)."""
    __tablename__ = "mention_enrichment"
    __table_args__ = (
        Index("ix_mention_enrichment_project_inter", "project_id", "is_interlocution"),
        Index("ix_mention_enrichment_project_target", "project_id", "target_entity"),
    )

    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"), primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    source_type: Mapped[str] = mapped_column(String(8))           # "post" | "news"
    author_role: Mapped[str] = mapped_column(String(8))           # "utente" | "ente"
    author_entity: Mapped[str | None] = mapped_column(Text, default=None)
    is_private_user: Mapped[bool] = mapped_column(Boolean, default=False)
    # perché l'autore di un post non è un utente privato: "elenco:<categoria>" (è nell'elenco degli
    # account non privati del progetto) o "fonte:<tipo dichiarato>"; None se privato, ente o articolo
    non_private_reason: Mapped[str | None] = mapped_column(String(80), default=None)
    target_entity: Mapped[str | None] = mapped_column(Text, default=None)
    mention_kind: Mapped[str | None] = mapped_column(String(16), default=None)
    sentiment_class: Mapped[str | None] = mapped_column(String(24), default=None)
    sentiment_score: Mapped[float | None] = mapped_column(Float, default=None)
    # come è stato ottenuto lo score: "modello" | "valore_atteso" | "classe" (core.labels.SCORE_METHODS)
    sentiment_score_method: Mapped[str | None] = mapped_column(String(16), default=None)
    sentiment_rationale: Mapped[str | None] = mapped_column(Text, default=None)
    is_interlocution: Mapped[bool | None] = mapped_column(Boolean, default=None)
    topic_primary: Mapped[str | None] = mapped_column(Text, default=None)
    topics: Mapped[list | None] = mapped_column(JSON, default=None)
    topic_evidence: Mapped[list | None] = mapped_column(JSON, default=None)
    model_versions: Mapped[dict | None] = mapped_column(JSON, default=None)
    classified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # fuori dal dataset di interesse (sponsorizzato, articolo vuoto/rassegna/duplicato…): niente
    # classificazione, escluso da tutti gli indicatori (codici in core.sources.EXCLUSION_LABELS)
    excluded_reason: Mapped[str | None] = mapped_column(String(16), default=None)
    # cluster del topic modelling non supervisionato (general_topic.topic_id dell'ultima run riuscita)
    topic_general: Mapped[int | None] = mapped_column(Integer, default=None)
    # tono del post verso l'ente (RF-SOCIAL-QUAL-001): prevalente, confidenza 0-1, evidenze testuali
    tone: Mapped[str | None] = mapped_column(String(24), default=None)
    tone_confidence: Mapped[float | None] = mapped_column(Float, default=None)
    tone_evidence: Mapped[list | None] = mapped_column(JSON, default=None)
    tone_source: Mapped[str | None] = mapped_column(String(64), default=None)
    sentiment_refined_from: Mapped[str | None] = mapped_column(String(24), default=None)   # prima dell'affinamento
    # solo post degli enti (RF-SOCIAL-OBB-014): repost, citazione @ di un utente
    is_repost: Mapped[bool | None] = mapped_column(Boolean, default=None)
    mentions_user: Mapped[bool | None] = mapped_column(Boolean, default=None)
    # origine di `Mention.language` (RF-SOCIAL-OBB-011): "fonte" | "dedotta" (dal testo; anche "und",
    # non determinata) | vuoto se la lingua non c'è ancora
    language_origin: Mapped[str | None] = mapped_column(String(8), default=None)


class Interlocution(Base):
    """Interlocuzione utente → ente, con prima risposta dell'ente e reiterazione (RF-SOCIAL-OBB-003…006).

    Una per coppia contenuto + ente (D3): un post che nomina due enti può aprirne due."""
    __tablename__ = "interlocution"
    __table_args__ = (
        UniqueConstraint("mention_id", "entity_key", name="uq_interlocution_mention_entity"),
        Index("ix_interlocution_project_entity_opened", "project_id", "entity_key", "opened_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"))
    entity_key: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(16))                 # "explicit" | "implicit"
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    response_mention_id: Mapped[int | None] = mapped_column(
        ForeignKey("mentions.id", ondelete="SET NULL"), default=None)
    response_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    response_minutes: Mapped[float | None] = mapped_column(Float, default=None)
    match_method: Mapped[str] = mapped_column(String(16), default="none")   # metadata | heuristic | none
    reiteration_of: Mapped[int | None] = mapped_column(Integer, default=None)   # id interlocuzione precedente
    # esiste, nella stessa finestra, una precedente con lo stesso argomento principale
    reiteration_same_topic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa_false())
    # esito: positivo | negativo | in_privato | non_determinato. Senza risposta dell'ente solo positivo o
    # negativo, altrimenti vuoto (in_privato e non_determinato esistono solo dove c'è una risposta)
    outcome: Mapped[str | None] = mapped_column(String(16), default=None)
    outcome_mention_id: Mapped[int | None] = mapped_column(
        ForeignKey("mentions.id", ondelete="SET NULL"), default=None)
    outcome_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    resolution_minutes: Mapped[float | None] = mapped_column(Float, default=None)   # apertura → esito positivo
    private_handoff: Mapped[bool] = mapped_column(Boolean, default=False)
    # tre tempi (RF-SOCIAL-OBB-005), minuti dall'interlocuzione, solo dove c'è una risposta.
    # intervento: primo post dell'ente collegato (la risposta o uno successivo) che invita in privato
    # o dichiara la risoluzione
    intervention_mention_id: Mapped[int | None] = mapped_column(
        ForeignKey("mentions.id", ondelete="SET NULL"), default=None)
    intervention_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    intervention_minutes: Mapped[float | None] = mapped_column(Float, default=None)
    # le due componenti della risoluzione: dichiarata dall'ente, confermata dall'utente
    entity_resolution_minutes: Mapped[float | None] = mapped_column(Float, default=None)
    user_confirmation_minutes: Mapped[float | None] = mapped_column(Float, default=None)


class ReptechParams(Base):
    """Parametri del motore per progetto (finestre di tempo…), modificabili dal RepTech Supervisor.

    Una riga per progetto; `params` contiene solo i valori salvati (gli altri valgono il predefinito
    di `app/reptech/params.py`) e, sotto `_applied`, quelli usati dall'ultima ricostruzione delle
    interlocuzioni. Cancellata in `delete_project_cascade`."""
    __tablename__ = "reptech_params"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), unique=True, index=True)
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_by: Mapped[str | None] = mapped_column(Text, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TopicModelRun(Base):
    """Run di topic modelling non supervisionato (RF-NEWS-OBB-003): coda consumata dal worker ML.

    Stato queued → running → done | failed. Per progetto è attiva l'ultima run `done`."""
    __tablename__ = "topic_model_run"
    __table_args__ = (Index("ix_topic_model_run_status", "status", "id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="queued")
    model_version: Mapped[str | None] = mapped_column(Text, default=None)
    params: Mapped[dict | None] = mapped_column(JSON, default=None)
    n_docs: Mapped[dict | None] = mapped_column(JSON, default=None)          # {"news": n, "post": n}
    error: Mapped[str | None] = mapped_column(Text, default=None)
    requested_by: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)


class GeneralTopic(Base):
    """Topic generale scoperto da una run (etichetta = parole più rappresentative del cluster)."""
    __tablename__ = "general_topic"
    __table_args__ = (UniqueConstraint("run_id", "scope", "topic_id", name="uq_general_topic_run"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("topic_model_run.id"), index=True)
    scope: Mapped[str] = mapped_column(String(8))                # "news" | "post"
    topic_id: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(Text)
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    size: Mapped[int] = mapped_column(Integer, default=0)


class ReptechModel(Base):
    """Versione di un modello di classificazione (sentiment 5 classi + interlocuzione + topic
    proposti) registrata per progetto (RF-IA-RETR-OBB-001: selezionabile nei risultati e nel
    playground). `active` = modello i cui risultati alimentano la dashboard."""
    __tablename__ = "reptech_model"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_reptech_model_version"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    version: Mapped[str] = mapped_column(Text)                    # es. "llm:openrouter/deepseek/deepseek-chat@p1"
    backend: Mapped[str] = mapped_column(String(16))              # "llm" | "lexicon" | "trained" | "fake"
    params: Mapped[dict | None] = mapped_column(JSON, default=None)
    label: Mapped[str | None] = mapped_column(Text, default=None)
    active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MentionPrediction(Base):
    """Risultato di UN modello su una mention: più modelli convivono (confronto, retraining)."""
    __tablename__ = "mention_prediction"
    __table_args__ = (
        UniqueConstraint("mention_id", "model_id", name="uq_mention_prediction_pair"),
        Index("ix_mention_prediction_model", "model_id", "mention_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    mention_id: Mapped[int] = mapped_column(ForeignKey("mentions.id", ondelete="CASCADE"))
    model_id: Mapped[int] = mapped_column(ForeignKey("reptech_model.id", ondelete="CASCADE"))
    sentiment_class: Mapped[str | None] = mapped_column(String(24), default=None)
    sentiment_score: Mapped[float | None] = mapped_column(Float, default=None)
    # come è stato ottenuto lo score: "modello" | "valore_atteso" | "classe" (core.labels.SCORE_METHODS)
    sentiment_score_method: Mapped[str | None] = mapped_column(String(16), default=None)
    sentiment_rationale: Mapped[str | None] = mapped_column(Text, default=None)
    is_interlocution: Mapped[bool | None] = mapped_column(Boolean, default=None)
    llm_topics: Mapped[list | None] = mapped_column(JSON, default=None)
    tone: Mapped[str | None] = mapped_column(String(24), default=None)
    tone_confidence: Mapped[float | None] = mapped_column(Float, default=None)
    tone_evidence: Mapped[list | None] = mapped_column(JSON, default=None)
    tone_source: Mapped[str | None] = mapped_column(String(64), default=None)
    sentiment_refined_from: Mapped[str | None] = mapped_column(String(24), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class NonPrivateAccount(Base):
    """Account che il RepTech Supervisor dichiara «non privato» per il progetto (testate e giornalisti,
    aziende, istituzioni, associazioni…): i loro post restano nei totali ma non tra le evidenze degli
    utenti privati. Lo stesso utente è la coppia fonte + account: `channel_key` e `handle_key` sono le
    forme normalizzate usate per il confronto (`app/reptech/non_private.py`), `channel` e `handle`
    restano come sono stati scritti. Cancellata in `delete_project_cascade`."""
    __tablename__ = "non_private_account"
    __table_args__ = (UniqueConstraint("project_id", "channel_key", "handle_key", name="uq_non_private_account"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    channel: Mapped[str] = mapped_column(Text)
    channel_key: Mapped[str] = mapped_column(Text)
    handle: Mapped[str] = mapped_column(Text)
    handle_key: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(16))           # una di non_private.CATEGORIES
    note: Mapped[str | None] = mapped_column(Text, default=None)
    created_by: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
