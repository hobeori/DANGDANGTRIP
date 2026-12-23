# 배포 가이드

`main`에 병합하면 GitHub Actions가 테스트한 뒤 자동으로 배포합니다. 처음 한 번만 아래 순서대로 준비하면 됩니다.

| 부분 | 배포되는 곳 | 자동 배포 파일 |
|---|---|---|
| 화면 `frontend/` | GitHub Pages · <https://hobeori.github.io/DANGDANGTRIP/> | `.github/workflows/deploy-frontend.yml` |
| 서버 `backend/` | Google Cloud Run · 서울 `asia-northeast3` | `.github/workflows/deploy-backend.yml` |
| DB와 강아지 사진 | Supabase · 서울 `ap-northeast-2` | 직접 |

순서: [1. 저장소 공개](#1-저장소-공개) → [2. Supabase](#2-supabase-만들기) → [3. 설정 파일](#3-설정-파일-고치기) → [4. DB 채우기](#4-google-cloud-준비와-db-채우기) → [5. 첫 배포](#5-비밀-값-등록과-첫-배포) → [6. GitHub 연결](#6-google-cloud와-github-연결) → [7. GitHub 설정](#7-github와-카카오-설정) → [8. 자동 배포 시작](#8-main에-병합해-자동-배포-시작) → [9. 확인](#9-확인하기)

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
   - 사진 주소를 아는 사람은 누구나 볼 수 있습니다. 파일 이름은 추측할 수 없는 무작위 글자입니다.
4. **Storage의 S3 설정**(S3 Configuration)에서 S3 연결을 켜고 **New access key**를 만듭니다. Access key ID와 Secret access key를 적어 둡니다. Secret은 한 번만 보입니다.

`프로젝트REF`는 프로젝트 주소 `https://supabase.com/dashboard/project/여기`의 마지막 글자입니다.

## 3. 설정 파일 고치기

작업 브랜치의 `backend/cloudrun.env.yaml`에서 `YOUR_PROJECT_REF`를 내 값으로 바꿔 커밋합니다. GitHub 웹에서 연필 버튼으로 고쳐도 됩니다. 이 값은 비밀이 아닙니다.

```yaml
SUPABASE_URL: "https://내프로젝트REF.supabase.co"
```

## 4. Google Cloud 준비와 DB 채우기

### 요금 걱정 줄이기

1. 처음 가입하면 **무료 체험**($300, 90일)이 시작됩니다. 직접 **유료 계정으로 업그레이드하지 않으면 청구되지 않습니다.**
2. [콘솔](https://console.cloud.google.com/)에서 새 프로젝트를 만듭니다.
3. **결제 → 예산 및 알림 → 예산 만들기**에서 **지출 상한 적용**(Spend cap enforcement)을 고르고, 이 프로젝트와 Cloud Run을 지정합니다. 금액은 월 $5 정도면 됩니다. 일반 알림만 있는 예산은 서비스를 멈추지 않습니다.
4. 배포 설정에도 서버 1대 제한(`--max-instances 1`)이 들어 있습니다.

### Cloud Shell 열기

콘솔 오른쪽 위 **Cloud Shell 활성화**(`>_`)를 누릅니다. 브라우저 안의 터미널이라 Windows와 macOS에서 명령이 같습니다. **4~6단계 명령은 모두 여기에서** 실행합니다.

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

### DB 채우기

**Session pooler** 주소(`5432`)를 붙여 넣고 Enter를 누릅니다. 화면에는 보이지 않습니다.

```bash
read -rsp "Session pooler 주소: " DATABASE_URL && export DATABASE_URL && echo
```

```bash
.venv/bin/python manage.py migrate
```

```bash
.venv/bin/python manage.py load_shared_data
```

`place: 7,925건`이 보이면 정상입니다.

**예시 회원과 커뮤니티 글** (선택) — 데모 계정의 이메일과 비밀번호를 정합니다. 비밀번호는 8자 이상이고 숫자로만 만들 수 없습니다.

```bash
read -rp "데모 이메일: " DEMO_EMAIL && read -rsp "데모 비밀번호: " DEMO_PASSWORD && export DEMO_EMAIL DEMO_PASSWORD && echo
```

```bash
DEMO_WEATHER=True .venv/bin/python manage.py prepare_rehearsal
```

```bash
DEMO_WEATHER=True .venv/bin/python manage.py seed_community
```

**관리자 계정**

```bash
.venv/bin/python manage.py createsuperuser
```

끝나면 주소를 지웁니다.

```bash
unset DATABASE_URL DEMO_PASSWORD
```

## 5. 비밀 값 등록과 첫 배포

Cloud Shell을 새로 열었다면 아래 준비 명령부터 다시 실행합니다.

```bash
export PROJECT_ID=$(gcloud config get-value project)
export PROJECT_NUMBER=$(gcloud projects describe $PROJECT_ID --format='value(projectNumber)')
export RUNTIME_SA=$PROJECT_NUMBER-compute@developer.gserviceaccount.com
```

```bash
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com
```

이미지를 만들고 비밀 값을 읽을 권한을 줍니다.

```bash
for ROLE in roles/run.builder roles/secretmanager.secretAccessor; do
  gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$RUNTIME_SA" --role=$ROLE --condition=None
done
```

비밀 값 4개를 등록합니다. 첫 번째는 자동으로 만들고, 나머지는 물어볼 때 붙여 넣습니다. DB 주소는 이번에는 **Transaction pooler**(`6543`)입니다.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48), end='')" | gcloud secrets create django-secret-key --data-file=-
```

```bash
read -rsp "Transaction pooler 주소: " V && printf '%s' "$V" | gcloud secrets create database-url --data-file=-; unset V
```

```bash
read -rsp "S3 Access key ID: " V && printf '%s' "$V" | gcloud secrets create supabase-s3-access-key --data-file=-; unset V
```

```bash
read -rsp "S3 Secret access key: " V && printf '%s' "$V" | gcloud secrets create supabase-s3-secret-key --data-file=-; unset V
```

첫 배포입니다. 저장소를 만들지 물으면 `Y`를 누릅니다. 몇 분 걸립니다.

권한 오류가 나면 방금 준 권한이 아직 퍼지는 중일 수 있으니 2~3분 뒤에 다시 실행합니다.

```bash
cd ~/DANGDANGTRIP && gcloud run deploy dangdangtrip-api \
  --source backend \
  --region asia-northeast3 \
  --allow-unauthenticated \
  --env-vars-file backend/cloudrun.env.yaml \
  --update-secrets DJANGO_SECRET_KEY=django-secret-key:latest,DATABASE_URL=database-url:latest,SUPABASE_S3_ACCESS_KEY=supabase-s3-access-key:latest,SUPABASE_S3_SECRET_KEY=supabase-s3-secret-key:latest \
  --max-instances 1 --min-instances 0 \
  --cpu 1 --memory 512Mi --cpu-throttling --timeout 30
