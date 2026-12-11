# Worker ML RepTech: stesso codice del backend + torch CPU e BERTopic.
FROM python:3.11-slim
WORKDIR /app
# hdbscan non ha wheel per arm64 (Apple Silicon): serve il compilatore C/C++ per costruirlo
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements-ml.txt
# Modello di embedding dentro l'immagine: il worker non deve scaricare nulla il giorno della prova
# (in compose il volume /models, se vuoto, viene inizializzato da qui). Vuoto = nessun precaricamento.
ENV HF_HOME=/models
# e5-large = predefinito e ripiego se l'embedding via API (Foundry) cade; MiniLM = opzione veloce
ARG PRELOAD_EMBEDDING="intfloat/multilingual-e5-large sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RUN for m in $PRELOAD_EMBEDDING; do python -c "import sys; from sentence_transformers import SentenceTransformer; SentenceTransformer(sys.argv[1])" "$m" || exit 1; done
COPY . .
CMD ["python", "-m", "app.reptech.worker"]
