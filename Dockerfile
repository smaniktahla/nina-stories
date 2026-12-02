FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ app/
COPY web/ web/
COPY config.example.yaml .

EXPOSE 8930

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8930"]
