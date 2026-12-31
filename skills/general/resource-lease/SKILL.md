---
name: resource-lease
description: GPU 작업과 1분 넘는 무거운 CPU 작업을 예약하고 실행한다. "GPU 점유", "자원 예약", "누가 GPU 쓰고 있나", "작업 멈췄나", "끊긴 작업 이어서", "resource lease" 요청에도 사용한다. 학습·추론·평가(Ollama 같은 로컬 LLM 호출 묶음 포함), 전체 시험·실험·벤치마크 전에 쓴다. 한 PC의 여러 세션·프로젝트가 예약 파일 하나를 함께 쓴다.
---

# Resource Lease

한 PC의 GPU(한 번에 한 예약)와 CPU 스레드(예약 합계가 예산 안)를 세션·프로젝트끼리 나눠 쓴다. 예약 파일 하나가 PC 전체 예약을 담고, 모든 프로젝트가 같은 파일을 쓴다. 예약은 강제가 아니라 약속이다: 예약하지 않은 작업을 막지 못하므로 GPU를 쓰는 세션은 모두 이 도구를 거친다.

## 언제 쓰나

- **예약한다:** GPU를 쓰는 모든 작업(CUDA 학습·추론, Ollama 등 로컬 LLM을 여러 번 부르는 평가·추출·시험, 대량 임베딩), 1분 넘는 무거운 CPU 작업(전체 시험, 실험, 부하 측정).
- **예약하지 않는다:** 몇 초짜리 확인, 대화, 파일 편집. 예산 밖에 남긴 스레드(기본 2)가 이 몫이다.
- 다른 세션의 작업은 끄거나 멈추지 않는다. 기다리거나(`run`은 자리가 나면 시작) 사용자에게 알린다.

## 도구와 설정

- 도구: 이 스킬의 `scripts/resource_lease.py`(라이브러리 `scripts/leases.py`). 표준 라이브러리만 쓰므로 Python 3.11 이상 아무 인터프리터로 실행한다. 경로는 `AI_SKILLS_HOME` 또는 작업 프로젝트 위쪽의 `ai_skills`로 찾는다.
- PC 정책: 작업공간 루트(ai_skills 옆)의 `resource_lease.toml`. `RESOURCE_LEASE_CONFIG`가 있으면 그 파일, 없으면 작업 폴더 위쪽에서 가장 가까운 것, 그것도 없으면 공용 라이브러리 옆의 것. 그래서 다른 드라이브나 작업공간 밖의 프로젝트도 같은 예약을 쓴다. 저장소에 넣지 않는다.

```toml
lease_file = "E:/runtime/leases.json"   # PC 전체 예약 파일(상대 경로면 이 설정 파일 기준)
cpu_threads = 12                       # 논리 CPU 수
cpu_budget = 10                        # 예약 합계 상한. 나머지는 짧은 확인·대화용
poll_s = 2.0
[ollama]
url = "http://127.0.0.1:11434"
```

- 설정을 찾지 못하면 CPU 예산은 논리 CPU−2, 예약 파일은 `~/.resource_lease/leases.json`이다. 다만 `--config`나 `RESOURCE_LEASE_CONFIG`로 지정한 파일이 없으면 기본값으로 넘어가지 않고 종료 코드 2로 멈춘다(예약이 다른 파일로 갈라지지 않게). 예약 파일은 예약이 잡혀 있을 때 옮기지 않는다(예약이 두 파일로 갈라진다). 옮길 때는 `status`로 예약·대기가 없음을 확인한 뒤 `lease_file`만 바꾼다.

## 명령

`L`은 `python <ai_skills>/skills/general/resource-lease/scripts/resource_lease.py`이다.

| 하려는 일 | 명령 |
|---|---|
| 지금 예약·대기·예약 밖 GPU 작업 보기 | `L status` (`--json`) |
| GPU 작업 | `L run --name d2-e3 --gpu --cpu 4 --expect 3h -- python train.py --workers 4` |
| Ollama 클라이언트(로컬 LLM 평가 등) | `L run --name m2-eval --gpu --ollama --cpu 2 -- vqa eval` |
| 긴 CPU 작업 | `L run --name pytest --cpu 2 --expect 10m -- python -m pytest -q` |
| 몇 시간 걸리는 작업 | 아래 "긴 작업" |
| 끝난 작업의 결과 보기 | `L history` (`--failed`, `--limit 20`, `--json`) |
| 이미 도는 프로세스에 붙이기 | `L acquire --name x --cpu 2 --pid <Windows PID>` → 나중에 `L release <ID>` |

