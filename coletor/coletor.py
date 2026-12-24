#!/usr/bin/env python3
"""Sawan - PiMonitor: lê os recursos do servidor e grava em JSON para o painel.

Roda no próprio servidor (serviço pimonitor-coletor), só com a biblioteca padrão. Só lê, nunca altera nada.
Fica fora do container para o site não precisar de acesso ao Docker, que equivale a acesso total à máquina.
"""
import http.client
import json
import os
import socket
import subprocess
import time
from collections import deque
from pathlib import Path

RAIZ = Path(os.environ.get("PIMONITOR_RAIZ", "/"))  # os testes trocam por uma pasta falsa
SAIDA = Path(os.environ.get("PIMONITOR_SAIDA", "/run/pimonitor"))
DOCKER = os.environ.get("PIMONITOR_DOCKER", "/var/run/docker.sock")
INTERVALO = 2
PASSO_HISTORICO = 10
PONTOS = 360  # 1 hora
TEMP_ATENCAO = float(os.environ.get("TEMP_ATENCAO") or 70)
TEMP_GRAVE = float(os.environ.get("TEMP_GRAVE") or 80)
NOME = os.environ.get("NOME") or socket.gethostname()


def texto(caminho, padrao=None):
    try:
        return (RAIZ / caminho).read_text().strip()
    except OSError:
        return padrao


def numero(caminho):
    try:
        return int(texto(caminho))
    except (TypeError, ValueError):
        return None


def tempos_cpu():
    """{'cpu': (ocupado, total), 'cpu0': ...}"""
    saida = {}
    for linha in texto("proc/stat", "").splitlines():
        partes = linha.split()
        if partes and partes[0].startswith("cpu"):
            v = [int(x) for x in partes[1:9]]
            total = sum(v)
            saida[partes[0]] = (total - v[3] - v[4], total)
    return saida


def uso(antes, agora):
    total = agora[1] - antes[1]
    return round(max(0, min(100, 100 * (agora[0] - antes[0]) / total)), 1) if total > 0 else 0.0


def memoria():
    m = {}
    for linha in texto("proc/meminfo", "").splitlines():
        chave, _, resto = linha.partition(":")
        if resto.split():
            m[chave] = int(resto.split()[0]) * 1024
    total = m.get("MemTotal", 0)
    usada = total - m.get("MemAvailable", 0)
    return {
        "total": total,
        "usada": usada,
        "pct": round(100 * usada / total, 1) if total else 0,
        "swap_total": m.get("SwapTotal", 0),
        "swap_usada": m.get("SwapTotal", 0) - m.get("SwapFree", 0),
    }


def discos():
    """Cada disco uma vez só; o do sistema vem primeiro."""
    vistos, lista = set(), []
    for linha in texto("proc/mounts", "").splitlines():
        origem, ponto, tipo = linha.split()[:3]
        if not origem.startswith("/dev/") or origem in vistos or ponto.startswith("/boot") or tipo == "squashfs":
            continue
        ponto = ponto.replace("\\040", " ")
        try:
            s = os.statvfs(ponto)
        except OSError:
            continue
        usado = (s.f_blocks - s.f_bfree) * s.f_frsize
        livre = s.f_bavail * s.f_frsize
        if usado + livre == 0:
            continue
        vistos.add(origem)
        lista.append({"ponto": ponto, "usado": usado, "livre": livre, "total": usado + livre,
                      "pct": round(100 * usado / (usado + livre), 1)})
    return sorted(lista, key=lambda d: (d["ponto"] != "/", d["ponto"]))


def temperatura():
    """Sensor da CPU: zona térmica conhecida, depois os chips de PC, depois a primeira zona que existir."""
    zonas = {texto(z.relative_to(RAIZ) / "type"): z for z in sorted((RAIZ / "sys/class/thermal").glob("thermal_zone*"))}
    candidatos = [zonas[t] / "temp" for t in ("cpu-thermal", "cpu_thermal", "x86_pkg_temp", "soc-thermal", "soc_thermal") if t in zonas]
    for h in sorted((RAIZ / "sys/class/hwmon").glob("hwmon*")):
        if texto(h.relative_to(RAIZ) / "name") in ("coretemp", "k10temp", "zenpower"):
            candidatos.append(h / "temp1_input")
    candidatos += [z / "temp" for z in zonas.values()]
    for arq in candidatos:
        valor = numero(arq.relative_to(RAIZ))
        if valor is not None and 0 < valor < 150000:
            return round(valor / 1000, 1)
    return None


