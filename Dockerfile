# 최소 API 이미지. 로컬 Docker 엔진이 꺼져있어 이번 마일스톤에서는 빌드/기동하지 않음.
FROM python:3.14-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY web ./web
ENV DEMO_MODE=false
EXPOSE 8765
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8765"]
