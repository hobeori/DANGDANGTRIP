# 1단계: 패키지를 미리 빌드해요. 컴파일러는 여기에만 있고 최종 이미지에는 남지 않아요
FROM python:3.13-slim AS builder
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt

# 2단계: 실제로 실행하는 가벼운 이미지
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8080
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir /wheels/* && rm -rf /wheels
COPY . .
# 관리자 화면의 CSS를 이미지 안에 모아 둬요 (DB와 비밀 값 없이 실행돼요)
RUN python manage.py collectstatic --noinput
RUN useradd --create-home app
USER app
# Cloud Run이 정해 주는 $PORT로 받아요.
# 프로세스를 1개로 둬야 메모리에 저장하는 요청 횟수 제한이 정확해요
CMD exec gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 60 --access-logfile -
