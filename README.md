# Sawan - PiMonitor

**Português** | [English](README.en.md)

Uma página inicial para o seu servidor caseiro: velocímetros de carro para CPU, memória, armazenamento e temperatura, e um botão para cada serviço que você hospeda. Feito para o Raspberry Pi, funciona também em outros servidores Linux.

![Painel no computador, tema claro](docs/light.webp)

| Tema escuro | Celular |
|---|---|
| ![Painel no tema escuro](docs/dark.webp) | <img src="docs/mobile.webp" alt="Painel no celular" width="240"> |

## O que ele mostra

- **CPU, memória, armazenamento e temperatura** em velocímetros. Toque em um deles para ver a última hora em gráfico.
- **Tempo ligado sem reiniciar**, em um hodômetro.
- **Luzes de aviso** que só acendem com problema: calor, energia fraca, memória, disco e containers.
- **Rede** e o **consumo de cada container** do Docker.
- **Botões dos seus serviços**, que apagam quando o container para.

Tema claro e escuro, celular e computador, português e inglês. Sem conta, sem nuvem e sem envio de dados para fora.

## Do que precisa

- Linux com `systemd` e cgroup v2 (Raspberry Pi OS Bookworm, Debian 12, Ubuntu 22.04 ou mais novos)
- [Docker](https://docs.docker.com/engine/install/), com o seu usuário [liberado para usar](https://docs.docker.com/engine/install/linux-postinstall/)
- Python 3.9 ou mais novo, `git` e `curl`

A luz de energia só aparece no Raspberry Pi, que é quem informa isso. No Raspberry Pi, se a memória dos containers não aparecer, acrescente `cgroup_enable=memory cgroup_memory=1` ao fim da linha de `/boot/firmware/cmdline.txt` e reinicie.

## Instalar

```bash
git clone https://github.com/sawandev/sawan-pimonitor.git
cd sawan-pimonitor
bash deploy/instalar.sh
```

No fim ele mostra o endereço do painel. A porta é a primeira livre a partir da 8096.

**Atualizar:** `git pull` e `bash deploy/instalar.sh`. A sua configuração é mantida, e se a versão nova não responder ele volta para a anterior.

**Remover:** `bash deploy/remover.sh`. Apaga também a pasta de configuração.

## Botões dos seus serviços

Edite `~/pimonitor/config/servicos.json` e recarregue a página:

```json
[
  {"nome": "Arquivos", "icone": "nuvem", "container": "arquivos", "porta": 8080, "caminho": "/"},
  {"nome": "Meu site", "icone": "site", "container": "site", "url": "https://example.com/"}
]
```

| Campo | Para que serve |
|---|---|
| `nome` | Texto do botão. Obrigatório |
| `porta` e `caminho` | Para serviço no mesmo servidor. Abre no endereço em que você abriu o painel |
| `url` | Para endereço completo. Use no lugar de `porta` |
| `container` | Nome do container. O botão apaga quando ele não está rodando. Opcional |
| `icone` | Um dos prontos ou um arquivo seu |

**Ícones prontos:** `nuvem`, `fotos`, `midia`, `fluxo`, `chat`, `link`, `site`, `casa`, `banco` e `terminal`.

**Ícone seu:** coloque um arquivo quadrado `.svg`, `.png`, `.webp` ou `.jpg` em `~/pimonitor/config/icones/` e use o nome completo, como `"icone": "meu-app.png"`.

## Configuração

Fica em `~/pimonitor/config/config.env`. Depois de mudar, rode o instalador de novo.

| Opção | Padrão | Para que serve |
|---|---|---|
| `PORTA` | primeira livre a partir de 8096 | Porta do painel |
| `ESCUTAR` | `0.0.0.0` | `0.0.0.0` abre para a rede; `127.0.0.1` só para o próprio servidor |
| `HOSTS` | vazio | Domínios próprios usados para abrir o painel, separados por vírgula. IP, `.local`, `.lan`, `.home`, `.internal` e `.ts.net` já funcionam |
| `NOME` | nome do servidor | Título no topo |
| `IDIOMA` | o do navegador | `pt` ou `en` |
| `TEMP_ATENCAO` e `TEMP_GRAVE` | `70` e `80` | Limites em °C, pensados para o Raspberry Pi 5. Em PC, consulte o limite do seu processador |

## Segurança

**O painel não tem login.** Quem alcança a porta vê os números, os nomes dos containers e os seus botões, mas não consegue alterar nada. Use na rede de casa ou por uma VPN. **Não abra para a internet** sem um proxy com autenticação na frente.

**Firewall:** portas abertas pelo Docker costumam passar por cima do `ufw`. Em um servidor com IP público, use `ESCUTAR=127.0.0.1` ou o IP da VPN.

**Visita por outro site:** o painel só responde a IP, nome de rede local ou domínio listado em `HOSTS`. Assim, um site malicioso aberto por alguém da rede não consegue ler as informações.

Como ele é montado:

- O **coletor** (`coletor/coletor.py`) roda no servidor como serviço do `systemd`, com o seu usuário, e só lê. Ele grava as leituras em `/run/pimonitor`, na memória, sem gastar o cartão SD.
- O **site** (`app/`) roda em um container sem privilégios e somente leitura. Ele só enxerga essas leituras e a pasta `config`, nunca o Docker.

Achou uma falha de segurança? Use **Security > Report a vulnerability** neste repositório, em vez de abrir uma issue pública.

## Problemas comuns

| Sintoma | O que olhar |
|---|---|
| "Leitura parada" | `journalctl -u pimonitor-coletor -n 50` |
| A página não abre | `docker logs --tail 50 pimonitor-web` |
| `endereco_nao_permitido` | Você abriu por um domínio próprio. Acrescente em `HOSTS` e instale de novo |
| Um botão não aparece | O endereço precisa começar com `http://` ou `https://`. O log do site diz qual foi ignorado |
| "Sem leitura" na temperatura | O servidor não informa esse sensor, o que é comum em máquinas virtuais |

## API

- `GET /api/estado`: leitura atual, renovada a cada 2 segundos
- `GET /api/historico`: última hora, em pontos `[horário, CPU %, memória %, temperatura]`
- `GET /api/health`: se o site e o coletor estão funcionando

## Desenvolver

```bash
pip install -r requirements.txt pytest
python -m pytest -q tests
```

O código está em português. Os textos da tela ficam em `app/textos/`; para outro idioma, copie `en.json`, traduza e registre em `TEXTOS` no `app/servidor.py`. Issues e pull requests são bem-vindos em português ou inglês.

## Licença

[MIT](LICENSE). A fonte Barlow usa a [SIL Open Font License](app/static/fontes/OFL.txt).

Projeto independente, sem vínculo com a Raspberry Pi Ltd. Raspberry Pi é marca da Raspberry Pi Ltd.
