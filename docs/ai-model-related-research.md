# 유사 시스템 비교 연구 및 추가 데이터 요구사항 (리뷰용)

작성: Claude, 2026-11-26 Asia/Seoul. 저장소 `D:/moon_claude`.
본 문서는 **구현 전 리서치 자료**다. 사용자 피드백 전 모델 학습·벡터DB 생성·외부 데이터 수집·커밋은 하지 않는다.
Google 로그인/README/소스 코드/`index.html`/공유 체크포인트는 수정하지 않는다.

## 0. 범위와 사실관계 선언

### 0.1 본 리서치가 하는 일

1. **수치 모델(model1, 비슷한 선수/성적 예측)** 과 **서사 RAG(model2, 별명/일화)** 에 대해, 공개 출처가 확인된 기존 시스템을 비교·대조한다.
2. 각 시스템에서 **공개적으로 검증된 메커니즘**과 **우리가 KBO 환경에서 실제로 획득 가능한 추가 데이터**를 구분한다.
3. 로컬에 영구 저장되고 선수별로 갱신되는 `player_insights` 산출물 설계를 제안한다.
4. 단계적 ablation 실험과 시간 분할(temporal split) 평가를 제안한다.

### 0.2 본 리서치가 하지 않는 일 / 하지 못하는 일

- 특정 시스템(PECOTA, ZiPS, THE BAT X, Steamer)의 **비공개 가중치·구현을 재현**한다고 주장하지 않는다. 공개된 원리만 비교한다.
- **KBO 공식 라이선스/상업적 재사용 권한은 확립되지 않았다.** 본 문서의 데이터 수집 제안은 전부 "권한 확보를 전제한" 조건부 안이다.
- 두 명(타자 62404, 투수 56709)의 로컬 샘플은 **파이프라인 타당성 점검용**이지 리그 모델 학습·평가에 필요한 데이터량이 **전혀 아니다**. 본 문서는 "현재 샘플로 모델을 학습 가능하다"고 주장하지 않는다.
- 로컬 샘플의 투수 파일명 정정: 이전 세션에서 `pitcher-daily-56709*` 로 저장된 응답 일부는 **팀 순위 테이블**이 혼입되어 있어 선수 레코드로 간주하지 않는다. 올바른 선수 Daily 는 `pitcher-daily-player-56709-2026-regular-post.parsed.json` 로, 정규 **17 경기**가 선수 프로필 `G=17` 과 일치한다. 타자 `hitter-daily-62404-2026-regular-post.parsed.json` 는 정규 **114 경기**가 `G=114` 와 일치하며, 커리어 응답은 2015–2026 **12 시즌**이다. 두 선수는 **샘플**이지 리그 데이터가 아니다.
- **비공개·유료·사용자 미승인 데이터는 포함하지 않는다.** StatCast/Hawk-Eye/TrackMan 수준 트래킹 데이터는 KBO 에 대해 **공개 접근 경로가 확인되지 않음**(아래 §2.6). MLB 사례와 혼동하지 않는다.

## 1. 제품 재확인 (요약)

- **model1 — 정량 정확성 중심**: 선수-시즌 수치 벡터를 이용한 비슷한 선수 Top-K + 다음 시즌/다음 기간 성적 예측. 리크 방지, 노출-가중 평가, 예측구간 필수.
- **model2 — 사실 근거가 있는 재미 콘텐츠**: 별명·일화의 사실(출처·날짜·연관 playerID) 은 결정론적 메타데이터로 다루고, 재미있는 어조의 **생성 문장은 "playful_text"** 로 명시 라벨링. 생성물은 **사실 소스로 재주입 금지**.
- 두 모델 모두 결과는 **선수별로 지속 저장**되고 **스냅샷·이벤트 트리거로 갱신**된다 (요청마다 재생성 아님). 자세한 스키마는 §5.

## 2. 수치 모델(model1) 비교 매트릭스

각 항목의 "공개 메커니즘" 은 운영사·제작자가 공개한 범위만을 기재한다. **현행 비공개 구현 세부는 알 수 없음**을 그대로 표기한다.

