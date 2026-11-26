r"""교수님 트윈(agentic-an-sim 의 resource_layer)만 따로 띄워 처리 시간과 슬라이스 구성비를 잰다.

    git clone https://github.com/zeroplus-bit/agentic-an-sim <어딘가>     # 이 저장소 밖에 받는다
    .venv310\Scripts\python -I tools\twin_bench.py <agentic-an-sim 경로>

서버(:8100 · :8200 · :8300)는 띄우지 않는다. 트윈 객체를 프로세스 안에서 만들어 직접 부른다.
받아 온 코드를 실행하는 스크립트라 `-I`(격리 모드)로 돌리고, 경로는 인자로만 넘긴다.
교수님 저장소에는 라이선스 파일이 없어 코드를 이 저장소에 넣지 않았다 — 그래서 경로를 받는다.

통합 설계 검토(claude/team/handover-sim-merge.md)의 근거 세 가지를 다시 잰다. 시드는 7 로 고정.
1. step() 한 번의 시간                — 트윈만 직접 돌리는 보조 하네스가 가능한지 (추천안 6)
2. validate() 의 시간(5 · 30 · 60초치) — 매초 사전 검증이 무거운지 (검토 15번)
3. 평상시 셀별 URLLC/eMBB 구성비 범위  — 고정 구성비를 가정한 HMM 이 트윈에서 맞는지 (검토 7번)

실측(교수님 저장소 63cac6d): 12셀 · 단말 400 · 셀 용량 400 Mbps, URLLC/eMBB 구성비 0.42~1.81배.
  2026-11-25  step() 평균 0.70 ms · validate 30초치 0.047초 · 60초치 0.089초
  2026-11-26  step() 평균 0.63 ms · validate 30초치 0.064초 · 60초치 0.103초
  2026-11-26  step() 평균 0.57 ms · validate 30초치 0.043초 · 60초치 0.078초
구성비는 시드가 같으면 같은 값이 나오고, 시간은 실행마다 조금 다르다.
"""
import statistics as st
import sys
import time

for _stream in (sys.stdout, sys.stderr):      # -I 는 PYTHONIOENCODING 을 무시한다
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

if len(sys.argv) != 2:
    print(__doc__)
    raise SystemExit(2)

repo = sys.argv[1]
sys.path.insert(0, repo)

import numpy as np                                             # noqa: E402
from common import config                                      # noqa: E402  (교수님 저장소)
from resource_layer.comm_twin import RanCoreTwin               # noqa: E402
from resource_layer.ue_edge_sim import UeEdgeSimulator         # noqa: E402

SEED = 7
SLICES = ("eMBB", "URLLC", "mMTC")

twin = RanCoreTwin(lambda cells: UeEdgeSimulator(config.CLIENT_CSV, cells, seed=SEED), config.BS_CSV, seed=SEED)
cells = list(twin.cells)
print(f"셀 {len(cells)}개 · 단말 {len(twin.ue.ues)}개 · 셀 용량 {twin.cells[cells[0]].capacity_mbps} Mbps")

# 1. step() — 트윈 1초 진행
t = []
for _ in range(50):
    t0 = time.perf_counter()
    twin.step()
    t.append(time.perf_counter() - t0)
print(f"step()                       평균 {st.mean(t) * 1000:.2f} ms · 최대 {max(t) * 1000:.2f} ms")

# 2. validate() — 트윈 복사본으로 N초치를 미리 돌려 보는 사전 검증 (NR-04 가 쓰는 것)
cell = cells[0]
for sec in (5, 30, 60):
    req = {"configId": f"bench-{sec}", "target": f"comm:{cell}",
           "config": {"allocation": {"eMBB": 0.3, "URLLC": 0.5, "mMTC": 0.2}}}
    d = []
    for _ in range(3):
        t0 = time.perf_counter()
        r = twin.validate(req, simulate_sec=sec)
        d.append(time.perf_counter() - t0)
    print(f"validate(simulate_sec={sec:<2})    평균 {st.mean(d):.3f} 초 · ok={r.get('ok')}")

# 3. 평상시 12셀 × 30초의 슬라이스별 단말 수 보정 — ue_edge_sim.py 의 식을 그대로 옮긴 것
avg = max(1.0, len(twin.ue.ues) / max(1, len(twin.cells)) / 3 * 0.55)
fac = []
for _ in range(30):
    twin.step()
    for c in cells:
        per = np.array([twin.ue.active_ues(c, s) for s in SLICES], dtype=float)
        fac.append(0.6 + 0.4 * np.clip(per / avg, 0.2, 2.5))
fac = np.array(fac)
print(f"슬라이스별 보정 (eMBB · URLLC · mMTC)  최소 {fac.min(axis=0).round(2)} · 최대 {fac.max(axis=0).round(2)} "
      f"· 평균 {fac.mean(axis=0).round(2)}")
ratio = fac[:, 1] / fac[:, 0]
print(f"URLLC/eMBB 구성비              최소 {ratio.min():.2f} · 최대 {ratio.max():.2f}  (평상시 기준 1.0)")
