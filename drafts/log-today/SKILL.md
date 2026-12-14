---
name: log-today
description: >
  오늘 한 일을 로컬 CSV 파일로 기록하는 스킬. Cowork과 Claude Code 어디서든 동작한다.
  여러 프로젝트의 작업을 날짜/프로젝트별로 append 방식으로 기록하며 프로젝트 구별이 된다.
  사용자가 "오늘 한 일 기록", "오늘 작업 로그", "today log", "daily log", "업무 기록",
  "log today", "작업 기록해줘" 등을 말할 때 반드시 이 스킬을 사용할 것.
  퇴근 전 일일 업무 정리, 프로젝트별 작업 내용 기록, 업무 시간 트래킹에 사용한다.
---

# log-today 스킬

오늘 한 일을 대화로 수집해서 `yyyymmdd_log_today.csv` 파일로 로컬에 저장한다.
Google API 불필요 — Cowork, Claude Code 어디서든 동작한다.

## 저장 경로 결정

실행 환경에 따라 저장 경로가 다르다. 아래 순서로 경로를 결정한다:

```bash
# Cowork 환경 확인
ls /sessions/eager-ecstatic-franklin/mnt/AI_TOOLS/daily_logs/ 2>/dev/null \
  && echo "COWORK" || echo "CLAUDE_CODE"
```

| 환경 | 저장 경로 |
|------|----------|
| Cowork | `/sessions/eager-ecstatic-franklin/mnt/AI_TOOLS/daily_logs/` |
| Claude Code (Windows) | `C:/Users/user/AI_TOOLS/daily_logs/` |

폴더가 없으면 먼저 생성한다:
```bash
mkdir -p /sessions/eager-ecstatic-franklin/mnt/AI_TOOLS/daily_logs  # Cowork
# 또는
mkdir -p "C:/Users/user/AI_TOOLS/daily_logs"  # Claude Code
```

오늘 날짜 기준 파일명: `20260321_log_today.csv`

## CSV 구조

```
date,project,category,task,detail,status,hours,blocker
2026-03-21,WebApp_v2,개발,로그인 API 구현,JWT 토큰 방식 구현,🔄진행중,3,인증 서버 연동 미완
2026-03-21,MobileApp,미팅,디자인 리뷰 참석,,✅완료,1,
```

**컬럼 설명:**
- `date`: 오늘 날짜 (YYYY-MM-DD)
- `project`: 프로젝트명
- `category`: 개발 / 기획 / 미팅 / 리뷰 / 기타
- `task`: 한 일 (한 줄 요약)
- `detail`: 상세 내용 (선택)
- `status`: ✅완료 / 🔄진행중 / ⏸보류
- `hours`: 소요 시간 (숫자, 예: 2.5)
- `blocker`: 막힌 것 / 이슈 (선택)

## 작업 흐름

### Step 1: 기존 파일 확인

오늘 날짜 CSV 파일이 이미 있는지 확인한다.
있으면 → 기존 항목을 보여주고 "추가로 기록할 내용이 있으신가요?" 라고 물어본다.
없으면 → 새 파일로 시작한다.

### Step 2: 프로젝트별 작업 수집

오늘 작업한 프로젝트를 먼저 물어본 뒤, 각 프로젝트에 대해 순서대로 상세 내용을 수집한다.

사용자가 자연어로 말해도 구조화해서 해석한다:
- "로그인 API 만들었는데 토큰 연동이 안 됨, 3시간" →
  task: "로그인 API 구현", hours: 3, status: 🔄진행중, blocker: "토큰 연동 미완"
- "오전에 디자인 리뷰 끝냈어" →
  task: "디자인 리뷰", category: 미팅, hours: (모르면 질문), status: ✅완료

각 프로젝트마다 질문할 항목:
```
[{프로젝트명}] 오늘 한 일을 알려주세요:
- 한 일 (간단히):
- 완료 여부: ✅완료 / 🔄진행중 / ⏸보류
- 소요 시간 (시간):
- 막힌 것 있었나요? (없으면 생략)
```

### Step 3: 기록 전 확인

수집된 내용을 보기 좋게 요약해서 보여주고 확인받는다:

```
📋 오늘의 작업 기록 (2026-03-21)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
[WebApp_v2] 로그인 API 구현 | 개발 | 🔄진행중 | 3h | ⚠️인증 서버 연동 미완
[MobileApp] 디자인 리뷰 참석 | 미팅 | ✅완료 | 1h
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
이대로 저장할까요?
```

### Step 4: CSV 저장

확인 후 CSV 파일에 append 방식으로 저장한다.

**신규 파일인 경우** — 헤더 포함해서 생성:
```python
import csv, os
from datetime import date

today = date.today().strftime('%Y-%m-%d')
filename = date.today().strftime('%Y%m%d') + '_log_today.csv'
filepath = os.path.join(DAILY_LOGS_DIR, filename)

rows = [
    [today, 'WebApp_v2', '개발', '로그인 API 구현', 'JWT 토큰 방식 구현', '🔄진행중', 3, '인증 서버 연동 미완'],
    [today, 'MobileApp', '미팅', '디자인 리뷰 참석', '', '✅완료', 1, ''],
]

with open(filepath, 'w', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f)
    writer.writerow(['date','project','category','task','detail','status','hours','blocker'])
    writer.writerows(rows)
```

**기존 파일이 있는 경우** — 헤더 없이 append:
```python
with open(filepath, 'a', newline='', encoding='utf-8-sig') as f:
    writer = csv.writer(f)
    writer.writerows(rows)
```

위 로직을 Bash에서 python3 인라인으로 실행한다.

### Step 5: 완료 알림 및 다음 제안

```
✅ 저장 완료!
📁 {filepath}
   → {n}개 항목 기록됨

내일 할 일도 계획할까요? "plan tomorrow" 라고 말씀해 주세요.
(plan-tomorrow는 Claude Code에서 실행하면 Google Sheets/Calendar까지 자동 연동됩니다)
```

## 주의사항

- CSV는 `utf-8-sig` 인코딩을 사용한다 (Excel에서 한글이 깨지지 않도록)
- 같은 날 여러 번 실행하면 기존 파일에 append된다 (중복 없음 보장하지 않으므로 Step 1에서 반드시 기존 내용 확인)
- `hours`는 숫자만 저장 (단위 없이)
- `blocker`와 `detail`이 없으면 빈 문자열로 저장
