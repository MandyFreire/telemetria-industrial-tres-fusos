# Alarmes

A regra que decide o que vira alarme, e a ficha de cada um. Os princípios são os da [YA-711](https://www.sintef.no/globalassets/project/hfc/documents/ya-711-principles-for-alarm-systems-design.pdf), guia norueguês para sistemas de alarme, na escala deste projeto.

## Regras

1. **Só é alarme se alguém precisa agir.** Sem ação possível, é informação de painel. Por isso parada planejada não alarma.
2. **Cada público recebe o seu.** Falha na cadeia de dados vai para o plantão de TI e OT, pelo Zabbix. Sorter parado vai para o supervisor, pelo Grafana.
3. **A causa avisa e segura o sintoma.** Com o link da Irlanda fora, o plantão recebe um alarme, não três.
4. **A severidade vem da consequência**, e não de quão grave a falha parece.
5. **Todo alarme tem causa provável, ação e prazo.** Sem isso, ele não entra no catálogo.

## Severidades

| Severidade | Consequência | Prazo para agir |
|---|---|---|
| Alta | O plantão fica cego: nenhum outro alarme é confiável | 15 min |
| Média | O painel mostra dado errado e ninguém percebe olhando a tela | 1 h |
| Aviso | Falta dado, e a falta aparece no painel | até o fim do turno |

<!-- distribuicao -->
| Severidade | Gatilhos | Parte do total |
| --- | --- | --- |
| Alta | 1 | 7 % |
| Média | 5 | 36 % |
| Aviso | 8 | 57 % |
<!-- fim -->

A YA-711 sugere cerca de 5 % na prioridade alta, 15 % na intermediária e 80 % na baixa. Com 14 gatilhos, um só já pesa 7 %, então o que vale aqui é a ordem: poucos altos, muitos avisos. Na primeira versão eram 7 altos em 13.

## Fichas do plantão

<!-- fichas -->
### Sonda de saúde sem resposta

| Severidade | Prazo para agir |
| --- | --- |
| Alta | 15 min |

- **O que significa:** O Zabbix não lê a sonda há 3 min. Atraso, dado congelado, link, fila e arquivos ficam sem vigilância.
- **Causa provável:** A sonda ou o PostgreSQL parou.
- **O que fazer:** Abra /saude no navegador. Veja `docker compose ps sonda postgres` e reinicie o que estiver parado.

### Dado congelado

| Severidade | Prazo para agir |
| --- | --- |
| Média | 1 h |

- **O que significa:** O estado diz rodando, mas o contador de caixas não anda há 10 min. O atraso fica normal.
- **Causa provável:** O CLP parou e o gateway repete o último valor.
- **O que fazer:** Compare o contador na tela do equipamento com o do painel. Avise o supervisor de que o número não vale e reinicie o CLP ou o gateway.

### Gateway e CLP discordam da velocidade

| Severidade | Prazo para agir |
| --- | --- |
| Média | 1 h |

- **O que significa:** A leitura direta do CLP e a do gateway ficaram diferentes por 5 min inteiros.
- **Causa provável:** Mapa de registradores ou ordem das palavras mudou, ou o CLP congelou para o gateway.
- **O que fazer:** Confirme a velocidade no equipamento para saber qual lado está certo. Depois reveja a última mudança no CLP ou no gateway.

### Parada sem carimbo do CLP

| Severidade | Prazo para agir |
| --- | --- |
| Média | 1 h |

- **O que significa:** O sorter de São Paulo aparece parado, mas o CLP não carimbou a hora da parada. O painel mostra uma parada comum.
- **Causa provável:** Alguém escreveu no registrador de estado pela rede, ou o programa do CLP mudou.
- **O que fazer:** Confirme no equipamento se ele parou e avise o supervisor. Descubra quem falou com o CLP na porta Modbus e bloqueie o que não for o gateway. Só religue depois.

### CLP sem resposta por Modbus

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** O Zabbix não lê o CLP de São Paulo há 2 min.
- **Causa provável:** CLP desligado, rede interrompida ou porta 502 bloqueada.
- **O que fazer:** Teste a rede até o CLP e veja se ele está ligado. Se só o Zabbix falha e o painel anda, o problema é o caminho do Zabbix.

### Nenhuma mensagem no broker

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** O broker da Irlanda não recebe nada há 2 min, com o link no ar.
- **Causa provável:** O Node-RED da borda ou o broker parou.
- **O que fazer:** Veja se o broker responde e depois o fluxo do Node-RED.

### Link da borda fora do ar

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** A borda da Irlanda perdeu o link e está guardando as mensagens. Elas chegam quando o link voltar.
- **Causa provável:** Falha da operadora ou do roteador.
- **O que fazer:** Acompanhe a fila. Se o link não voltar em 30 min, acione a operadora.

### Fila da borda alta

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** Há mensagens demais guardadas na borda. Se ela reiniciar, podem se perder.
- **Causa provável:** O link está fora há muito tempo, ou voltou e o reenvio não anda.
- **O que fazer:** Não reinicie a borda. Resolva o link primeiro.

### Nenhum arquivo novo do México

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** O script do México parou de entregar arquivos na pasta de FTP.
- **Causa provável:** Script parado, disco cheio ou senha do FTP vencida.
- **O que fazer:** Veja o agendamento do script e o espaço em disco. O arquivo atrasado entra sozinho quando ele voltar.

### Dado atrasado

| Severidade | Prazo para agir |
| --- | --- |
| Aviso | até o fim do turno |

- **O que significa:** O painel do supervisor está mostrando dado velho deste site.
- **Causa provável:** O gateway deste site parou. As outras causas têm alarme próprio e seguram este.
- **O que fazer:** Veja o log do gateway e se ele consegue gravar no PostgreSQL.
<!-- fim -->

## Alarmes do supervisor

| Alarme | Quando | O que fazer | E-mail |
|---|---|---|---|
| Sorter parado | Parado há mais de 2 min, fora de parada planejada | Ver a causa no painel. Se os três sites pararam juntos, a causa é comum: olhe o WMS primeiro | Depois de 5 min |
| No-read acima de 1 % | Na última hora | Limpar o leitor antes que ele pare o sorter | Não |
| Dado atrasado | Mais de 3 min sem dado | Não decidir pelo painel. O plantão já foi avisado pelo Zabbix | Não |

## Como saber se está bom

Referências da YA-711 para olhar uma vez por mês, no histórico do painel do plantão:

| Medida | Bom | Ruim |
|---|---|---|
| Alarmes por operador, em operação normal | Menos de 1 a cada 10 min | Mais de 1 por minuto |
| Alarmes por operador, numa falha grande | Menos de 1 por minuto | Mais de 10 por minuto |

Alarme que abre muito e nunca gera ação deve ser corrigido ou retirado. As mudanças ficam em `zabbix/alarmes.py`, com o motivo no commit.
