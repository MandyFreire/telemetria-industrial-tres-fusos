# Plano para a AWS

> É um plano. Nada foi criado em conta nenhuma da AWS. Preços em dólar, sem impostos, da tabela pública da AWS consultada em 29/12/2026.

## Decisão

Um servidor pequeno no Lightsail roda o que já existe no `docker-compose.yml`, e o AWS IoT Core recebe os dados dos três sites. **Custa cerca de US$ 15 por mês**, na região de Ohio (`us-east-2`). O IoT SiteWise entra depois, como experimento, por mais US$ 3 por mês.

O PostgreSQL continua sendo o banco. Turno na hora local, meta por turno e paradas por causa são consultas SQL já testadas, e trocar de banco obrigaria a reescrever os painéis sem resolver nenhum problema deste volume.

## Arquitetura

```mermaid
flowchart LR
  subgraph srv["Servidor Lightsail, 2 GB"]
    sp["Borda São Paulo<br/>Modbus"]
    ie["Borda Irlanda<br/>MQTT"]
    mx["Borda México<br/>CSV"]
    cons["Consumidor"]
    pg[("PostgreSQL<br/>UTC")]
    graf["Grafana<br/>supervisor"]
    zbx["Zabbix<br/>plantão"]
  end
  iot["AWS IoT Core"]
  sw["IoT SiteWise<br/>fase 3"]
  ses["Amazon SES"]
  sp -- "MQTT com TLS" --> iot
  ie -- "MQTT com TLS" --> iot
  mx -- "MQTT com TLS" --> iot
  iot -- "QoS 1, sessão persistente" --> cons
  cons --> pg
  pg --> graf
  pg --> zbx
  cons -. "lotes de 10 pontos" .-> sw
  graf -- "avisos" --> ses
  zbx -- "avisos" --> ses
```

As três bordas são simuladas e ficam no mesmo servidor, mas só falam com o centro pelo IoT Core. Uma borda pode ir para outra máquina sem mudar o resto.

**A hora é resolvida na borda, antes da nuvem.** O IoT Core não garante a ordem das mensagens. O resolvedor da hora repetida e a correção do relógio do CLP guardam estado entre uma leitura e outra, então não cabem numa função sem memória no centro. Para a nuvem sobe só o dado já em UTC, com unidade e qualidade.

**Queda do servidor.** O IoT Core guarda as mensagens de uma sessão persistente por até 1 hora por padrão e as devolve a no máximo 10 por segundo. A chave (tag, instante UTC) do banco descarta o que vier repetido. Uma queda maior que 1 hora perde dado, a menos que a cota seja aumentada (até 7 dias, com MQTT 5).

## Volume usado na conta

| Item | Valor |
|---|---|
| Leituras | 3 sites × 3 sinais, a cada 5 s, o ritmo do modo ao vivo |
| Pontos por mês | 4.730.400 (730 horas) |
| Mensagens publicadas por mês | 1.095.000. São Paulo e Irlanda mandam uma a cada 5 s com os três sinais; o México manda uma por minuto |
| Mensagens cobradas no IoT Core | 2.190.000, porque a entrega ao consumidor também conta |
| Banco | 50,6 MB por dia, 1,5 GB por mês. Medido com um dia de dados num PostgreSQL 16 |
| Memória | Cerca de 0,5 GB para os contêineres e os dois processos Python, sem carga. Os contêineres foram medidos com `docker stats` recém-iniciados |

## Custo por mês

| Item | Conta | US$ |
|---|---|---|
| Lightsail 2 GB, 2 vCPU, 60 GB de disco, IPv4 e 3 TB de tráfego | preço fechado | 12,00 |
| Snapshots | 20 GB × 0,05 (estimativa de uso) | 1,00 |
| IoT Core, mensagens | 2,19 milhões × 1,00 | 2,19 |
| IoT Core, conexão | 4 conexões × 43.800 min × 0,08 por milhão | 0,01 |
| SES | 300 e-mails × 0,0001 (estimativa de uso) | 0,03 |
| **Total** | | **15,23** |
| Fase 3, SiteWise em lotes de 10 pontos | mensagens 0,47, agregados 2,37, armazenamento 0,10 no primeiro mês | 2,94 |
| **Total com SiteWise** | | **18,17** |

