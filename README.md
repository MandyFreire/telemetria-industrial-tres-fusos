# Telemetria em três fusos: Modbus, MQTT e CSV até OPC UA em UTC

> **Projeto didático.** Os três sites, os equipamentos, os dados e o incidente são simulados para estudar integração de dados industriais. Não representam nenhuma empresa, planta ou viagem real.

**Primeira vez por aqui?** Comece pelo [COMECE_AQUI.md](COMECE_AQUI.md). Em 10 minutos, só com Python, você roda os três sites no seu computador.

Três sorters de intralogística em três países, cada um falando um protocolo diferente e cada um com o seu relógio. O projeto junta tudo em um dado só, com uma hora só, e mostra o que dá errado quando isso não é feito.

[![testes](https://github.com/MandyFreire/telemetria-industrial-tres-fusos/actions/workflows/testes.yml/badge.svg)](https://github.com/MandyFreire/telemetria-industrial-tres-fusos/actions/workflows/testes.yml)

![Visão geral dos três sites, cinco minutos depois da queda do WMS](results/grafana_visao_geral.png)

| Documento | Para quê |
|---|---|
| [ARQUITETURA.md](ARQUITETURA.md) | Por que foi montado assim: tabelas, turno, conta do OEE, segurança e o que muda em produção |
| [ALARMES.md](ALARMES.md) | O que vira alarme, com que severidade, e o que fazer em cada um |
| [FALHAS.md](FALHAS.md) | Falhas prontas para provocar e o que observar |
| [zabbix/README.md](zabbix/README.md) | O template do Zabbix: macros, itens e gatilhos |
| [seguranca/README.md](seguranca/README.md) | Um intruso escreve no CLP: o que o SCADA vê e o que o Suricata vê |
| [docs/plano-aws.md](docs/plano-aws.md) | Os três sites mandando dado para a AWS por centavos, com alarme de site sem dado, e o plano maior |

![Antes e depois da normalização do tempo](results/antes_depois.png)

## O caos de propósito

| Site | Fuso | Protocolo | O que complica |
|---|---|---|---|
| São Paulo | UTC−3, sem horário de verão | CLP legado em Modbus TCP | Float com as duas palavras invertidas, contador de 32 bits em dois registradores, relógio do CLP sem NTP e 7 minutos adiantado |
| Irlanda | UTC+0 no inverno, UTC+1 no verão | MQTT com JSON, como um fluxo de Node-RED | Velocidade em pés por minuto, timestamp em hora local sem offset e o único site com horário de verão |
| México | UTC−6, sem horário de verão | CSV deixado numa pasta de FTP a cada 5 min | Data em dd/mm/aaaa, velocidade em metros por minuto, nomes em espanhol, sem qualidade do dado e um lote reenviado em duplicidade |

O cenário cai de propósito no pior dia possível, **31/10/2027**, quando a Irlanda sai do horário de verão e a hora local entre 01:00 e 02:00 acontece duas vezes. Nesse dia, às **01:30:00 UTC**, o WMS central fica fora do ar e os três sorters param juntos. Para completar, o link da Irlanda cai das 01:20 às 01:45 UTC.

## Arquitetura

```mermaid
flowchart LR
  subgraph SP["São Paulo, UTC−3"]
    clp[CLP legado] -- Modbus TCP --> gsp[Gateway SP]
  end
  subgraph IE["Irlanda, UTC+0/+1"]
    nr[Node-RED] -- MQTT JSON --> borda[Guarda e reenvia]
  end
  subgraph MX["México, UTC−6"]
    scr[Script legado] -- CSV por FTP --> gmx[Gateway MX]
  end
  gsp --> norm
  borda --> gie[Gateway IE] --> norm
  gmx --> norm
  norm["Normalização<br/>UTC, unidades SI, qualidade, nomes"] --> hist[Historiador<br/>ordena pela origem, descarta duplicata]
  hist --> ua[Servidor OPC UA<br/>SourceTimestamp em UTC]
  hist -. preparado, sem deploy .-> aws[AWS IoT Core / IoT SiteWise]
```

Os bytes trafegam de verdade. O CLP é um servidor Modbus TCP (pymodbus), a Irlanda publica num broker MQTT (amqtt), o México escreve arquivos numa pasta e o central serve OPC UA (asyncua). Só o tempo é acelerado: 2 horas de operação rodam em poucos segundos.

## Como cada problema foi tratado

- **Relógio do CLP adiantado.** As leituras cíclicas são carimbadas pelo gateway, que tem NTP. Eventos carimbados pelo próprio CLP são corrigidos pelo offset medido a cada leitura entre o relógio do CLP e o do gateway.
- **Hora repetida na saída do horário de verão.** A mensagem da Irlanda traz um número de sequência. Se a sequência sobe e a hora local volta, a mensagem está na segunda passagem da hora repetida. Se o gateway não tem histórico para decidir, a amostra sai como UNCERTAIN, nunca como GOOD por chute.
- **Hora que não existe na entrada do horário de verão.** Uma hora local entre 01:00 e 02:00 de 28/03/2027 em Dublin é recusada com erro, em vez de ser convertida em silêncio.
- **dd/mm contra mm/dd.** O formato de data é configuração do gateway do México. O teste mostra o mesmo arquivo virando 5 de novembro ou 11 de maio conforme a configuração.
- **Unidades.** Tudo vira m/s na entrada. O nome da tag diz o sinal e a unidade fica junto da amostra.
- **Duplicata e fora de ordem.** O historiador usa a chave (tag, instante UTC da origem), descarta repetição e ordena pelo tempo da origem, não pela ordem de chegada.
- **Qualidade.** GOOD, UNCERTAIN e BAD, os mesmos nomes do OPC UA e do AWS IoT SiteWise. Dado sem qualidade informada entra como UNCERTAIN.

## Resultado

Critérios escritos antes de rodar, em [`run.py`](run.py). Saída completa em [`results/verificacoes.json`](results/verificacoes.json).

| | Critério | Medido |
|---|---|---|
| C1 | As três paradas do incidente a no máximo 30 s de 01:30:00 UTC | as três em 01:30:00 UTC |
| C2 | Irlanda, nenhuma mensagem da hora repetida no instante errado | zero erradas. Sem o resolvedor, 720 cairiam 1 h antes. 1 marcada UNCERTAIN |
| C3 | São Paulo, carimbo do CLP corrigido a no máximo 2 s da hora certa | relógio 7 min adiantado, erro 0 s depois da correção |
| C4 | México, lote reenviado sem gerar amostra repetida | 30 linhas repetidas descartadas |
| C5 | Irlanda, nada perdido com 25 min de link fora e série em ordem | 1440 enviadas, 1440 recebidas, fila máxima de 301 mensagens |
| C6 | Velocidade dos três em m/s a no máximo 1 % do real | erro 0,00 % nos três |
| C7 | SourceTimestamp do OPC UA igual ao instante UTC normalizado | 9 variáveis, diferença 0 s |
| C8 | Sem normalizar, as três paradas espalhadas por mais de 5 h | 6,0 h entre 19:30 do México e 01:30 da Irlanda |

**8 de 8 critérios passaram.** Os 56 testes em `tests/` também passam, incluindo a entrada do horário de verão (28/03/2027) e as consultas do dashboard rodando num PostgreSQL 16 de verdade.

## Visão geral dos três sites

É a página inicial do Grafana e o primeiro dos três níveis de painel. Responde se algum site precisa de atenção agora, com o estado, a causa e a hora local de cada um, o OEE do turno e os alarmes de operação. Um clique no site abre o painel do supervisor no mesmo horário.

OEE é disponibilidade × desempenho × qualidade. A conta, com um exemplo, está em [ARQUITETURA.md](ARQUITETURA.md#5-oee).

## Painel do supervisor do turno

![Supervisor da Irlanda na noite de 9 horas](results/grafana_supervisor.png)

O painel principal é para quem toca o turno. Cada bloco responde uma pergunta:

| Pergunta do supervisor | Painel |
|---|---|
| Em que turno estou e quanto ele dura de verdade? | Turno atual, com início e fim na hora local e a duração real. Fica âmbar quando não é 8 h |
| Vou bater a meta? | Caixas no turno, % da meta até agora, projeção no fim do turno e meta do turno |
| Por que parou? | Paradas do turno por causa, em minutos perdidos, e a lista com início e fim na hora local |
| Tem algo pedindo ação agora? | Alarmes ativos: sorter parado há mais de 2 min fora de parada planejada, no-read acima de 1 % na última hora e dado atrasado |
| A hora a hora está no ritmo? | Caixas por hora contra a meta nas últimas 24 horas completas. Hora abaixo da meta fica âmbar |
| A separação está errando? | No-read e desvio não executado a cada 15 min, com faixa de atenção acima de 1 % |
| Como foram os últimos turnos? | Histórico de 7 dias com horas reais, caixas, meta, % da meta, minutos parado e maior causa |
| Posso confiar no dado? | Último minuto recebido, % incerto e de onde vem o carimbo de tempo |

O site é uma variável do painel, e o fim do intervalo de tempo escolhido no Grafana funciona como "agora". O mesmo painel serve para operar ao vivo e para rever um turno passado.

**Onde o fuso vira operação.** O turno é fechado na hora local de cada site, a partir de uma tabela de turnos (06h, 14h e 22h). O banco converte o início e o fim de cada turno para UTC, e a duração sai dessa diferença. Na noite de 30 para 31/10/2027 o turno da noite da Irlanda tem **9 horas** e a meta acompanha (37.800 caixas em vez de 33.600). O turno fechou com 37.910 caixas, 100 % da meta certa. Quem usasse a meta de 8 horas veria 113 % e acharia que sobrou folga. Na noite de 27 para 28/03/2027 acontece o contrário: 7 horas.

**Três situações para ver nas prévias** (em `results/`):
- `supervisor_irlanda_noite_9h.png`, a noite de 9 horas com a parada do WMS.
- `supervisor_sao_paulo_wms.png`, cinco minutos depois da queda do WMS. Aparece o alarme "Sorter parado" e a meta do turno cai para 89 %.
- `supervisor_mexico_no_read.png`, o leitor sujando durante dois dias. O no-read passa de 1 % e o alarme aparece antes de virar parada.

**De onde vêm os dados.** `telemetria/operacao.py` gera uma semana (25/10 a 01/11/2027) minuto a minuto, com paradas por causa, no-read, desvio não executado e rampa cheia. Cada site codifica do seu jeito (registradores com código numérico de causa e relógio adiantado, JSON com causa em inglês e hora local sem offset, CSV com causa em espanhol e data dd/mm) e os gateways normalizam (`telemetria/semana.py`). O teste confere que, depois de passar pelos três formatos, as 30.240 contagens e as 118 paradas voltam idênticas à verdade. Os transportes de rede foram exercitados no cenário de 2 horas; a semana passa pelos codificadores e gateways sem rede.

## Zabbix, quem vigia quem traz os dados

O Grafana responde "a operação vai bem?". O Zabbix responde "a estrutura que traz os dados está de pé?". O supervisor não precisa saber que caiu um link; o plantão de TI e OT precisa, com escalada e registro de quem reconheceu o alarme.

```mermaid
flowchart LR
  sim[Simulador ao vivo<br/>CLP Modbus, broker MQTT, FTP] --> gw[Gateways] --> pg[(PostgreSQL UTC)]
  pg --> graf[Grafana<br/>supervisor do turno]
  pg --> sonda[Sonda de saúde<br/>HTTP JSON]
  sonda --> zbx[Zabbix<br/>plantão de TI e OT]
  sim -- Modbus direto, sem passar pelo gateway --> ag[Zabbix agent 2] --> zbx
  sim -- assinatura MQTT --> ag
  zbx -. plugin oficial .-> graf
```

| O que o Zabbix vigia | Como | Gatilho |
|---|---|---|
| Sonda de saúde | Item HTTP agent a cada 30 s, com itens dependentes por JSONPath | Sonda sem resposta há 3 min (alta) |
| Atraso do dado de cada site | Diferença entre agora e o último carimbo UTC no banco | Mais de 180 s por 2 min (aviso) |
| Dado congelado de cada site | Contador de caixas sem andar com o estado em rodando na janela inteira | 10 min sem andar (média) |
| Link da borda da Irlanda | Estado publicado pela borda | Link fora (aviso) |
| Fila de reenvio da Irlanda | Mensagens guardadas na borda | Mais de 100 (aviso) |
| Script do México | Idade do arquivo CSV mais novo na pasta de FTP | Mais de 180 s (aviso) |
| CLP de São Paulo | `modbus.get` do agent 2, direto no CLP, registradores 0 e 1 em uint16 | Sem resposta há 2 min (aviso) |
| Broker da Irlanda | `mqtt.get` do agent 2 assinando o tópico do sorter | Nenhuma mensagem há 2 min (aviso) |
| Parada sem carimbo do CLP, em São Paulo | O estado foi a zero e o CLP não registrou a hora de uma parada nova | Na leitura seguinte, passados 15 s da parada (média) |
| Gateway contra CLP | Velocidade lida direto no CLP contra a gravada pelo gateway | Mais de 0,1 m/s de diferença durante 5 min inteiros (média) |

A severidade vem da consequência: alta quando o plantão fica cego, média quando o painel mostra dado errado sem ninguém perceber, aviso quando falta dado e a falta aparece. A regra e a ficha de cada alarme estão em [ALARMES.md](ALARMES.md).

**Leitura independente do CLP.** O agent 2 lê os dois registradores crus e um pré-processamento JavaScript (`zabbix/decodificar_float.js`) desinverte as palavras e monta o float. É a mesma conta do gateway, feita por outro caminho. Se os dois discordam, o problema está na decodificação ou no gateway, e o painel do supervisor não merece confiança até resolver.

**Dado congelado, o caso que o atraso não pega.** Se o CLP para e o gateway segue publicando o último valor, a amostra chega com hora nova e o atraso fica em zero. Velocidade e estado não provam nada, porque ficam constantes na operação normal. O contador de caixas prova: com o estado em rodando durante a janela inteira, ele tem que andar. Com o sorter parado, nada é acusado. A janela é de 600 s e o mínimo é de 10 amostras (`JANELA_CONGELADO_S` e `MIN_AMOSTRAS_CONGELADO`, variáveis de ambiente da sonda).

![Alarme de dado congelado no Zabbix](results/zabbix_dado_congelado.png)

**O alarme disparou num Zabbix 7.0 real, em 28/12/2026.** Os registradores do CLP de São Paulo foram congelados às 18:13:00 UTC, com o gateway ainda publicando. O alarme abriu às 18:22:57, só para São Paulo, com o atraso do dado em 2,8 s e o Grafana mostrando os três sites em RODANDO. O CLP voltou às 18:23:49 e o alarme fechou às 18:23:57.

**Parada que o CLP não registrou.** Quando o programa do CLP para o sorter, ele carimba a hora. Quem zera o estado pela rede não carimba nada, e no painel as duas paradas são iguais. O alarme compara as duas coisas. A história completa, com o ataque visto pela rede, está em [seguranca/](seguranca/README.md).

**Sem alarme em cascata.** Com o link da Irlanda fora, o alarme "nenhuma mensagem no broker" e o de dado atrasado da Irlanda ficam suprimidos por dependência. Com o script do México ou o CLP de São Paulo parado, o de dado atrasado do site também. O plantão recebe a causa, não cinco sintomas.

**Paradas de operação não viram alarme no Zabbix.** Sorter parado por esteira travada é assunto do supervisor, no Grafana. O Zabbix só toca quando a cadeia de dados falha.

**Modo ao vivo.** `python -m telemetria.ao_vivo` roda os três sites em tempo real, com caos programado a cada hora: cada sorter para 2 minutos (São Paulo no minuto 10, Irlanda no 25, México no 40), o link da Irlanda cai dos minutos 50 a 53, e nas horas pares o script do México deixa de entregar arquivos do minuto 0 ao 11. A sonda (`python -m telemetria.sonda`) responde em `/saude`.

Para subir tudo:

```
python run.py
docker compose up -d
python zabbix/configurar.py http://localhost:8081 Admin zabbix
python zabbix/notificar.py http://localhost:8081 Admin zabbix
```

O script importa o template `zabbix/template_telemetria_tres_fusos.yaml` (formato do Zabbix 7.0) e cria o host `sorter-tres-fusos`, o mesmo nome do agent 2 no compose. O Grafana sobe na 11.6 com o plugin oficial do Zabbix e a fonte de dados já provisionada.

## Painel do plantão

![Painel do plantão logo depois da volta dos sites, com dois avisos abertos e um já resolvido](results/grafana_plantao.png)

Captura do Grafana 11.6 lendo o Zabbix 7.0, com falhas provocadas de propósito. O painel "Plantão, problemas do Zabbix" usa o plugin oficial e atualiza a cada 30 s:

| Pergunta do plantão | Painel |
|---|---|
| O que está aberto agora e o que é mais grave? | Problemas abertos, da severidade mais alta para a mais baixa |
| O dado está vivo? | Um quadro por site, NORMAL ou CONGELADO |
| O dado está chegando na hora? | Atraso do último dado por site, em âmbar a partir de 180 s |
| O que já abriu e fechou? | Histórico do período escolhido, 6 horas por padrão |

Só entram os hosts do grupo `Sorters`. Os quatro painéis abrem com fundo escuro (`GF_USERS_DEFAULT_THEME: dark` no compose). Quem já escolheu um tema no próprio perfil do Grafana continua com o dele.

## Avisos por e-mail

Cada público recebe só o que é dele:

| Quem recebe | Quem envia | Quando |
|---|---|---|
| Plantão de TI e OT | Zabbix (`zabbix/notificar.py`) | Problema de aviso para cima no grupo `Sorters`: um e-mail na abertura, um lembrete a cada 30 min enquanto ninguém reconhece e um no encerramento |
| Supervisor do turno | Grafana (`grafana/provisioning/alerting/avisos.yaml`) | Sorter parado há mais de 5 min e quando volta a rodar. No painel o alarme aparece com 2 min; o e-mail espera mais para não avisar de parada curta |

**Sem configurar nada, nenhum e-mail sai da máquina.** Tudo cai no Mailpit, uma caixa de teste em http://localhost:8025. Para enviar de verdade, copie `.env.example` para `.env`, preencha servidor e destinatários, rode `docker compose up -d` e de novo o `notificar.py`. O `.env` está no `.gitignore`.

**O que os testes de falha mostraram.** Cada falha foi provocada com o Zabbix e o Grafana rodando, e três defeitos só apareceram assim:

- Depois de uma queda do link, a Irlanda parava de gravar até reiniciar. O cliente MQTT caía por silêncio e voltava sem a assinatura do tópico. Quem pegou foi o alarme de dado atrasado.
- Com o script do México parado, o sintoma (dado atrasado) avisava 6 min antes da causa (nenhum arquivo novo). O limite do arquivo baixou de 600 para 180 s, e agora a causa vem primeiro e segura o sintoma.
- Uma parada normal fazia o alarme de divergência entre gateway e CLP tocar à toa.

Em 29/12/2026, com o simulador inteiro desligado por 7 min, abriram só as três causas, uma por site, cada uma com o seu e-mail. Nenhum aviso de dado atrasado saiu, mesmo com o dado de quase 8 min de idade.

## Painel da integração


![Prévia do dashboard no fuso de São Paulo](results/previa_dashboard_sao_paulo.png)

O dado fica no PostgreSQL com `timestamptz`, ou seja, em UTC. O dashboard usa o fuso do navegador de quem olha, então a mesma tela mostra a parada às 22:30 para quem está em São Paulo, às 01:30 para quem está em Dublin e às 19:30 para quem está no México, sempre no mesmo ponto do eixo.

O desenho segue a ideia de tela de alto desempenho (ISA-101): cinza quando está tudo normal e cor só quando algo pede atenção. Sorter parado aparece em âmbar e falha em vermelho.

| Painel | O que mostra |
|---|---|
| Estado agora, um por site | RODANDO em cinza, PARADO em âmbar, FALHA em vermelho |
| Estado dos três sorters | Linha do tempo dos três no mesmo relógio. É o painel que mostra o incidente alinhado |
| Velocidade da esteira | Em m/s, depois da conversão de pés por minuto e metros por minuto |
| Tempo parado | Minutos parado e o instante da primeira parada, por site |
| Qualidade e origem do tempo | Quantas amostras GOOD e UNCERTAIN e de onde veio o carimbo de tempo |

Na prévia no fuso de Dublin dá para ver a hora repetida no próprio eixo: depois de 01:57 vem 01:12 de novo. O dado não está errado, é a hora local que se repete. É por isso que o banco guarda UTC.

O `docker compose up -d` (comandos na seção do Zabbix) carrega o cenário de 2 horas e a semana de operação e sobe o Grafana em http://localhost:3000 com os quatro painéis provisionados. A visão geral abre como página inicial. Para carregar num PostgreSQL que você já tem, use `python carregar_postgres.py "<DSN>"`.

## Rodar

Python 3.11 ou mais novo.

```
pip install -r requirements.txt
python -m pytest
python run.py
python grafico.py
PG_DSN="<DSN do PostgreSQL>" python -m pytest tests/test_consultas_grafana.py
PG_DSN="<DSN do PostgreSQL>" python grafana/previa.py
python carregar_operacao.py "<DSN do PostgreSQL>"
PG_DSN="<DSN do PostgreSQL>" python -m pytest tests/test_supervisor.py
PG_DSN="<DSN do PostgreSQL>" python grafana/previa_supervisor.py
```

## Limites

- Tudo roda numa máquina só, sem latência de rede real. Por isso os erros de C1 e C3 deram 0 s. Com rede de verdade, a correção do relógio do CLP fica com o erro da latência da leitura.
- O passo da simulação é de 5 s em São Paulo e na Irlanda e de 30 s no México. A precisão do incidente não passa disso.
- A ponte para a AWS (`telemetria/aws.py`) monta o corpo de `BatchPutAssetPropertyValue` do IoT SiteWise e o tópico do IoT Core, mas não foi enviada para uma conta da AWS. O SiteWise só aceita timestamps de até 7 dias atrás e 10 minutos à frente do envio, e até 10 entries por chamada. Por isso o cenário de 2027 precisa ser deslocado para o momento do envio (`deslocar_para_agora`) e mandado em lotes.
- O Grafana 11.6 rodou em 28/12/2026 com os painéis abrindo sem erro. A fonte de dados do Zabbix conectou (plugin 6.13.0) e alimenta o painel do plantão. As imagens `previa_*` e `supervisor_*` são prévias desenhadas com as mesmas consultas, não capturas do Grafana.
- No modo ao vivo a visão geral e o painel do supervisor ficam sem dado, porque o simulador grava só a tabela `telemetria`. Contagens, turnos e paradas existem apenas na semana de 2027.
- Dos alarmes do painel do supervisor, só o de sorter parado avisa por e-mail. O de no-read depende da tabela `contagem`, que o modo ao vivo não grava.
- O envio foi testado com o Mailpit, sem autenticação nem criptografia. Um servidor externo com senha e TLS ainda não foi testado.
- Num Zabbix 7.0 real, todos os tipos de gatilho do template já foram vistos abrindo e fechando. Dado congelado foi provocado só em São Paulo.
- O alarme de parada sem carimbo só existe em São Paulo, porque só aquele CLP registra a hora da parada. Ele olha a parada mais recente, então não vê um ataque que caiba entre duas leituras do gateway (5 s), nem um intruso que escreva também um carimbo falso. Uma parada normal logo depois do ataque fecha o alarme.
- Se o México nunca entregou um arquivo, por exemplo ao subir tudo nos primeiros minutos de uma hora par, a sonda responde idade -1 e nenhum alarme do México toca até o primeiro arquivo chegar.
- O Zabbix em Docker já vem com um host "Zabbix server" que procura um agent que não existe no compose. O aviso "Zabbix agent is not available" é dele, não dos sorters, e some ao desativar esse host.
- A detecção de dado congelado depende do contador de caixas. Ela não vê um CLP que congelou com o sorter parado, nem um sensor de velocidade travado sozinho, e só volta a avaliar um site quando a janela inteira for de operação (até 10 min depois de uma parada). Um sorter rodando vazio por mais de 10 min seria acusado sem estar congelado. Nesse caso, aumente `JANELA_CONGELADO_S`.
- A semana de operação passa pelos codificadores e gateways dos três sites, mas não pelos transportes de rede. Metas, taxas de falha e causas são inventadas para o estudo.
- O OEE usa capacidades nominais inventadas e falhas leves. Os valores, acima de 90 % nos turnos fechados, servem para conferir a conta, não como referência de operação.
- O resolvedor da hora repetida depende da sequência da origem. A solução certa é a origem mandar o offset no timestamp, em ISO 8601.

## Próximos passos

1. Ligar a [etapa 1 da AWS](docs/plano-aws.md): o código está em `telemetria/nuvem.py` e `nuvem/`, testado sem conta na AWS. Falta rodar numa conta de verdade.
2. Caos de rede com latência e perda reais entre contêineres.
3. Cenário completo, com os três sites, também na entrada do horário de verão. Hoje só o caminho da Irlanda tem teste para 28/03/2027.

## Licença

[MIT](LICENSE).

## Referências

- [Arquitetura de referência para chão de fábrica, InfluxData](https://github.com/influxdata/influxdb3-ref-iiot) (Apache 2.0). Inspirou a organização dos documentos, a visão geral e o OEE por turno. Nenhum código foi copiado.
- [Diretrizes para templates do Zabbix](https://www.zabbix.com/documentation/guidelines/en/thosts)
- [YA-711, princípios para sistemas de alarme](https://www.sintef.no/globalassets/project/hfc/documents/ya-711-principles-for-alarm-systems-design.pdf)
- [Boas práticas de painéis do Grafana](https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/best-practices/)
- Fusos e regras de horário de verão pela base IANA (tzdata) do Python `zoneinfo`.
- [AWS IoT SiteWise, BatchPutAssetPropertyValue](https://docs.aws.amazon.com/iot-sitewise/latest/APIReference/API_BatchPutAssetPropertyValue.html)
- [AWS IoT SiteWise com Grafana](https://docs.aws.amazon.com/iot-sitewise/latest/userguide/grafana-integration.html)
- [Zabbix, parâmetros do modbus.get](https://www.zabbix.com/documentation/current/en/manual/appendix/items/modbus)
- [Zabbix, plugin MQTT do agent 2 (só checagem ativa)](https://www.zabbix.com/integrations/mqtt)
- [Plugin Zabbix para Grafana, exige Grafana 11.6 ou mais novo](https://grafana.com/docs/plugins/alexanderzobnin-zabbix-app/latest/)
