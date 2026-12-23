#!/usr/bin/env bash
# 댕댕트립 서버를 Google Cloud Run에 처음 배포하는 스크립트. Google Cloud Shell에서 실행해요.
#
#   bash scripts/cloud-setup.sh         처음 준비와 첫 배포 (중간에 멈추면 다시 실행해도 돼요)
#   bash scripts/cloud-setup.sh keys    기상청·AI 키 넣기
#
# 비밀 값은 화면, 명령 기록, 파일에 남기지 않고 Secret Manager로만 보내요.
set -euo pipefail
cd "$(dirname "$0")/.."

SERVICE=dangdangtrip-api
REGION=asia-northeast3
REPO_ID=1508370625     # hobeori/DANGDANGTRIP. 이름은 남이 다시 쓸 수 있지만 번호는 바뀌지 않아요
OWNER_ID=184951356     # hobeori
VENV="${VENV:-$HOME/.dangdangtrip-venv}"

step() { printf '\n\033[1;32m▶ %s\033[0m\n' "$*"; }
die() { printf '\n\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }
yes_no() { local a; read -rp "$1 [y/N] " a; [[ $a == [yY]* ]]; }
ask_secret() { # 결과는 REPLY에. 입력한 글자는 보이지 않아요
  read -rsp "$1: " REPLY
  echo
  REPLY="${REPLY//[$'\r\n\t ']/}"
}
# 방금 만든 계정과 권한은 퍼지는 데 시간이 걸려서 몇 번 다시 해 봐요
retry() {
  local n
  for n in 1 2 3 4 5; do
    "$@" >/dev/null && return 0
    echo "  잠시 뒤 다시 해 볼게요 ($n/5)"
    sleep "${RETRY_WAIT:-15}"
  done
  die "명령을 마치지 못했어요: $1 $2 $3"
}

PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
[[ -n $PROJECT_ID && $PROJECT_ID != "(unset)" ]] || die "먼저 실행하세요: gcloud config set project 내_프로젝트_ID"
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"
RUN_SA="dangdangtrip-run@$PROJECT_ID.iam.gserviceaccount.com"
BUILD_SA="dangdangtrip-build@$PROJECT_ID.iam.gserviceaccount.com"
DEPLOY_SA="github-deployer@$PROJECT_ID.iam.gserviceaccount.com"

secret_exists() { gcloud secrets describe "$1" >/dev/null 2>&1; }
save_secret() { # save_secret 이름 값. 서버 계정에는 이 비밀 하나만 읽을 권한을 줘요
  if secret_exists "$1"; then
    printf '%s' "$2" | gcloud secrets versions add "$1" --data-file=- >/dev/null
  else
    printf '%s' "$2" | gcloud secrets create "$1" --replication-policy=automatic --data-file=- >/dev/null
  fi
  allow_secret "$1"
}
allow_secret() {
  retry gcloud secrets add-iam-policy-binding "$1" \
    --member="serviceAccount:$RUN_SA" --role=roles/secretmanager.secretAccessor
  echo "  $1 저장됨"
}
make_account() {
  gcloud iam service-accounts describe "$1@$PROJECT_ID.iam.gserviceaccount.com" >/dev/null 2>&1 ||
    gcloud iam service-accounts create "$1" --display-name="$2"
}
project_role() {
  retry gcloud projects add-iam-policy-binding "$PROJECT_ID" \
    --member="serviceAccount:$1" --role="$2" --condition=None
}

if [[ ${1:-} == keys ]]; then
  step "API 키 넣기 (건너뛰려면 그냥 Enter)"
  updates=()
  ask_secret "기상청 인증키"
  if [[ -n $REPLY ]]; then save_secret kma-service-key "$REPLY"; updates+=(KMA_SERVICE_KEY=kma-service-key:latest); fi
  ask_secret "GMS 키"
  if [[ -n $REPLY ]]; then save_secret gms-key "$REPLY"; updates+=(GMS_KEY=gms-key:latest); fi
  [[ ${#updates[@]} -gt 0 ]] || die "넣은 키가 없어요."
  gcloud run services update "$SERVICE" --region "$REGION" --update-secrets "$(IFS=,; echo "${updates[*]}")" --quiet
  echo "키를 넣었어요. AI를 쓰려면 backend/cloudrun.env.yaml의 GMS_BASE_URL과 LLM_MODEL도 채우세요."
  exit 0
fi
[[ $# -eq 0 ]] || die "사용법: bash scripts/cloud-setup.sh [keys]"

echo "Google Cloud 프로젝트: $PROJECT_ID"
echo "결제 → 예산 및 알림에서 Cloud Run 지출 상한을 먼저 만들어 두는 것을 추천해요."
yes_no "이 프로젝트에 배포할까요?" || die "멈췄어요. 아무것도 바꾸지 않았어요."

step "1/6 필요한 기능 켜기"
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
  secretmanager.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com

step "2/6 역할마다 계정을 나누고 꼭 필요한 권한만 주기"
make_account dangdangtrip-run "Cloud Run server"
make_account dangdangtrip-build "Image build"
make_account github-deployer "GitHub Actions deploy"
project_role "$BUILD_SA" roles/run.builder
project_role "$DEPLOY_SA" roles/run.sourceDeveloper
project_role "$DEPLOY_SA" roles/serviceusage.serviceUsageConsumer
for sa in "$RUN_SA" "$BUILD_SA"; do
  retry gcloud iam service-accounts add-iam-policy-binding "$sa" \
    --member="serviceAccount:$DEPLOY_SA" --role=roles/iam.serviceAccountUser
done

step "3/6 비밀 값을 Secret Manager에 저장하기 (입력한 글자는 보이지 않아요)"
if secret_exists django-secret-key; then allow_secret django-secret-key
else save_secret django-secret-key "$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"; fi

if secret_exists database-url && ! yes_no "DB 주소가 이미 있어요. 새로 넣을까요?"; then allow_secret database-url
else
  while true; do
    ask_secret "Supabase Transaction pooler 주소 (비밀번호까지 넣은 것)"
    if [[ $REPLY == *"["* || $REPLY == *"]"* ]]; then echo "  [YOUR-DATABASE-PASSWORD]를 대괄호까지 지우고 실제 비밀번호로 바꿔 주세요."
    elif [[ $REPLY =~ ^postgres(ql)?://[^:@/]+:[^@/]+@[a-z0-9.-]+\.pooler\.supabase\.com:6543/[a-z]+(\?.*)?$ ]]; then break
    else echo "  postgresql://...:비밀번호@....pooler.supabase.com:6543/postgres 형식이 아니에요. 비밀번호의 특수문자도 확인하세요."; fi
  done
  save_secret database-url "$REPLY"
fi
for row in "supabase-s3-access-key|S3 Access key ID" "supabase-s3-secret-key|S3 Secret access key"; do
  name="${row%%|*}" label="${row#*|}"
  if secret_exists "$name" && ! yes_no "$label가 이미 있어요. 새로 넣을까요?"; then allow_secret "$name"; continue; fi
  REPLY=""
  while [[ -z $REPLY ]]; do ask_secret "$label"; done
  save_secret "$name" "$REPLY"
done
unset REPLY

step "4/6 DB에 표와 장소 자료 넣기"
[[ -x $VENV/bin/python ]] || python3 -m venv "$VENV"
"$VENV/bin/python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' || die "Python 3.11 이상이 필요해요."
"$VENV/bin/python" -m pip install --quiet --disable-pip-version-check -r backend/requirements.txt
# 긴 작업은 같은 주소의 5432 포트(Session pooler)로 해요. 이 괄호 밖으로는 주소가 나가지 않아요
(
  cd backend
  DATABASE_URL="$(gcloud secrets versions access latest --secret=database-url | sed 's/\.pooler\.supabase\.com:6543/.pooler.supabase.com:5432/')"
  export DATABASE_URL
  python="$VENV/bin/python"
  "$python" manage.py migrate
  if [[ $("$python" manage.py shell -v 0 -c 'from places.models import Place; print(Place.objects.exists())' | tail -1) == True ]]; then
    echo "  장소 자료가 이미 있어서 그대로 뒀어요."
  else
    "$python" manage.py load_shared_data
  fi
  if yes_no "예시 회원과 커뮤니티 글도 넣을까요? (데모 계정이 하나 만들어져요)"; then
    read -rp "데모 이메일: " DEMO_EMAIL
    while true; do
      ask_secret "데모 비밀번호 (12자 이상)"
      [[ ${#REPLY} -ge 12 ]] && break
      echo "  누구나 접속하는 서버라 12자 이상으로 정해 주세요."
    done
    export DEMO_EMAIL DEMO_PASSWORD="$REPLY" DEMO_WEATHER=True
    "$python" manage.py prepare_rehearsal
    "$python" manage.py seed_community
  fi
)

step "5/6 Cloud Run에 배포하기 (몇 분 걸려요)"
gcloud run deploy "$SERVICE" --source backend --region "$REGION" --allow-unauthenticated \
  --build-service-account "projects/$PROJECT_ID/serviceAccounts/$BUILD_SA" \
  --service-account "$RUN_SA" \
  --env-vars-file backend/cloudrun.env.yaml \
  --update-secrets DJANGO_SECRET_KEY=django-secret-key:latest,DATABASE_URL=database-url:latest,SUPABASE_S3_ACCESS_KEY=supabase-s3-access-key:latest,SUPABASE_S3_SECRET_KEY=supabase-s3-secret-key:latest \
  --max-instances 1 --min-instances 0 --cpu 1 --memory 512Mi --cpu-throttling --timeout 30 --quiet

policy="$(mktemp)"
cat >"$policy" <<'JSON'
[
  {"name": "keep-recent", "action": {"type": "Keep"}, "mostRecentVersions": {"keepCount": 2}},
  {"name": "delete-old", "action": {"type": "Delete"}, "condition": {"tagState": "any", "olderThan": "1d"}}
]
JSON
gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy \
  --location="$REGION" --policy="$policy" >/dev/null || echo "  오래된 이미지 자동 삭제는 설정하지 못했어요. 배포에는 문제없어요."
rm -f "$policy"

step "6/6 GitHub의 main에서만 배포할 수 있게 연결하기 (키 파일 없음)"
gcloud iam workload-identity-pools describe github --location=global >/dev/null 2>&1 ||
  gcloud iam workload-identity-pools create github --location=global
condition="assertion.repository_id=='$REPO_ID' && assertion.repository_owner_id=='$OWNER_ID' && assertion.ref=='refs/heads/main'"
gcloud iam workload-identity-pools providers describe dangdangtrip \
  --location=global --workload-identity-pool=github >/dev/null 2>&1 ||
  retry gcloud iam workload-identity-pools providers create-oidc dangdangtrip \
    --location=global --workload-identity-pool=github \
    --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping=google.subject=assertion.sub,attribute.repository_id=assertion.repository_id \
    --attribute-condition="$condition"
pool="projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/github"
retry gcloud iam service-accounts add-iam-policy-binding "$DEPLOY_SA" \
  --role=roles/iam.workloadIdentityUser \
  --member="principalSet://iam.googleapis.com/$pool/attribute.repository_id/$REPO_ID"

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
code="$(curl -s -o /dev/null -w '%{http_code}' --max-time 60 "$URL/api/v1/places/" || true)"
[[ $code == 200 ]] && step "서버가 정상으로 응답했어요" ||
  printf '\n\033[1;33m! 서버 응답이 %s예요. 로그를 확인하세요: gcloud run services logs read %s --region %s --limit 50\033[0m\n' "$code" "$SERVICE" "$REGION"

cat <<TEXT

GitHub 저장소 → Settings → Secrets and variables → Actions 에 넣을 값 (비밀 값이 아니에요)

[Secrets]
  VITE_API_BASE_URL    $URL/api/v1

[Variables]
  GCP_PROJECT_ID       $PROJECT_ID
  GCP_SERVICE_ACCOUNT  $DEPLOY_SA
  GCP_WIF_PROVIDER     $pool/providers/dangdangtrip
TEXT
