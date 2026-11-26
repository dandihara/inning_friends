"""오프라인 처리 파이프라인 경계 (미연결).

Future 수집기(별도 DB·큐·컨테이너)는 본 서비스와 별도로 동작하며,
완성된 **스냅샷**만 아티팩트 디렉토리로 넘겨준다. 메인 앱 런타임은 이 모듈을 import 하지 않는다.

이번 마일스톤에서 실제 수집/큐/모델 학습은 수행하지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SnapshotManifest:
    """수집기 → AI 서비스 아티팩트 핸드오프 스키마 자리.

    실제 수집이 도입되면 version/created_at/source/checksum 등을 포함해 확장한다.
    """

    version: str
    source: str
    note: str = "수집 미구현. 설계 자리표."
