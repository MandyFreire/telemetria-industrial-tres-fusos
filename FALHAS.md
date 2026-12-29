# Roteiro de falhas

Falhas prontas para ver o projeto reagir. As da primeira parte são de dados já carregados: basta escolher o horário. As da segunda acontecem sozinhas no modo ao vivo.

## 1. Semana simulada (visão geral e supervisor)

O fim do intervalo de tempo do Grafana funciona como "agora". Os links abrem o painel no instante certo, com o projeto no ar em `localhost:3000`.

| Falha | Abrir | O que observar |
|---|---|---|
| O WMS central cai e os três param juntos | [Visão geral, 31/10 01:35 UTC](http://localhost:3000/d/visao-geral?from=2027-10-30T01:35:00.000Z&to=2027-10-31T01:35:00.000Z) | Os três em PARADO há 5 min. O OEE de São Paulo é o mais afetado, porque o turno dela tinha só 35 min |
| A mesma queda, vista por um site | [Supervisor, São Paulo](http://localhost:3000/d/supervisor-turno?from=2027-10-30T01:35:00.000Z&to=2027-10-31T01:35:00.000Z&var-site=sao-paulo) | Alarme "Sorter parado", causa WMS fora e 89 % da meta |
| A noite de 9 horas da Irlanda | [Supervisor, Irlanda](http://localhost:3000/d/supervisor-turno?from=2027-10-30T05:00:00.000Z&to=2027-10-31T05:00:00.000Z&var-site=irlanda) | Duração real em âmbar e meta de 37.800 caixas, em vez de 33.600 |
| O leitor do México vai sujando durante dois dias | [Supervisor, México](http://localhost:3000/d/supervisor-turno?from=2027-10-30T12:30:00.000Z&to=2027-10-31T12:30:00.000Z&var-site=mexico) | O no-read passa de 1 % e o alarme abre horas antes da parada das 14:00 UTC |
| Manutenção planejada nos três | [Visão geral, 27/10 10:30 UTC](http://localhost:3000/d/visao-geral?from=2027-10-26T10:30:00.000Z&to=2027-10-27T10:30:00.000Z) | PLANEJADA em cinza, sem alarme e sem queda na disponibilidade |
| O dado para de chegar | [Visão geral, 01/11 06:10 UTC](http://localhost:3000/d/visao-geral?from=2027-10-31T06:10:00.000Z&to=2027-11-01T06:10:00.000Z) | SEM DADO em vermelho e alarme "Dado atrasado" nos três |

## 2. Modo ao vivo (integração e plantão)

O simulador repete este roteiro a cada hora. Os minutos são os do relógio, em qualquer fuso de hora cheia.

| Minuto | O que acontece | O que observar |
|---|---|---|
| 0 a 11, só nas horas pares em UTC | O script do México não entrega arquivos | No Plantão, abre "nenhum arquivo novo" e o atraso do México cresce. Quando volta, o acumulado chega de uma vez |
| 10 a 12 | São Paulo para | Na Integração, São Paulo fica PARADO. O Zabbix não alarma: parada é assunto do supervisor |
| 25 a 27 | Irlanda para | O mesmo, na Irlanda |
| 40 a 42 | México para | O mesmo, no México |
| 50 a 53 | O link da Irlanda cai | No Plantão, abre "link da borda fora do ar". A borda guarda as mensagens e reenvia na volta, sem perda |

## 3. Falhas provocadas à mão (plantão)

Com tudo no ar, abra o painel do [Plantão](http://localhost:3000/d/plantao) e a [caixa de e-mail de teste](http://localhost:8025).

| Falha | Comando | O que abre | O que não pode abrir |
|---|---|---|---|
| O plantão fica cego | `docker compose stop sonda` | "Sonda de saúde sem resposta", alta, em cerca de 3 min | |
| Alguém zera o estado do CLP de São Paulo pela rede | `docker compose exec simulador python seguranca/intruso.py` | "Sorter parado sem o CLP carimbar a parada", média, em menos de 1 min. O painel mostra só PARADO | O mesmo alarme na parada normal, dos minutos 10 a 12 |
| Os três sites somem de uma vez | `docker compose stop simulador` | Em cerca de 3 min, uma causa por site: CLP sem resposta em São Paulo, broker sem mensagem na Irlanda e nenhum arquivo novo no México | "Dado atrasado", que é o sintoma. As causas seguram os três |

Para voltar, `docker compose start sonda` ou `docker compose start simulador`. Para desfazer o ataque, rode `docker compose exec simulador python seguranca/intruso.py --desfazer`. Esse alarme fica aberto por mais 10 min, para ninguém perder um ataque curto, ou fecha antes se houver uma parada normal. Os outros fecham quando a leitura volta. Cada um manda o seu e-mail de encerramento. Faça o teste do simulador fora dos minutos 50 a 53, quando o link da Irlanda também cai, e fora do começo das horas pares, quando o México já está sem entregar.
