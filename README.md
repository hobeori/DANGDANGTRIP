<div align="center">

<img src="frontend/public/dog.png" width="96" alt="댕댕트립 로고">

# 댕댕트립

**반려견과 갈 수 있는 곳만 골라 하루 일정을 짜 주는 웹 서비스**

서울 · 경기 · 인천의 장소 7,925곳에서 여행지, 식당, 카페를 찾아 하루 코스로 이어 줍니다.

![Vue](https://img.shields.io/badge/Vue_3-4FC08D?logo=vuedotjs&logoColor=white)
![Vite](https://img.shields.io/badge/Vite_8-646CFF?logo=vite&logoColor=white)
![Django](https://img.shields.io/badge/Django_5.2-092E20?logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF_3.18-A30000)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)

SSAFY 16기 관통 프로젝트 · 서울 5반 8조

[서비스 소개](#서비스-소개) · [주요 기능](#주요-기능) · [**서버 여는 방법**](#서버-여는-방법) · [데모 따라 하기](#데모-따라-하기) · [문제 해결](#문제-해결)

</div>

![댕댕트립 홈](docs/images/home.jpg)

## 서비스 소개

반려견과 외출하려면 장소마다 동반이 되는지, 실내에도 들어갈 수 있는지, 그 시간에 문을 여는지 따로 찾아봐야 합니다. 갑자기 비가 오면 처음부터 다시 찾아야 합니다.

댕댕트립은 방문 날짜와 시각, 동반 구역을 먼저 확인하고 조건에 맞는 장소로 일정을 만듭니다. 예보가 바뀌면 **카페 한 곳만 실내로 바꾸고 공원과 식당은 그대로 둘 수 있습니다.**

## 주요 기능

| 기능 | 내용 |
|---|---|
| **AI 일정 추천** | "산책하고 테라스 카페에 가고 싶어요"처럼 적으면 여행지 → 식당 → 카페 순서로 하루 일정을 제안합니다. |
| **한 곳만 바꾸기** | 저장한 코스에서 원하는 장소만 바꿉니다. 나머지 장소와 시각은 유지되고, 바꾼 뒤 되돌릴 수 있습니다. |
| **방문 시각 예보** | 기상청 예보를 읽어 비, 눈, 추위가 예상되면 실내 장소를 우선합니다. |
| **장소 찾기** | 지역과 종류로 장소를 찾고 카카오맵에서 위치를 확인합니다. 지도를 움직이면 보이는 범위의 장소로 목록과 핀이 바뀝니다. |
| **준비물 안내** | 장소 규정과 강아지 크기에 맞는 준비물을 모아 보여 줍니다. |
| **커뮤니티** | 다른 보호자의 코스를 날짜만 골라 담고, 다녀온 장소에 후기를 남깁니다. |

회원가입 없이도 추천을 받을 수 있습니다. 로그인하면 보던 일정을 그대로 이어서 저장합니다.

| 추천 일정과 지도 | 장소 찾기 |
|---|---|
| ![추천 일정](docs/images/course.jpg) | ![장소 찾기](docs/images/places.jpg) |

![커뮤니티](docs/images/community.jpg)

### 추천은 이렇게 만들어집니다

1. **거르기** · 동반 금지, 휴무, 영업 종료, 거리 초과, 구역이 맞지 않는 장소를 서버가 먼저 뺍니다.
2. **점수 매기기** · 선호 활동 30, 날씨 25, 거리 20, 후기 15, 정보 신뢰도 10의 비중으로 계산합니다.
3. **AI가 고르기** · AI는 통과한 후보 안에서만 고릅니다. 서버가 결과를 다시 검사하며, AI가 응답하지 않으면 점수순으로 추천합니다.

## 기술 구성

```mermaid
flowchart LR
    U[브라우저] --> V[Vue 3 화면<br>127.0.0.1:5173]
    V --> D[Django API<br>127.0.0.1:8000]
    V --> K[카카오맵]
    D --> S[(SQLite)]
    D --> W[기상청 예보]
    D --> G[SSAFY GMS<br>AI 추천]
```

| 폴더 | 내용 |
|---|---|
| `frontend/` | Vue 3, Vite, Pinia, Vue Router |
| `backend/` | Django, DRF. 회원, 강아지, 장소, 코스, 날씨, AI, 커뮤니티 |
| `backend/fixtures/` | 장소 7,925곳과 동반 규정, 준비물 |
| `docs/ERD.dbml` | DB 구조([dbdiagram.io](https://dbdiagram.io)에 붙여 넣으면 그림으로 볼 수 있습니다) |

---

## 서버 여는 방법

처음 쓰는 컴퓨터 기준입니다. **화면(Vue)과 서버(Django)를 터미널 두 개에서 각각 켭니다.** 명령은 한 줄씩 복사해 실행하세요.

- [0. 프로그램 설치](#0-프로그램-설치)
- [1. 코드 받기](#1-코드-받기)
- [2. 키 준비하기](#2-키-준비하기)
- [3. Django 설치와 설정](#3-django-설치와-설정)
- [4. 데모 DB 만들기](#4-데모-db-만들기)
- [5. Django 켜기](#5-django-켜기)
- [6. Vue 설정하고 켜기](#6-vue-설정하고-켜기)
- [7. 잘 열렸는지 확인하기](#7-잘-열렸는지-확인하기)

### 0. 프로그램 설치

| 프로그램 | 버전 | 받는 곳 |
|---|---|---|
| Git | 최신 | [git-scm.com](https://git-scm.com/downloads) |
| Python | 3.11 이상 | [python.org](https://www.python.org/downloads/) |
| Node.js | 24 LTS(24.12 이상) 또는 22.18 이상의 22 버전 | [nodejs.org](https://nodejs.org/) |

Windows에서 Python 설치 화면에 **Add python.exe to PATH**가 보이면 체크하세요. 설치가 끝나면 터미널을 새로 엽니다. Windows는 **PowerShell**, macOS는 **터미널** 앱을 씁니다.

### 1. 코드 받기

```sh
git clone https://github.com/dldudwnsdlek/Dang_Dang_Trip.git
```

```sh
cd Dang_Dang_Trip
```

### 2. 키 준비하기

지도, 날씨, AI는 외부 서비스라 키가 필요합니다. **키가 없어도 서버는 열리므로** 먼저 3번으로 넘어가고 나중에 채워도 됩니다.

| 기능 | 넣을 곳 | 키가 없으면 |
|---|---|---|
| 지도 · 카카오맵 | `frontend/.env`의 `VITE_KAKAO_JS_KEY` | 지도 대신 장소 목록을 보여 줍니다 |
| 날씨 · 기상청 | `backend/.env`의 `KMA_SERVICE_KEY` | 날씨를 빼고 추천합니다. 시연용 예보는 키 없이 됩니다 |
| AI · SSAFY GMS | `backend/.env`의 `GMS_KEY`, `GMS_BASE_URL`, `LLM_MODEL` | 점수순으로 추천합니다. AI로 바꾸기 대신 '다른 곳 보기'를 씁니다 |

> [!IMPORTANT]
> 실제 키가 든 `.env` 파일은 이 저장소에 없습니다. 팀원은 기존 컴퓨터의 `backend/.env`와 `frontend/.env`를 USB처럼 안전한 방법으로 옮겨 같은 자리에 넣으면 됩니다. GitHub에는 올리지 마세요.

<details>
<summary><b>카카오맵 키 발급하기</b></summary>

1. [카카오디벨로퍼스](https://developers.kakao.com/console/app)에 로그인하고 앱을 만듭니다.
2. **앱 → 플랫폼 키 → JavaScript 키**로 들어가 키를 복사합니다. REST API 키가 아니라 **JavaScript 키**입니다.
3. 같은 키의 **JavaScript SDK 도메인**에 아래 두 주소를 등록합니다.
   - `http://127.0.0.1:5173`
   - `http://localhost:5173`
4. 콘솔에 카카오맵 사용 설정이 있으면 켭니다.

자세한 내용은 [카카오맵 API 가이드](https://apis.map.kakao.com/web/guide/)에 있습니다.

</details>

<details>
<summary><b>기상청 키 발급하기</b></summary>

1. [공공데이터포털](https://www.data.go.kr/)에 가입하고 로그인합니다.
2. 아래 두 서비스에서 각각 **활용신청**을 누릅니다. 날짜에 따라 둘 다 쓰므로 모두 신청해야 합니다.
   - [기상청 단기예보 조회서비스](https://www.data.go.kr/data/15084084/openapi.do)
   - [기상청 중기예보 조회서비스](https://www.data.go.kr/data/15059468/openapi.do)
3. 마이페이지에서 **일반 인증키**를 복사합니다. Encoding과 Decoding 중 어느 것을 넣어도 됩니다.

발급 직후에는 키가 바로 동작하지 않을 수 있습니다.

</details>

<details>
<summary><b>AI(SSAFY GMS) 키 넣기</b></summary>

SSAFY에서 발급받은 GMS 키를 `GMS_KEY`에 넣습니다. `GMS_BASE_URL`에는 호출 주소에서 `/chat/completions` 앞까지, `LLM_MODEL`에는 사용할 모델 이름을 적습니다. 추천을 받을 때 GMS 크레딧이 사용됩니다.

</details>

### 3. Django 설치와 설정

**첫 번째 터미널**에서 `Dang_Dang_Trip` 폴더에 있는 상태로 시작합니다.

**Windows (PowerShell)**

```powershell
cd backend
```

```powershell
py -m venv .venv
```

```powershell
.venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
copy .env.example .env
```

**macOS**

```sh
cd backend
```

```sh
python3 -m venv .venv
```

```sh
.venv/bin/python -m pip install -r requirements.txt
```

```sh
cp .env.example .env
```

> 이미 쓰던 `.env`를 옮겨 왔다면 마지막 복사 명령은 건너뛰세요. 덮어쓰면 키가 지워집니다. 대신 아래 표의 항목이 없으면 직접 추가합니다.

이제 `backend/.env`를 메모장이나 VS Code로 열어 아래 값을 채웁니다.

| 항목 | 넣을 값 |
|---|---|
| `DJANGO_SECRET_KEY` | 아래 명령으로 나온 긴 글자 |
| `DJANGO_DB_NAME` | `demo.sqlite3` |
| `DEMO_WEATHER` | `True` |
| `DEMO_EMAIL` | 데모 로그인에 쓸 이메일. 비우면 `rehearsal@example.test` |
| `DEMO_PASSWORD` | 직접 정한 8자 이상의 비밀번호. 숫자로만 만들 수 없습니다 |
| `KMA_SERVICE_KEY`, `GMS_...` | 준비한 키. 없으면 비워 둡니다 |

```powershell
# Windows · DJANGO_SECRET_KEY 만들기
.venv\Scripts\python -c "import secrets; print(secrets.token_urlsafe(48))"
```

```sh
# macOS · DJANGO_SECRET_KEY 만들기
.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 4. 데모 DB 만들기

DB 파일은 저장소에 없고, 아래 명령이 `backend/demo.sqlite3`를 새로 만듭니다. **처음 한 번만 하면 됩니다.** 위에서 `DJANGO_DB_NAME`과 `DEMO_WEATHER`를 바꾸고 저장했는지 먼저 확인하세요.

**Windows (PowerShell)**

```powershell
.venv\Scripts\python manage.py migrate
```

```powershell
.venv\Scripts\python manage.py loaddata places.json policies.json supplies.json
```

```powershell
.venv\Scripts\python manage.py prepare_rehearsal
```

```powershell
.venv\Scripts\python manage.py seed_community
```

**macOS**

```sh
.venv/bin/python manage.py migrate
```

```sh
.venv/bin/python manage.py loaddata places.json policies.json supplies.json
```

```sh
.venv/bin/python manage.py prepare_rehearsal
```

```sh
.venv/bin/python manage.py seed_community
```

| 명령 | 만들어지는 것 |
|---|---|
| `migrate` | 빈 DB와 표 |
| `loaddata` | 장소 7,925곳, 동반 규정, 준비물 |
| `prepare_rehearsal` | 로그인할 수 있는 데모 회원, 강아지 콩이(5kg)와 보리(15kg), 지난 코스 1개 |
| `seed_community` | 예시 회원 10명, 바로 담는 코스 10개, 추천 코스 6개, 장소 후기 25개 |

예시 회원의 글은 팀이 쓴 연습용 글이며 실제 방문 기록이 아닙니다.

### 5. Django 켜기

```powershell
# Windows
.venv\Scripts\python manage.py runserver 127.0.0.1:8000
```

```sh
# macOS
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

`Starting development server at http://127.0.0.1:8000/`이 나오면 성공입니다. **이 터미널은 닫지 말고 그대로 둡니다.**

### 6. Vue 설정하고 켜기

**두 번째 터미널**을 새로 열어 `Dang_Dang_Trip` 폴더로 이동한 뒤 실행합니다.

**Windows (PowerShell)**

```powershell
cd frontend
```

```powershell
npm.cmd ci
```

```powershell
copy .env.example .env
```

**macOS**

```sh
cd frontend
```

```sh
npm ci
```

```sh
cp .env.example .env
```

쓰던 `frontend/.env`를 옮겨 왔다면 여기서도 복사 명령은 건너뜁니다. 지도를 보려면 `frontend/.env`의 `VITE_KAKAO_JS_KEY=` 뒤에 카카오 JavaScript 키를 넣고 저장합니다. 그다음 화면을 켭니다.

```powershell
# Windows
npm.cmd run dev -- --host 127.0.0.1 --strictPort
```

```sh
# macOS
npm run dev -- --host 127.0.0.1 --strictPort
```

브라우저에서 **<http://127.0.0.1:5173>** 을 엽니다.

### 7. 잘 열렸는지 확인하기

| 확인할 것 | 정상일 때 |
|---|---|
| **서버** | [장소 찾기](http://127.0.0.1:5173/#/places)에 `검색 결과 7,925곳`이 보입니다 |
| **지도** | 장소 찾기 오른쪽에 카카오맵과 종류 아이콘이 나타납니다 |
| **날씨** | 홈에서 일정을 추천받으면 아래에 시각별 날씨가 나옵니다 |
| **데모 DB** | [커뮤니티](http://127.0.0.1:5173/#/community)에 코스와 후기가 보입니다 |
| **로그인** | `DEMO_EMAIL`과 `DEMO_PASSWORD`로 로그인하면 내 강아지에 콩이와 보리가 있습니다 |

### 실제 날씨와 시연용 날씨 바꾸기

`backend/.env`의 `DEMO_WEATHER`를 바꾸고 Django를 다시 켭니다. DB는 그대로 씁니다.

| 값 | 날씨 | 쓰는 때 |
|---|---|---|
| `DEMO_WEATHER=True` | 시연용 예보. 맑음 8℃로 시작하고, 저장한 코스에서 비로 바꾸는 버튼이 생깁니다 | 발표와 연습 |
| `DEMO_WEATHER=False` | 실제 기상청 예보. `KMA_SERVICE_KEY`가 필요합니다 | 평소 사용 |

기상청 키가 동작하는지 확인하는 명령입니다. `backend` 폴더에서 실행합니다.

```powershell
# Windows
.venv\Scripts\python manage.py check_integrations --live --only kma
```

```sh
# macOS
.venv/bin/python manage.py check_integrations --live --only kma
```

`kma · 응답 확인`이 나오면 정상입니다.

### 끄기와 다시 켜기

끌 때는 두 터미널에서 각각 `Ctrl + C`를 누릅니다. 다음부터는 설치 없이 [5번](#5-django-켜기) 명령을 `backend`에서, [6번](#6-vue-설정하고-켜기)의 마지막 명령을 `frontend`에서 실행하면 됩니다.

`git pull`로 새 코드를 받은 뒤에는 `backend`에서 3번의 `pip install`과 4번의 `migrate`를, `frontend`에서 `npm ci`를 한 번씩 다시 실행합니다.

## 배포하기

`main`에 병합하면 GitHub Actions가 화면은 GitHub Pages에, 서버는 Google Cloud Run에 배포합니다. DB는 Supabase를 씁니다. 처음 준비하는 방법은 [배포 가이드](docs/DEPLOY.md)에 있습니다.

## 데모 따라 하기

`DEMO_WEATHER=True`로 켠 상태에서 진행합니다. 3번에는 GMS 키가 필요합니다.

1. 홈에서 날짜와 지역을 고르고 **AI 일정 추천받기**를 누릅니다. **자세히 보고 저장하기**에서 로그인하고 코스를 저장합니다.
2. 저장한 코스에서 **시연 · 오후 비로 전환**을 누릅니다. 14시 예보가 비, 3℃로 바뀝니다.
3. "공원과 식당은 그대로 두고 카페만 실내로 바꿔 줘"라고 요청합니다. 카페만 바뀌고 나머지는 유지됩니다. 반경 안에 조건에 맞는 실내 카페가 없으면 기존 일정을 지키고 이유를 알려 줍니다.
4. **내 코스 → 지난 코스**에서 후기를 씁니다. 콩이와 보리를 함께 고를 수 있습니다.

## 문제 해결

| 증상 | 해결 방법 |
|---|---|
| `py`를 찾을 수 없다고 나와요 | 터미널을 새로 열어 보세요. 그래도 안 되면 `py` 대신 `python`을 씁니다. |
| 화면은 열리는데 장소가 안 나와요 | 첫 번째 터미널에서 Django가 켜져 있는지, [4번](#4-데모-db-만들기)의 `loaddata`를 실행했는지 확인합니다. |
| 지도가 안 보여요 | JavaScript 키인지, 카카오에 `http://127.0.0.1:5173`을 등록했는지 확인합니다. `.env`를 바꿨다면 Vue를 다시 켭니다. |
| 날씨가 안 나와요 | 기상청 단기예보와 중기예보를 모두 신청했는지 확인합니다. 급하면 `DEMO_WEATHER=True`로 바꿉니다. |
| `별도 시연 DB를 지정하고…`라고 나와요 | `backend/.env`에서 `DJANGO_DB_NAME=demo.sqlite3`, `DJANGO_DEBUG=True`, `DEMO_WEATHER=True`인지 확인합니다. |
| 데모 비밀번호를 바꾸고 싶어요 | 이미 만든 계정에는 `.env`를 바꿔도 적용되지 않습니다. `manage.py changepassword 데모이메일`을 실행합니다. |
| 포트가 이미 사용 중이라고 나와요 | 전에 켠 서버가 남아 있습니다. 그 터미널에서 `Ctrl + C`로 끄고 다시 켭니다. |
| AI가 잠시 안 돼요 | 추천과 AI 바꾸기는 합쳐서 1분에 3번, AI 바꾸기는 코스마다 하루 5번까지입니다. 서비스 전체로 하루 300번을 넘게 부르면 자정까지 점수순으로 추천합니다. |

## 테스트

```sh
# backend 폴더 · Windows는 .venv\Scripts\python
.venv/bin/python -m pytest
```

```sh
# frontend 폴더 · Windows는 npm.cmd
npm run test:unit -- --run
```

2026년 12월 23일 macOS의 새 폴더에서 백엔드 359개, 프론트엔드 228개를 모두 통과했습니다.

## 데이터와 사진 출처

- 장소: 한국문화정보원, 식품의약품안전처, 서울시, 행정안전부, 한국관광공사 공공데이터와 팀 수집 자료를 함께 씁니다. [출처와 정리 방법](backend/data/README.md)
- 날씨: 기상청 단기예보와 중기예보 · 지도: 카카오맵
- 홈 배경: 제주 안돌오름 비밀의 숲, ⓒ한국관광콘텐츠랩-라이브스튜디오, 공공누리 제1유형([원본](https://conlab.visitkorea.or.kr/TAP/hub/photoKoreaLibrary/detail.do?contentId=eswtIa)).

영업시간과 동반 규정은 바뀔 수 있으니 방문 전에 장소에 확인해 주세요.

## 팀

| 이름 | 담당 |
|---|---|
| 구희철 | PM, 데이터, 인증, 장소와 코스 API, 날씨, 추천, AI |
| 이영준 | Vue 화면, 지도, UX, 후기, 발표 자료 |
