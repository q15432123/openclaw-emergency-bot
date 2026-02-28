FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY emergency_bot.py .

CMD ["python3", "emergency_bot.py"]
