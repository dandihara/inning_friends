# 모델 코드 경계

- `player_performance/`: 기록 기반 유사 선수 검색과 성적 예측. 수치 예측은 별도 검증 대상으로 다룬다.
- `nickname_rag/`: 별명·에피소드 근거 검색 및 재미용 콘텐츠 생성. 실제 출처와 생성 해석을 구분한다.
- 기존 `base.py`, `registry.py`, `unconfigured.py`는 서비스 공통 모델 계약을 유지한다.

현재 새 폴더는 경계만 마련한 상태다. 모델·벡터 DB 구축은 사용자의 계획 검토 후 진행한다.
학습 데이터, 모델 가중치와 생성 결과는 이 소스 폴더에 넣지 않는다.
프로젝트 내 `services/ai/artifacts/`, `services/ai/modelcache/` 등 Git에서 제외된 경로를 사용한다.
메인 앱은 이 폴더를 직접 import하지 않고 AI 서비스 HTTP API를 호출한다.