- `run`은 자리가 없으면 기다린다(먼저 기다린 요청이 제 몫을 잡아 둔다). `--no-wait`는 바로, `--timeout 30m`은 그 뒤 종료 코드 75로 끝난다. 명령이 끝나면 예약을 풀고 명령의 종료 코드를 돌려준다.
- 명령에는 `RESOURCE_LEASE_ID`·`RESOURCE_LEASE_CPU`·`RESOURCE_LEASE_GPU`가 넘어간다. 그 안에서 다시 `run`하면 바깥 예약을 쓴다. 프로젝트 CLI가 스스로 예약할 때도 `RESOURCE_LEASE_ID`가 있으면 다시 예약하지 않는다.
- `--workers`·`--threads`는 예약한 `--cpu`에 맞춘다. 부하 측정처럼 PC를 혼자 써야 하면 예산 전부(`--cpu 10`, GPU도 쓰면 `--gpu`)를 잡는다.
- Git Bash의 `$$`·`$!`는 Windows PID가 아니다. `acquire --pid`에는 Windows PID를 준다.
- 종료 코드: 75 예약 못 함·대기 시간 초과, 76 시작 전 확인 실패(입력 없음·디스크 부족), 2 잘못된 요청, 3 예약 파일을 쓸 수 없음.

## 긴 작업: 시작 전 확인, 멈춤, 이어서 하기

```powershell
python <L 경로> run --name d2-train --gpu --cpu 4 --expect 6h --need data/train.json --need-free D:/out=40GB --watch D:/out/train.log --stall 20m --resume "python train.py --resume D:/out/last.pt" -- python train.py --out D:/out
```

1. **시작 전:** 입력은 `--need`, 디스크 여유는 `--need-free`로 적는다. 기다리기 전과 자리가 난 뒤에 한 번씩 보고, 모자라면 시작하지 않는다. 몇 시간짜리는 먼저 아주 작은 입력으로 끝까지(저장·재개 포함) 돌려 본다. 파일 검증처럼 나눌 수 있는 작업은 묶음마다 결과를 따로 저장하고 `run`도 묶음마다 한다. 묶음 사이에 다른 세션이 자리를 얻을 수 있고, 끊겨도 그 묶음만 다시 하면 된다.
2. **도는 중:** `--watch`에 로그 파일이나 출력 폴더를 적으면 `status`가 마지막 새 출력이 얼마 전인지 보여 주고, `--stall`(기본 15분)을 넘으면 "멈춤 의심"이라고 적는다. 폴더는 바로 아래 항목만 본다. 체크포인트 간격보다 넉넉하게 준다.
3. **"멈춤 의심"이나 "넘음"은 판정이 아니다.** 로그 끝, 프로세스의 CPU·GPU 사용, 디스크 오류를 확인한다. 이 도구는 작업을 끄지 않는다. 내가 시작한 작업만, 멈춘 근거를 확인한 뒤 끈다. 다른 세션의 작업이면 사용자에게 알린다.
4. **끊긴 뒤(재부팅, 앱 종료):** `history --failed`에서 끊긴 작업과 `--resume` 명령을 본다. 체크포인트가 온전한지 확인하고 같은 옵션의 `run`으로 다시 예약해 이어서 한다. `--resume`이 없으면 처음부터 도는 명령일 수 있으므로 기존 결과를 덮어쓰는지 먼저 본다.
   - "종료 코드 N"은 결과 파일로 다시 확인한다. CUDA 작업은 다 끝내고도 0이 아닌 코드로 끝날 수 있다.
   - `acquire`로 잡은 예약은 결과를 알 수 없어 "결과 모름"으로 나오고 `--failed`에는 나오지 않는다.

명령과 `--resume`은 기록 파일에 그대로 남는다. 토큰이나 비밀번호를 적지 않는다.

## Ollama 예약(`--ollama`)

Ollama 클라이언트의 GPU 작업은 클라이언트가 아니라 Ollama 서버가 띄운 실행기(`llama-server`)에서 돈다. 또 서버는 마지막 요청 뒤 몇 분 동안 모델을 VRAM에 둔다. 그래서 `--gpu --ollama [URL]` 예약은:

- 예약 중에는 Ollama 프로세스를 이 예약의 GPU 작업으로 보고 `status`의 "예약 밖 GPU 작업"에서 뺀다.
- 명령이 끝나면(또는 `release` 때) 올라간 모델을 모두 내리고(`keep_alive: 0`) 빈 것을 확인한 뒤 예약을 푼다. 서버가 꺼져 있으면 건너뛰고, 60초 안에 안 내려가면 경고만 남긴다.

예약 없이 Ollama를 부르면 실행기가 "예약 밖 GPU 작업"으로 보인다. 짧은 질문 하나도 모델을 VRAM에 수 분 남기므로, GPU 예약이 다른 세션에 잡혀 있으면 묻지 않거나 끝나기를 기다린다.

## 확인

- 상태: `L status`. "예약 밖 GPU 작업"에는 nvidia-smi가 보는 CUDA 프로세스 가운데 GPU 예약에 속하지 않은 것이 나온다(예약 보유 프로세스의 자식은 그 예약에 속한다. 화면 그리기 앱(C+G)은 세지 않는다).
- 기록: 예약 파일 옆 `leases.log.jsonl`(승인·대기·해제·만료, 끝난 작업의 종료 코드와 이어서 하는 명령). `history`가 이것을 읽는다.
- 시험: `python -m unittest discover -s <이 스킬>/tests -v`. 시험은 임시 예약 파일·설정만 쓴다.