### 2.1 PECOTA (Baseball Prospectus)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | **같은 연령대**의 과거 선수 코호트에서 **comparables** 를 뽑고, 그 코호트의 후속 궤적으로 예측·percentile 구간을 산출. 리그·파크·선발/불펜 보정과 playing-time depth charts 를 함께 공개. ([개요](https://www.baseballprospectus.com/pecota-projections/), [Comparables 역사](https://www.baseballprospectus.com/news/article/4980/you-could-look-it-up-tales-from-pecota/), [Prospects 서문](https://www.baseballprospectus.com/news/article/5836/lies-damned-lies-pecota-takes-on-prospects-introduction/), [Depth-chart 업데이트](https://www.baseballprospectus.com/news/article/97926/bp-announcements-an-exciting-update-to-our-leaderboards/)) |
| 검증된 추가 데이터 | 다년 리그 평균·파크 팩터, 선발/불펜 분리, 연령대 코호트 궤적, 수비 포지션별 playing-time. |
| KBO 제품 적용 | **A-2 예측기의 코호트(Analog) 단계**로 차용. **"같은 연령 ± 2세, 같은 포지션/역할, 비슷한 노출(PA/BF) 구간"** 의 과거 KBO 선수 궤적에서 분위수 밴드를 뽑아 **model1 예측구간의 베이스라인**으로 사용. |
| 비공개/우리가 못 하는 부분 | 현행 PECOTA 가중치·feature 셋·보정 상수는 비공개. **재현 주장을 하지 않는다**. KBO 에는 공개된 파크 팩터 집계가 **확인된 공식 수치로 존재하지 않음** → 자체 산출 또는 null 처리 필요. |

### 2.2 ZiPS (Dan Szymborski / FanGraphs)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | 제작자 공개 설명: 4년 이상(일반) 가중치, 코호트 기반 연령 보정, 투수 유형별 처리, 부상·수비 조정. ([2026 ZiPS 안내](https://blogs.fangraphs.com/the-2026-zips-projections-are-almost-here/), [FanGraphs Projection 원칙](https://library.fangraphs.com/principles/projections/)) |
| 검증된 추가 데이터 | 다년 연속 시즌(결측 포함), 연령·포지션, 수비 정보, 투수 역할. |
| KBO 제품 적용 | **A-2 베이스라인의 "다년 가중 + 연령 보정"** 축으로 차용. "가장 최근 시즌의 과적합" 을 막는 비율 가중치의 **정확한 수치는 교차검증으로 자체 결정**. |
| 비공개/우리가 못 하는 부분 | 공개된 feature 가중치 수치표는 존재하지 않음. "ZiPS 스타일" 이라고 쓸 수 있을 뿐, **"ZiPS 와 동일" 주장은 하지 않는다**. |

### 2.3 Steamer / DepthCharts / ATC (FanGraphs 블렌드)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | Steamer 는 파크/파크 중립 분리, 수비 가정, playing-time 조정을 공개 ([Steamer 용어집](https://www.steamerprojections.com/index.php/about/glossary)). FanGraphs **DepthCharts 는 Steamer/ZiPS 50:50 블렌드 + RosterResource 출전시간**, **ATC 는 과거 정확도 기반 가중 앙상블** ([2026 projections 통합 안내](https://blogs.fangraphs.com/all-the-2026-projections-are-in/)). |
| 검증된 추가 데이터 | 공식·스포츠북 라인업/부상 상태(RosterResource 역할), 과거 예측 정확도(앙상블 가중치용). |
| KBO 제품 적용 | **A-3 "앙상블" 레이어**로 차용. (i) 레이트 예측기 N개, (ii) 노출 예측기 N개를 각각 돌리고, (iii) 과거 홀드아웃 정확도에 비례한 **ATC-류 가중 평균**을 산출. 블렌딩 가중치는 **자동이 아니라 검증 결과로 선택**. |
| 비공개/우리가 못 하는 부분 | 각 구성 모델의 실시간 가중치·구간별 성능 세부. 우리는 **자체 백테스트 결과를 공개 가능한 형태**로 저장해야 한다. |

