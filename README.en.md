# Sawan - PiMonitor

[Português](README.md) | **English**

A home page for your home server: car-style gauges for CPU, memory, storage and temperature, plus a button for each service you host. Made for the Raspberry Pi, it also works on other Linux servers.

![Dashboard on a computer, dark theme](docs/dark.webp)

## What it shows

- **CPU, memory, storage and temperature** gauges. Tap one to see the last hour as a chart.
- **Uptime**, as an odometer.
- **Warning lights** that only turn on when something is wrong: heat, low power, memory, disk and containers.
- **Network** and the **usage of each Docker container**.
- **Buttons for your services**, which go grey when the container stops.

Light and dark themes, phone and desktop, English and Portuguese. No account, no cloud, and no data sent anywhere.

## Requirements

- Linux with `systemd` and cgroup v2 (Raspberry Pi OS Bookworm, Debian 12, Ubuntu 22.04 or newer)
- [Docker](https://docs.docker.com/engine/install/), with your user [allowed to use it](https://docs.docker.com/engine/install/linux-postinstall/)
- Python 3.9 or newer, `git` and `curl`

The power light only appears on the Raspberry Pi, which is what reports it. On a Raspberry Pi, if container memory is missing, add `cgroup_enable=memory cgroup_memory=1` to the end of the line in `/boot/firmware/cmdline.txt` and reboot.

## Install

```bash
git clone https://github.com/sawandev/sawan-pimonitor.git
cd sawan-pimonitor
bash deploy/instalar.sh
```

It prints the dashboard address at the end. The port is the first free one from 8096 up. The installer messages are in Portuguese.

**Update:** `git pull`, then `bash deploy/instalar.sh`. Your settings are kept, and if the new version does not respond it goes back to the previous one.

**Remove:** `bash deploy/remover.sh`. This also deletes the settings folder.

## Buttons for your services

Edit `~/pimonitor/config/servicos.json` and reload the page:

```json
[
  {"nome": "Files", "icone": "nuvem", "container": "files", "porta": 8080, "caminho": "/"},
  {"nome": "My site", "icone": "site", "container": "site", "url": "https://example.com/"}
]
```

| Field | What it does |
|---|---|
| `nome` | Button label. Required |
| `porta` and `caminho` | Port and path of a service on the same server. Opens on the address you used for the dashboard |
| `url` | Full address. Use it instead of `porta` |
| `container` | Container name. The button goes grey when it is not running. Optional |
| `icone` | A built-in icon or your own file |

**Built-in icons:** `nuvem` (cloud), `fotos` (photos), `midia` (media), `fluxo` (automation), `chat`, `link`, `site`, `casa` (home), `banco` (database) and `terminal`.

**Your own icon:** put a square `.svg`, `.png`, `.webp` or `.jpg` file in `~/pimonitor/config/icones/` and use its full name, such as `"icone": "my-app.png"`.

## Settings

They live in `~/pimonitor/config/config.env`. Run the installer again after changing them.

| Option | Default | What it does |
|---|---|---|
| `PORTA` | first free from 8096 | Dashboard port |
| `ESCUTAR` | `0.0.0.0` | `0.0.0.0` listens on the network; `127.0.0.1` on the server only |
| `HOSTS` | empty | Your own domains used to open the dashboard, comma-separated. IPs, `.local`, `.lan`, `.home`, `.internal` and `.ts.net` already work |
| `NOME` | hostname | Title at the top |
| `IDIOMA` | the browser's | `pt` or `en` |
| `TEMP_ATENCAO` and `TEMP_GRAVE` | `70` and `80` | Warning and critical limits in °C, meant for the Raspberry Pi 5. On a PC, check your processor's limit |

## Security

**The dashboard has no login.** Anyone who can reach the port sees the numbers, the container names and your buttons, but cannot change anything. Use it on your home network or through a VPN. **Do not expose it to the internet** without an authenticating proxy in front.

**Firewall:** ports published by Docker usually bypass `ufw`. On a server with a public IP, use `ESCUTAR=127.0.0.1` or the VPN address.

**Other websites:** the dashboard only answers to IPs, local network names or domains listed in `HOSTS`, so a malicious site opened by someone on the network cannot read the information.

How it is built:

- The **collector** (`coletor/coletor.py`) runs on the server as a `systemd` service, under your user, and only reads. It writes the readings to `/run/pimonitor`, in memory, so it does not wear out the SD card.
- The **site** (`app/`) runs in an unprivileged, read-only container. It only sees those readings and the `config` folder, never Docker.

Found a security flaw? Use **Security > Report a vulnerability** in this repository instead of opening a public issue.

## Troubleshooting

| Symptom | Where to look |
|---|---|
| "Readings stopped" | `journalctl -u pimonitor-coletor -n 50` |
| The page does not open | `docker logs --tail 50 pimonitor-web` |
| `endereco_nao_permitido` | You used your own domain. Add it to `HOSTS` and install again |
| A button is missing | The address must start with `http://` or `https://`. The site log says which one was skipped |
| "No reading" for temperature | The server does not report that sensor, which is common on virtual machines |

## API

- `GET /api/estado`: current reading, refreshed every 2 seconds
- `GET /api/historico`: last hour, as `[time, CPU %, memory %, temperature]` points
- `GET /api/health`: whether the site and the collector are working

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest -q tests
```

The code is in Portuguese. On-screen text lives in `app/textos/`; for another language, copy `en.json`, translate it and register it in `TEXTOS` in `app/servidor.py`. Issues and pull requests are welcome in English or Portuguese.

## License

[MIT](LICENSE). The Barlow font uses the [SIL Open Font License](app/static/fontes/OFL.txt).

Independent project, not affiliated with Raspberry Pi Ltd. Raspberry Pi is a trademark of Raspberry Pi Ltd.
