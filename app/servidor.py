"""Sawan - PiMonitor: só mostra o que o coletor grava. Não acessa o Docker nem altera nada."""
import ipaddress
import json
import os
import re
import time
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_from_directory

BASE = Path(__file__).resolve().parent
DADOS = Path(os.environ.get("PIMONITOR_DADOS", "/dados"))
CONFIG = Path(os.environ.get("PIMONITOR_CONFIG", "/config"))
IDIOMA = os.environ.get("IDIOMA", "")  # pt ou en; vazio segue o navegador
VERSAO = (BASE.parent / "VERSION").read_text().strip()
TEXTOS = {i: json.loads((BASE / "textos" / f"{i}.json").read_text(encoding="utf-8")) for i in ("pt", "en")}
HOSTS = {h.strip().lower() for h in os.environ.get("HOSTS", "").split(",") if h.strip()}  # nomes extras aceitos
NOMES_LOCAIS = (".local", ".lan", ".home", ".home.arpa", ".internal", ".ts.net")
LIMITE_ATRASO = 15  # segundos sem leitura nova até avisar

app = Flask(__name__)


def host_permitido(host):
    """Só IP, nome de rede local ou nome liberado. Impede que um site da internet aponte o domínio
    dele para este servidor e leia o painel pelo navegador de quem está na rede (DNS rebinding)."""
    nome = re.sub(r":\d+$", "", host).strip("[]").lower().rstrip(".")
    try:
        ipaddress.ip_address(nome)
        return True
    except ValueError:
        pass
    if not re.fullmatch(r"[a-z0-9-]+(\.[a-z0-9-]+)*", nome):
        return False
    return "." not in nome or nome.endswith(NOMES_LOCAIS) or nome in HOSTS


@app.before_request
def conferir_host():
    if not host_permitido(request.headers.get("Host", "")):
        return jsonify(erro="endereco_nao_permitido"), 403


def idioma():
    if IDIOMA in TEXTOS:
        return IDIOMA
    return request.accept_languages.best_match(["en", "pt", "pt-BR", "pt-PT"], "en")[:2]


def servicos():
    """Botões da tela, lidos de servicos.json. Entrada com endereço inválido é ignorada."""
    try:
        lista = json.loads((CONFIG / "servicos.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as erro:
        app.logger.error("servicos.json não pôde ser lido: %s", erro)
        return []
    host = request.host.rsplit(":", 1)[0]
    if not re.fullmatch(r"[A-Za-z0-9.-]+", host):
        host = "localhost"
    saida = []
    for s in lista if isinstance(lista, list) else []:
        if not isinstance(s, dict) or not s.get("nome"):
            continue
        if isinstance(s.get("porta"), int):
            url = f"http://{host}:{s['porta']}/{str(s.get('caminho', '')).lstrip('/')}"
        else:
            url = str(s.get("url", ""))
        if not re.match(r"https?://", url):
            app.logger.error("serviço ignorado, endereço inválido: %s", s["nome"])
            continue
        icone = str(s.get("icone") or "site")
        proprio = "." in icone
        saida.append({
            "nome": s["nome"], "url": url, "container": s.get("container", ""),
            "icone": f"/icones/{icone}" if proprio else f"/static/icones/{icone}.svg",
        })
    return saida


def ler(nome):
    try:
        return json.loads((DADOS / nome).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def idade(estado):
    return max(0, time.time() - estado["em"]) if estado else None


@app.get("/")
def inicio():
    return render_template("painel.html", versao=VERSAO, servicos=servicos(), t=TEXTOS[idioma()])


@app.get("/icones/<nome>")
def icone_proprio(nome):
    if not re.fullmatch(r"[\w-]+\.(svg|png|webp|jpg)", nome):
        abort(404)
    return send_from_directory(CONFIG / "icones", nome)


@app.get("/api/estado")
def estado():
    dados = ler("estado.json")
    if not dados:
        return jsonify(erro="sem_leitura"), 503
    dados["idade"] = round(idade(dados), 1)
    dados["atrasado"] = dados["idade"] > LIMITE_ATRASO
    return jsonify(dados)


@app.get("/api/historico")
def historico():
    return jsonify(ler("historico.json") or {"boot": None, "pontos": []})


@app.get("/api/health")
def health():
    atraso = idade(ler("estado.json"))
    return jsonify(ok=True, versao=VERSAO, coletor=atraso is not None and atraso <= LIMITE_ATRASO)


@app.after_request
def cabecalhos(resposta):
    resposta.headers["Content-Security-Policy"] = (
        "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    )
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["Cross-Origin-Resource-Policy"] = "same-origin"  # outro site não descobre o painel pelas imagens
    resposta.headers["Referrer-Policy"] = "no-referrer"
    resposta.headers["X-Robots-Tag"] = "noindex"
    if resposta.mimetype in ("application/json", "text/html"):
        resposta.headers["Cache-Control"] = "no-store"
    return resposta
