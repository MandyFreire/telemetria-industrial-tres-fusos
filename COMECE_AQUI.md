# Comece aqui

Primeira vez por aqui? Calma, você não precisa entender o projeto inteiro para ver ele funcionando. São quatro níveis. Cada um roda sozinho, e você para no que quiser.

| Nível | Tempo | Precisa de | O que você vê |
|---|---|---|---|
| 1. Rodar o cenário | 10 min | Só Python | Os três sites, os três protocolos e o horário de verão, com 8 critérios conferidos |
| 2. Rodar os testes | 2 min | O mesmo do nível 1 | 34 testes passando e 19 pulados (esses precisam de banco) |
| 3. Abrir os painéis | 15 a 30 min na primeira vez | Docker | Grafana, Zabbix e a caixa de e-mail de teste no navegador |
| 4. O intruso no Modbus | 10 min | Linux ou WSL, com root | O Suricata pegando uma escrita no CLP que o SCADA achou normal |

## Nível 1. Rodar o cenário (Windows, Mac ou Linux)

1. Instale o Python 3.11 ou mais novo em [python.org](https://www.python.org/downloads/). No Windows, marque a opção "Add python.exe to PATH" na instalação.
2. Baixe o projeto. Quem usa Git faz `git clone https://github.com/MandyFreire/telemetria-industrial-tres-fusos.git`. Quem não usa clica em **Code** e depois em **Download ZIP** aqui no GitHub, e descompacta.
3. Abra um terminal dentro da pasta do projeto e crie um ambiente só para ele, para não bagunçar o Python do computador:

   Windows (PowerShell)
   ```
   py -m venv .venv
   .venv\Scripts\activate
   ```

   Mac ou Linux
   ```
   python3 -m venv .venv
   source .venv/bin/activate
   ```

4. Instale as bibliotecas e rode:
   ```
   pip install -r requirements.txt
   python run.py
   ```

Em poucos segundos aparecem oito linhas começando com `PASSOU`, de C1 a C8, e no fim `8 de 8`.

**O que acabou de acontecer.** Um CLP falou Modbus TCP, um broker recebeu MQTT, um script deixou arquivos CSV numa pasta e um servidor OPC UA entregou tudo junto, em UTC. Os bytes passaram pela rede de verdade, dentro do seu computador. Só o relógio foi acelerado, e 2 horas de operação rodam em segundos.

**Agora abra `results/antes_depois.png`.** Em cima, as três paradas do mesmo incidente aparecem espalhadas por 6 horas, porque cada site carimbou a hora do seu jeito. Embaixo, depois de normalizar, as três caem no mesmo instante, 01:30:00 UTC. O projeto inteiro existe para chegar no gráfico de baixo.

Quer saber o que cada critério confere? Está tudo em [`run.py`](run.py), escrito antes de rodar.

## Nível 2. Rodar os testes

Com o ambiente do nível 1 ainda ativo:

```
python -m pytest -q
```

O esperado é `34 passed, 19 skipped`. Os pulados conferem as consultas do Grafana e a sonda num PostgreSQL de verdade e só rodam com a variável `PG_DSN` apontando para um banco. Quem sobe o nível 3 já tem esse banco.

Uma boa porta de entrada é [`tests/test_entrada_horario_verao.py`](tests/test_entrada_horario_verao.py). Ele mostra que 01:30 do dia 28/03/2027 em Dublin é uma hora que não existe, e que o projeto recusa esse dado com erro em vez de inventar um horário.

## Nível 3. Abrir os painéis

Precisa do [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Windows ou Mac) ou do Docker Engine (Linux). Na primeira vez ele baixa as imagens do PostgreSQL, do Grafana e do Zabbix, então reserve uma conexão boa e alguns GB de disco.

```
docker compose up -d
```

Depois de alguns minutos:

| Endereço | O que é | Acesso |
|---|---|---|
| http://localhost:3000 | Grafana, com a visão geral, o supervisor do turno e o plantão | Abre direto, sem login |
| http://localhost:8081 | Zabbix | Usuário `Admin`, senha `zabbix` |
| http://localhost:8025 | Mailpit, a caixa de e-mail de teste | Abre direto. Nenhum e-mail sai do seu computador |

Para o Zabbix já vir com o template e o host, rode uma vez, com o ambiente do nível 1 ativo:

```
python zabbix/configurar.py http://localhost:8081 Admin zabbix
python zabbix/notificar.py http://localhost:8081 Admin zabbix
```

Agora vem a parte divertida. O [FALHAS.md](FALHAS.md) tem falhas prontas, cada uma com um link que abre o painel no minuto certo. Comece pela queda do WMS e pela noite de 9 horas da Irlanda.

Para desligar tudo e apagar os dados: `docker compose down -v`.

## Nível 4. O intruso no Modbus

Só em Linux, ou no Windows pelo [WSL](https://learn.microsoft.com/pt-br/windows/wsl/install), porque a captura de rede precisa de root.

```
sudo apt install suricata tcpdump
sudo "$(which python)" seguranca/teste_intruso.py
python seguranca/testar_endereco.py
```

O roteiro e o resultado estão no [README da pasta](seguranca/README.md). Spoiler: o SCADA vê uma parada comum, e o Suricata vê alguém que não devia escrevendo no CLP.

## Deu ruim?

| Sintoma | O que fazer |
|---|---|
| `python` não é reconhecido no Windows | Use `py` no lugar de `python`, ou reinstale marcando "Add python.exe to PATH" |
| O PowerShell não deixa ativar o `.venv` | Rode uma vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` e tente de novo |
| Erro de porta em uso no `run.py` | Ele usa as portas 5021 (Modbus), 1884 (MQTT) e 4841 (OPC UA). Feche o que estiver nelas ou espere alguns segundos e rode de novo |
| Erro de porta em uso no `docker compose` | Ele usa 3000, 8081 e 8025. Pare o que estiver usando essas portas |
| O Grafana abre sem dados | O serviço `carga` ainda está populando o banco. Espere um minuto e atualize a página |

## Por onde seguir

- [README.md](README.md), a visão completa, com o que cada site complica e como foi resolvido
- [ARQUITETURA.md](ARQUITETURA.md), o porquê de cada escolha, incluindo o OEE e o que mudaria numa planta de verdade
- [ALARMES.md](ALARMES.md), o que vira alarme, com que severidade e o que fazer em cada um