def cooler():
    """RPM do cooler. Parado (0) só conta no cooler oficial do Pi: em PC, entrada sem cooler também marca 0."""
    outro = None
    for arq in sorted((RAIZ / "sys/class/hwmon").glob("hwmon*/fan*_input")):
        rpm = numero(arq.relative_to(RAIZ))
        if rpm is None:
            continue
        if texto(arq.parent.relative_to(RAIZ) / "name") == "pwmfan":
            return rpm
        outro = outro or rpm or None
    return outro


def bytes_rede():
    recebido = enviado = 0
    for linha in texto("proc/net/dev", "").splitlines()[2:]:
        nome, _, resto = linha.partition(":")
        if (RAIZ / "sys/class/net" / nome.strip() / "device").exists():  # só placa de verdade
            v = resto.split()
            recebido += int(v[0])
            enviado += int(v[8])
    return recebido, enviado


def throttled():
    try:
        r = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=3)
        return int(r.stdout.strip().split("=")[1], 16)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


class ConexaoDocker(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(4)
        self.sock.connect(DOCKER)


def listar_containers():
    """None quando o Docker não responde."""
    con = ConexaoDocker("localhost")
    try:
        con.request("GET", "/containers/json?all=1")
        r = con.getresponse()
        return json.loads(r.read()) if r.status == 200 else None
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        con.close()


def consumo_container(cid):
    """(microssegundos de CPU, bytes de memória), lido do cgroup: não pesa como o docker stats."""
    for base in (f"sys/fs/cgroup/system.slice/docker-{cid}.scope", f"sys/fs/cgroup/docker/{cid}"):
        cpu = texto(f"{base}/cpu.stat")
        if cpu is None:
            continue
        micro = next((int(l.split()[1]) for l in cpu.splitlines() if l.startswith("usage_usec")), 0)
        mem = numero(f"{base}/memory.current")
        if mem is not None:
            for l in (texto(f"{base}/memory.stat", "")).splitlines():
                if l.startswith("inactive_file "):
                    mem = max(0, mem - int(l.split()[1]))
        return micro, mem
    return None, None


def por_calor(bits):
    """Bit 3 é limite de temperatura. O bit 2 (mais lento) também acende por energia fraca, o bit 0."""
    return bool(bits & 8 or (bits & 4 and not bits & 1))


def avisos(e):
    """Luzes do painel. nivel: 'atencao' ou 'grave'. O texto de cada código fica em app/textos."""
    lista = []

    def add(luz, nivel, codigo, alvo=""):
        lista.append({"luz": luz, "nivel": nivel, "codigo": codigo, "alvo": alvo})

    t, bits, rpm = e["temperatura"], e["throttled"] or 0, e["cooler_rpm"]
    if t is not None and t >= TEMP_GRAVE or por_calor(bits):
        add("calor", "grave", "quente")
    elif t is not None and t >= TEMP_ATENCAO:
        add("calor", "atencao", "morno")
    elif por_calor(bits >> 16):
        add("calor", "atencao", "ja_quente")
    if rpm == 0 and t is not None and t >= 60:
        add("calor", "grave", "cooler")
    if bits & 1:
        add("energia", "grave", "energia")
    elif bits & (1 << 16):
        add("energia", "atencao", "ja_energia")
    m = e["memoria"]["pct"]
    if m >= 85:
        add("memoria", "grave" if m >= 92 else "atencao", "memoria")
    for d in e["discos"]:
        if d["pct"] >= 80:
            add("disco", "grave" if d["pct"] >= 90 else "atencao", "disco", d["ponto"])
    if e["containers"] is None:
        add("containers", "grave", "docker")
    for c in e["containers"] or []:
        if c["situacao"] in ("reiniciando", "com_erro"):
            add("containers", "grave", c["situacao"], c["nome"])
    return sorted(lista, key=lambda a: a["nivel"] != "grave")


SITUACOES = {"running": "rodando", "restarting": "reiniciando", "paused": "pausado", "dead": "com_erro"}


class Coletor:
    def __init__(self):
        self.cpu = tempos_cpu()
        self.rede = bytes_rede()
        self.quando = time.monotonic()
        self.cont_cpu = {}
        self.bits = None
        self.proximo_lento = 0
        self.proximo_ponto = 0
        self.boot = next((int(l.split()[1]) for l in texto("proc/stat", "").splitlines()
                          if l.startswith("btime")), 0)
        self.pontos = deque(self.historico_salvo(), maxlen=PONTOS)

    def historico_salvo(self):
        try:
            h = json.loads((SAIDA / "historico.json").read_text())
            return [p for p in h["pontos"] if p[0] > time.time() - PONTOS * PASSO_HISTORICO] if h["boot"] == self.boot else []
        except (OSError, ValueError, KeyError):
            return []

    def containers(self, segundos):
        brutos = listar_containers()
        if brutos is None:
            return None
        lista, novos = [], {}
        for c in brutos:
            situacao = SITUACOES.get(c["State"], "parado")
            if situacao == "rodando" and "(unhealthy)" in c.get("Status", ""):
                situacao = "com_erro"
            micro, mem = consumo_container(c["Id"]) if c["State"] == "running" else (None, None)
            pct = None
            if micro is not None:
                novos[c["Id"]] = micro
                if c["Id"] in self.cont_cpu and segundos > 0:
                    # 100% = todos os núcleos ocupados, a mesma escala do mostrador de CPU
                    pct = round(max(0, micro - self.cont_cpu[c["Id"]]) / (segundos * 1e4 * (os.cpu_count() or 1)), 1)
            lista.append({"nome": c["Names"][0].lstrip("/"), "situacao": situacao, "cpu": pct, "memoria": mem})
        self.cont_cpu = novos
        # problema primeiro; depois por faixas de 20 MB, para a lista não ficar trocando de ordem
        return sorted(lista, key=lambda c: (c["situacao"] == "rodando", -((c["memoria"] or 0) // 20_000_000), c["nome"]))

    def ler(self):
        agora, cpu, rede = time.monotonic(), tempos_cpu(), bytes_rede()
        seg = agora - self.quando
        if agora >= self.proximo_lento:
            self.bits, self.proximo_lento = throttled(), agora + 10
        freq = numero("sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
        e = {
            "em": time.time(),
            "nome": NOME,
            "limites": {"temp_atencao": TEMP_ATENCAO, "temp_grave": TEMP_GRAVE},
            "ligado_ha": int(float(texto("proc/uptime", "0").split()[0])),
            "cpu": {
                "pct": uso(self.cpu["cpu"], cpu["cpu"]),
                "nucleos": [uso(self.cpu[n], cpu[n]) for n in sorted(cpu) if n != "cpu" and n in self.cpu],
                "ghz": round(freq / 1e6, 1) if freq else None,
                "carga": [float(x) for x in texto("proc/loadavg", "0 0 0").split()[:3]],
            },
            "memoria": memoria(),
            "discos": discos(),
            "temperatura": temperatura(),
            "cooler_rpm": cooler(),
            "throttled": self.bits,
            "rede": {"recebe": max(0, round((rede[0] - self.rede[0]) / seg)) if seg > 0 else 0,
                     "envia": max(0, round((rede[1] - self.rede[1]) / seg)) if seg > 0 else 0},
            "containers": self.containers(seg),
        }
        e["avisos"] = avisos(e)
        self.cpu, self.rede, self.quando = cpu, rede, agora
        return e

    def ciclo(self):
        e = self.ler()
        gravar("estado.json", e)
        if time.monotonic() >= self.proximo_ponto:
            self.proximo_ponto = time.monotonic() + PASSO_HISTORICO
            self.pontos.append([int(e["em"]), e["cpu"]["pct"], e["memoria"]["pct"], e["temperatura"]])
            gravar("historico.json", {"boot": self.boot, "pontos": list(self.pontos)})


def gravar(nome, dados):
    """Troca o arquivo de uma vez, para o site nunca ler pela metade. Fica na memória, não gasta o cartão."""
    tmp = SAIDA / f".{nome}.tmp"
    tmp.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")))
    tmp.chmod(0o644)
    tmp.replace(SAIDA / nome)


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    c = Coletor()
    while True:
        time.sleep(INTERVALO)
        try:
            c.ciclo()
        except Exception as erro:  # uma leitura ruim não pode derrubar o serviço
            print(f"leitura falhou: {type(erro).__name__}: {erro}", flush=True)


if __name__ == "__main__":
    main()