Nenhuma camada gratuita foi descontada. Se 2 GB não bastarem com o Zabbix em carga, o plano de 4 GB soma US$ 12 e o total vai a US$ 27,23.

### Três coisas que mudam a conta

- **Um tópico por sinal triplica as mensagens.** É o que `telemetria/aws.py` faz hoje. O IoT Core passaria de US$ 2,20 para US$ 6,57.
- **Painel lendo o SiteWise direto custa por leitura.** Um painel com 6 horas de dado bruto dos nove sinais, atualizando a cada 30 s, custa perto de US$ 0,09 por hora aberto, ou US$ 68 se ficar aberto o mês inteiro. Com média por minuto cai para menos de US$ 0,01 por hora.
- **Dez vezes mais sorters.** O IoT Core vai a US$ 22 e o SiteWise a US$ 29 por mês. O banco cresce 15 GB por mês e o servidor de 2 GB deixa de servir.

## Alternativas

Mesmo volume, em Ohio.

| Opção | US$ por mês | Por que não agora |
|---|---|---|
| **Servidor + IoT Core (escolhida)** | **15** | |
| SiteWise como banco principal, Grafana gerenciado, servidor só para o Zabbix | 41 | Sem turnos, metas e paradas, que ainda pediriam um banco SQL à parte |
| Lambda, RDS PostgreSQL e Grafana gerenciado, servidor só para o Zabbix | 48 | É o caminho para produção: banco com backup gerenciado e sem servidor de aplicação. Para um estudo, paga o triplo pela mesma tela |
| Igual à anterior, com Timestream for InfluxDB no lugar do RDS | 123 | A menor instância já custa US$ 88 por mês, para 1,5 GB de dado mensal, e as consultas SQL dos painéis teriam que ser reescritas |

O Grafana gerenciado entra com 1 editor (US$ 9) e 2 leitores (US$ 5 cada). As três alternativas mantêm um servidor de US$ 13 porque a AWS não tem Zabbix gerenciado.

**Situação dos serviços em dezembro de 2026.** IoT Core, IoT SiteWise, Timestream for InfluxDB, Managed Grafana e Lightsail não estão nas listas da AWS de serviços em manutenção ou em encerramento. Estão fechados para clientes novos, e ficam fora do plano: Timestream for LiveAnalytics, SiteWise Monitor e o pacote de processamento do SiteWise Edge.

## Região

| | Ohio | Irlanda | São Paulo |
|---|---|---|---|
| Total da opção escolhida | 15,23 | 15,23 | 16,34 |
| IoT SiteWise | sim | sim, 20 % mais caro | **não tem** |
| Grafana gerenciado | sim | sim | **não tem** |

Ohio também é a região que a AWS atribui a quem abre conta pelo cadastro simplificado com endereço no Brasil. Com uma leitura a cada 5 s, a distância não pesa.

**Conta nova.** Quem nunca teve conta na AWS recebe US$ 100 em créditos no cadastro e pode ganhar mais US$ 100. Seis meses da opção escolhida custam US$ 91. O plano gratuito acaba em 6 meses ou quando o crédito acaba, e a conta é suspensa se não passar para o plano pago. Lightsail, IoT Core, SiteWise e SES estão na lista do plano gratuito do cadastro simplificado. O Grafana gerenciado não está.

## Segurança

- Um certificado X.509 por site, com política que só deixa publicar no tópico daquele site. O consumidor tem o dele e só lê.
- Nenhuma chave da AWS no código. O consumidor troca o certificado por credencial temporária para escrever no SiteWise.
- Só a porta de SSH aberta, e só para o IP de quem administra. Grafana e Zabbix continuam presos em `127.0.0.1` e são abertos por túnel SSH.
- Antes de subir: trocar a senha padrão do Zabbix e as senhas de exemplo do `.env`, e desligar o acesso anônimo do Grafana.
- Alerta de orçamento em US$ 10 e US$ 20, criado antes de qualquer outro recurso.

## O que muda no código

