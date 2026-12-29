# Arquitetura

Complemento do [README](README.md). Lá está o que o projeto mostra e como rodar. Aqui está por que ele foi montado assim.

1. [Hierarquia e nomes](#1-hierarquia-e-nomes)
2. [Caminho do dado](#2-caminho-do-dado)
3. [Tabelas](#3-tabelas)
4. [Turno](#4-turno)
5. [OEE](#5-oee)
6. [Painéis em três níveis](#6-painéis-em-três-níveis)
7. [Quem alarma o quê](#7-quem-alarma-o-quê)
8. [Segurança](#8-segurança)
9. [O que muda em produção](#9-o-que-muda-em-produção)

## 1. Hierarquia e nomes

Três sites, um sorter por site. A tag segue `site/equipamento/sinal`, por exemplo `irlanda/sorter01/velocidade`. A ordem vai do maior para o menor, como na hierarquia da ISA-95, só que com menos níveis: não há área nem linha, porque cada site tem um equipamento só.

| Sinal | Unidade | Observação |
|---|---|---|
| `velocidade` | m/s | Convertida na entrada, de pés por minuto na Irlanda e de metros por minuto no México |
| `caixas_total` | caixas | Contador que só cresce. É a prova usada para achar dado congelado |
| `estado` | 0 ou 1 | Parado ou rodando |

## 2. Caminho do dado

Cada site tem um gateway que entrega a mesma `Amostra` ([`telemetria/model.py`](telemetria/model.py)): instante em UTC, unidade SI, qualidade e origem do carimbo de tempo. Depois do gateway, nada no projeto sabe de que país ou protocolo o dado veio.

A regra é resolver o tempo na entrada, uma vez. Quem lê o banco só converte de UTC para a hora local na hora de mostrar.

## 3. Tabelas

| Tabela ou view | Uma linha é | Chave | Por que existe |
|---|---|---|---|
| `telemetria` | Uma leitura de um sinal | `(tag, ts)` | Dado bruto normalizado. A chave descarta o lote reenviado do México |
| `contagem` | Um minuto de um site | `(site, ts)` | Caixas lidas, no-read e desvio falho, já por minuto. Evita refazer a conta do bruto a cada tela |
| `parada` | Uma parada com causa | `(site, inicio)` | Início e fim em UTC, com a causa traduzida para um nome só |
| `site_config`, `turno_config` | Um site, um turno | | Fuso, meta e horário local dos turnos |
| `oee_config` | A capacidade nominal de um site | `site` | Referência do desempenho no OEE |
| `turno` (view) | Um turno de um dia | | Converte o turno local para UTC. A duração sai dessa conta |
| `minuto_oee` (view) | Um minuto de um site | | Marca os minutos de parada planejada |

## 4. Turno

Os turnos começam às 06h, 14h e 22h na hora local de cada site. O turno leva a data do dia em que começou: a noite de 30/10 termina na manhã de 31/10. Na troca de horário de verão, a noite da Irlanda tem 9 ou 7 horas e a meta acompanha.

## 5. OEE

OEE = Disponibilidade × Desempenho × Qualidade.

| Fator | Conta | De onde vem |
|---|---|---|
| Disponibilidade | tempo rodando / tempo planejado | `contagem.rodando_s`. O tempo planejado são os minutos recebidos, menos os de parada planejada |
| Desempenho | caixas / (tempo rodando × capacidade nominal) | `oee_config.caixas_h_nominal`. Limitado a 100 % |
| Qualidade | caixas lidas e desviadas certo / caixas | Tira o no-read e o desvio não executado |

**Exemplo, São Paulo em 31/10 às 01:35 UTC.** O turno começou há 35 min e o WMS caiu há 5:

- Disponibilidade = 30 min rodando / 35 min planejados = 85,7 %
- Desempenho = 2.706 caixas / (0,5 h × 5.400 caixas/h) = 100,2 %, limitado a 100 %
- Qualidade = 2.690 / 2.706 = 99,4 %
- **OEE = 0,857 × 1 × 0,994 = 85,2 %**

**Decisões que mudam o número:**

- Parada planejada não conta como perda. Ela também não vira alarme, porque ninguém precisa agir.
- Minuto que não chegou não entra na conta, nem como parado nem como rodando. Buraco no dado é assunto do painel do plantão.
- O desempenho é limitado a 100 %. Se ele ficar sempre no limite, a capacidade nominal cadastrada está baixa demais.
- Âmbar abaixo de 85 %, referência usual de mercado, e vermelho abaixo de 60 %, escolha deste estudo. Como as falhas são simuladas e leves, os valores aqui ficam acima do que se vê numa operação real.

## 6. Painéis em três níveis

| Nível | Painel | Pergunta |
|---|---|---|
| 1 | Visão geral | Algum site precisa de atenção agora? |
| 2 | Supervisor do turno | O que está acontecendo neste site e por quê? |
| 3 | Integração e Plantão | O dado que estou vendo é confiável? |

Um clique no site, na visão geral, abre o supervisor já no site e no horário certos. Os atalhos no topo ligam os quatro painéis.

Cinza é normal. Âmbar pede atenção e vermelho pede ação. Os JSON em `grafana/dashboards/` são gerados por `grafana/gerar_*.py`: mude o gerador, nunca o JSON. O teste automático recusa um JSON diferente do que o gerador produz.

## 7. Quem alarma o quê

| | Grafana | Zabbix |
|---|---|---|
| Pergunta | A operação vai bem? | A estrutura que traz o dado está de pé? |
| Quem recebe | Supervisor do turno | Plantão de TI e OT |
| Exemplos | Sorter parado, no-read alto | CLP sem resposta, dado congelado, link fora |

## 8. Segurança

É um projeto de estudo e tem simplificações que não servem para produção:

- Grafana aberto para leitura sem login, e senhas de exemplo no compose. As portas só escutam em `127.0.0.1`.
- MQTT sem usuário nem TLS. Modbus TCP não tem autenticação por natureza, e por isso deve ficar numa rede separada. O que acontece quando um intruso alcança o CLP está em [seguranca/](seguranca/README.md).
- O usuário do Grafana no banco também grava. Em produção ele seria só de leitura.

## 9. O que muda em produção

- **Origem do tempo:** a Irlanda mandaria o timestamp com offset, em ISO 8601, e o resolvedor da hora repetida deixaria de ser necessário.
- **Retenção:** `telemetria` com prazo, por exemplo 30 dias. `contagem` e `parada` ficam.
- **Volume:** com muitos equipamentos, partição por tempo ou TimescaleDB, sem mudar as consultas.
- **OEE:** gravar o resultado no fechamento do turno, para que uma mudança de meta ou de capacidade não altere o passado.
