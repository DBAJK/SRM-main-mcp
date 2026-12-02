# SRM-MCP — LLM 에이전트 기반 5G 네트워크 슬라이스 오케스트레이션

> 기존 5G 네트워크 슬라이싱 데모(규칙 · LSTM · DQN 기반 자원 배분)를 **MCP 서버 5개 · 도구 21개**로 분해하고,
> **LLM 에이전트가 상황 판단 · 정책 선택 · 벤더 조달 · 사람 호출(에스컬레이션)을 수행**하도록 바꾼 실험 환경

![재난 상황 비교](results/paper/fig_main.png)

## 개요

| 항목 | 내용 |
|---|---|
| 기간 | 2026.09 ~ 2026.10 |
| 인원 | 3인 팀 |
| 본인 역할 | **MCP 서버 5개(①~⑤) + 공통 계약(`srm_mcp/common`) 전체 구현**, 모델 적재 검증, 저장소 생성 · 브랜치 병합 |
| 출발점 | MIT 라이선스 5G 네트워크 슬라이싱 데모 (원본 설명 : [docs/original-demo-README.md](docs/original-demo-README.md)) |

## 무엇을 바꿨나

| | 기존 데모 | 이 프로젝트 |
|---|---|---|
| 상황 판단 (재난 · 행사 · IoT 급증) | 사람이 플래그로 선언 | 에이전트가 관측으로 추론 |
| 정책 선택 | 고정 (실패 시 조용히 규칙 기반으로 대체) | 정책별 신뢰도를 비교해 에이전트가 선택, 실패는 숨기지 않고 반환 |
| 용량 부족 | 대응 없음 | 벤더 마켓에서 슬라이스 조달 |
| 사람 개입 | 상시 감시 | 신뢰도가 기준(τ = 0.45) 미만일 때만 호출 |
| 판단 근거 | 없음 | 매 스텝 결정 · 근거 · 결과를 장부에 기록 |

## 결과

조건 : 평상시 1시간 → 재난 발생, 10스텝(15분 × 10), seed 0~4 평균. 상세 : [results/paper/table_comparison.md](results/paper/table_comparison.md)

| 기준 | 기존 데모 | 고정 루프 | LLM 오케스트레이터 |
|---|---|---|---|
| SLA 위반 / 10스텝 | 7.0 | 5.8 | 5.8 (재난 시 0.8 기준 적용 : 5.0) |
| 사람 개입 | 상황 선언 + 상시 감시 | 1.8회 | 1.8회 |
| 운영 정책 변경 | 코드 수정 | 코드 수정 + 재배포 | 프롬프트 문단 수정 (코드 변경 0) |

- 대규모 측정(고정 루프, 10시드 × 5시나리오) : SLA 충족률 **0.288 → 0.527** (50개 조합 전부 개선)
- 같은 도구 · 같은 규칙이면 두 드라이버의 성능은 같다. 오케스트레이터의 차이는 **운영 정책을 자연어로 바꿀 수 있다는 점**이다.

## 아키텍처

```
                       ┌──────────── LLM 에이전트 ────────────┐
                       │ 상황 판단 · 정책 선택 · 조달 · 에스컬레이션 │
                       │ Guard(안전장치) · Trace(호출 기록) · 심판    │
                       └───┬────────┬────────┬────────┬────────┬───┘
                           │ MCP    │        │        │        │
                 ① observe   ② policy   ③ market   ④ audit   ⑤ feedback
                 시뮬레이터     배분 정책     벤더 조달      결정 장부     결과 · 신뢰도
                 (정답 비노출)  (규칙 · LSTM)  (점수 · 레이팅)               (EMA + 축소)
```

- **서버 간 직접 호출 금지** : 모든 값은 에이전트가 중계한다. 판단은 에이전트, 서버는 능력만 제공한다.
- **정답 비노출** : 시뮬레이터의 정답 플래그(`is_emergency` 등)는 어떤 도구 반환값에도 나오지 않고, 채점기만 오프라인으로 읽는다.
- **드라이버 둘** : `fixed`(파이썬이 루프를 돌리고 LLM은 판단 4가지만 답함)와 `orchestrator`(LLM이 도구를 직접 호출)를 서로의 대조군으로 둔다.

