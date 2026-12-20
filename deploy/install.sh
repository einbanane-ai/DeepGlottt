#!/bin/sh
# Install DeepGlottt on a Linux machine with Docker (a Raspberry Pi 5 with 8 GB, or any
# arm64/x86-64 server), from a copy of this repository on that machine:
#
#   ./deploy/install.sh                      # asks a few questions
#   ./deploy/install.sh --accounts <name>    # accounts on, <name> is the admin
#   ./deploy/install.sh --yes                # no questions: defaults (no accounts, local AI)
#
# Other options: --ai local|cloud|none (which AI the tutor uses; local downloads ~3.5 GB of
#                models and needs 8 GB of memory, cloud and none download nothing extra),
#                --no-speech (leave out pronunciation checks: ~250 MB smaller),
#                --no-models (skip the model download, e.g. when it's done),
#                --dry-run   (print the commands instead of running them).
# Running it again is safe: it keeps deploy/pi/.env (except what --ai and --no-speech
# change) and the data folder, rebuilds and restarts the app, and pulls only missing models.
set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
COMPOSE="docker compose -f $HERE/pi/compose.yaml"
ENV_FILE="$HERE/pi/.env"
PORT=8486

ASK=1
MODELS=1
DRY=0
ADMIN=""
AI=""
SPEECH=""
while [ $# -gt 0 ]; do
  case "$1" in
    --yes|-y) ASK=0 ;;
    --no-models) MODELS=0 ;;
    --no-speech) SPEECH=0 ;;
    --ai) shift; AI="${1:-}"
      case "$AI" in local|cloud|none) ;; *) echo "--ai needs local, cloud or none" >&2; exit 2 ;; esac ;;
    --dry-run) DRY=1 ;;
    --accounts) shift; ADMIN="${1:-}"; [ -n "$ADMIN" ] || { echo "--accounts needs a name" >&2; exit 2; } ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
  esac
  shift
done

say() { printf '\n\033[1m%s\033[0m\n' "$*"; }
run() {
  if [ "$DRY" = 1 ]; then echo "+ $*"; else sh -c "$*"; fi
}
ask() {  # ask "question" default → answer
  if [ "$ASK" = 0 ] || [ ! -t 0 ]; then echo "$2"; return; fi
  printf '%s [%s] ' "$1" "$2" >&2
  read -r answer
  echo "${answer:-$2}"
}
env_get() {  # env_get KEY → its value in $ENV_FILE (empty when missing)
  if [ -f "$ENV_FILE" ]; then sed -n "s/^$1=//p" "$ENV_FILE" | tail -1; fi
}
env_set() {  # env_set KEY VALUE: replace the line, or add it
  if [ "$DRY" = 1 ]; then echo "+ set $1=$2 in $ENV_FILE"; return; fi
  if grep -q "^$1=" "$ENV_FILE" 2>/dev/null; then
    tmp="$ENV_FILE.tmp"; sed "s|^$1=.*|$1=$2|" "$ENV_FILE" > "$tmp" && mv "$tmp" "$ENV_FILE"
  else
    echo "$1=$2" >> "$ENV_FILE"
  fi
}

say "1/6  Docker"
if ! command -v docker >/dev/null 2>&1 || ! docker compose version >/dev/null 2>&1; then
  if [ "$DRY" = 1 ]; then
    echo "(docker not found; carrying on because of --dry-run)"
  else
    echo "DeepGlottt runs in Docker, which isn't installed (or lacks 'docker compose')."
    echo "Install it with:  curl -fsSL https://get.docker.com | sh"
    echo "then add yourself to the docker group (sudo usermod -aG docker \$USER), log in again"
    echo "and run this script once more."
    exit 1
  fi
else
  docker compose version
fi

say "2/6  Settings (deploy/pi/.env)"
HAD_ENV=0
[ -f "$ENV_FILE" ] && HAD_ENV=1
if [ -f "$ENV_FILE" ]; then
  echo "Keeping the existing $ENV_FILE."
else
  zone="$(cat /etc/timezone 2>/dev/null || timedatectl show -p Timezone --value 2>/dev/null || true)"
  if [ -z "$zone" ] && [ -L /etc/localtime ]; then
    zone="$(readlink /etc/localtime | sed 's|.*/zoneinfo/||')"
  fi
  zone="$(ask "Time zone (for 'today' and the study plan)?" "${zone:-UTC}")"
  content="# Written by deploy/install.sh; see .env.example for what each value does.
DEEPGLOTTT_TZ=$zone
# A Mac running DeepGlottt.app (optional): its model and its Claude bridge.
DEEPGLOTTT_MAC_LLM=
DEEPGLOTTT_CLAUDE_BRIDGE=
# The app over https, needed for the microphone in the browser (optional).
DEEPGLOTTT_SECURE_URL="
  if [ "$DRY" = 1 ]; then
    echo "+ write $ENV_FILE:"; echo "$content" | sed 's/^/    /'
  else
    echo "$content" > "$ENV_FILE"
    echo "Wrote $ENV_FILE (time zone $zone)."
  fi
fi

# Which AI, and speech recognition. Older .env files predate the question: they ran local AI.
if [ "$HAD_ENV" = 1 ] && ! grep -q '^DEEPGLOTTT_AI=' "$ENV_FILE"; then
  [ -n "$AI" ] || AI=local
