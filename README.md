# Family_Calendar · 우리집 보드

가족 4명이 단톡방 링크로 쓰는 **장보기 요청 · 이번 달 목표 · 월말 회고** 웹앱.

## 폴더
```
backend/        FastAPI + SQLite 서버 (프론트도 같이 제공)
  app/
    main.py       앱 시작, 라우터 등록, 알림 워커 실행
    config.py     설정 (.env 읽음)
    models.py     DB 테이블
    events.py     ★ 이벤트 기록 + 알림 규칙(RULES)
    notifier.py   알림 워커 (웹 푸시 / 로그)
    messages.py   알림 문구
    routers/      API: requests(장보기), goals(목표), retros(회고), push, common
    seed.py       가족 이름·위치 초기값
  tests/          pytest
  scripts/gen_vapid.py   웹 푸시 키 만들기
frontend/       실제 화면 (index.html, style.css, app.js, sw.js)
prototype/      디자인 실험용 파일 하나짜리 버전 (서버 없이 동작)
docs/기획.md
```

## 처음 실행 (Windows, VS Code 터미널)
```powershell
cd C:\Family_Calendar\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
- 화면: http://localhost:8000/?t=dev-token
- API 문서(직접 호출해보기): http://localhost:8000/docs
- 테스트: `python -m pytest -q`

PowerShell에서 `activate`가 막히면 한 번만:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

## 같은 와이파이의 휴대폰으로 써보기
```powershell
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
`ipconfig`로 PC의 IPv4 주소 확인 → 휴대폰에서 `http://<그 주소>:8000/?t=dev-token`
(Windows 방화벽 허용 창이 뜨면 "개인 네트워크" 허용)

## 설정 (.env)
`backend/.env.example`을 `backend/.env`로 복사해서 수정.
- `FAMILY_TOKEN`: 가족 링크 토큰. 배포 전에 꼭 긴 문자열로 바꾸기
- `VAPID_*`: 웹 푸시 키 (아래)

## 알림
- 규칙: `backend/app/events.py`의 `RULES`만 고치면 됨
- 기본은 서버 터미널에 `[알림 → 엄마] ...` 로그로 찍힘
- 실제 휴대폰 알림(웹 푸시):
  1. `python scripts/gen_vapid.py` → 출력 두 줄을 `.env`에 붙여넣고 서버 재시작
  2. 화면 오른쪽 위 이름 → 알림 "켜기"
  3. 웹 푸시는 **HTTPS 주소**(또는 localhost)에서만 동작 → 배포 후 사용
  4. 아이폰은 Safari 공유 → "홈 화면에 추가" 후 그 아이콘으로 열어야 알림 가능

## 구조 한 줄 요약
API는 데이터를 바꾸고 `events` 테이블에 기록만 한다 → 알림 워커가 그 테이블을 읽어 보낸다.
알림이 실패해도 요청 등록은 영향 없음. 나중에 워커 부분만 Redis/Kafka로 교체 가능.

## API
| 동작 | API | 이벤트 → 알림 |
|---|---|---|
| 앱 초기 정보 | `GET /api/bootstrap` | |
| 요청 목록 | `GET /api/requests?state=active\|done\|all` | |
| 요청 등록 | `POST /api/requests` | request.created → 나머지 전원 |
| 내가 살게 / 취소 | `POST /api/requests/{id}/claim`, `/unclaim` | request.claimed → 요청한 사람 |
| 샀어요 | `POST /api/requests/{id}/complete` | request.completed → 요청한 사람 |
| 요청 지우기 | `DELETE /api/requests/{id}` | 없음 |
| 이번 달 목표 | `GET /api/goals?year=&month=` | |
| 목표 등록 / 수정 | `POST /api/goals`, `PATCH /api/goals/{id}` | 없음 |
| 응원 | `POST /api/goals/{id}/cheer` | goal.cheered → 목표 주인 |
| 회고 시작 / 저장 / 목록 | `POST /api/retros/start`, `POST /api/retros`, `GET /api/retros` | retro.started → 나머지 전원 |
| 이벤트 로그 | `GET /api/events` | |
| 알림 구독 | `POST /api/push/subscribe`, `/unsubscribe` | |

모든 요청 헤더: `X-Family-Token`(가족 토큰), 쓰기는 `X-Member-Id`(누가)도 필요.

## 다음 단계
1. 집 와이파이에서 가족이 써보며 불편한 점 고치기
2. 배포(HTTPS) → 단톡방 공지에 링크
3. 웹 푸시 켜기
