# AI 리서치 요약 — 사용자 검토용

2026-11-26. 상세 설계: [ai-model-plan.md](ai-model-plan.md), Claude 비교 조사: [ai-model-related-research.md](ai-model-related-research.md).

## 두 제품

| 제품 | 목표 | 추천 구조 |
|---|---|---|
| 유사 선수·미래 성적 | 정확도를 검증하는 분석 | 수치 유사도 검색 + 별도의 성적 예측 모델 + 근거 설명 |
| 별명·에피소드 | 실제 근거를 바탕으로 재미있는 선수 카드 | 선수/별명/사건/출처 관계 + 키워드·벡터 검색 + RAG |

RAG가 미래 성적 수치를 만들어 내게 하지 않는다. 예측 모델의 결과를 RAG가 설명한다.

## 비슷한 시스템과 강화 데이터

| 참고 사례 | 배울 점 | 우리 데이터에 추가할 내용 |
|---|---|---|
| PECOTA | 같은 나이의 비교 선수와 성적 전망 | 나이, 과거 선수의 이후 성적, 역할·리그·구장 맥락 |
| Marcel 계열 | 최근 기록 가중, 평균으로의 회귀, 나이 조정 | 최근 3~5시즌과 PA/BF·투구 아웃 수. 먼저 비교할 단순 기준 모델 |
| ZiPS·Steamer·Depth Charts | 실력과 출장 기회/역할을 구분 | 출장 기회, 선발/구원, 팀·구장 환경, 등록/말소·역할 변화 |
| THE BAT X | 결과뿐 아니라 타구·투구 과정 정보 활용 | 타구 속도/발사각, 구속/무브먼트/회전 등. KBO 제공 경로는 미확인 |
| Contextual Retrieval·GraphRAG | 문맥과 엔티티 관계를 검색에 활용 | 선수 ID, 별명 변형, 사건과 날짜, 출처 URL·영상 타임코드·상충 근거 |

기존 MLB 예측 모델의 비공개 구현을 그대로 재현한다거나 KBO에서 같은 정확도를 보장한다는 뜻은 아니다.

근거: [PECOTA](https://www.baseballprospectus.com/pecota-projections/), [Marcel 확률적 구현](https://www.pymc-labs.com/blog-posts/bayesian-marcel), [ZiPS 개발자 설명](https://blogs.fangraphs.com/the-2026-zips-projections-are-almost-here/), [Steamer](https://www.steamerprojections.com/index.php/about/glossary), [THE BAT X](https://fantasy.fangraphs.com/introducing-the-bat-x/), [투수 확장](https://blogs.fangraphs.com/introducing-the-bat-x-for-pitchers-and-the-batcast-stuff-model/), [Contextual Retrieval](https://www.anthropic.com/research/contextual-retrieval), [GraphRAG](https://www.microsoft.com/en-us/research/project/graphrag/).

## 유사도 추천

- 유형: 표준화·표본 보정 후 코사인.
- 수준: 표준화 후 가중 유클리드.
- 추가 실험: 수축 공분산 Mahalanobis로 지표 간 상관 보정.
- 예측: 역거리를 과거 비교군의 이후 성적에 가중하는 방법과 기준 모델 비교.
- 여러 해의 궤적/DTW는 기본 모델을 검증한 뒤 추가.

단위 정규화 후 코사인과 유클리드는 같은 순위를 낼 수 있어 독립 근거로 합치지 않는다. 타자와 투수 벡터도 분리한다. 작은 수치 데이터는 exact 검색으로 먼저 검증한다.

## 벡터 DB와 갱신

초기는 독립 AI 저장소 PostgreSQL+pgvector를 추천한다. 수치 벡터, 텍스트 벡터와 출처 관계를 분리한다. 검색 규모와 요구가 커질 때 Qdrant를 비교한다. 한국어 임베딩 후보 BGE-M3/E5는 작은 별명 정답 세트로 비교한 후 확정한다.

선수별 결과는 player_id, 기준일, 데이터/모델 버전, 예측 구간 또는 출처, 생성 시각과 함께 저장한다. 새 검증 스냅샷이 들어오면 영향받는 선수만 갱신한다. 실패하면 이전 정상 결과를 유지한다. 사실 유래와 재미 해석은 다른 필드이며, 생성 문장을 사실 근거로 재사용하지 않는다.

## 실제 상태와 다음 결정

- 코드 폴더 분리: models/player_performance/, models/nickname_rag/.
- 가용성 표본: 타자114경기, 투수17경기, 타자2015~2026 경력12시즌. 전체 수집 한도가 아니라 두 선수 표본이다.
- 향후 전체 수집: 올해 전 선수 → 과거 시즌. 제공·이용 범위 확인, 체크포인트·누락·중복·해시 검증 포함.
- 아직 모델 학습, 가중치 다운로드, 임베딩 생성, 벡터 DB 구축은 하지 않았다.
- 우선 제안: 다음 시즌 예측부터 시작하고, 유사도는 유형/수준을 분리하며, 별명 카드는 사실/재미를 구분한다.
- 정확도는 시즌 단위 시간순 검증으로 기준 모델과 비교한다. 현재 달성한 예측 정확도 수치는 없다.

YouTube 공식 자막 다운로드는 편집 권한이 필요하다. 무관한 공개 영상의 자막을 자유롭게 대량 확보할 수 있다고 가정하지 않는다. [공식 안내](https://developers.google.com/youtube/data/reference/rest/v3/captions/download).
