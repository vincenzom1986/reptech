# Worker ML RepTech: stesso codice del backend + torch CPU e BERTopic.
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt requirements-ml.txt ./
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements-ml.txt
COPY . .
CMD ["python", "-m", "app.reptech.worker"]