fi
if [ -z "$AI" ]; then
  AI="$(env_get DEEPGLOTTT_AI)"
fi
if [ -z "$AI" ]; then
  if [ "$ASK" = 1 ] && [ -t 0 ]; then
    echo
    echo "Which AI should the tutor use? (Reviews, words, forms and listening work without one.)"
    echo "  1  Local models on this machine: private and free, downloads ~3.5 GB, needs 8 GB of memory"
    echo "  2  A cloud model: add a key (OpenAI, Anthropic, Google, OpenRouter, Groq...) in the app's"
    echo "     Settings > Language models afterwards; nothing extra to download"
    echo "  3  No AI"
    case "$(ask "Choice?" "1")" in
      2|cloud) AI=cloud ;;
      3|none|no) AI=none ;;
      *) AI=local ;;
    esac
  else
    AI=local
  fi
fi
if [ -z "$SPEECH" ]; then
  SPEECH="$(env_get DEEPGLOTTT_SPEECH)"
fi
if [ -z "$SPEECH" ]; then
  SPEECH=1
  if [ "$ASK" = 1 ] && [ -t 0 ]; then
    echo
    case "$(ask "Check your pronunciation with speech recognition (~250 MB more)? y/n" "y")" in
      n|N|no) SPEECH=0 ;;
    esac
  fi
fi
case "$AI" in
  local) profiles=local-ai; pi_llm=http://ollama:11434; tutor=auto ;;
  cloud) profiles=; pi_llm=; tutor=model ;;
  none) profiles=; pi_llm=; tutor=off; MODELS=0 ;;
esac
[ "$AI" = local ] || MODELS=0
[ -f "$ENV_FILE" ] || [ "$DRY" = 1 ] || : > "$ENV_FILE"
env_set DEEPGLOTTT_AI "$AI"
env_set COMPOSE_PROFILES "$profiles"
env_set DEEPGLOTTT_PI_LLM "$pi_llm"
env_set DEEPGLOTTT_TUTOR_DEFAULT "$tutor"
env_set DEEPGLOTTT_SPEECH "$SPEECH"
echo "AI: $AI.  Speech recognition: $( [ "$SPEECH" = 1 ] && echo on || echo off )."

if [ -z "$ADMIN" ] && [ "$ASK" = 1 ] && [ -t 0 ]; then
  echo
  echo "Accounts let several people share this server, each with their own words and progress."
  echo "Without them, everyone who opens the app shares one learner."
  ADMIN="$(ask "Name of the admin account (leave empty for no accounts)?" "")"
fi

say "3/6  Building and starting DeepGlottt (the first build takes 10-20 minutes)"
mkdir -p "$ROOT/data" 2>/dev/null || true
[ "$AI" = local ] && { mkdir -p "$ROOT/ollama" 2>/dev/null || true; }
run "$COMPOSE up -d --build"
if [ "$AI" != local ]; then  # local AI chosen before: stop its containers (models stay on disk)
  run "docker rm -f deepglottt-ollama deepglottt-llm-gateway >/dev/null 2>&1 || true"
fi

say "4/6  Local models"
if [ "$MODELS" = 1 ]; then
  run "$HERE/pi/setup-models.sh"
elif [ "$AI" = local ]; then
  echo "Skipped (--no-models)."
else
  echo "None needed (AI: $AI)."
fi

say "5/6  Waiting for the app"
if [ "$DRY" = 0 ]; then
  tries=0
  until curl -fs -o /dev/null "http://127.0.0.1:$PORT/"; do
    tries=$((tries + 1))
    [ $tries -gt 120 ] && { echo "The app didn't answer after 10 minutes: docker logs deepglottt"; exit 1; }
    sleep 5
  done
  echo "Up."
fi
if [ "$AI" = local ]; then
  run "docker exec -u deepglottt deepglottt python /app/scripts/configure_local_models.py /app/data/user/settings/model_catalog.json"
elif [ "$AI" = cloud ]; then
  echo "Next: open the app, then Settings > Providers to add your key and Settings > Language models to pick a model."
fi

say "6/6  Accounts"
if [ -n "$ADMIN" ]; then
  if [ -t 0 ] && [ -z "${DEEPGLOTTT_ADMIN_PASSWORD:-}" ]; then
    run "docker exec -it -u deepglottt deepglottt python /app/scripts/accounts.py on --admin '$ADMIN'"
  else
    run "docker exec -u deepglottt -e DEEPGLOTTT_ADMIN_PASSWORD deepglottt python /app/scripts/accounts.py on --admin '$ADMIN'"
  fi
  run "docker restart deepglottt >/dev/null"
  echo "Sign in as $ADMIN, then add the others under Admin › Users."
else
  echo "Off (one shared learner). Turn them on later with:"
  echo "  docker exec -it -u deepglottt deepglottt python /app/scripts/accounts.py on --admin <name> && docker restart deepglottt"
fi

host="$(hostname 2>/dev/null || echo localhost)"
ip="$(hostname -I 2>/dev/null | awk '{print $1}')"
say "Done. Open DeepGlottt at http://$host.local:$PORT${ip:+  (or http://$ip:$PORT)}"
