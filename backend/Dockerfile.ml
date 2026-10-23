# Worker ML RepTech: stesso codice del backend + torch CPU e BERTopic.
FROM python:3.11-slim
WORKDIR /app
# hdbscan non ha wheel per arm64 (Apple Silicon): serve il compilatore C/C++ per costruirlo
RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements-ml.txt
COPY . .
CMD ["python", "-m", "app.reptech.worker"]
