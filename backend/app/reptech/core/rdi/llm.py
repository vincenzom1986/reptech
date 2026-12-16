"""Motore LLM per la prova RDI (Azure AI Foundry o altro provider LiteLLM), in gara con i locali.

- Esempi nel prompt: per ogni lotto di post si inseriscono i casi PIÙ SIMILI del training
  (vicini per embedding o TF-IDF), così il modello applica il criterio della Banca appreso
  dagli esempi (§3, §4) e non il proprio.
- Misura onesta: sul training ogni post è classificato SENZA sé stesso tra gli esempi
  (leave-one-out), quindi il confronto con i motori locali in validazione incrociata è alla pari.
- Combinazioni: LLM puro, e LLM + motore locale con pesi/soglie scelti sulle predizioni
  fuori-fold; vince la configurazione con più punti (tabelle della gara).
- Robustezza: un lotto che fallisce si ritenta, poi si divide a metà; i post rimasti senza
  risposta prendono la predizione locale (contati e dichiarati nel report).
- Topic modeling: l'LLM propone SOLO il nome dei topic a partire dalle parole chiave del
  modello; le parole chiave non si toccano (§5).
"""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Callable, Sequence

from app.reptech.core.rdi.dataset import SENTIMENT_LABELS, normalize_sentiment
from app.reptech.core.rdi.local import (Candidate, TaskResult, decode_topics, sentiment_points,
                                        topic_points)
from app.reptech.core.rdi.metrics import sentiment_metrics, topic_metrics
from app.reptech.core.rdi.taxonomy import Taxonomy

PROMPT_VERSION = "rdi-v2"
MAX_CHARS = 1200
CompleteFn = Callable[[list[dict]], str]

SENTIMENT_SYSTEM = (
    "Sei un analista esperto di tutela della clientela bancaria e finanziaria. Classifichi post in "
    "italiano che riguardano intermediari finanziari.\n\n"
    "COMPITO: assegna a ciascun post ESATTAMENTE UNA etichetta di sentiment tra: positivo, negativo, neutro.\n\n"
    "CRITERI:\n"
    "- Valuta il significato complessivo del post e il giudizio espresso nei confronti dell'intermediario, "
    "del prodotto, del servizio o dell'esperienza descritta, non la sola presenza di singole parole positive "
    "o negative.\n"
    "- Considera le formulazioni implicite, le negazioni e gli eventuali elementi di ironia o sarcasmo.\n"
    "- Gli ESEMPI ETICHETTATI sono il riferimento: applica lo stesso criterio con cui sono stati annotati, "
    "anche quando differisce dalla tua intuizione.\n\n"
    "Rispondi SOLO con un array JSON, un oggetto per post, nell'ordine dato: "
    '[{"i": 1, "sentiment": "positivo|negativo|neutro"}]'
)

TOPIC_RULES = (
    "- assegna da zero a cinque topic, usando ESCLUSIVAMENTE le denominazioni dell'elenco, scritte esattamente "
    "come sono;\n"
    "- la classificazione è multi-label: se il post affronta più aspetti pertinenti assegna tutti i topic "
    "supportati dal contenuto, non solo il più importante; il riferimento al topic non deve essere incidentale;\n"
    "- assegna tutti e soli i topic effettivamente presenti nel contenuto; non inferire un topic solo perché "
    "plausibile o normalmente associato alla situazione descritta;\n"
    "- considera sinonimi, parafrasi, abbreviazioni e formulazioni equivalenti;\n"
    "- usa gli ESEMPI ETICHETTATI come riferimento per casi simili, senza copiarne le etichette per la sola "
    "somiglianza delle parole;\n"
    "- se nessun topic è applicabile restituisci una lista vuota."
)