```

마지막에 나오는 **Service URL**을 적어 둡니다. 뒤에 `/api/v1/places/`를 붙여 브라우저로 열었을 때 장소 목록이 나오면 성공입니다.

오래된 이미지는 자동으로 지우게 합니다. 쌓이면 보관료가 나갑니다.

```bash
cat > ~/cleanup.json <<'JSON'
[
  {"name": "keep-recent", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 2}},
  {"name": "delete-old", "action": {"type": "Delete"}, "condition": {"tagState": "any", "olderThan": "1d"}}
]
JSON
gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy --location=asia-northeast3 --policy="$HOME/cleanup.json"
```

### 날씨와 AI 키 (선택)

키가 없어도 서비스는 열립니다. 날씨 키를 넣는 예입니다.

```bash
read -rsp "기상청 키: " V && printf '%s' "$V" | gcloud secrets create kma-service-key --data-file=-; unset V
gcloud run services update dangdangtrip-api --region asia-northeast3 --update-secrets KMA_SERVICE_KEY=kma-service-key:latest
```

AI는 같은 방법으로 `gms-key`를 만들어 `GMS_KEY=gms-key:latest`로 넣고, `backend/cloudrun.env.yaml`의 `GMS_BASE_URL`과 `LLM_MODEL`을 채웁니다.

## 6. Google Cloud와 GitHub 연결

GitHub Actions가 배포할 수 있게 합니다. 키 파일을 만들지 않고 **이 저장소의 `main`에서 실행한 작업만** 믿게 하는 방식입니다. 5단계의 준비 명령을 실행한 상태에서 이어 갑니다.

```bash
export REPO=hobeori/DANGDANGTRIP
export SA=github-deployer@$PROJECT_ID.iam.gserviceaccount.com
gcloud iam service-accounts create github-deployer
```

```bash
for ROLE in roles/run.sourceDeveloper roles/serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding $PROJECT_ID --member="serviceAccount:$SA" --role=$ROLE --condition=None
done
gcloud iam service-accounts add-iam-policy-binding $RUNTIME_SA --member="serviceAccount:$SA" --role=roles/iam.serviceAccountUser
```

```bash
gcloud iam workload-identity-pools create github --location=global
gcloud iam workload-identity-pools providers create-oidc dangdangtrip \
  --location=global --workload-identity-pool=github \
  --issuer-uri="https://token.actions.githubusercontent.com" \
  --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository" \
  --attribute-condition="assertion.repository=='$REPO' && assertion.ref=='refs/heads/main'"