```
srm_mcp/      # MCP 서버 5개 (observe · policy · market · audit · feedback)
agent/        # 에이전트 : 고정 루프, orchestrator/(게이트웨이 · 심판 · 프롬프트), guard · trace
eval/         # 채점 (정답 조인 · 지표 산출)
tools/        # 모델 적재 검증 · 계약 검사 · 실험 일괄 실행
claude/       # 설계 문서 정본 (spec · flow · build · rationale · team)
results/      # 실험 결과 · 논문 그림
```

## 본인 담당 — MCP 서버 전체

`srm_mcp/` 의 서버 5개와 공통 모듈을 모두 처음 구현했다 (현재 코드 기준 약 85%). 에이전트 · 채점 · 웹 UI 는 팀원이 맡았다.

| 서버 | 내용 |
|---|---|
| 공통 `common` | `Observation` · `Decision` 등 서버 간 계약 스키마, 상수, 원자적 JSON 저장 |
| ① observe | 기존 995줄 데모에서 시뮬레이터 추출 : 가상 시계 · 전용 난수로 재현성 확보, 슬라이스별 용량 · 조달 리스, 정답 플래그는 도구에 노출하지 않고 채점용 파일에만 기록 |
| ② policy | 규칙 기반 · LSTM 예측 정책을 도구로 래핑. `situation` 을 필수 인자로 받아 정답 의존 제거, 실패 시 조용한 대체 대신 `status` 로 반환 |
| ③ market | 기존 마켓 엔진의 벤더 점수 로직 추출, 조달 · 레이팅 갱신, 시간당 단가 → 스텝 단가 환산 |
| ④ audit | 결정 · 에스컬레이션 장부, 관측만으로 계산하는 운영 지표(개입 수 · SLA 위반 · MTTR) |
| ⑤ feedback | 결정 결과로 정책별 신뢰도 갱신 (EMA + 축소 보정), 요청 배분 · 실제 적용 배분 분리 기록 |
| 모델 적재 검증 | TF 2.15.1 고정 후 LSTM · DQN 적재 · 출력 범위 · 결정성 검증 (`tools/step0_verify_models.py`) |
| 후속 보완 | LSTM 표본이 없을 때 정책 사전값으로 시작, 위반 보정 복원, 개입한 스텝의 결과 귀속 분리, 목표 배분표 · 임계값 불일치 진단 도구 |

## 실행 방법

```bash
# Python 3.10 · TensorFlow 2.15.1 (2.16+ 는 기존 모델 적재 실패)
py -3.10 -m venv .venv310
.venv310/Scripts/python -m pip install -r requirements-mcp.txt

# 고정 루프 / LLM 오케스트레이터
.venv310/Scripts/python run.py --driver fixed --scenario mixed --seed 0
.venv310/Scripts/python run.py --driver orchestrator --scenario mixed --seed 0 --fresh

# LLM 없이 게이트웨이 · 심판 검사
.venv310/Scripts/python tools/check_orchestrator.py

# 웹 UI
.venv310/Scripts/python web/serve.py
```

오케스트레이터는 Claude Code CLI(`claude -p`)를 LLM 백엔드로 사용한다.
마켓 데모의 Gemini 연동을 쓰려면 `5G-Marketplace/.env.example` 을 `.env` 로 복사해 키를 넣는다.

## 문서

- [설계 문서 지도](claude/README.md) — 도구 계약 · 데이터 흐름 · 산출식 · 설계 근거
- [역할 분담](claude/team/roles.md) · [B → A·C 인수인계](claude/team/handover.md)
- [에이전트 구조](agent/README.md) · [MCP 서버](srm_mcp/README.md)
- [비교표 원문](results/paper/table_comparison.md)

## 라이선스

MIT (출발점이 된 데모의 라이선스를 따른다. [LICENSE](LICENSE))
