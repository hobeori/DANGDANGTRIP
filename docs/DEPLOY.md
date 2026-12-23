# 배포 가이드

`main`에 병합하면 GitHub Actions가 테스트한 뒤 자동으로 배포합니다. 처음 한 번만 아래 순서대로 준비하면 됩니다.

| 부분 | 배포되는 곳 | 자동 배포 파일 |
|---|---|---|
| 화면 `frontend/` | GitHub Pages · <https://hobeori.github.io/DANGDANGTRIP/> | `.github/workflows/deploy-frontend.yml` |
| 서버 `backend/` | Google Cloud Run · 서울 `asia-northeast3` | `.github/workflows/deploy-backend.yml` |
| DB와 강아지 사진 | Supabase · 서울 `ap-northeast-2` | 직접 |

순서: [1. 저장소 공개](#1-저장소-공개) → [2. Supabase](#2-supabase-만들기) → [3. 설정 파일](#3-설정-파일-확인하기) → [4. Google Cloud](#4-google-cloud-준비) → [5. 첫 배포](#5-스크립트로-첫-배포하기) → [6. GitHub 설정](#6-github와-카카오-설정) → [7. 자동 배포 시작](#7-main에-병합해-자동-배포-시작) → [8. 확인](#8-확인하기)

> [!IMPORTANT]
> 비밀번호, DB 주소, 키는 GitHub 파일에 적지 않습니다. Google Cloud의 Secret Manager에만 넣습니다.
> `backend/.env`에 `DATABASE_URL`을 적어 두지도 마세요. 연습하던 명령이 실제 서비스 DB를 바꾸게 됩니다.

---

## 1. 저장소 공개

GitHub 무료 플랜은 공개 저장소에서만 Pages를 쓸 수 있습니다. 코드, 커밋한 사람의 이름과 이메일, 수집한 사진 주소가 공개되니 **팀원 동의를 먼저 받으세요.**

저장소 → **Settings → General** → 맨 아래 **Danger Zone → Change visibility → Public**

비공개로 두려면 GitHub Pro가 필요합니다.

## 2. Supabase 만들기

1. [supabase.com](https://supabase.com/dashboard)에서 **New project**를 누릅니다.
   - Region: **Northeast Asia (Seoul)**
   - Database Password: **영문과 숫자로만** 길게 만들고 따로 적어 둡니다. 특수문자가 들어가면 주소에 넣을 때 변환해야 합니다.
   - **Data API는 끕니다.** 켜 두면 Django를 거치지 않고 표를 읽는 통로가 생깁니다. 이미 만들었다면 프로젝트 설정의 API(Data API) 화면에서 끕니다.
2. 위쪽 **Connect** 버튼을 눌러 주소 두 개를 복사합니다. `[YOUR-PASSWORD]`를 1번의 비밀번호로 바꿉니다.

   | 이름 | 포트 | 쓰는 곳 |
   |---|---|---|
   | **Transaction pooler** | `6543` | Cloud Run 서버 |
   | **Session pooler** | `5432` | `migrate`와 자료 넣기 |

   ```text
   postgresql://postgres.프로젝트REF:비밀번호@....pooler.supabase.com:6543/postgres
   ```
3. **Storage → New bucket**에서 사진 보관함을 만듭니다.
   - 이름: `dog-photos`, **Public bucket: 켜기**
   - 파일 크기 제한 3MB, 허용 형식 `image/jpeg, image/png, image/webp`
   - 사진 주소를 아는 사람은 누구나 볼 수 있습니다. 파일 이름은 추측할 수 없는 무작위 글자입니다.
4. **Storage의 S3 설정**(S3 Configuration)에서 S3 연결을 켜고 **New access key**를 만듭니다. Access key ID와 Secret access key를 적어 둡니다. Secret은 한 번만 보입니다.

`프로젝트REF`는 프로젝트 주소 `https://supabase.com/dashboard/project/여기`의 마지막 글자입니다.

## 3. 설정 파일 확인하기

`backend/cloudrun.env.yaml`의 `SUPABASE_URL`이 내 프로젝트 주소인지 확인합니다. 비밀이 아닌 값만 적는 파일입니다.

## 4. Google Cloud 준비

### 요금 걱정 줄이기

1. 처음 가입하면 **무료 체험**($300, 90일)이 시작됩니다. 직접 **유료 계정으로 업그레이드하지 않으면 청구되지 않습니다.**
2. [콘솔](https://console.cloud.google.com/)에서 새 프로젝트를 만듭니다.
3. **결제 → 예산 및 알림 → 예산 만들기**에서 **지출 상한 적용**(Spend cap enforcement)을 고르고, 이 프로젝트와 Cloud Run을 지정합니다. 금액은 월 $5 정도면 됩니다. 일반 알림만 있는 예산은 서비스를 멈추지 않습니다.
4. 배포 설정에도 서버 1대 제한(`--max-instances 1`)이 들어 있습니다.

### Cloud Shell 열기

콘솔 오른쪽 위 **Cloud Shell 활성화**(`>_`)를 누릅니다. 브라우저 안의 터미널이라 Windows와 macOS에서 명령이 같습니다. **명령은 모두 여기에서** 실행합니다.

```bash
gcloud config set project 내_프로젝트_ID
```

```bash
git clone -b claude/compassionate-wright-htymvo https://github.com/hobeori/DANGDANGTRIP.git
```

```bash
cd ~/DANGDANGTRIP/backend && python3 --version
```

Python이 3.11 이상이면 계속합니다.

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
```

## 5. 스크립트로 첫 배포하기

아래 명령 하나가 비밀 값 저장, DB 채우기, 첫 배포, GitHub 연결까지 합니다. 중간에 멈추면 **같은 명령을 다시 실행**하면 됩니다.

```bash
cd ~/DANGDANGTRIP && bash scripts/cloud-setup.sh
```

물어보는 것은 세 가지입니다. 입력한 글자는 화면에 보이지 않습니다.

1. **Transaction pooler 주소** (`6543`, 비밀번호까지 넣은 것)
2. **S3 Access key ID**와 **Secret access key**
3. 예시 회원과 커뮤니티 글을 넣을지 (선택)

마지막에 출력되는 값은 6단계에서 GitHub에 넣습니다. 비밀 값이 아닙니다.

스크립트가 계정을 셋으로 나눠 꼭 필요한 권한만 줍니다.

| 계정 | 할 수 있는 일 |
|---|---|
| `dangdangtrip-run` (서버) | 등록한 비밀 값 읽기만 |
| `dangdangtrip-build` | 이미지 만들기만 |
| `github-deployer` | 배포만. 이 저장소의 `main`에서 실행한 작업만 쓸 수 있고 키 파일이 없습니다 |

### 날씨와 AI 키 넣기 (나중에)

키가 없어도 서비스는 열립니다. 준비되면 실행하세요. 없는 키는 Enter로 건너뜁니다.

```bash
cd ~/DANGDANGTRIP && bash scripts/cloud-setup.sh keys
```

AI를 쓰려면 `backend/cloudrun.env.yaml`의 `GMS_BASE_URL`과 `LLM_MODEL`도 채웁니다.

## 6. GitHub와 카카오 설정

저장소 **Settings**에서 설정합니다.

1. **Pages → Build and deployment → Source**: **GitHub Actions**
2. **Secrets and variables → Actions → Secrets** 탭

   | 이름 | 값 |
   |---|---|
   | `VITE_API_BASE_URL` | `https://Service_URL/api/v1` (끝에 `/`를 붙이지 않음) |
   | `VITE_KAKAO_JS_KEY` | 카카오 JavaScript 키 |

3. 같은 화면 **Variables** 탭: 5단계에서 출력한 `GCP_PROJECT_ID`, `GCP_SERVICE_ACCOUNT`, `GCP_WIF_PROVIDER`

[카카오디벨로퍼스](https://developers.kakao.com/console/app)의 **JavaScript SDK 도메인**에는 `https://hobeori.github.io`를 추가합니다. 경로는 붙이지 않습니다.

> `VITE_`로 시작하는 값은 완성된 화면 코드에 그대로 들어가 누구나 볼 수 있습니다. 진짜 비밀 값은 넣지 마세요. 카카오 키는 도메인 제한이 보호합니다.

## 7. `main`에 병합해 자동 배포 시작

작업 브랜치로 Pull Request를 만들어 `main`에 병합합니다. 저장소 **Actions** 탭에서 **Frontend**와 **Backend**가 초록색이 되면 끝입니다.

- `frontend/`를 고치면 화면만, `backend/`를 고치면 서버만 배포됩니다.
- Pull Request에서는 테스트만 하고 배포하지 않습니다.
- 다시 배포하려면 Actions에서 워크플로우를 골라 **Run workflow**를 누릅니다. Secrets만 바꿨을 때도 이렇게 합니다.

## 8. 확인하기

| 확인할 것 | 정상일 때 |
|---|---|
| <https://hobeori.github.io/DANGDANGTRIP/> | 배경 사진과 함께 홈이 열립니다 |
| [장소 찾기](https://hobeori.github.io/DANGDANGTRIP/#/places) | `검색 결과 7,925곳`과 지도가 보입니다 |
| 장소 찾기에서 새로고침 | 404 없이 같은 화면이 열립니다 |
| 회원가입 후 강아지 사진 올리기 | 새로고침해도 사진이 남아 있습니다 |
| 코스 저장 → 공유 링크 | 시크릿 창에서도 열립니다 |
| `Service URL/admin/` | **404가 나와야 정상입니다.** 관리자 화면은 인터넷에 열지 않습니다 |

한동안 접속이 없으면 서버가 꺼집니다. 그다음 첫 접속은 몇 초 더 걸립니다.

---

## 배포한 뒤에

아래 두 작업은 Cloud Shell에서 DB에 직접 연결합니다. 먼저 준비 명령을 실행합니다. 주소를 화면에 보여 주지 않고 가져옵니다.

```bash
cd ~/DANGDANGTRIP/backend && git pull && export DATABASE_URL="$(gcloud secrets versions access latest --secret=database-url | sed 's/:6543/:5432/')"
```

**DB 구조를 바꿨을 때** — `migrate`는 자동으로 실행되지 않습니다. 병합하기 **전에** 새 코드가 있는 브랜치로 옮겨 실행합니다. 열을 지우는 변경은 반대로 새 코드를 먼저 배포한 뒤에 실행합니다.

```bash
~/.dangdangtrip-venv/bin/python manage.py migrate
```

**관리자 화면이 필요할 때** — Cloud Shell에서만 잠깐 켭니다. 계정이 없으면 `createsuperuser`로 먼저 만듭니다. 웹 미리보기(포트 8080)를 열고 주소 뒤에 `/admin/`을 붙입니다. 미리보기는 본인 Google 계정으로만 열립니다.

```bash
DJANGO_ALLOWED_HOSTS='*' ~/.dangdangtrip-venv/bin/python manage.py runserver 8080
```

끝나면 `Ctrl + C`로 끄고 주소를 지웁니다.

```bash
unset DATABASE_URL
```

**비밀 값을 바꿀 때** — `cloud-setup.sh`를 다시 실행해 새로 넣겠다고 답합니다. 유출이 의심되면 Supabase나 발급처에서 **기존 값을 먼저 폐기**하세요.


**오류 로그 보기**

```bash
gcloud run services logs read dangdangtrip-api --region asia-northeast3 --limit 50
```

| 증상 | 확인할 것 |
|---|---|
| 화면이 하얗게 나와요 | 저장소 이름과 `frontend/vite.config.js`의 `base`가 대소문자까지 같은지 확인합니다. |
| 콘솔에 CORS 오류가 나와요 | `cloudrun.env.yaml`의 `CORS_ALLOWED_ORIGINS`에 경로 없이 주소만 있는지 확인합니다. 서버 오류일 때도 이렇게 보일 수 있으니 로그도 봅니다. |
| 서버가 400을 돌려줘요 | `DJANGO_ALLOWED_HOSTS`에 접속한 주소가 있는지 확인합니다. |
| 서버가 켜지지 않아요 | 로그에 `...를 설정하세요`가 있으면 그 비밀 값이 빠진 것입니다. |
| DB에 연결되지 않아요 | `database-url`이 6543 포트의 Transaction pooler 주소이고 비밀번호가 맞는지 확인합니다. Supabase 무료 프로젝트는 오래 쓰지 않으면 멈추니 대시보드에서 다시 켭니다. |
| 사진만 올라가지 않아요 | `SUPABASE_URL`, 보관함 이름 `dog-photos`, S3 키를 확인합니다. |
| Backend의 배포가 Skipped예요 | Variables에 `GCP_PROJECT_ID`가 있는지 확인합니다. |
| Backend 배포에서 권한 오류가 나요 | `cloud-setup.sh`를 다시 실행하고, Variables 세 값이 출력과 같은지 확인합니다. |

## 보안 점검표

- [ ] Google, GitHub, Supabase 계정에 모두 **2단계 인증**을 켰다
- [ ] GitHub **Settings → Advanced Security**에서 Secret scanning과 **Push protection**을 켰다
- [ ] GitHub **Settings → Rules**에서 `main`은 Pull Request와 테스트 통과가 있어야 병합되게 했다
- [ ] 카카오 JavaScript SDK 도메인에 우리 주소만 있다
- [ ] Supabase Data API가 꺼져 있다
- [ ] Cloud Run 지출 상한이 있다
- [ ] DB 주소와 키를 적어 둔 메모를 지웠다

**공부가 끝났을 때** — 프로젝트를 지우면 더는 요금이 생기지 않습니다. 되돌리기 어려우니 프로젝트 ID를 꼭 확인하세요. Supabase 프로젝트는 대시보드에서 따로 지웁니다.

```bash
gcloud projects delete 내_프로젝트_ID
```
