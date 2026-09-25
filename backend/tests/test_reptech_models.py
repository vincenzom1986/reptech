from datetime import date, datetime, timezone

from app.models import (Dataset, DictionaryUpload, EntityStats, GeneralTopic, Interlocution, Mention,
                        MentionEnrichment, MentionEntity, MentionPrediction, Project, ReptechModel, SupervisedEntity,
                        TopicModelRun)

TABLES = (Interlocution, MentionEnrichment, MentionEntity, EntityStats, SupervisedEntity, DictionaryUpload,
          GeneralTopic, TopicModelRun, ReptechModel, MentionPrediction)


def _seed(db, org_id):
    p = Project(name="RT", kind="reptech", org_id=org_id)
    db.add(p)
    db.flush()
    ds = Dataset(project_id=p.id, filename="x.csv")
    db.add(ds)
    db.flush()
    m1 = Mention(project_id=p.id, dataset_id=ds.id, text="@bancaxyz aiuto")
    m2 = Mention(project_id=p.id, dataset_id=ds.id, text="ciao, scrivici in DM")
    db.add_all([m1, m2])
    db.flush()
    up = DictionaryUpload(project_id=p.id, kind="enti", filename="e.json", content="{}",
                          effective_from=date(2026, 1, 1), status="valid")
    db.add(up)
    db.flush()
    db.add_all([
        SupervisedEntity(project_id=p.id, upload_id=up.id, entity_key="xyz", name="Banca XYZ",
                         accounts={"x": ["bancaxyz"]}, keywords=[]),
        EntityStats(project_id=p.id, entity_key="xyz", year=2026, reclami=10, rapporti=1e6),
        MentionEntity(project_id=p.id, mention_id=m1.id, entity_key="xyz", kind="explicit", is_target=True,
                      upload_id=up.id),
        MentionEnrichment(mention_id=m1.id, project_id=p.id, source_type="post", author_role="utente",
                          is_private_user=True, target_entity="xyz"),
        Interlocution(project_id=p.id, mention_id=m1.id, entity_key="xyz", kind="explicit",
                      opened_at=datetime(2026, 5, 1, tzinfo=timezone.utc), response_mention_id=m2.id,
                      match_method="heuristic"),
    ])
    run = TopicModelRun(project_id=p.id, status="done")
    db.add(run)
    db.flush()
    db.add(GeneralTopic(project_id=p.id, run_id=run.id, scope="post", topic_id=0, label="aiuto", keywords=["aiuto"],
                        size=1))
    model = ReptechModel(project_id=p.id, version="fake@0", backend="fake", active=True)
    db.add(model)
    db.flush()
    db.add(MentionPrediction(project_id=p.id, mention_id=m1.id, model_id=model.id, sentiment_class="negativo"))
    db.commit()
    return p, ds


def _counts(db):
    return {t.__tablename__: db.query(t).count() for t in TABLES}


def test_delete_project_cascade_clears_reptech_tables(db, db_org_id):
    from app.api.projects import delete_project_cascade
    p, _ = _seed(db, db_org_id)
    assert all(v >= 1 for v in _counts(db).values())
    delete_project_cascade(db, p.id)
    assert all(v == 0 for v in _counts(db).values())
    assert db.query(Mention).count() == 0


def test_delete_dataset_clears_per_mention_rows(db, db_org_id):
    from app.api.projects import delete_dataset_cascade
    p, ds = _seed(db, db_org_id)
    delete_dataset_cascade(db, ds.id)
    c = _counts(db)
    assert c["interlocution"] == c["mention_enrichment"] == c["mention_entity"] == c["mention_prediction"] == 0
    assert c["reptech_model"] == 1                                          # il registro resta
    assert c["supervised_entity"] == 1 and c["dictionary_upload"] == 1     # dizionari restano
    assert c["topic_model_run"] == c["general_topic"] == 1                  # la run resta (storico del modello)