| Arquivo | Mudança |
|---|---|
| `telemetria/ao_vivo.py` | Hoje junta os três sites e grava direto no banco. Separar em bordas que publicam no IoT Core e um consumidor que grava |
| `telemetria/aws.py` | Uma mensagem por leitura com os três sinais, em vez de um tópico por sinal. Agrupar 10 pontos por propriedade no envio ao SiteWise |
| Fila da Irlanda | Hoje fica na memória e some se a borda reiniciar. Gravar em disco |
| `telemetria/sonda.py` | Lê o estado do link e a pasta de FTP no disco local. Se uma borda for para outra máquina, esses dois sinais precisam vir pelo IoT Core |
| Banco | Apagar leituras com mais de 90 dias, o que segura a tabela perto de 4,6 GB |

O SiteWise só aceita dado de até 7 dias atrás e poucos minutos à frente. O cenário de 31/10/2027 continua rodando só no PostgreSQL; para a AWS vai o modo ao vivo.

## Fases

| Fase | Entrega | Pronta quando |
|---|---|---|
| 0. Sem custo | Bordas e consumidor separados, testados com um broker local | Os testes atuais passam e o consumidor pode cair e voltar sem perder dado |
| 1. Base | Conta, alerta de orçamento, servidor, projeto rodando nele | Os quatro painéis abrem pelo túnel SSH e um snapshot foi restaurado |
| 2. IoT Core | Certificados, bordas publicando, consumidor gravando | O link da Irlanda cai por 3 min e nada se perde. O consumidor fica 30 min parado e recupera tudo |
| 3. SiteWise, por 1 semana | Os nove sinais modelados e um painel comparando com o PostgreSQL | Mesma contagem de pontos nos dois lados. Aí se decide se fica |
| 4. E-mail | SES no lugar do Mailpit | Um alarme do Zabbix e um do Grafana chegam numa caixa real. No modo de teste, o SES só envia para endereços verificados |

**Para desligar tudo:** apagar servidor, snapshots, IP fixo, certificados e modelos do SiteWise. Servidor parado no Lightsail continua sendo cobrado; só para de custar quando é apagado.

## O que ainda não foi verificado

- Nada rodou na AWS. O custo é cálculo sobre preço de tabela, não fatura.
- A memória foi medida sem hosts no Zabbix e sem ninguém nos painéis. A folga real no servidor de 2 GB só aparece na fase 1.
- O custo de leitura do SiteWise supõe 50 valores por mensagem cobrada, a regra da página de preços, e o armazenamento supõe 150 bytes por ponto, o número do exemplo da AWS.
- Não foi conferido se o plugin do Zabbix está no catálogo do Grafana gerenciado. Só importa se a opção gerenciada for escolhida.

## Fontes

- Preços: [tabela pública da AWS](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/index.json), arquivos de cada serviço por região
- Regras de cobrança: [IoT Core](https://aws.amazon.com/iot-core/pricing/additional-details), [IoT SiteWise](https://aws.amazon.com/iot-sitewise/pricing)
- [Planos do Lightsail](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-bundles.html)
- Situação dos serviços: [em manutenção](https://docs.aws.amazon.com/general/latest/gr/maintenance_services.html), [em encerramento](https://docs.aws.amazon.com/general/latest/gr/sunset_services.html)
- Regiões: [SiteWise](https://docs.aws.amazon.com/general/latest/gr/iot-sitewise.html), [Grafana gerenciado](https://docs.aws.amazon.com/grafana/latest/userguide/what-is-Amazon-Managed-Service-Grafana.html), [cadastro simplificado](https://docs.aws.amazon.com/accounts/latest/reference/project-regions.md)
- Conta nova: [créditos e plano gratuito](https://aws.amazon.com/free/free-tier-faqs/), [serviços incluídos](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.md)
- [Sessão persistente e ordem das mensagens no IoT Core](https://docs.aws.amazon.com/iot/latest/developerguide/mqtt.html)
- [Limites de tempo do BatchPutAssetPropertyValue](https://docs.aws.amazon.com/iot-sitewise/latest/APIReference/API_BatchPutAssetPropertyValue.html)
- [Credencial temporária a partir do certificado](https://docs.aws.amazon.com/iot/latest/developerguide/authorizing-direct-aws.html)