### 2.4 THE BAT / THE BAT X (Derek Carty)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | 타자: **150+ 개의 batted-ball 후보 변수**(발사각·타구속도·spray angle 서브셋 등) 중 유의한 것을 선정 ([THE BAT X 소개](https://fantasy.fangraphs.com/introducing-the-bat-x/)). 투수: **velocity/movement/spin 기반 "stuff" 모델과 표면 스탯 모델의 블렌드** ([투수용/batcast stuff](https://blogs.fangraphs.com/introducing-the-bat-x-for-pitchers-and-the-batcast-stuff-model/)). |
| 검증된 추가 데이터 | Statcast 수준 batted-ball 과 pitch tracking. MLB 환경에서 공개 접근 가능. |
| KBO 제품 적용 | **옵션**. KBO 에 대한 트래킹 데이터 공개 접근 경로가 확립되지 않은 한, **"THE BAT X 류" 는 차용하지 않는다**. §2.6 참조. |
| 비공개/우리가 못 하는 부분 | KBO 트래킹 데이터의 라이선스 소유자가 분명하지 않음. **공식 파트너십·유료 계약 없이는 획득 불가**로 가정. |

### 2.5 Bayesian MARCEL (PyMC Labs 공개 구현)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | 3년 최근성 가중치 + 리그 평균으로의 shrinkage + 연령 보정, 불확실성은 posterior 로 표현. ([Bayesian MARCEL](https://www.pymc-labs.com/blog-posts/bayesian-marcel)) |
| 검증된 추가 데이터 | 선수-시즌 rate + exposure(PA/BF). 외부 컨텍스트 거의 불필요. |
| KBO 제품 적용 | **A-2 베이스라인의 최우선 후보.** 데이터량이 작은 KBO에서 **가장 먼저 구동해야 하는 베이스라인**. MARCEL(+Bayesian) → ZiPS 류(다년 가중) → 코호트 분위수(PECOTA 류) → 앙상블(ATC 류) 순으로 단계 상승. |
| 비공개/우리가 못 하는 부분 | 공개된 구현 자체는 투명하지만, **KBO 데이터에서 검증되지 않음**. 노출-가중 MAE·quantile coverage 로 **자체 검증 선행 필수**. |

### 2.6 트래킹 데이터(Statcast/Hawk-Eye/TrackMan) 가용성

- MLB 는 Statcast 가 공개 API 로 제공되지만, **KBO 는 공식 공개 API 가 확인되지 않음**. 2024년 전후 Hawk-Eye/TrackMan 도입 보도가 있어도, **외부가 접근할 수 있는 상업 라이선스 경로는 본 문서 작성 시점 기준으로 확인되지 않았다**. 따라서:
  - 본 문서는 "확인된 KBO 공개 트래킹 소스는 없음" 으로 표기한다. 이는 **"존재하지 않는다"가 아니라 "확인된 경로가 없다"** 이다 (추가 조사 또는 KBO 측 승인 필요).
  - THE BAT X 류의 batted-ball/스터프 모델은 **별도 데이터 소스 확보가 선행되지 않는 한 로드맵에 올리지 않는다**.

### 2.7 KBO 환경에서 실제로 획득 가능한 입력 (model1 우선순위)

입력은 "획득 가능성 × 모델 기여도" 순으로 분류한다. **모든 항목은 공식 KBO 기록 페이지 또는 사용자 승인 소스로 한정**하고, 상업 라이선스가 확인될 때까지는 로컬 저장·공개 비공개 원칙을 유지한다.

