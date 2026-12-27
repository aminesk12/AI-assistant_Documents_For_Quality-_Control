FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY assistant assistant
COPY quality quality
RUN useradd --create-home app
USER app
ENV PYTHONUNBUFFERED=1
CMD ["uvicorn", "assistant.api:app", "--host", "0.0.0.0", "--port", "8000"]
