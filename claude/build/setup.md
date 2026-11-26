# 설치 안내 — 새 PC 에서 처음 돌리기까지

Windows 기준이다. 명령은 PowerShell 또는 Git Bash 에서 저장소 루트(`SRM-main-mcp/`)에서 친다.
규칙 판단자만 돌리려면 1~4단계, Claude 칸(LLM 판단자 · 오케스트레이터)까지 돌리려면 5단계까지 한다.

> 이 문서는 2026-09-29 에 한 PC 를 처음부터 세우며 실제로 막힌 곳을 모은 것이다.
> 구성 설명은 `runtime.md`, 모델 검증 항목의 뜻은 `step0.md` 에 있다.

## 한눈에

| 단계 | 할 일 | 빠뜨리면 |
|---|---|---|
| 1 | Python **3.10** 설치 | TF 가 안 깔린다. 3.14 로도 서버는 뜨지만 lstm · 수요 분류기가 **조용히 꺼진다** |
| 2 | `.venv310` + `requirements-mcp.txt` | — |
| 3 | 모델 파일 검증 (6/6) | 줄바꿈 변환으로 모델이 깨져 있으면 lstm 이 **조용히 꺼진다** |
| 4 | 자체 검사 7종 | 코드 · 환경 문제를 실험 전에 못 잡는다 |
| 5 | Claude CLI 로그인 | LLM · 오케스트레이터 칸이 첫 스텝 전에 멈춘다 |

## 1. Python 3.10 설치

TensorFlow 2.15.1 이 Python 3.10 까지만 지원한다(`requirements-mcp.txt` 첫 줄). 다른 버전이 이미 있어도 옆에 설치하면 된다.

```powershell
winget install --id Python.Python.3.10 --source winget --scope user
py -0p          # 목록에 -3.10-64 가 보이면 된다
```

`--source winget` 을 빼면 msstore 소스의 인증서 오류로 멈추는 PC 가 있다.

## 2. 가상환경 `.venv310`

이름은 반드시 `.venv310` 이다. `tools/run_matrix.py` 가 이 이름을 먼저 찾고, 없으면 `.venv`(다른 버전일 수 있다)로 넘어간다.

```powershell
py -3.10 -m venv .venv310
.venv310\Scripts\python -m pip install --upgrade pip
.venv310\Scripts\python -m pip install -r requirements-mcp.txt
```

⚠️ 루트의 `requirements.txt` 가 **아니다.** 그것은 원본 프로젝트(torch · transformers 등)용이고 MCP 실행에는 필요 없다.

확인:

```powershell
.venv310\Scripts\python -c "import tensorflow as tf, fastmcp; print(tf.__version__, fastmcp.__version__)"
# 2.15.1 4.x
```

pip 이 `Cache entry deserialization failed` 경고를 많이 내도 무해하다(다른 버전 Python 의 pip 캐시를 읽다 나는 것).

## 3. 모델 파일 검증

```powershell
$env:PYTHONIOENCODING = "utf-8"
.venv310\Scripts\python tools\step0_verify_models.py
```

끝이 **`6/6 통과`** 여야 한다.

### `Cannot parse keras metadata ... Error parsing message` 가 나오면

모델 파일이 줄바꿈 변환(LF → CRLF)으로 깨진 것이다. `keras_metadata.pb` 는 안에 JSON 을 담고 있어 git 이 텍스트로 오판한다.
`.gitattributes` 가 이를 막지만, **그 설정이 들어오기 전에 받은 작업 폴더**는 이미 깨진 파일을 들고 있다.
저장소 안의 원본은 멀쩡하므로 원본을 다시 꺼내면 된다. Git Bash 에서:

```bash
for f in $(git ls-files 5G-Network-Slicing/models); do
  [ "$(git cat-file -s HEAD:$f)" != "$(stat -c %s "$f")" ] && git show "HEAD:$f" > "$f" && echo "복구 $f"
done
```

다시 `step0_verify_models.py` 를 돌려 6/6 을 확인한다. 복구 뒤 `git status` 가 두 파일을 `M` 으로 보여도 내용은 원본과 같다
(`git hash-object` 가 저장소 값과 일치). 모델 폴더는 `.gitignore` 대상이라 커밋에도 섞이지 않는다.

## 4. 자체 검사 7종

```powershell
$env:PYTHONIOENCODING = "utf-8"
$env:TF_CPP_MIN_LOG_LEVEL = "2"      # TF 로그 줄이기 (선택)
foreach ($c in "observe","policy","market","audit","feedback","mock","orchestrator") {
  "$c : " + (.venv310\Scripts\python tools\check_$c.py | Select-Object -Last 1)
}
```