| 우선순위 | 입력 | 획득 경로 | 왜 필요한가 |
|---|---|---|---|
| **P0** | 선수-시즌 counts/rates (타자·투수 분리) | KBO 공식 Basic/Daily 페이지(파싱 완료 사례 있음) | model1 의 최소 입력. 유사 선수·레이트 예측 전부 의존. |
| **P0** | 노출 (PA, BF, IP\*3) | 같은 Basic/Daily | 레이트 예측과 노출 예측의 **분리** 필수. |
| **P0** | 시즌·리그 연도 | 자동 | 리그·시즌 단위 z-score 보정. |
| **P0** | 생년월일·연령 | 공식 프로필 페이지 | 연령 코호트·PECOTA 류 Analog, MARCEL 연령 보정. |
| **P0** | 포지션·투타 핸드니스 | 공식 프로필 | 포지션별 리그 평균 shrink, 좌/우 스플릿. |
| **P1** | 선발/불펜 역할 (투수) | Daily 집계(GS/App) | 선발·불펜 리그 평균/분산이 다르므로 그룹 분리 필수. |
| **P1** | 팀·홈구장 | 공식 소속 | 파크 팩터 자체 산출 전까지는 **그룹 공변량**으로만 사용. |
| **P1** | 다년 커리어(최근 3년 가중) | 공식 커리어 테이블 | ZiPS·MARCEL 가중치 기반. |
| **P2** | 부상·엔트리 등록 이력 | KBO 등록 이력 공개 범위 (확인 필요) | 노출 예측·anomaly 제거. 라이선스 확인 전 자동 수집 금지. |
| **P2** | 포지션 수비 지표 (수비율·UZR 유사) | 공식 수비 페이지 | 포지션 수비 보정. UZR 류는 KBO 공개 산출 미확인. |
| **P3** | 파크 팩터(자체 산출) | 공식 홈/원정 점수 집계로부터 **자체 계산** | PECOTA/Steamer 식 파크 중립화. 자체 산출 전까지는 null. |
| **P3** | 상대 팀/상대 투수·상대 타자 | Daily 로그 | 상대 강도 조정. 샘플 안정화 어려우므로 ablation 로 검증. |
| **Out of scope** | 트래킹(발사각·구속·스핀) | KBO 공개 경로 미확인 | §2.6. 별도 라이선스 확보 전 로드맵에 올리지 않는다. |

## 3. 서사 RAG(model2) 비교 매트릭스

