# AI 모델/벡터DB 설계 Claude 독립 리뷰 (사용자 승인 전)

작성: Claude, 2026-11-26 Asia/Seoul. 저장소 `D:/moon_claude`.
(이전 세션에서 "Opus 4.7" 로 적힌 모델 버전 자체 서명은 외부로 독립 검증되지 않았으므로 제거함.)
본 문서는 **구현 전 리뷰용 플랜**이다. 사용자 피드백 전 모델 학습·벡터DB 생성·크롤링·커밋은 하지 않는다.
Google 로그인 수정 작업과 파일 충돌을 피하기 위해 본 문서(`docs/ai-model-claude-review.md`) 외의 파일은 수정하지 않는다.

## 0. 참조 범위 및 사실관계 확인

- 로컬 수집 현황: `services/ai/artifacts/kbo-records/2026-11-26/` (raw HTML + `*.parsed.json`).
  - `audit-manifest.json` 기준으로 bounded 1군 record 가용성 감사만 수행됨 (`scope: "bounded first-team record availability audit, not complete dataset"`), 전 리그 풀스캔 아님.
  - 기본 기록(Basic) 시즌 드롭다운은 1982–2026 중 **9999가 센티널로 혼입**되어 있으므로 1982–2026(45시즌)만 유효. 개인 Daily 는 2001–2026(26시즌).
  - 기본 시리즈 드롭다운 기본값 `7=KBO 한국시리즈` → **정규시즌이 필요한 경우 반드시 `0` 선택** (audit-manifest selectors 에도 `value:"7"` 로 명시됨).
  - 타자 62404 정규 Daily 응답 114 경기 = 프로필 `G=114` 와 일치, 3–9월 분포. 투수 56709 정규 Daily, 타자 62404 정규 경력 응답 저장됨 (Codex 정규화 진행 중).
  - 2026 팀 스케줄은 이미 `807 = 734 final + 73 cancel` 로 수집되어 있으나 **선수 데이터셋이 아님** (게임 단위). 선수 벡터/시계열은 별도 수집·정규화 필요.
- 권리/수집 범위: robots.txt 는 일반 `User-agent:* Disallow:/`, 기록 페이지의 재사용/상업적 라이선스가 **확립되지 않음**. 본 리뷰는 재현/학습권 확보를 전제하지 않는다. 로컬 원문은 유지, 공개는 집계·프로비넌스 문서만.
- Codex 가 KBO/유튜브/웹을 추가 수집·크롤링하는 것은 본 리뷰 범위가 아니며, Claude 도 본 세션에서 수집하지 않는다.

## 1. 제품 경계 재정의 (동의, 강조 보완)

사용자 요구 두 제품을 다음 모듈로 분리한다.

- **제품 A — "비슷한 선수 유형 + 미래 성적 예측"**
  - A-1 수치 유사도 엔진(Numeric Similar-Player): 선수-시즌 벡터, 근접이웃.
  - A-2 성적 예측(Temporal Forecaster): 다음 시즌 기회(PA/IP) 와 레이트/스킬을 **분리** 예측.
  - A-3 설명 RAG(옵션): A-1/A-2 결과에 대한 설명·사례 인용.
- **제품 B — "별명/일화 RAG"**
  - B-1 엔티티/별명 해석(Alias Resolver): KBO 공식 playerID 가 근간, 별명 다대다.
  - B-2 Evidence RAG: 출처 URL/타임코드/저작권/신뢰도까지 포함한 검색·근거 설명.
  - B-3 비교 모드: 같은 별명·유사 일화를 가진 선수 비교.

Codex 권고에 동의: **RAG 는 "검색 + 근거 기반 설명"** 이며 **수치 예측기가 아니다**. RAG 를 예측 모듈로 혼용하지 말 것.

## 2. 수치 유사도 엔진 설계 리뷰 (A-1)

### 2.1 동의

- 벡터는 선수-시즌의 **레이트/구성비에서 결정론적으로 파생**한다. 스탯 표의 범용 텍스트 임베딩은 금지.
- **타자/투수 분리**, 가능하면 포지션·선발/불펜·리그 시대 그룹 내 정규화.
- 소표본 보정: **Empirical Bayes shrinkage** (리그 평균·분산 기반). PA/BF 혹은 **innings-outs(IP*3)** 를 분모·가중치에 명시.
- 리그+시즌 단위 표준화(z-score) + **원자 counts 는 raw 보존** (해석/백테스트용).
- 시간 누수 방지: fit·scaler·그룹 통계는 **시즌별 chronological fold** 로만 계산. 미래 시즌 데이터를 fit 에 넣지 않는다.
- 소규모 데이터에서는 **정확 KNN(NumPy/sklearn) 우선**, ANN 인덱스는 성능·규모가 증명된 뒤 도입.

