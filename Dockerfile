FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY doc_chunker ./doc_chunker
EXPOSE 8000
CMD ["uvicorn", "doc_chunker.main:app", "--host", "0.0.0.0", "--port", "8000"]