def macro_usage(train_topics: Sequence[Sequence[str]], tax: Taxonomy, *, min_posts: int = 5, low: float = 0.3,
                high: float = 0.7) -> list[str]:
    """Come chi ha annotato usa i Macro-topic SENZA propagazione accanto alle loro Specificazioni, contato sul
    solo training. La tassonomia non lo dice e l'LLM da solo tende ad aggiungerli sempre; con pochi post, o
    senza una tendenza netta, la regola non si scrive."""
    out = []
    for n in tax.nodes:
        kids = {c.name for c in tax.nodes if c.parent == n.name and not c.propagate}
        with_kids = [g for g in train_topics if kids & set(g)]
        if not kids or len(with_kids) < min_posts:
            continue
        both = sum(n.name in g for g in with_kids)
        alone = sum(n.name in g and not kids & set(g) for g in train_topics)
        share = both / len(with_kids)
        if low <= share <= high:
            continue
        names = ", ".join(c.name for c in tax.nodes if c.name in kids)
        out.append(
            f"- «{n.name}» e le sue specificazioni ({names}): nel training, su {len(with_kids)} post con almeno una di "
            f"queste specificazioni, «{n.name}» è assegnato anche lui in {both}; è assegnato senza di esse in {alone} "
            "post. " + (
                f"Quindi non aggiungere «{n.name}» solo perché è presente una sua specificazione: assegnalo quando il "
                "post tratta un aspetto del macro-topic che nessuna specificazione copre." if share < low else
                f"Quindi, quando assegni una di queste specificazioni, di norma assegna anche «{n.name}»."))
    return out


def topic_system(tax: Taxonomy, usage: Sequence[str] = ()) -> str:
    lines = []
    for n in tax.nodes:
        head = f"- {n.name}" + (f"  [Specificazione di: {n.parent}]" if n.parent else "  [Macro-topic]")
        if n.description:
            head += f" — {n.description}"
        if n.keywords:
            head += f" (es.: {', '.join(n.keywords[:8])})"
        lines.append(head)
    return (
        "Sei un analista esperto di tutela della clientela bancaria e finanziaria. Classifichi post in italiano "
        "che riguardano intermediari finanziari secondo una tassonomia di topic.\n\n"
        "TASSONOMIA:\n" + "\n".join(lines) + "\n\nREGOLE:\n" + TOPIC_RULES + "\n\n"
        + ("USO DEI MACRO-TOPIC NEL TRAINING (criterio di chi ha annotato):\n" + "\n".join(usage) + "\n\n"
           if usage else "") +
        "Rispondi SOLO con un array JSON, un oggetto per post, nell'ordine dato: "
        '[{"i": 1, "topics": ["<denominazione>", ...]}]'
    )


NAMES_SYSTEM = (
    "Ti do dei topic scoperti automaticamente in post sul settore bancario, ciascuno con le sue parole chiave "
    "in ordine di rilevanza. Per ciascuno proponi una denominazione descrittiva in italiano, di 2-6 parole, che "
    "riassuma le parole chiave senza aggiungere concetti che non vi compaiono. Denominazioni tutte diverse.\n"
    'Rispondi SOLO con un oggetto JSON {"<topic_id>": "<denominazione>", ...}.'
)

RATIONALE_SYSTEM = (
    "Sei un analista di una banca. Per ogni post ricevi il testo e l'esito proposto dal modello "
    "(sentiment o topic). Spiega in al più 30 parole, in italiano, perché il caso è dubbio o perché "
    "l'esito è plausibile. Rispondi solo con un array JSON di oggetti {\"i\": <numero>, \"motivazione\": <testo>}."
)


def _short(text, words: int = 30) -> str | None:
    if not isinstance(text, str) or not text.strip():
        return None
    return " ".join(text.split()[:words])


def _clip(t: str) -> str:
    t = " ".join((t or "").split())
    return t[:MAX_CHARS]


def _first_json(out: str, kind=list):
    dec = json.JSONDecoder()
    opener = "[" if kind is list else "{"
    for m in re.finditer(re.escape(opener), out or ""):
        try:
            v, _ = dec.raw_decode(out, m.start())
        except json.JSONDecodeError:
            continue
        if isinstance(v, kind):
            return v
    return None


def litellm_complete(model: str, *, timeout: float = 90.0, db=None, org_id=None,
                     api_key: str | None = None, api_base: str | None = None,
                     api_version: str | None = None, reasoning_effort: str | None = None,
                     temperature: float = 0.0) -> CompleteFn:
    """Con `api_key` già risolta la funzione non tocca il DB: sicura nei thread del motore."""
    from app.ingest.ai.llm import complete

    def fn(messages):
        return complete(messages, model=model, db=db, org_id=org_id, timeout=timeout, temperature=temperature,
                        api_key=api_key, api_base=api_base, api_version=api_version,
                        reasoning_effort=reasoning_effort)
    return fn