### 3.1 GraphRAG (Microsoft Research)

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | 엔티티·관계 추출 → **커뮤니티 요약** → 로컬·글로벌 쿼리. ([GraphRAG](https://www.microsoft.com/en-us/research/project/graphrag/), [원 논문](https://www.microsoft.com/en-us/research/publication/from-local-to-global-a-graph-rag-approach-to-query-focused-summarization/)) |
| 검증된 추가 데이터 | 엔티티·관계·주제 클러스터. LLM 인덱싱 비용 발생. |
| KBO 제품 적용 | **별명·일화 코퍼스가 작을 때는 과잉**. 우리는 **SQL 관계 그래프(player ↔ nickname ↔ event ↔ source)** + 하이브리드 검색으로 시작하고, 코퍼스가 커지고 "구단/세대 단위 테마 요약"이 필요해졌을 때 GraphRAG 평가. |
| 비공개/우리가 못 하는 부분 | 운영 비용과 LLM 호출량 최적화 세부는 각 조직이 자체 튜닝. **MVP 비용 효율 기준 미달** 가능성이 커 즉시 도입하지 않음. |

### 3.2 Anthropic Contextual Retrieval

| 항목 | 내용 |
|---|---|
| 공개 메커니즘 | 각 청크에 **청크 특화 컨텍스트 헤더**를 LLM 으로 생성·prepend 하고, 덴스+BM25 하이브리드 + 리랭킹 시 검색 정확도가 향상된다는 벤더 평가. ([Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval)) |
| 검증된 추가 데이터 | 청크 원문 + 신뢰된 메타데이터. |
| KBO 제품 적용 | **컨텍스트 헤더를 결정론적 메타데이터**(playerID, 공식명, 소속, 이벤트 날짜, 매체, URL, 저작권 라벨) 로 **LLM 없이** 생성해 prepend. LLM 이 결측 사실을 **지어내지 못하도록** 템플릿·검증을 강제한다. 하이브리드 + 리랭킹 도입 효과는 **자체 평가셋으로 재측정 필수** — 벤더 보고 수치는 KBO 보장 아님. |
| 비공개/우리가 못 하는 부분 | 벤더 평가 자체가 공개 벤치마크 데이터가 아니라 Anthropic 내부 실험. 그대로 수치를 들고 "KBO 에서 X% 개선" 이라 주장할 수 없다. |

### 3.3 임베딩 모델(한국어 혼합) 후보

| 모델 | 공개 정보 | 적합도 가설 |
|---|---|---|
| [`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3) | 다국어, 덴스/스파스/ColBERT-류 동시 지원, 덴스 1024차원, 8192 토큰. | 별명·일화 혼합 질의(짧은 별명 ↔ 긴 기사)에 유리할 가능성. |
| [`intfloat/multilingual-e5-large`](https://huggingface.co/intfloat/multilingual-e5-large) | 다국어 1024차원, `query:` / `passage:` 접두어 사용. | 표준적이고 안정적. baseline 으로 적합. |
| 한국어 특화(예: ko-sroberta 계열) | 한국어 뉴스·NLI 로 파인튜닝. | 짧은 한국어 별명·기사 리드의 어휘 매칭 강점 가능. |

- **결정은 "다운로드 → 벤치 → 선택"** 순이며, **본 문서 단계에서는 가중치 다운로드·커밋을 하지 않는다**. 사용자 승인 후 로컬 소형 평가셋(별명 100 + 일화 100) 으로 Recall@k·MRR 비교.
- 선택 후에도 `(model_name, model_version, dim, normalizer, text_preproc_hash)` 를 저장하고, **모델 교체 시 전량 재임베딩** 파이프라인과 **소스 SHA256** 체크섬을 유지.

### 3.4 YouTube/영상 전사

- YouTube Data API `captions.download` 는 **영상 편집 권한**이 있는 경우에 한해 다운로드 가능하며, **요청 비용 200 units**. ([captions.download](https://developers.google.com/youtube/data/reference/rest/v3/captions/download))
- 임의 공개 영상의 자막을 Data API 로 자동 수집하는 것은 **ToS 밖**이다. 우리 제품의 일반 사용자 Google 로그인 clientID 는 **YouTube Data API ingestion 용 자격이 아니다**.
- 허용되는 입력: (i) **라이선스가 명확한 공식 공개 자막**, (ii) **사용자 본인이 업로드/직접 제공**한 전사, (iii) 매체 기사 등 **출처·인용 가능한 짧은 발췌**.
- 저장 스키마는 `rights` 필드로 `official | press | ugc | user_submitted` 로 라벨링하며, **대량 복사 금지, 최소 인용 원칙**.

### 3.5 결론: "이미 있는 KBO 별명 모델" 유무

본 리서치의 공개 출처 검토 범위 내에서는 **확인된 공개 KBO 별명/일화 전용 모델이 없다**. 이는 "존재하지 않는다"가 아니라 **"검토된 출처에서 확인되지 않았다"** 는 뜻이며, 커뮤니티 위키·언론 특집·구단 콘텐츠는 **데이터 소스**로 참조할 수 있어도 **모델 재사용 대상은 아니다**.

## 4. 수치 모델 vs 검색 아키텍처 vs 임베딩 모델 — 혼동 금지

세 레이어는 **독립적으로 평가·교체**해야 한다.

| 레이어 | 교체 단위 | 평가 지표 | 혼동하면 생기는 문제 |
|---|---|---|---|
| **수치 모델(A-1/A-2)** | EB/MARCEL/코호트/GBM | 노출-가중 MAE, quantile coverage, Top-K 안정성 | 이걸 "RAG 성능" 으로 섞으면 RAG 지표가 통계 예측 오차를 책임지는 역할 혼동. |
| **검색 아키텍처(B)** | BM25 / 덴스 / 하이브리드 / 리랭킹 / GraphRAG | Recall@k, MRR, citation-supported accuracy | 숫자가 좋아 보여도 임베딩 모델 교체로 지표 요동. 반드시 임베딩 고정하고 아키텍처만 교체. |
| **임베딩 모델** | bge-m3 / e5-large / ko-sroberta | 동일 평가셋 Recall@k·MRR | 거꾸로 아키텍처 고정하고 임베딩만 교체. 두 레이어를 동시에 바꾸면 **원인 식별 불가**. |

모든 교체는 **단일 변수 한 번에 하나** 원칙(§6 ablation 설계).

## 5. 선수별 지속 산출물 설계 (`player_insights`)

### 5.1 키/버전

```
player_insights(
  player_id         INTEGER,        -- KBO 공식 ID (예: 62404, 56709)
  as_of             TEXT,           -- 데이터 스냅샷 시각 (ISO8601, UTC)
  kind              TEXT,           -- 'similar' | 'forecast' | 'nickname_card'
  data_version      TEXT,           -- 입력 데이터셋 해시(예: canonical snapshot hash)
  model_version     TEXT,           -- 모델 버전(수치·임베딩·프롬프트 템플릿 포함)
  payload_json      TEXT,           -- 결과 본문(아래 참고)
  evidence_json     TEXT,           -- 소스 ID/URL/타임코드/행 범위
  uncertainty_json  TEXT,           -- interval_low/high, coverage, 최소 노출 충족 여부
  eligibility_json  TEXT,           -- 게이트 통과 여부와 사유
  checksum          TEXT,           -- payload+evidence+keys 의 SHA256
  stale             INTEGER,        -- 0/1, 입력 변경 감지 시 1
  last_success_at   TEXT,           -- 마지막 성공 생성 시각
  created_at        TEXT,
  PRIMARY KEY (player_id, as_of, kind, data_version, model_version)
);

player_insights_current(
  player_id  INTEGER,
  kind       TEXT,
  as_of      TEXT,       -- 현재 노출 중인 스냅샷을 가리키는 포인터
  PRIMARY KEY (player_id, kind)
);
```

- **이뮤터블 히스토리**: `player_insights` 행은 **덮어쓰지 않는다**. 현재 노출본은 `player_insights_current` 포인터가 결정.
- **결정론적 무효화**: `data_version` 또는 `model_version` 이 바뀌면 포인터가 **자동으로** 새 행을 가리키도록 트리거. 체크섬이 변하지 않으면 **재계산해도 덮어쓰지 않는다**(노이즈 방지).
- **체크섬**: `sha256(player_id || kind || data_version || model_version || normalized(payload) || normalized(evidence))`. 체크섬 불일치는 버그 신호 → 신규 행 추가 + 경보, 기존 포인터는 유지.

### 5.2 kind 별 payload 규약

- `similar` (model1 A-1)
  - `top_k`: [{player_id, score_style, score_level, basis_season, exposure, rationale_fields:[...]}]
  - `rationale_fields` 는 **파생된 수치 벡터의 상위 기여 피처**만. 생성형 문장 금지.
- `forecast` (model1 A-2)
  - `horizon`: 'next_season' | 'next_30d'
  - `exposure_pred`: {pa_or_bf: {p10,p50,p90}}
  - `rate_pred`: {metric: {p10,p50,p90}}
  - `min_exposure_met`: bool, `inputs_missing`: [...]
  - **cutoff**: `as_of` 보다 이후 시즌/경기 데이터는 입력에 사용되지 않았음을 **시스템이 강제**(§5.4 리크 방지).
- `nickname_card` (model2)
  - `facts`: [{nickname, variants[], event_type, event_date, player_id, source_id, source_url, rights, confidence, contradictions[]}]
  - `playful_text`: 생성된 문장(label=`generated_suggestion`), **facts 를 벗어나는 내용 금지**(검증 규칙 §5.5).
  - `facts` 는 재주입 금지: 다음 세대 임베딩/검색 인덱스 재구축 시 **원천 소스**만 사용하고 `playful_text` 는 입력으로 쓰지 않는다.

### 5.3 갱신 트리거

| 트리거 | 설명 |
|---|---|
| 데이터 스냅샷 완료 | `canonical.player_season` 또는 `canonical.events` 배치 커밋 후 영향받는 player 셋만 재계산. |
| 선수 프로필 이벤트 | 포지션/팀 변경, 등록/말소 등의 이벤트 로그 수신 시 영향 선수 큐잉. |
| 모델/임베딩 버전 변경 | 전체 재계산 배치. 완료 전까지 포인터는 이전 버전 유지. |
| 수동 플러시 | 관리자 승인된 playerID 리스트만 허용. |
| **요청마다 재생성 금지** | 사용자 조회 요청은 항상 `player_insights_current` 포인터만 읽고, 즉시 재계산을 트리거하지 않는다. |

### 5.4 리크 방지(model1 전용) 와 as_of 규약

- 모든 입력 테이블은 `(player_id, event_date, league, season)` 를 보유하고, 학습·추론 시 **`event_date <= as_of`** 로 필터링하는 쿼리 래퍼를 공용 라이브러리로 강제.
- Rolling-origin 평가(§6)에서 사용된 동일 쿼리 래퍼로 서빙도 수행 → **학습/서빙 스키마 일치**.
- 피처 스케일러·그룹 통계(리그·연령대)는 `as_of` 기준으로 **별도 저장**(`scaler_versions`). 미래 데이터로 fit 금지.

### 5.5 생성 실패와 사실 오염 방지

- `nickname_card` 생성 단계에서 다음 **거부 조건** 중 하나라도 걸리면 **기존 유효 카드 유지**, 새 행 추가하지 않음:
  - 참조된 모든 fact 의 `source_id` 가 `player_id` 와 일치하지 않음.
  - `playful_text` 에 `facts` 바깥의 고유명/연도/숫자가 포함(사후 토큰 매칭 검증).
  - 모델 응답에 `event_date` 가 fact 와 **다른 값으로 생성**된 경우.
- 거부 사건은 `player_insights_errors` 에 사유·입력 해시와 함께 기록.
- **LLM 산출은 평가 데이터로도 재사용 금지.** 오염 체인을 원천 차단.

### 5.6 자격 게이트 (eligibility)

- model1 `forecast`: `min_exposure` 미만(예: 타자 PA<50, 투수 IP<20) 은 "예측 불가(설명)" 로 분류, 숫자 억지 생성 금지.
- model1 `similar`: 이웃 중 **최소 노출 미달 비율이 50% 초과**이면 "표본 부족" 라벨 + 상위 K 축소.
- model2 `nickname_card`: 소스 수 1건 + ugc 는 노출하되 `confidence='low'`. 공식 소스 0건이면 공개 라벨에 노란 경고 표시.
- 사용자 선호 제어(예: "재미 톤 비활성화") 는 **표시 레이어** 설정으로만 연결하고, 저장된 행은 그대로 둔다.

## 6. 단계적 Ablation 과 시간 분할 평가

### 6.1 수치 모델(model1)

데이터량이 작은 KBO 에서 **"가장 단순한 것부터 이겨야 넘어간다"** 원칙:

| 단계 | 모델 | 통과 기준(예시) |
|---|---|---|
| 0 | "직전 시즌 그대로" | 노출-가중 MAE 기준선 생성 |
| 1 | 리그 평균으로 shrink | 단계 0 대비 유의미한 개선 |
| 2 | Bayesian MARCEL(3년 가중 + 연령 보정 + EB) | 단계 1 통과 |
| 3 | ZiPS 류 다년 가중 + 역할 분리 | 단계 2 통과 |
| 4 | PECOTA 류 코호트 분위수(Analog) | 단계 3 통과(특히 극단치 처리) |
| 5 | GBM 류(LightGBM) 소규모 피처셋 | 단계 4 통과 + overfit 미검출 |
| 6 | ATC 류 앙상블(단계 1~5 블렌딩) | 단계 5 통과 또는 CI 내 동등 + 안정성 ↑ |

- **평가 분할**: `TimeSeriesSplit` / Rolling-origin **시즌 단위**. 랜덤 행 분할 금지.
- **지표**: 노출-가중 MAE, RMSE, **quantile coverage(80% 구간이 78–82%)**, calibration plot.
- **유의성**: 블록 부트스트랩 95% CI. 단일 시즌 운 효과 제거.
- **안정성**: 시간순 분할은 유지하고 학습 구간의 표본·측정값을 재표집했을 때 Top-5 유사 선수의 Jaccard를 측정한다. 초기 검토 목표는 0.6 이상이며 실제 평가 후 합의한다.

### 6.2 검색 아키텍처(model2)

| 단계 | 아키텍처 | 통과 기준(예시) |
|---|---|---|
| 0 | 정확 매칭(별명 사전 + 변형) | 100 질의 Recall@10 baseline |
| 1 | BM25(ko-mecab) | 단계 0 대비 Recall@10 향상 |
| 2 | 덴스(선정된 임베딩) | BM25 단독 대비 특정 질의 유형(장문·일화)에서 유의미한 향상 |
| 3 | 하이브리드(BM25+덴스 + RRF) | 두 단독 대비 공통 상승 |
| 4 | 리랭킹(cross-encoder) | 단계 3 대비 Top-5 citation-supported accuracy 상승 |
| 5 | GraphRAG | 단계 4 대비 "구단·세대 테마 요약" 질의에서만 상승(비용 대비 효용 평가) |

- **임베딩 교체**는 §4 원칙대로 아키텍처를 고정한 상태에서 **단독 비교**.
- **temporal test**: 뉴스 기사 발행일 기준으로 `train < cutoff < test` 분할. 최신 별명/일화가 답변에 혼입되는 **시간 리크** 검증.

### 6.3 최종 산출물의 "universal best 금지"

본 리서치는 **특정 알고리즘·임베딩·아키텍처가 보편적으로 최선**이라고 선언하지 않는다. 모든 선택은 **단계별 통과 여부와 KBO 평가셋 성능** 으로 결정된다.

## 7. Codex 권고에 대한 명시적 이견/보강

| 주제 | Codex 권고 요지(요약) | Claude 의견 |
|---|---|---|
| 수치 거리 함수 | cosine + Euclidean 양대 거리 | **동의하되** 유닛 정규화 전/후 구분 필수. `‖a−b‖²=2−2cos` 관계로 정규화 후 두 거리는 독립 아님. 역거리는 **거리의 대안이 아니라 이웃 가중치**. |
| 벡터 저장 선택 | pgvector 또는 Qdrant | **단계적**: NumPy/FAISS → pgvector → (B 커지면) Qdrant. 단일 경로 조기 확정 금지. |
| 임베딩 모델 선정 | 후보군 열거 | **한국어 평가셋 벤치 전 확정 금지**. 다운로드/API 호출 사용자 승인 후. |
| GraphRAG 즉시 도입 | 엔티티/커뮤니티 요약 | **MVP 범위 밖**. SQL 관계 그래프 + 하이브리드 검색으로 선행. 비용·효용 평가 후 재검토. |
| YouTube 자막 | ingest 후보 | **업로더 권한 없는 스크래핑 금지**. 공식/언론/사용자 제공만 허용. |
| THE BAT X 류 트래킹 | 차용 가능성 | **KBO 공개 트래킹 경로 미확인** → 별도 라이선스 확보 전 로드맵 제외. |
| 저장 산출물 | 결과 저장 | 본 문서 §5 `player_insights` 이뮤터블 + 포인터 + 체크섬으로 **확장**. 생성 실패 시 기존 카드 유지, LLM 산출은 **소스 재주입 금지**. |

## 8. 사용자 결정 요청(리뷰 포인트)

1. **데이터 획득 범위**: §2.7 P0·P1 까지만 선행 수집, P2·P3 는 라이선스/승인 후 진행하는 안으로 좋은가?
2. **단계적 평가 통과 원칙**: §6.1/§6.2 "이전 단계를 유의하게 이겨야 다음 단계" 를 공식 규칙으로 채택하는가?
3. **`player_insights` 이뮤터블 + 포인터 + 체크섬 구조**: §5 설계로 진행해도 되는가? (롤백·감사·사용자 선호 반영이 모두 포인터 교체로 처리됨)
4. **model2 사실 오염 방지 룰**: §5.5 거부 조건과 LLM 산출 재사용 금지 규칙을 **하드 룰**로 채택하는가?
5. **model2 코퍼스 범위**: 공식 KBO/언론/사용자 제공 자료만 허용, YouTube 자동 자막 수집은 금지(§3.4)로 확정하는가?
6. **model1 트래킹 데이터**: §2.6 결론대로 **별도 라이선스 확보 전** 트래킹 기반 모델은 로드맵 밖으로 두는가?

사용자 피드백 후 Codex 와 합의하여 수집 범위·파이프라인·PR 분할을 결정한다. **지금 단계에서는 모델 학습·벡터DB 생성·외부 수집·구매·다운로드를 수행하지 않는다.**

---

REVIEW_READY_FOR_CODEX. Changed files: `docs/ai-model-related-research.md` (신규), `docs/ai-model-claude-review.md` (최하단 "리서치 확장" 섹션만 추가, 작성자 표기 정정). 주요 결정/이견: §2.6 KBO 트래킹 "확인된 공개 경로 없음" 보수적 표기, §3.5 "확인된 공개 KBO 별명 모델 없음" 표기, §4 세 레이어 독립 평가, §5 이뮤터블 포인터·체크섬·사실 오염 방지, §6 단계적 통과 기준과 temporal test, §7 Codex 권고 보강.
