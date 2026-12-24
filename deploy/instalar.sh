#!/usr/bin/env bash
# Instala ou atualiza o PiMonitor. Pode rodar de novo sem problema; a pasta config é preservada.
# Só mexe no que é dele: ~/pimonitor, o container pimonitor-web e o serviço pimonitor-coletor.
set -euo pipefail

ORIGEM="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJ="$HOME/pimonitor"
CONFIG="$PROJ/config"
WEB="pimonitor-web"
SERVICO="pimonitor-coletor"
UNIDADE="/etc/systemd/system/$SERVICO.service"
TAG="$(date +%Y%m%d-%H%M%S)"

passo() { echo; echo "==> $*"; }
falha() { echo "ERRO: $*" >&2; exit 1; }
valor() { sed -n "s/^$1=//p" "$CONFIG/config.env" | tail -n 1 | tr -d '\r'; }

passo "1. Conferências"
[ "$(id -u)" != 0 ] || falha "rode com o seu usuário, sem sudo."
[ "$ORIGEM" != "$PROJ" ] && [ "$ORIGEM" != "$PROJ/app" ] || falha "baixe o projeto em outra pasta: $PROJ é onde ele fica instalado."
for c in docker python3 curl systemctl ss; do command -v "$c" >/dev/null || falha "falta o programa $c."; done
docker info >/dev/null 2>&1 || falha "o usuário $(whoami) não consegue usar o Docker. Veja https://docs.docker.com/engine/install/linux-postinstall/"

mkdir -p "$CONFIG/icones"
if [ ! -f "$CONFIG/config.env" ]; then
  usadas="$(ss -ltnH | awk '{print $4}' | sed 's/.*://' | sort -u)"
  porta=8096
  while grep -qx "$porta" <<<"$usadas"; do porta=$((porta + 1)); done
  sed "s/^PORTA=.*/PORTA=$porta/" "$ORIGEM/config.exemplo.env" > "$CONFIG/config.env"
fi
[ -f "$CONFIG/servicos.json" ] || echo "[]" > "$CONFIG/servicos.json"
chmod 755 "$PROJ" "$CONFIG" "$CONFIG/icones"
chmod 644 "$CONFIG/config.env" "$CONFIG/servicos.json"
python3 -m json.tool "$CONFIG/servicos.json" >/dev/null || falha "$CONFIG/servicos.json tem um erro de escrita. Confira vírgulas e aspas."
PORTA="$(valor PORTA)"
ESCUTAR="$(valor ESCUTAR)"
ESCUTAR="${ESCUTAR:-0.0.0.0}"
[[ "$PORTA" =~ ^[0-9]+$ ]] || falha "PORTA inválida em $CONFIG/config.env."
[[ "$ESCUTAR" =~ ^[0-9.]+$ ]] || falha "ESCUTAR inválido em $CONFIG/config.env."
echo "porta: $PORTA"

passo "2. Montando a versão $(cat "$ORIGEM/VERSION")"
docker build -q -t "$WEB:$TAG" "$ORIGEM"

passo "3. Leitor de recursos (pode pedir a sua senha)"
rm -rf "$PROJ/app.antigo"
[ ! -d "$PROJ/app" ] || mv "$PROJ/app" "$PROJ/app.antigo"
mkdir -p "$PROJ/app"
cp -R "$ORIGEM/coletor" "$ORIGEM/deploy" "$ORIGEM/VERSION" "$PROJ/app/"
grupos=""
for g in docker video; do if getent group "$g" >/dev/null; then grupos="$grupos$g "; fi; done
sed -e "s|@USUARIO@|$(whoami)|" -e "s|@PASTA@|$PROJ|" -e "s|@GRUPOS@|${grupos% }|" "$ORIGEM/deploy/$SERVICO.service" | sudo tee "$UNIDADE" >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable "$SERVICO"
sudo systemctl restart "$SERVICO"

passo "4. Site"
ANTERIOR="$(docker inspect --format '{{.Image}}' "$WEB" 2>/dev/null || true)"
subir() {
  docker rm -f "$WEB" >/dev/null 2>&1 || true
  docker run -d --name "$WEB" --restart unless-stopped \
    -p "$ESCUTAR:$PORTA:8000" -v /run/pimonitor:/dados:ro -v "$CONFIG:/config:ro" \
    -e "IDIOMA=$(valor IDIOMA)" -e "HOSTS=$(valor HOSTS)" \
    --security-opt no-new-privileges:true --read-only --tmpfs /tmp --cap-drop ALL \
    --memory 128m --pids-limit 50 \
    --log-opt max-size=5m --log-opt max-file=2 "$1" >/dev/null
}
subir "$WEB:$TAG"

local_ip="$ESCUTAR"
[ "$local_ip" != 0.0.0.0 ] || local_ip=127.0.0.1
ok=0
for _ in $(seq 1 30); do
  saude="$(curl -fsS "http://$local_ip:$PORTA/api/health" 2>/dev/null || true)"
  if [[ "$saude" == *'"coletor":true'* ]]; then ok=1; break; fi
  sleep 2
done
if [ "$ok" != 1 ]; then
  echo "O painel não respondeu em 60 segundos. Últimas mensagens:"
  docker logs --tail 20 "$WEB" 2>&1 || true
  sudo journalctl -u "$SERVICO" -n 20 --no-pager || true
  if [ -n "$ANTERIOR" ] && [ -d "$PROJ/app.antigo" ]; then
    echo "Voltando para a versão anterior."
    rm -rf "$PROJ/app"; mv "$PROJ/app.antigo" "$PROJ/app"
    sudo systemctl restart "$SERVICO"
    subir "$ANTERIOR"
  fi
  falha "instalação não concluída."
fi
docker tag "$WEB:$TAG" "$WEB:latest"
docker images "$WEB" --format '{{.Tag}}' | { grep -E '^[0-9]{8}-[0-9]{6}$' || true; } | sort -r | tail -n +4 \
  | while read -r t; do docker rmi "$WEB:$t" >/dev/null 2>&1 || true; done
rm -rf "$PROJ/app.antigo"

[ "$ESCUTAR" != 0.0.0.0 ] || local_ip="$(hostname -I | awk '{print $1}')"
echo
echo "PAINEL NO AR / DASHBOARD IS UP: http://$local_ip:$PORTA"
echo "Botões dos serviços / service buttons: $CONFIG/servicos.json"
