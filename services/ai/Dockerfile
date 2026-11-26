# 이닝메이트 AI 서비스 전용 이미지. 메인 앱 이미지와 완전히 분리된 빌드 컨텍스트.
# 실제 ML 의존성(torch 등)은 model-extras 를 통해서만 설치한다.
FROM python:3.11-slim

WORKDIR /srv/ai

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    INNINGMATE_AI_HOST=0.0.0.0 \
    INNINGMATE_AI_PORT=8780

COPY requirements.txt /srv/ai/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml /srv/ai/pyproject.toml
COPY src /srv/ai/src
# 모델 가중치/캐시/아티팩트는 이미지에 포함하지 않는다. volume 또는 외부 스토리지에서 주입.

RUN pip install --no-cache-dir -e .

EXPOSE 8780

# 로컬 전용 바인딩은 compose port 매핑(127.0.0.1:8780:8780)에서 보장한다.
CMD ["uvicorn", "inningmate_ai.api:app", "--host", "0.0.0.0", "--port", "8780"]
