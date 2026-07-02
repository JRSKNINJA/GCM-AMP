FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV STATE_FILE=/shared/state.json \
    DB_FILE=/shared/dashboard.db \
    PORT=8000

EXPOSE 8000

CMD ["python", "-u", "app.py"]
