# Um intruso no Modbus de São Paulo

O Modbus TCP não tem senha: quem alcança a porta do CLP lê e escreve. Este teste põe o [Suricata](https://suricata.io), um IDS gratuito, para vigiar a rede do CLP simulado, e compara o que o SCADA e o Suricata veem do mesmo ataque.

## O cenário

| Quem | Endereço | O que faz |
|---|---|---|
| Gateway legítimo | 127.0.0.1 | Lê os 17 registradores do CLP a cada 0,5 s. Nunca escreve |
| Intruso simulado | 127.0.0.2 | Lê o mapa, escreve 0 no registrador de estado e zera a velocidade |

A ordem é operação, parada normal feita pelo CLP, volta e ataque. A parada normal serve de comparação.

## Resultado

Rodado em 29/12/2026 com o Suricata 7.0.3 do Ubuntu 24.04. Os critérios foram escritos antes, em [`teste_intruso.py`](teste_intruso.py). Saída completa em [`resultado.json`](resultado.json).

| | Critério | Medido |
|---|---|---|
| S1 | O que o gateway grava depois do ataque é igual ao de uma parada normal | igual: velocidade 0, estado 0, contador parado, qualidade GOOD |
| S2 | O Suricata dispara as três regras durante o ataque | as três, todas com origem em 127.0.0.2 |
| S3 | Nenhum alerta com origem no gateway | zero, na operação e na parada normal |

| Regra | Alertas |
|---|---|
| Cliente fora da lista falando com o CLP | 1 |
| Escrita de host não autorizado | 2, uma por escrita |
| Escrita no registrador de estado | 1 |

## A pista que virou alarme

Numa parada de verdade o CLP carimba a hora em `ultima_parada`. O intruso não mexeu nesse registrador, então o estado foi a zero com o carimbo da parada anterior. Este teste mostrou que o dado para perceber já existia e ninguém olhava.

Agora o gateway grava o carimbo, a sonda compara os dois e o Zabbix abre [Parada sem carimbo do CLP](../ALARMES.md#parada-sem-carimbo-do-clp). Num Zabbix 7.0 real, em 29/12/2026:

| Hora (UTC) | O que aconteceu | Alarme |
|---|---|---|
| 11:08:01 | Parada normal, com carimbo, por 1 min | Não abriu |
| 11:10:30 | O intruso zera o estado | Abriu às 11:11:00, com e-mail ao plantão |
| 11:12:30 | O ataque é desfeito | Fechou às 11:22:30, depois dos 10 min de retenção |

Com o modo ao vivo no ar, `docker compose exec simulador python seguranca/intruso.py` repete o ataque e `--desfazer` devolve o estado.

## O endereço da regra conta a partir de 1

O estado está no registrador 4, no protocolo e no código. No Suricata a regra é `address 5`, porque ele numera a partir de 1, como diz a [documentação](https://docs.suricata.io/en/suricata-7.0.3/rules/modbus-keyword.html). `address 4` carrega sem erro e não dispara nesta escrita: ela vigia o registrador 3, que é parte do contador de caixas.

[`testar_endereco.py`](testar_endereco.py) relê a captura do ataque com uma regra por forma:

| Forma | Dispara na escrita do estado? |
|---|---|
| `address 4` | não |
| `address 5` | sim |
| `address 5, value 0` | sim |
| `address >3` | sim, mas pega também do registrador 3 em diante |

## Rodar

Linux, com root para capturar em `lo`. Dura uns 30 s.

```
sudo apt install suricata tcpdump
pip install -r requirements.txt
sudo "$(which python)" seguranca/teste_intruso.py
python seguranca/testar_endereco.py
```

O segundo script usa a [`captura.pcap`](captura.pcap), que também abre no Wireshark (decodifique a porta 5020 como Modbus).

## Limites

- O Suricata aqui só alerta. Ele não bloqueou nada: as escritas entraram no CLP.
- As três regras foram escritas para esta rede e dependem da lista de endereços em [`suricata.yaml`](suricata.yaml). Não vêm prontas.
- Um intruso que use o endereço do gateway escapa das regras 1 e 2. A regra 3 vale para qualquer origem, mas só foi testada com o intruso, e uma leitura feita desse endereço não dispara nada.
- Tudo roda numa máquina só, com o intruso em outro endereço de loopback. Numa planta, o Suricata precisa receber o tráfego por uma porta espelhada do switch.
- O CLP simulado obedece ao registrador de estado, por isso a escrita para o sorter. Num CLP real, depende do programa: muitos reescrevem o estado a cada varredura.
- O alarme do carimbo não vê um intruso que escreva também uma hora de parada falsa. O Suricata vê.
- O teste não faz parte da integração contínua, porque precisa de root e do Suricata instalado.