### 2.2 거리 함수 — 의도적으로 Codex 원안 교정

- **cosine = "스타일/프로필 방향"**, **표준화 가중 Euclidean (또는 Mahalanobis) = "수준(level)"** 을 분리해 두 신호를 생산.
- 중요 교정: **유닛 정규화 후 cosine 과 Euclidean 은 독립이 아니다.** `‖a−b‖² = 2 − 2·cos(a,b)` (단, `‖a‖=‖b‖=1`). 따라서 "두 거리를 앙상블" 은 정규화 전/후를 명확히 구분해야 하며, **정규화 전 가중 Euclidean + 정규화 후 cosine** 를 분리 산출해야 비로소 독립 신호 가정이 성립한다.
  - 참고: scikit-learn `cosine_similarity` (https://scikit-learn.org/stable/modules/generated/sklearn.metrics.pairwise.cosine_similarity.html).
- **역거리(inverse distance) 는 "거리 계열의 대안" 이 아니라 이웃 가중치 함수**다. 별도 거리로 카운트하지 말 것.
- **Mahalanobis** 는 상관 메트릭 중복을 완화하지만, 소표본에서는 **공분산 shrinkage (Ledoit–Wolf 등)** 가 필수. PCA 는 선택(해석용).
- **궤적 유사도/DTW** 는 다중 시즌 커리어 비교 단계에서 추가. MVP 범위 밖.
- 결론: MVP 는 **(a) 표준화 가중 Euclidean (level)**, **(b) L2 정규화 후 cosine (style)**, 결과를 **별도 랭킹**으로 노출하고 UI 에서 사용자가 블렌딩. 자동 블렌드는 백테스트 후 도입.

### 2.3 벡터 구성 초안 (리뷰용, 숫자는 미확정)

- 타자: `AVG, OBP, SLG, ISO, BB%, K%, BABIP, HR/PA, GB%/FB%, Spd(없으면 SB-CS/opp proxy), wRC+(가능 시)`; 분모 `PA`; raw `H/HR/BB/K/SB/CS/PA/AB`.
- 투수: `K/9, BB/9, HR/9, GB%, FIP, ERA−, LOB%, IP, BF, pitches/IP (가능 시)`; 분모 `BF` 또는 `IP*3`.
- 공통 메타: `season, league_year_z, age, role(selector/reliever/platoon), team_park_factor`. **park factor 미보유 시 null 로 두고 보정 생략**. 상상 보정 금지.

### 2.4 수용 기준 (A-1)

- 결정론적 파생: 같은 입력 CSV → 같은 벡터·같은 KNN 결과 (seed 고정 + 해시 검증).
- 리크 테스트: **같은 시즌의 타겟 통계가 feature 에 포함되지 않음** (unit test).
- 블라인드 유사 선수 평가: 사람이 작성한 선수유형 라벨 20–50개에 대해 **Top-5 Precision, Top-10 Recall** 측정. 기준선(단순 OPS 매칭) 대비 개선 요구.
- Stability: fold 셔플에도 근접 5인 중 ≥3인 중복.

## 3. 시계열 예측 설계 리뷰 (A-2)

### 3.1 동의

- **기회(PA/IP) 예측과 레이트(Rate) 예측을 분리**. 결합은 최종 projection 단계에서만.
- 1단계 베이스라인: **Empirical Bayes + Age/Recency 가중** (이 프로젝트의 소표본에 적합). 2단계: 코호트 분위수 예측(Analog). 3단계: 백테스트 후 tabular boosting(예: LightGBM) 도입. 각 단계 간 **MAE/RMSE·quantile coverage 로 개선 증명 전에는 넘어가지 않는다**.
- 분할: `TimeSeriesSplit`/Rolling-origin, season 경계로 **그룹** (https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html). **랜덤 행 분할 금지**.
- 사용자가 "레이트만" 입력한 경우 **유일 식별 불가**: 나이·포지션·PA 범위 없이는 예측이 수렴하지 않음. UI 에서 결측과 불확실성(예측구간)을 **반드시 표시**. 가짜 확신 금지.

### 3.2 교정/추가

- 평가: **노출-가중 MAE** (PA/BF 로 가중) 을 레이트 지표 기본으로. 단순 MAE 는 저PA 외곽치에 민감.
- 베이스라인 셋: (i) "이전 시즌 그대로", (ii) "리그 평균으로 shrink", (iii) "Marcel 류 가중 3년". 모든 상위 모델은 최소 이 셋을 이겨야 함.
- Calibration: 분위수 예측의 **coverage (예: 80% 구간이 실제 78–82%)**, calibration plot 를 리포트.
- 선수 신인/귀환/부상: **최소 노출 임계**(예: PA≥50 or IP≥20) 미만은 "예측 불가(설명)" 로 분류, 모델 강제 추정 금지.

### 3.3 수용 기준 (A-2)

- Rolling-origin 2시즌 홀드아웃에서 모든 상위 모델 ≥ 3개 베이스라인 모두를 노출-가중 MAE 기준 통계적으로 (예: 블록 부트스트랩 95% CI) 상회.
- 예측구간 coverage 가 명목 대비 ±5%p 이내.
- UI 응답에 `prediction, interval_low, interval_high, min_exposure_met, inputs_missing[]` 를 **항상** 포함.

## 4. 별명/일화 RAG 리뷰 (B)

### 4.1 동의

- **playerID 기반 엔티티 해석**. 별명은 M:N, **같은 별명이 같은 사람을 뜻하지 않는다** (예: "코끼리", "천재타자").
- 저장 스키마: `nickname_original, variants[], event_type (origin|catchphrase|incident|skill|appearance), claim, source_pub_date, earliest_attestation_date, actual_event_date, source_url, timecode, short_evidence_quote, rights (official|press|ugc|user_submitted), confidence, contradictions[]`.
- **LLM 생성 사실을 소스로 재주입 금지** (오염 방지). LLM 산출물은 `label=generated_suggestion` 로 분리 저장.
- 같은 **문구(동일 wording)** 와 같은 **유래(event)** 는 서로 다른 검색 경로. 하나의 쿼리에 묶지 말고 별도 인덱스/필터 필드로.
- YouTube 자막 다운로드 API 는 **업로더 권한 필수** (https://developers.google.com/youtube/v3/docs/captions/download). 무제한 스크래핑은 금지. 우선순위: **라이선스 보유 자막 + 메타데이터/기사 인용**. 사용자 제공 전사(transcript) 는 별도 승인 필드로 저장.

### 4.2 교정/추가

- **중복 사건 집계(dedup)**: 같은 event 가 여러 기사로 인용될 수 있음. `event_id` 로 묶고 결과에서 소스 다양성 랭킹(동일 매체 과대표 방지).
- **반증(contradictions)** 과 **철회/정정** 처리 절차 명문화: 최신 정정 기사가 있으면 원본 confidence 하향.
- **민감/사생활**: 선수 가족·건강·사생활 일화는 공식 발표/본인 발언 이외는 저장 금지 기본값.

### 4.3 수용 기준 (B)

- 엔티티 해석: 수작업 평가셋 100 질의에 대해 **playerID precision ≥ 0.95, recall ≥ 0.85**.
- 검색: Recall@10 / MRR + **citation-supported accuracy** (답변 문장 당 인용 매칭률).
- **"답을 모를 때 모른다"** 거부율: 함정 질의 20개에 대해 ≥ 90% 정답 거부.
- 상충 사실 응답: contradictions 있는 질의는 "상이한 주장이 존재" 라고 명시.

## 5. 저장소·벡터DB 선택 리뷰

### 5.1 후보 비교 (요구 사항 충족 여부 중심)

| 후보 | 장점 | 단점 | MVP 적합도 |
|---|---|---|---|
| **PostgreSQL (정규화된 canonical/evidence) + Qdrant (named vector collections: numeric_style, numeric_level, narrative_ko)** | 벡터 종류별 다른 차원·모델 버전 공존, 하이브리드 검색(스파스+덴스+필터+RRF) 공식 지원 | 운영 요소 2개, 리소스 ↑ | 중 (B 가 커지면 유리) |
| **PostgreSQL + pgvector** | 운영 1개, 트랜잭션 일관성, 소규모엔 충분 | 하이브리드/필터·RRF 는 애플리케이션 레이어에서 조립, 다중 네임드 벡터는 테이블 분리로 모사 | **MVP 최적** |
| **NumPy/FAISS + 파일 스토어 (프로토타입)** | 가장 단순·빠른 반복, 결정론 | 서빙/권한/백업 수동, 동시성 약함 | 초기 PoC 만 |

- 참고: Qdrant hybrid (https://qdrant.tech/documentation/search/hybrid-queries/), filtering (https://qdrant.tech/documentation/concepts/filtering/), pgvector (https://github.com/pgvector/pgvector).
- **권고(리뷰용 제안, 사용자 선택 대상)**: 1단계 **NumPy/FAISS 로컬 프로토타입 → 2단계 PostgreSQL+pgvector → 3단계 (B 가 커진 뒤) Qdrant 추가 도입**. 유료 클라우드/모델 API 없음.
- **중요 원칙**:
  - 벡터DB 는 **권위 있는 진실 저장소가 아니다**. 원자 사실·출처·버전은 **관계형(canonical)** 에 보관, 벡터는 파생·재생성 가능.
  - **과거 예측 결과를 벡터DB 에 저장하지 않는다** (혼동/오염). 예측 아카이브는 별도 `forecast_runs` 테이블.
  - 수치/서사 벡터는 **차원·모델·버전이 다르다** → named collection 또는 별도 테이블. 동일 테이블 혼재 금지.

### 5.2 임베딩 모델 선정 — **아직 미확정**

- Codex 권고 동의: **한국어 코퍼스에서 벤치마크 전 특정 모델/차원에 커밋하지 않는다**. 상용 유료 API 호출/대형 가중치 다운로드는 사용자 승인 전 금지.
- 후보군(검토 대상, 확정 아님): multilingual-e5-base, BGE-M3, ko-sroberta 계열. **최종 선택은 소규모 한국어 평가셋(별명·일화) 에서의 Recall@k 기준**.
- 모든 임베딩 산출물은 `(model_name, model_version, dim, normalizer, text_preproc_hash)` 튜플 기록. **버전 교체 시 전량 재임베딩 파이프라인** 과 소스 **SHA256 체크섬** 필수.

### 5.3 하이브리드 검색 파이프라인 (B 전용)

1. 정확 매칭: 별명 원문 / 변형 alias 사전.
2. 스파스: BM25/ko-mecab tokenizer.
3. 덴스: 선정된 임베딩.
4. 메타데이터 필터: `player_id, event_type, rights, date_range`.
5. **RRF (Reciprocal Rank Fusion)** 로 결합, 이후 event_id 로 **중복/소스 그룹화**.
6. 상위 k 에 대해 인용 검증(원문 스니펫 span 매칭) 후 답변.

### 5.4 수용 기준 (저장/검색)

- 재생성 테스트: 원자 데이터로부터 벡터·인덱스를 **스크립트 한 번으로 재구축** 가능, 해시 동일.
- 롤백: 임베딩 모델 버전 N→N-1 로 24시간 내 롤백 가능 (서빙 설정 스위치).
- 백업: canonical DB 는 매일 로컬 백업, 벡터 인덱스는 재생성 스크립트+소스 해시로 복구.

## 6. 두 제품 간 데이터/모듈 매핑

```
raw records (KBO HTML/parsed.json)
  └─ normalizer (결정론, season/league 단위)
      ├─ canonical.player_season  → numeric vectors (style/level) → KNN  [A-1]
      ├─ canonical.player_season  → forecaster (EB → cohort → GBM)       [A-2]
      └─ canonical.player_master  → alias/event store → RAG index        [B]
```

**공유 원칙**: `player_id` 가 유일 열쇠. 별명/언론 표기 매칭은 B-1 에서만 수행, A 모듈은 결과를 **playerID 로만** 소비.

## 7. 명시적 반대/보류 사항

- **반대**: "유닛 정규화 후 cosine 과 Euclidean 을 독립 신호로 평균" 하는 제안 — 수학적으로 동치 관계이므로 이득 없음. 반드시 **정규화 전/후를 구분**.
- **반대**: 역거리를 "거리의 대안" 으로 열거 — 이웃 **가중치**지 거리 아님.
- **보류**: 벤치마크 전 특정 임베딩 모델/차원 확정, Mahalanobis 의 full covariance (shrinkage 없이) 사용, DTW/시계열 커리어 매칭 (MVP 밖).
- **보류**: Qdrant 를 1단계 도입 — pgvector 로 충분함을 먼저 증명.
- **반대**: YouTube 전사를 권한 없이 대량 스크래핑. API ToS 위반 소지.
- **반대**: LLM 가설을 "출처" 로 재사용. 반드시 `generated_suggestion` 라벨 분리.

## 8. 평가 리소스 추정 (가정 명시)

- 수치 유사: 사람 라벨 20–50 선수유형, 사람 2시간 × 1회.
- 예측: 2시즌 롤링 홀드아웃 + 3개 베이스라인. 소규모(N≤수천 선수-시즌) 라 노트북 수준 계산.
- RAG: 별명 100 항목 + 일화 100 사례 (수작업). 평가셋 초기 설계 Codex-Claude 합동 1 스프린트 가정.
- 상기 수치는 **MVP 추정**이며, 실제 노동/시간 예산은 사용자 확정 후 재계산.

## 9. 사용자 결정 요청 (리뷰 포인트)

1. 저장소 1단계: **NumPy/FAISS → pgvector** 경로로 승인하는가? Qdrant 는 B 가 커질 때 재검토.
2. 거리 산출: **cosine(스타일) + 가중 Euclidean(수준) 2채널 노출** 안으로 진행하는가? 자동 블렌딩 금지.
3. 예측: **노출/레이트 분리 + EB 베이스라인 선행** 승인?
4. RAG 수집 범위: **공식·언론·사용자 제공 전사** 만 허용, 유튜브 비권한 스크래핑 금지 승인?
5. 평가 셋 사람 작업량(별명 100 + 일화 100 + 선수유형 50) 승인?

사용자 피드백 수령 후 Codex 와 합의하여 세부 작업분할·수집 범위·파이프라인 PR 을 열 예정이다. **지금은 모델 학습, 벡터DB 생성, KBO/YouTube 추가 수집을 수행하지 않는다.**

---

REVIEW_READY_FOR_CODEX. Changed files: `docs/ai-model-claude-review.md` (신규, 본 문서만). 주요 이의/결정: §2.2 거리 정규화 수학 교정과 역거리 분류 수정, §5 저장소 단계적 경로(FAISS→pgvector→Qdrant), §3 노출/레이트 분리 + 노출-가중 MAE, §4 LLM 결과의 소스 오염 금지 및 유튜브 자막 권한 요건, §7 명시 반대/보류 목록.

## 10. 리서치 확장 — 2026-11-26 갱신

본 리뷰의 수치 모델·RAG·임베딩 선택·저장 산출물 설계에 대해, 공개 출처로 검증 가능한 유사 시스템 비교와 KBO에서 실제로 획득 가능한 추가 데이터 요구를 **별도 문서**로 확장했다.

- 참조: [`docs/ai-model-related-research.md`](./ai-model-related-research.md)
- 신규 반영 요점
  - PECOTA·ZiPS·Steamer/DepthCharts/ATC·THE BAT X·Bayesian MARCEL(PyMC Labs 공개 구현) 의 **공개 메커니즘**과 **우리가 KBO에서 획득 가능한/불가능한 데이터**를 매트릭스로 분리 (연구 §2).
  - "KBO 공개 트래킹(발사각·구속·스핀) 접근 경로는 검토된 출처에서 확인되지 않음" 을 **보수적으로** 명기. 존재 부정 아님, 라이선스 확인 전 로드맵 제외 (연구 §2.6).
  - GraphRAG / Contextual Retrieval / bge-m3·e5-large·ko-sroberta 를 **아키텍처·임베딩 모델·수치 모델** 세 레이어로 분리 평가. 한 번에 한 변수만 교체 (연구 §3, §4).
  - YouTube Data API `captions.download` 는 업로더 권한·200 unit 과금 — 일반 Google 로그인 clientID 는 **ingestion 자격이 아님**. 공식·언론·사용자 제공만 허용 (연구 §3.4).
  - 공개 출처 검토 범위 내에서 **확인된 공개 KBO 별명/일화 모델은 없다**(= "존재하지 않는다"가 아님) (연구 §3.5).
  - 선수별 지속 산출물 `player_insights` 를 **이뮤터블 이력 + current 포인터 + 체크섬 + eligibility 게이트** 로 설계. 요청마다 재생성 금지, 생성 실패 시 기존 유효 카드 유지, LLM 산출의 **사실 소스 재주입 금지** (연구 §5).
  - 단계적 ablation 과 **시즌 단위 TimeSeriesSplit / Rolling-origin**, 노출-가중 MAE·quantile coverage·블록 부트스트랩 CI, Top-K 안정성(jaccard) 기준을 공식 통과 룰로 제안 (연구 §6).
  - Codex 권고에 대한 명시적 이견(단계적 저장소, 임베딩 선정 선 벤치, GraphRAG MVP 밖, 트래킹 로드맵 제외)을 표로 정리 (연구 §7).
- 로컬 샘플 사실관계 재확인: 올바른 투수 Daily 파일명은 `pitcher-daily-player-56709-2026-regular-post.parsed.json` (정규 17경기 = 프로필 G=17). 이전 `pitcher-daily-56709*` 응답 중 팀 순위 테이블이 혼입된 것은 **선수 레코드로 카운트하지 않음**. 타자 62404 정규 Daily 114경기 = 프로필 G=114, 커리어 2015–2026 = 12시즌. **두 명은 파이프라인 샘플이지 리그 학습 데이터가 아님**.
- 본 세션에서도 외부 수집·모델 학습·벡터DB 생성·구매·가중치 다운로드는 수행하지 않았다.