gcloud iam service-accounts add-iam-policy-binding $SA \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/attribute.repository/$REPO"
```

7단계에서 넣을 값 세 개를 출력합니다.

```bash
echo "GCP_PROJECT_ID       $PROJECT_ID"
echo "GCP_SERVICE_ACCOUNT  $SA"
echo "GCP_WIF_PROVIDER     projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github/providers/dangdangtrip"
```

## 7. GitHub와 카카오 설정

저장소 **Settings**에서 설정합니다.

1. **Pages → Build and deployment → Source**: **GitHub Actions**
2. **Secrets and variables → Actions → Secrets** 탭

   | 이름 | 값 |
   |---|---|
   | `VITE_API_BASE_URL` | `https://Service_URL/api/v1` (끝에 `/`를 붙이지 않음) |
   | `VITE_KAKAO_JS_KEY` | 카카오 JavaScript 키 |

3. 같은 화면 **Variables** 탭: 6단계에서 출력한 `GCP_PROJECT_ID`, `GCP_SERVICE_ACCOUNT`, `GCP_WIF_PROVIDER`

[카카오디벨로퍼스](https://developers.kakao.com/console/app)의 **JavaScript SDK 도메인**에는 `https://hobeori.github.io`를 추가합니다. 경로는 붙이지 않습니다.

> `VITE_`로 시작하는 값은 완성된 화면 코드에 그대로 들어가 누구나 볼 수 있습니다. 진짜 비밀 값은 넣지 마세요. 카카오 키는 도메인 제한이 보호합니다.

## 8. `main`에 병합해 자동 배포 시작

작업 브랜치로 Pull Request를 만들어 `main`에 병합합니다. 저장소 **Actions** 탭에서 **Frontend**와 **Backend**가 초록색이 되면 끝입니다.

- `frontend/`를 고치면 화면만, `backend/`를 고치면 서버만 배포됩니다.
- Pull Request에서는 테스트만 하고 배포하지 않습니다.
- 다시 배포하려면 Actions에서 워크플로우를 골라 **Run workflow**를 누릅니다. Secrets만 바꿨을 때도 이렇게 합니다.

## 9. 확인하기

| 확인할 것 | 정상일 때 |
|---|---|
| <https://hobeori.github.io/DANGDANGTRIP/> | 배경 사진과 함께 홈이 열립니다 |
| [장소 찾기](https://hobeori.github.io/DANGDANGTRIP/#/places) | `검색 결과 7,925곳`과 지도가 보입니다 |
| 장소 찾기에서 새로고침 | 404 없이 같은 화면이 열립니다 |
| 회원가입 후 강아지 사진 올리기 | 새로고침해도 사진이 남아 있습니다 |
| 코스 저장 → 공유 링크 | 시크릿 창에서도 열립니다 |
| `Service URL/admin/` | 디자인이 적용된 관리자 로그인 화면이 나옵니다 |

한동안 접속이 없으면 서버가 꺼집니다. 그다음 첫 접속은 몇 초 더 걸립니다.

---

## 배포한 뒤에

**DB 구조를 바꿨을 때** — `migrate`는 자동으로 실행되지 않습니다. 병합하기 **전에** Cloud Shell에서 새 코드를 받아 4단계의 `read`(Session pooler)와 `migrate`를 실행합니다. 열을 지우는 변경은 반대로 새 코드를 먼저 배포한 뒤에 실행합니다.

**비밀 값을 바꿀 때** — 새 값을 넣고 다시 배포합니다.

```bash
read -rsp "새 값: " V && printf '%s' "$V" | gcloud secrets versions add database-url --data-file=-; unset V
```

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
| Backend 배포에서 권한 오류가 나요 | 6단계 명령을 모두 실행했는지, `GCP_WIF_PROVIDER`에 프로젝트 **번호**가 들어갔는지 확인합니다. |

**공부가 끝났을 때** — 프로젝트를 지우면 더는 요금이 생기지 않습니다. 되돌리기 어려우니 프로젝트 ID를 꼭 확인하세요. Supabase 프로젝트는 대시보드에서 따로 지웁니다.

```bash
gcloud projects delete 내_프로젝트_ID
```