def _neighbors(sim_rows, k: int, exclude: Sequence[int | None]) -> list[list[int]]:
    import numpy as np
    out = []
    for r, ex in zip(sim_rows, exclude):
        order = np.argsort(-r)
        out.append([int(j) for j in order if j != ex][:k])
    return out


def similarity(train_texts, query_texts, emb_tr=None, emb_q=None):
    import numpy as np
    if emb_tr is not None and emb_q is not None:
        return np.asarray(emb_q) @ np.asarray(emb_tr).T
    from sklearn.feature_extraction.text import TfidfVectorizer
    v = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True).fit(list(train_texts))
    return (v.transform(list(query_texts)) @ v.transform(list(train_texts)).T).toarray()


class LLMUnavailable(RuntimeError):
    """Il modello non risponde (chiave, rete, deployment): si smette di chiamarlo per tutto il giro."""


@dataclass
class LLMEngine:
    model: str
    complete: CompleteFn
    batch_size: int = 10
    k_examples: int = 12                   # tarato sul training: da 4 a 12 gli errori sui topic si dimezzano
    max_examples: int = 120
    concurrency: int = 8
    max_consecutive_errors: int = 8        # interruttore: errori di chiamata di fila prima di arrendersi
    min_coverage: float = 0.9              # quota minima di post con risposta valida per concorrere
    calls: int = 0
    errors: int = 0
    failed_items: dict = field(default_factory=dict)
    coverage: dict = field(default_factory=dict)
    prompts: dict = field(default_factory=dict)
    temperature: float | None = 0.0        # None = non inviata (i modelli a ragionamento la rifiutano)
    reasoning_effort: str | None = None
    disabled_reason: str | None = None
    raw_test: dict = field(default_factory=dict)       # risposte grezze sul test per task (None = nessuna risposta)
    seconds: float = 0.0                               # tempo totale delle chiamate (per il tempo medio)
    _consecutive: int = field(default=0, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def info(self) -> dict:
        return {"modello": self.model, "versione_istruzioni": PROMPT_VERSION,
                "temperatura": "non inviata" if self.temperature is None else self.temperature,
                "livello_di_ragionamento": self.reasoning_effort or "non impostato",
                "post_per_chiamata": self.batch_size, "esempi_simili_per_post": self.k_examples,
                "chiamate": self.calls, "chiamate_fallite": self.errors,
                "post_senza_risposta_valida": dict(self.failed_items), "copertura": dict(self.coverage),
                "disattivato": self.disabled_reason, "prompts": self.prompts}

    # --- infrastruttura di chiamata ------------------------------------------------------
    def _call(self, system: str, user: str):
        if self.disabled_reason:
            raise LLMUnavailable(self.disabled_reason)
        with self._lock:
            self.calls += 1
        t0 = time.perf_counter()
        try:
            out = self.complete([{"role": "system", "content": system}, {"role": "user", "content": user}])
        except Exception as exc:
            with self._lock:
                self.seconds += time.perf_counter() - t0
                self.errors += 1
                self._consecutive += 1
                if self._consecutive >= self.max_consecutive_errors and not self.disabled_reason:
                    self.disabled_reason = (f"{self._consecutive} chiamate di fila non riuscite, l'ultima con: "
                                            f"{type(exc).__name__}: {str(exc)[:200]}")
            raise
        with self._lock:
            self.seconds += time.perf_counter() - t0
            self._consecutive = 0
        return out

    def _check_coverage(self, task: str, local: TaskResult, oof: list, tst: list, force: bool) -> bool:
        """Registra la copertura; False se l'LLM non può concorrere (troppi post senza risposta: le
        predizioni sarebbero in gran parte quelle locali, e il confronto direbbe il falso)."""
        cov = min(sum(o is not None for o in oof) / max(1, len(oof)), sum(t is not None for t in tst) / max(1, len(tst)))
        self.coverage[task] = round(cov, 3)
        if cov >= self.min_coverage:
            return True
        msg = (f"LLM con risposta valida solo sul {cov:.0%} dei post (minimo {self.min_coverage:.0%})")
        if force:
            local.notes.append(msg + ": usato comunque perché richiesto, con il locale sui post mancanti")
            return True
        local.notes.append(msg + ": escluso dal confronto, resta il motore locale")
        return False

    def _run_batches(self, batches: list[tuple[list[int], str]], system: str,
                     parse: Callable[[str, int], list | None]) -> dict[int, object]:
        """batches: (indici, user prompt). Ritorna indice → valore; ritenta e spezza i lotti falliti."""
        results: dict[int, object] = {}

        def attempt(idx, user):
            for _ in range(2):
                try:
                    vals = parse(self._call(system, user), len(idx))
                    if vals is not None:
                        return dict(zip(idx, vals))
                except LLMUnavailable:
                    return None
                except Exception:                          # noqa: BLE001 — rete/quota/parsing
                    pass
            return None

        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            done = list(pool.map(lambda b: (b, attempt(*b)), batches))
        retry = []
        for (idx, user), res in done:
            if res is None:
                retry.append(idx)
            else:
                results.update(res)
        return results, retry

    # --- costruzione dei lotti -------------------------------------------------------------
    def _user(self, idx, texts, neighbors, examples_fmt, in_sample: bool) -> str:
        """Prompt utente del lotto. In valutazione sul training (`in_sample`) nessun post del
        lotto compare tra gli esempi: né sé stesso né i compagni di lotto (niente fuga di etichette)."""
        banned = set(idx) if in_sample else set()
        ex: list[int] = []
        for i in idx:
            taken = 0
            for j in neighbors[i]:
                if taken >= self.k_examples:
                    break
                if j in banned:
                    continue
                taken += 1                    # stessi k esempi per post sul training e sul test
                if j not in ex:
                    ex.append(j)
        ex = ex[:self.max_examples]
        return ("ESEMPI ETICHETTATI (dal training set):\n" +
                json.dumps([examples_fmt(j) for j in ex], ensure_ascii=False) +
                "\n\nPOST DA CLASSIFICARE:\n" +
                json.dumps([{"i": n, "testo": _clip(texts[i])} for n, i in enumerate(idx, 1)], ensure_ascii=False))

    def _predict(self, texts, neighbors, examples_fmt, system, parse, task: str, in_sample: bool = False) -> list:
        """Lotti in parallelo; quelli falliti si dimezzano e si ritentano fino al singolo post."""
        pending = [list(range(s, min(s + self.batch_size, len(texts)))) for s in range(0, len(texts), self.batch_size)]
        got: dict[int, object] = {}
        while pending:
            batches = [(idx, self._user(idx, texts, neighbors, examples_fmt, in_sample)) for idx in pending]
            res, failed = self._run_batches(batches, system, parse)
            got.update(res)
            if self.disabled_reason:                       # interruttore scattato: niente altri tentativi
                raise LLMUnavailable(self.disabled_reason)
            pending = []
            for idx in failed:
                if len(idx) > 1:
                    h = len(idx) // 2
                    pending += [idx[:h], idx[h:]]
        missing = len(texts) - len(got)
        self.failed_items[task] = self.failed_items.get(task, 0) + missing
        return [got.get(i) for i in range(len(texts))]

    # --- parsing ---------------------------------------------------------------------------
    @staticmethod
    def _parse_by_i(out: str, n: int, key: str, conv) -> list | None:
        arr = _first_json(out, list)
        if not isinstance(arr, list):
            return None
        by_i = {o["i"]: o for o in arr if isinstance(o, dict) and isinstance(o.get("i"), int)}
        if not by_i and len(arr) == n and all(isinstance(o, dict) for o in arr):
            by_i = {k: o for k, o in enumerate(arr, 1)}
        vals = []
        for k in range(1, n + 1):
            o = by_i.get(k)
            v = conv(o.get(key)) if o is not None else None
            if v is None:
                return None                              # lotto incompleto: si ritenta
            vals.append(v)
        return vals

    # --- Task 1 ---------------------------------------------------------------------------
    def predict_sentiment(self, train_texts, train_labels, texts, sim, exclude=None) -> list:
        nb = _neighbors(sim, self.k_examples + (self.batch_size if exclude else 0), exclude or [None] * len(texts))
        self.prompts["sentiment"] = SENTIMENT_SYSTEM
        fmt = lambda j: {"testo": _clip(train_texts[j]), "sentiment": train_labels[j]}  # noqa: E731
        return self._predict(texts, nb, fmt, SENTIMENT_SYSTEM,
                             lambda out, n: self._parse_by_i(out, n, "sentiment", normalize_sentiment),
                             "sentiment", in_sample=exclude is not None)

    def compete_sentiment(self, local: TaskResult, train_texts, train_labels, test_texts, emb_tr=None,
                          emb_te=None, force: bool = False) -> Candidate:
        import numpy as np
        loc = local.best
        oof = self.predict_sentiment(train_texts, train_labels, train_texts,
                                     similarity(train_texts, train_texts, emb_tr, emb_tr),
                                     exclude=list(range(len(train_texts))))
        tst = self.predict_sentiment(train_texts, train_labels, test_texts,
                                     similarity(train_texts, test_texts, emb_tr, emb_te))
        self.raw_test["sentiment"] = list(tst)
        if not self._check_coverage("sentiment", local, oof, tst, force):
            return loc
        oof = [o if o is not None else l for o, l in zip(oof, loc.oof_pred)]
        tst = [o if o is not None else l for o, l in zip(tst, loc.test_pred)]
        m = sentiment_metrics(list(train_labels), oof)
        llm = Candidate(name=f"llm:{self.model}", params={"esempi": self.k_examples}, points=sentiment_points(m),
                        cv=_keep(m, ("macro_f1", "neg_precision", "neg_recall", "accuracy")),
                        test_pred=tst, oof_pred=oof)
        cands = [llm]
        classes = loc.extra.get("classes", list(SENTIMENT_LABELS))
        for tau in (0.6, 0.7, 0.8, 0.9):                  # LLM, salvo locale molto sicuro e in disaccordo
            def mix(llm_lab, proba):
                j = int(np.argmax(proba))
                return classes[j] if proba[j] >= tau else llm_lab
            o2 = [mix(a, p) for a, p in zip(oof, loc.oof_proba)]
            t2 = [mix(a, p) for a, p in zip(tst, loc.test_proba)]
            m2 = sentiment_metrics(list(train_labels), o2)
            cands.append(Candidate(name=f"llm+locale:{self.model}", params={"soglia_locale": tau},
                                   points=sentiment_points(m2),
                                   cv=_keep(m2, ("macro_f1", "neg_precision", "neg_recall", "accuracy")),
                                   test_pred=t2, oof_pred=o2))
        local.candidates.extend(cands)
        pool = cands if force else cands + [loc]
        return max(pool, key=lambda c: (c.points, c.cv.get("macro_f1", 0), c.name.startswith("llm")))

    # --- Task 2 ---------------------------------------------------------------------------
    def predict_topics(self, train_texts, train_topics, texts, sim, tax: Taxonomy, exclude=None) -> list:
        nb = _neighbors(sim, self.k_examples + (self.batch_size if exclude else 0), exclude or [None] * len(texts))
        system = topic_system(tax, macro_usage(train_topics, tax))
        self.prompts["topic"] = system

        def conv(v):
            if v is None:
                return None
            if isinstance(v, str):
                v = [v] if v.strip() else []
            if not isinstance(v, list):
                return None
            return tax.finalize([str(x) for x in v])
        fmt = lambda j: {"testo": _clip(train_texts[j]), "topic": list(train_topics[j])}  # noqa: E731
        return self._predict(texts, nb, fmt, system, lambda out, n: self._parse_by_i(out, n, "topics", conv),
                             "topic", in_sample=exclude is not None)

    def compete_topics(self, local: TaskResult, train_texts, train_topics, test_texts, tax: Taxonomy,
                       emb_tr=None, emb_te=None, unclassified_mode: str = "gold_positive",
                       force: bool = False) -> Candidate:
        import numpy as np
        loc = local.best
        oof = self.predict_topics(train_texts, train_topics, train_texts,
                                  similarity(train_texts, train_texts, emb_tr, emb_tr), tax,
                                  exclude=list(range(len(train_texts))))
        tst = self.predict_topics(train_texts, train_topics, test_texts,
                                  similarity(train_texts, test_texts, emb_tr, emb_te), tax)
        self.raw_test["topic"] = [list(t) if t is not None else None for t in tst]
        if not self._check_coverage("topic", local, oof, tst, force):
            return loc
        oof = [o if o is not None else l for o, l in zip(oof, loc.oof_pred)]
        tst = [o if o is not None else l for o, l in zip(tst, loc.test_pred)]
        gold = [list(t) for t in train_topics]
        m = topic_metrics(gold, oof, tax.names)
        cands = [Candidate(name=f"llm:{self.model}", params={"esempi": self.k_examples},
                           points=topic_points(m, unclassified_mode), cv=_keep(m), test_pred=tst, oof_pred=oof)]
        labels = list(loc.extra.get("labels", []))
        all_labels = list(tax.names)

        def scores(llm_set, proba, w):
            p = {lab: float(v) for lab, v in zip(labels, proba)}
            return np.array([w * (lab in llm_set) + (1 - w) * p.get(lab, 0.0) for lab in all_labels])
        for w in (0.5, 0.7):
            for thr in (0.3, 0.4, 0.5, 0.6):
                if loc.oof_proba is None:
                    break
                o2 = [decode_topics(scores(set(a), pr, w), all_labels, [thr] * len(all_labels), tax, None)
                      for a, pr in zip(oof, loc.oof_proba)]
                m2 = topic_metrics(gold, o2, tax.names)
                t2 = [decode_topics(scores(set(a), pr, w), all_labels, [thr] * len(all_labels), tax, None)
                      for a, pr in zip(tst, loc.test_proba)]
                cands.append(Candidate(name=f"llm+locale:{self.model}", params={"peso_llm": w, "soglia": thr},
                                       points=topic_points(m2, unclassified_mode), cv=_keep(m2), test_pred=t2,
                                       oof_pred=o2))
        local.candidates.extend(cands)
        pool = cands if force else cands + [loc]
        return max(pool, key=lambda c: (c.points, -c.cv.get("hamming_loss", 100), c.name.startswith("llm")))

    # --- Task 3: nomi --------------------------------------------------------------------
    def name_topics(self, words: dict[int, list[str]]) -> dict[int, str] | None:
        if not words:
            return None
        self.prompts["nomi_topic"] = NAMES_SYSTEM
        user = json.dumps({str(t): w for t, w in sorted(words.items())}, ensure_ascii=False)
        for _ in range(2):
            try:
                obj = _first_json(self._call(NAMES_SYSTEM, user), dict)
            except Exception:                            # noqa: BLE001
                obj = None
            if isinstance(obj, dict):
                names: dict[int, str] = {}
                for t in words:
                    v = " ".join(str(obj.get(str(t), "")).split())[:80]
                    if not v or v.lower() in {n.lower() for n in names.values()}:
                        break
                    names[t] = v
                else:
                    return names
        return None

    # --- revisione: motivazioni brevi ----------------------------------------------------
    def rationales(self, items: list[dict], timeout: float) -> dict[int, str]:
        """`items` = [{"i": chiave, "testo": ..., "esito": ...}]. Motivazioni brevi; ciò che non arriva entro
        `timeout` secondi si abbandona (le chiamate in corso finiscono da sole, i lotti in coda si annullano)."""
        if not items or self.disabled_reason:
            return {}
        self.prompts["motivazioni_revisione"] = RATIONALE_SYSTEM
        batches = [items[k:k + self.batch_size] for k in range(0, len(items), self.batch_size)]

        def one(batch: list[dict]) -> dict[int, str]:
            # numerazione 1..n dentro il lotto, come gli altri prompt; poi si torna alle chiavi del chiamante
            msg = [{"i": k, "testo": it["testo"], "esito": it["esito"]} for k, it in enumerate(batch, 1)]
            raw = self._call(RATIONALE_SYSTEM, json.dumps(msg, ensure_ascii=False))
            vals = self._parse_by_i(raw, len(batch), "motivazione", _short) or []
            return {it["i"]: v for it, v in zip(batch, vals) if v}

        pool = ThreadPoolExecutor(max_workers=max(1, self.concurrency))
        futures = [pool.submit(one, b) for b in batches]
        done, _ = wait(futures, timeout=timeout)
        pool.shutdown(wait=False, cancel_futures=True)
        out: dict[int, str] = {}
        for f in done:
            if not f.cancelled() and f.exception() is None:
                out.update(f.result())
        return out


def _keep(m: dict, keys: Sequence[str] | None = None) -> dict:
    return {k: v for k, v in m.items() if isinstance(v, float) and (keys is None or k in keys)}
