FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY cli/ ./cli/
COPY static/ ./static/
COPY data/ ./data/

# SQLite database file lives next to the code; mount a volume at /app
# if you want reports to survive container restarts.
EXPOSE 8101

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8101"]
