FROM python:3.11-slim

# Системные зависимости для OpenCV и MediaPipe
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Зависимости без macOS-специфичных пакетов
COPY requirements.txt .
RUN pip install --no-cache-dir \
    mediapipe==0.10.14 \
    opencv-python-headless==4.10.0.84 \
    numpy==1.26.4 \
    pytest==8.2.0 \
    pytest-cov==5.0.0

# Исходный код
COPY . .

CMD ["pytest", "tests/", "-v", "--tb=short"]