일곱 줄 모두 `전부 통과` 여야 한다. 서버를 띄우지 않고 도구 함수와 게이트웨이를 직접 부르는 검사라 LLM 사용량은 없다.

`PYTHONIOENCODING=utf-8` 을 빼면 Windows 기본 콘솔(cp949)이 `—` 같은 글자에서 `UnicodeEncodeError` 로 죽는 스크립트가 있다.

## 5. Claude CLI 로그인 (Claude 칸만)

LLM 판단자(`--decider llm`)와 오케스트레이터(`--driver orchestrator`)는 `claude -p` 를 부른다. **구독 계정으로만** 돈다.

```powershell
claude auth login          # SSO 조직이면 claude auth login --sso
claude auth status         # loggedIn: true
```

맨몸 `claude` 는 대화형 화면이라 터미널에 따라 입력이 안 먹을 수 있다. `auth login` 을 쓴다.

## 따로 할 필요 없는 것

| 항목 | 이유 |
|---|---|
| `data/vendors.json` | 없으면 `run.py` 가 원본에서 만든다 |
| `srm_mcp/policy/ranges.json` | 저장소에 들어 있다 (3단계가 다시 만들어도 같다) |
| MCP 서버 5개 | `run.py` 가 칸마다 띄우고 끈다 |

## 첫 실행

규칙 판단자 한 칸 (무료 · 약 20초):

```powershell
.venv310\Scripts\python run.py --arm proposed_rule --scenario emergency --seed 0 --fresh --memory-mode cold
```

결과는 `runs\proposed_rule-emergency-s0\report.html` 을 브라우저로 연다.

제대로 선 환경인지 확인하는 기준값 — 규칙 판단자는 결정적이라 **어느 PC 에서나 같은 숫자**가 나와야 한다
(2026-09-29 main `c439f43` 기준, 기본 설정):

| 칸 | SLA 위반 | 개입 | 상황 인지 | 조달비 |
|---|---|---|---|---|
| `proposed_rule-emergency-s0` (60스텝) | 31 | 31 | 1.0 | 4125.0 |

이 숫자는 아래 명령이 만드는 `runs\_matrix\확인\summary.csv` 에서 본다(`sla_violations` · `interventions` ·
`perception_accuracy` · `procurement_cost` 열). 다르면 코드 버전이나 환경변수를 먼저 본다.

```powershell
.venv310\Scripts\python tools\run_matrix.py --name 확인 --variants proposed_rule --scenarios emergency --seeds 0 --go
```

여러 칸은 `tools\run_matrix.py` 로 돌린다. `--go` 없이 부르면 계획과 비용 추정만 보여 준다.

```powershell
.venv310\Scripts\python tools\run_matrix.py --name 연습 --variants baseline,proposed_rule --scenarios emergency --seeds 0
```

## Claude 칸을 돌리기 전에 확인할 것

첫 칸의 정책 서버 기록에 `lstm=True classifier=True` 가 찍히는지 본다.

```powershell
Select-String "lstm=" runs\<run_id>\servers\policy.log
```

`lstm=False` 면 1 · 3단계 문제다. 이 상태로 돌린 Claude 칸은 lstm 과 수요 분류기가 꺼진 채라,
TF 환경에서 돈 결과와 **비교할 수 없다**(workplan-2 §1.6 정정 참조).

## 자주 막히는 곳

| 증상 | 원인 | 해결 |
|---|---|---|
| lstm 제안이 `model_load_failed: No module named 'tensorflow'` | Python 3.10 이 아닌 가상환경으로 돌았다 | 1 · 2단계. `.venv310\Scripts\python` 으로 실행 |
| lstm 제안이 `model_load_failed: ... Cannot parse keras metadata` | 모델 파일 CRLF 손상 | 3단계의 복구 명령 |
| 스크립트가 `UnicodeEncodeError: 'cp949'` 로 죽는다 | 콘솔 인코딩 | `$env:PYTHONIOENCODING = "utf-8"` |
| 두 번째 실행부터 1스텝째부터 개입한다 | warm 모드가 `data/reliability.json` 의 앞 실행 성적을 이어 쓴다(설계상 의도) | 비교 실험은 `--memory-mode cold`. 초기화는 그 파일을 다른 이름으로 옮긴다 |
| 같은 run_id 로 다시 돌리면 `duplicate_decision` | 장부가 남아 있다 | `--fresh` |
| `winget` 이 인증서 오류로 멈춘다 | msstore 소스 | `--source winget` |
| `check_orchestrator` 가 `CLI 토큰 갱신 충돌 — N초 뒤 다시 부른다` 를 찍는다 | 로그인 확인 호출이 다른 Claude 세션의 토큰 갱신과 겹쳤다 | 기다리면 된다. 3회 안에 `전부 통과` 로 끝나면 정상 |
