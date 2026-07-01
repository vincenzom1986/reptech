# Default-model org-aware — Design

**Data:** 2026-07-01
**Branch:** `fix-default-model` (off `main` @ a53bdf2)

## Goal
Chiudere il GAP "default-model": il default LLM è `settings.llm_model` (env `LLM_MODEL`, default `anthropic/claude-sonnet-4-6`), ma un'org può avere configurata SOLO una chiave di un provider diverso (es. l'org Internal ha solo `openrouter`). Le feature che NON passano un `model` esplicito (es. **peak-summary**, e potenziali future) chiamano `complete()` sul default Anthropic senza chiave → **502**. Fix: risolvere il default dal **provider configurato dell'org** invece che dall'env globale. Elimina il workaround `LLM_MODEL=openrouter/deepseek/deepseek-chat`.

## Contesto (stato attuale)
- **Funnel unico** `app/ingest/ai/llm.py::complete(messages,*,model,db,org_id,…)`: `chosen = model or settings.llm_model`; `resolve_api_key(chosen.split("/")[0], db, org_id)` (già org-scoped da M5.1).
- `app/security/keys.py`: `resolve_api_key(provider, db, org_id)` (DB cifrato > env, solo se db+org_id) e `configured_providers(db, org_id) -> set[str]` (provider con chiave DB o env per l'org).
- `app/ai/models.py`: `CURATED_MODELS` (id/label/tier/provider), `PROVIDER_ENV`, `available_models(db, org_id)` (curati filtrati per provider configurato).
- Iniezioni di `settings.llm_model`: (a) funnel `llm.py:24`; (b) `peak_summary.py:45` `model or settings.llm_model`; (c) `output.py:26` `/ai/models` ritorna `default: settings.llm_model`; (d) `themes.py:53` registra `model or settings.llm_model` come metadato (modello usato, non una chiamata).
- **Tutti gli endpoint feature** avvolgono la chiamata LLM in `except Exception → HTTPException(502)`: `output.py:72` (insight), `ask.py:112`+`129` (estrazione+risposta), `themes.py:48` (genera), `analytics.py:216` (peak-summary). → un errore specifico sollevato dentro il generatore verrebbe mascherato in 502.
- Feature con `ModelSelect` (insight/ask/themes) NON hanno il bug quando l'utente sceglie un modello; ma il **default** mostrato dalla UI viene da `/ai/models.default` = `settings.llm_model`.

## Decisioni (brainstorming)
1. Auto-default quando il provider del default globale non è configurato = **bilanciato/economico** per provider: `anthropic→claude-sonnet-4-6`, `openai→gpt-4o-mini`, `gemini→gemini-2.5-flash`, `openrouter→deepseek/deepseek-chat`.
2. Org senza NESSUN provider configurato = **errore chiaro anticipato** (`409` con messaggio IT), non il 502 generico.
3. Dopo il fix, **rimuovere** il workaround `LLM_MODEL` da `docker-compose.local8002.yml`; il default globale torna a Sonnet.
4. Risoluzione nel **funnel `complete()`** (copre peak-summary + future) + helper condiviso riusato da `/ai/models.default` e dal metadato temi.

---

## Componenti

### 1. `app/ai/models.py` — helper + mappa + eccezione
```python
class NoProviderConfiguredError(Exception):
    """L'org non ha alcun provider LLM configurato (né DB né env)."""

PROVIDER_DEFAULT_MODEL = {
    "anthropic": "anthropic/claude-sonnet-4-6",
    "openai": "openai/gpt-4o-mini",
    "gemini": "gemini/gemini-2.5-flash",
    "openrouter": "openrouter/deepseek/deepseek-chat",
}
_PROVIDER_PRIORITY = ["anthropic", "openai", "gemini", "openrouter"]

def resolve_default_model(db, org_id) -> str:
    from app.security.keys import configured_providers   # lazy: evita ciclo
    provs = configured_providers(db, org_id)
    if not provs:
        raise NoProviderConfiguredError()
    default_provider = settings.llm_model.split("/")[0]
    if default_provider in provs:
        return settings.llm_model                        # rispetta il default globale se usabile
    for prov in _PROVIDER_PRIORITY:
        if prov in provs:
            return PROVIDER_DEFAULT_MODEL[prov]
    return settings.llm_model                            # difensivo (provs ⊆ priority → irraggiungibile)
```
- `PROVIDER_DEFAULT_MODEL` valori tutti presenti in `CURATED_MODELS` (così la UI può mostrarli/selezionarli).
- Import `settings` in cima al modulo (oggi non importato) — nessun ciclo (config non importa models).

### 2. `app/ingest/ai/llm.py` — funnel org-aware
```python
chosen = model
if chosen is None:
    if db is not None and org_id is not None:
        from app.ai.models import resolve_default_model   # lazy
        chosen = resolve_default_model(db, org_id)
    else:
        chosen = settings.llm_model
```
- Con `model` esplicito: invariato. Senza `model` ma con contesto org: auto-default. Senza contesto org (test/ingest): `settings.llm_model` come oggi.
- `resolve_default_model` può sollevare `NoProviderConfiguredError` (gestito dall'handler globale).

### 3. `app/ai/peak_summary.py` — usa il funnel
`peak_summary.py:45`: `complete(messages, model=model, db=db, org_id=org_id)` (rimosso `or settings.llm_model` → il funnel risolve l'org-default).

### 4. `app/main.py` — exception handler globale
Registrare (accanto agli handler M5.2c) `NoProviderConfiguredError` → `JSONResponse(status_code=409, {"detail": "Nessuna chiave LLM configurata per l'organizzazione: aggiungine una in Impostazioni."})`. Un solo punto, copre ogni feature (presente e futura).

### 5. Endpoint feature — non mascherare l'errore chiaro
In `output.py` (insight), `ask.py` (×2), `themes.py` (genera), `analytics.py` (peak-summary): aggiungere `except NoProviderConfiguredError: raise` **prima** di `except Exception → 502`. Così l'errore specifico raggiunge l'handler globale (409) invece del 502 generico. (`NoProviderConfiguredError` non è `HTTPException`, quindi l'ordine delle clausole risolve correttamente.)

### 6. `/ai/models` — default org-aware, degrada a None
`output.py:26`: 
```python
try:
    default = resolve_default_model(db, ctx.org_id)
except NoProviderConfiguredError:
    default = None
return {"default": default, "models": available_models(db, ctx.org_id)}
```
Così la UI pre-seleziona un modello usabile; con 0 provider `default=None` e `models=[]` (nessun crash del selettore).

### 7. `app/api/themes.py` — metadato modello accurato
`themes.py:53`: registrare il modello effettivo con `model or resolve_default_model(db, ctx.org_id)`. Gira solo dopo un `generate()` andato a buon fine → un provider esiste → non solleva.

### 8. Cleanup deploy
Rimuovere la riga `LLM_MODEL: "openrouter/deepseek/deepseek-chat"` (+ commento) da `docker-compose.local8002.yml` (**file untracked**: modifica locale di deploy, non committata nel branch). Il default globale torna a Sonnet; l'org Internal (solo openrouter) ottiene comunque `openrouter/deepseek/deepseek-chat` via `resolve_default_model`.

## Data flow
Feature senza model esplicito → `complete(model=None, db, org_id)` → `resolve_default_model` → provider configurato dell'org → id modello → `resolve_api_key` (org-scoped) → LiteLLM. Org Internal → `openrouter/deepseek/deepseek-chat` (identico al workaround). `/ai/models.default` usa lo stesso helper → UI coerente.

## Error handling / edge cases
- Org 0 provider → `NoProviderConfiguredError` → **409** chiaro (feature); `/ai/models.default=None` (nessun errore, la UI mostra lista vuota).
- Default globale valido per l'org (es. org con chiave anthropic) → `resolve_default_model` ritorna `settings.llm_model` (comportamento storico preservato).
- `model` esplicito passato dall'utente → nessuna risoluzione, invariato (anche id sconosciuto → 502 come oggi, fuori scope).
- Nessun contesto org in `complete()` (test/ingest/mapping-suggester) → `settings.llm_model`, invariato.
- `resolve_api_key` resta l'unica lettura chiavi (già org-scoped, leak chiuso M5.1) — non toccata.

## Testing
- **Unit `resolve_default_model`** (nuovo test, DB fixture + ProviderKey/env monkeypatch): (a) provider del default globale configurato → ritorna `settings.llm_model`; (b) solo openrouter configurato → `openrouter/deepseek/deepseek-chat`; (c) più provider → sceglie per priorità; (d) 0 provider → solleva `NoProviderConfiguredError`.
- **`complete()`**: con `model=None`+db+org_id monkeypatchando `resolve_default_model`/`litellm.completion` → usa l'org-default; senza contesto org → `settings.llm_model`.
- **Endpoint**: un endpoint feature (es. peak-summary o insight) su org senza provider → risposta **409** con il detail atteso (no 502). Feature esistenti con Fake generator restano verdi.
- Suite backend intera verde. **Smoke Postgres non necessario** (nessun SQL/GROUP BY nuovo), ma la suite gira comunque su Postgres in CI.
- Frontend: nessun cambiamento di codice → `vitest`+`build` restano verdi (nessun nuovo test).
- **Live smoke**: sul deploy (workaround rimosso, default globale Sonnet) chiamare peak-summary **senza** `model` sull'org Internal → 200 con sintesi (auto-default openrouter/deepseek). Verificare che `/ai/models.default` sia un modello openrouter.

## Scope
**In:** helper `resolve_default_model` + mappa + eccezione; funnel `complete()` org-aware; peak-summary via funnel; handler globale 409; re-raise negli endpoint feature; `/ai/models.default` org-aware con degrado a None; metadato temi accurato; rimozione workaround env.
**Fuori:** cambiare il default globale `settings.llm_model` (resta Sonnet); pesi/priorità configurabili da UI; validazione/whitelist dei model id espliciti (id sconosciuto → 502 come oggi); modifiche a `resolve_api_key`/`configured_providers`; migrazioni DB.

## Open questions
Nessuna (approccio, mappa modelli, codice 409 e rimozione workaround risolti in brainstorming).
