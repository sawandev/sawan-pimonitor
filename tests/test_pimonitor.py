import json, os, re, socketserver, sys, threading, time
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import pytest

BASE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(BASE), str(BASE / "coletor")]
import coletor as col
from app import servidor

A, B, C, D = "a" * 64, "b" * 64, "c" * 64, "d" * 64


def escrever(raiz, arquivos):
    for nome, valor in arquivos.items():
        p = raiz / nome
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(valor)


@pytest.fixture
def pi(tmp_path, monkeypatch):
    raiz, saida = tmp_path / "raiz", tmp_path / "saida"
    saida.mkdir()
    cg = "sys/fs/cgroup/system.slice/docker-%s.scope/"
    escrever(raiz, {
        "proc/stat": "cpu 100 0 100 800 0 0 0 0\ncpu0 50 0 50 400 0 0 0 0\ncpu1 50 0 50 400 0 0 0 0\nbtime 1000\n",
        "proc/meminfo": "MemTotal: 8000 kB\nMemFree: 100 kB\nMemAvailable: 4000 kB\nSwapTotal: 500 kB\nSwapFree: 100 kB\n",
        "proc/mounts": "/dev/root / ext4 rw 0 0\n/dev/root /outra ext4 rw 0 0\n/dev/mmcblk0p1 /boot/firmware vfat rw 0 0\ntmpfs /run tmpfs rw 0 0\n",
        "proc/net/dev": "x\ny\n eth0: 1000 0 0 0 0 0 0 0 500 0\n docker0: 9999999 0 0 0 0 0 0 0 9999999 0\n",
        "proc/uptime": "500000.5 1\n", "proc/loadavg": "0.30 0.20 0.10 1/1 1\n",
        "sys/class/net/eth0/device": "", "sys/class/thermal/thermal_zone0/type": "acpitz\n", "sys/class/thermal/thermal_zone0/temp": "20000\n",
        "sys/class/thermal/thermal_zone1/type": "cpu-thermal\n", "sys/class/thermal/thermal_zone1/temp": "45500\n",
        "sys/class/hwmon/hwmon2/name": "pwmfan\n", "sys/class/hwmon/hwmon2/fan1_input": "3000\n",
        "sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq": "2400000\n",
        cg % A + "cpu.stat": "usage_usec 1000\nuser_usec 1\n", cg % A + "memory.current": "3000000\n",
        cg % A + "memory.stat": "anon 1\ninactive_file 1000000\n",
    })
    lista = [
        {"Id": A, "Names": ["/web"], "State": "running", "Status": "Up 2 days (healthy)"},
        {"Id": B, "Names": ["/caindo"], "State": "restarting", "Status": "Restarting (1)"},
        {"Id": C, "Names": ["/velho"], "State": "exited", "Status": "Exited (0)"},
        {"Id": D, "Names": ["/doente"], "State": "running", "Status": "Up 1 hour (unhealthy)"},
    ]

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            corpo = json.dumps(lista).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(corpo))); self.end_headers()
            self.wfile.write(corpo)
        def address_string(self): return ""
        def log_message(self, *a): pass

    sock = f"/tmp/pimonitor-{os.getpid()}.sock"
    Path(sock).unlink(missing_ok=True)
    srv = socketserver.ThreadingUnixStreamServer(sock, H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(col, "RAIZ", raiz)
    monkeypatch.setattr(col, "SAIDA", saida)
    monkeypatch.setattr(col, "DOCKER", sock)
    monkeypatch.setattr(col, "throttled", lambda: 0)
    yield raiz, saida
    srv.shutdown(); srv.server_close(); os.unlink(sock)


def test_leitura_completa(pi):
    raiz, saida = pi
    c = col.Coletor()
    escrever(raiz, {"proc/stat": "cpu 125 0 125 950 0 0 0 0\ncpu0 100 0 50 450 0 0 0 0\ncpu1 50 0 50 500 0 0 0 0\nbtime 1000\n"})
    c.ciclo()
    e = json.loads((saida / "estado.json").read_text())
    assert e["cpu"]["pct"] == 25 and e["cpu"]["nucleos"] == [50, 0] and e["cpu"]["ghz"] == 2.4
    assert e["memoria"]["pct"] == 50 and e["memoria"]["swap_usada"] == 400 * 1024
    assert [d["ponto"] for d in e["discos"]] == ["/"]
    assert e["temperatura"] == 45.5 and e["cooler_rpm"] == 3000 and e["ligado_ha"] == 500000
    web = next(x for x in e["containers"] if x["nome"] == "web")
    assert web["memoria"] == 2000000 and web["situacao"] == "rodando"
    assert {(a["codigo"], a["alvo"]) for a in e["avisos"]} == {("reiniciando", "caindo"), ("com_erro", "doente")}
    assert len(json.loads((saida / "historico.json").read_text())["pontos"]) == 1


def test_cpu_do_container_e_rede(pi):
    raiz, _ = pi
    c = col.Coletor(); c.ler()
    c.quando -= 2
    escrever(raiz, {f"sys/fs/cgroup/system.slice/docker-{A}.scope/cpu.stat": "usage_usec 2001000\n",
                    "proc/net/dev": "x\ny\n eth0: 5000 0 0 0 0 0 0 0 2500 0\n"})
    e = c.ler()
    web = next(x for x in e["containers"] if x["nome"] == "web")
    assert web["cpu"] == pytest.approx(100 / os.cpu_count(), rel=.05)
    assert 1900 < e["rede"]["recebe"] <= 2000


def test_docker_fora_do_ar(pi, monkeypatch):
    monkeypatch.setattr(col, "DOCKER", "/tmp/nao-existe.sock")
    e = col.Coletor().ler()
    assert e["containers"] is None and e["avisos"][0]["luz"] == "containers"


def test_historico_some_se_o_pi_reiniciou(pi):
    _, saida = pi
    pontos = [[int(time.time()), 1, 2, 3]]
    (saida / "historico.json").write_text(json.dumps({"boot": 1000, "pontos": pontos}))
    assert list(col.Coletor().pontos) == pontos
    (saida / "historico.json").write_text(json.dumps({"boot": 7, "pontos": pontos}))
    assert not col.Coletor().pontos


@pytest.mark.parametrize("muda,luz,nivel", [
    ({"temperatura": 72}, "calor", "atencao"), ({"temperatura": 81}, "calor", "grave"),
    ({"throttled": 0x80000}, "calor", "atencao"), ({"throttled": 0x50000}, "energia", "atencao"),
    ({"throttled": 0x50005}, "energia", "grave"), ({"cooler_rpm": 0, "temperatura": 65}, "calor", "grave"),
    ({"memoria": {"pct": 93}}, "memoria", "grave"), ({"discos": [{"ponto": "/", "pct": 82}]}, "disco", "atencao"),
])
def test_avisos(muda, luz, nivel):
    bom = {"temperatura": 50, "throttled": 0, "cooler_rpm": 4000, "memoria": {"pct": 50},
           "discos": [{"ponto": "/", "pct": 40}], "containers": []}
    assert col.avisos(bom) == []
    r = col.avisos({**bom, **muda})
    assert (r[0]["luz"], r[0]["nivel"]) == (luz, nivel)
    if luz == "energia": assert all(a["luz"] == "energia" or a["nivel"] == "grave" for a in r)


def test_cooler_de_pc_parado_nao_vira_aviso(pi):
    raiz, _ = pi
    escrever(raiz, {"sys/class/hwmon/hwmon2/name": "nct6775\n", "sys/class/hwmon/hwmon2/fan1_input": "0\n"})
    assert col.cooler() is None
    escrever(raiz, {"sys/class/hwmon/hwmon2/fan2_input": "900\n"})
    assert col.cooler() == 900


def test_temperatura_de_pc(pi):
    raiz, _ = pi
    escrever(raiz, {"sys/class/thermal/thermal_zone1/type": "outra\n", "sys/class/hwmon/hwmon5/name": "k10temp\n",
                    "sys/class/hwmon/hwmon5/temp1_input": "61250\n"})
    assert col.temperatura() == 61.2


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(servidor, "DADOS", tmp_path)
    monkeypatch.setattr(servidor, "CONFIG", tmp_path)
    return servidor.app.test_client(), tmp_path


def test_leitura_e_cabecalhos(site):
    w, pasta = site
    assert w.get("/api/estado").status_code == 503 and w.get("/api/health").json["coletor"] is False
    (pasta / "estado.json").write_text(json.dumps({"em": time.time()}))
    assert w.get("/api/estado").json["atrasado"] is False and w.get("/api/health").json["coletor"] is True
    (pasta / "estado.json").write_text(json.dumps({"em": time.time() - 60}))
    assert w.get("/api/estado").json["atrasado"] is True
    r = w.get("/")
    assert "script-src 'self'" in r.headers["Content-Security-Policy"] and " style=" not in r.text


def test_sem_servicos_nao_mostra_botoes(site):
    w, pasta = site
    assert 'id="servicos"' not in w.get("/").text
    (pasta / "servicos.json").write_text("isto não é json")
    assert w.get("/").status_code == 200


def test_botoes(site):
    w, pasta = site
    (pasta / "servicos.json").write_text(json.dumps([
        {"nome": "Arquivos", "icone": "nuvem", "porta": 8080, "caminho": "/x/"},
        {"nome": "Site", "icone": "meu.svg", "url": "https://example.com/"},
        {"nome": "Ruim", "url": "javascript:alert(1)"}, {"nome": "<b>Sem endereço</b>"}, "lixo"]))
    t = w.get("/", headers={"Host": "servidor.local:8096"}).text
    assert 'href="http://servidor.local:8080/x/"' in t and 'href="https://example.com/"' in t
    assert 'src="/static/icones/nuvem.svg?' in t and 'src="/icones/meu.svg?' in t
    assert "javascript:" not in t and "<b>" not in t


def test_icone_proprio_so_de_imagem(site):
    w, pasta = site
    (pasta / "icones").mkdir()
    (pasta / "icones" / "meu.svg").write_text("<svg/>")
    (pasta / "config.env").write_text("x")
    assert w.get("/icones/meu.svg").status_code == 200
    for ruim in ("config.env", "..%2fconfig.env", "../config.env"):
        assert w.get(f"/icones/{ruim}").status_code == 404


def test_idiomas_completos(site):
    w, _ = site
    assert servidor.TEXTOS["pt"].keys() == servidor.TEXTOS["en"].keys()
    assert 'lang="pt-BR"' in w.get("/", headers={"Accept-Language": "pt-BR,pt;q=0.9"}).text
    assert 'lang="en"' in w.get("/", headers={"Accept-Language": "de"}).text
    fonte = (BASE / "app/static/painel.js").read_text() + (BASE / "app/templates/painel.html").read_text()
    codigos = {"quente", "morno", "ja_quente", "cooler", "energia", "ja_energia", "memoria", "disco", "docker", "reiniciando", "com_erro"}
    usados = set(re.findall(r"\bt\('(\w+)'", fonte)) | set(re.findall(r"{{ t\.(\w+)", fonte)) | {f"aviso_{c}" for c in codigos}
    usados |= {c + s for c in re.findall(r"quantos\('(\w+)'", fonte) for s in ("", "_um")}
    assert not usados - servidor.TEXTOS["pt"].keys()


def test_exemplo_valido():
    icones = {p.stem for p in (BASE / "app/static/icones").glob("*.svg")}
    for s in json.loads((BASE / "exemplos/servicos.json").read_text()):
        assert s["icone"] in icones


@pytest.mark.parametrize("host,passa", [
    ("192.0.2.10:8096", True), ("[2001:db8::1]:8096", True), ("localhost:8096", True), ("raspberrypi", True), ("servidor.local:8096", True),
    ("pi.exemplo.ts.net:8096", True), ("site-malicioso.example", False), ("192.0.2.10.site.example:8096", False), ("local.example", False), ('"><script>', False), ("", False)])
def test_so_aceita_endereco_da_rede(tmp_path, monkeypatch, host, passa):
    monkeypatch.setattr(servidor, "DADOS", tmp_path)
    (tmp_path / "estado.json").write_text(json.dumps({"em": time.time()}))
    r = servidor.app.test_client().get("/api/estado", headers={"Host": host})
    assert r.status_code == (200 if passa else 403)
    assert r.headers["Cross-Origin-Resource-Policy"] == "same-origin"


def test_host_liberado_na_configuracao(monkeypatch):
    assert not servidor.host_permitido("painel.example.com")
    monkeypatch.setattr(servidor, "HOSTS", {"painel.example.com"})
    assert servidor.host_permitido("painel.example.com:443") and not servidor.host_permitido("outro.example.com")
