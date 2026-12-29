# Plano para a AWS

> Nada foi criado em conta nenhuma da AWS. Preços em dólar, sem impostos, da tabela pública da AWS consultada em 29/12/2026.

## Decisão

**Primeira etapa: os três sites mandando dado para a AWS e um alarme de "site parou de mandar dado", por cerca de US$ 0,04 por mês.** O código está pronto e testado sem conta na AWS. Grafana, Zabbix e PostgreSQL continuam no computador, no Docker.

A conta usada tem mais de 12 meses, então as cotas gratuitas de primeiro ano não valem. Sobra o que é gratuito para sempre, mais centavos de IoT Core.

O servidor na nuvem, de US$ 15 por mês, fica para quando os painéis precisarem ser vistos de fora. Está em [Plano maior](#plano-maior-painéis-na-nuvem).

## Etapa 1: dado e alarme na nuvem

```mermaid
flowchart LR
  subgraph pc["Seu computador, Docker"]
    tres["Três sites"] --> pg[("PostgreSQL<br/>UTC")]
    pg --> env["Envio<br/>telemetria/nuvem.py"]
  end
  subgraph aws["AWS"]
    iot["IoT Core<br/>regra"] --> ddb[("DynamoDB")]
    ag["EventBridge Scheduler<br/>a cada minuto"] --> lam["Lambda<br/>alarme"]
    ddb --> lam --> sns["SNS"]
  end
  env -- "MQTT com certificado,<br/>1 mensagem por minuto por site" --> iot
  sns -- "e-mail" --> voce["Plantão"]
```

- **Quem coloca o horário é a borda, não a nuvem.** O JSON da Irlanda chega sem fuso. O gateway resolve a hora repetida e só depois o dado sobe, já em UTC. A nuvem grava ao lado a hora em que recebeu (`recebido_ms`), para comparar.
- **O banco é a fila.** Sem internet, os minutos ficam no PostgreSQL e saem em ordem na volta. A chave (site, minuto) impede duplicata.
- **O alarme olha a hora de origem.** Uma fila antiga chegando não fecha o alarme, e um relógio adiantado não o cala. Ele abre com 5 min sem dado, avisa uma vez, e avisa de novo quando volta.
- **O que ele não vê:** dado congelado, que chega com hora nova. Isso continua com o Zabbix.
- **Se o computador desligar, os três sites alarmam.** É o comportamento certo: a nuvem parou de receber.

### Custo da etapa 1

Volume: 3 sites × 1 mensagem por minuto = 131.400 mensagens por mês (730 horas). Preços de Ohio (`us-east-2`).

| Serviço | Uso por mês | Gratuito | US$ |
|---|---|---|---|
| IoT Core, mensagens | 131.400 | não são cobradas pelo Basic Ingest, que entrega direto à regra | 0,00 |
| IoT Core, regra e ação | 131.400 de cada | só no primeiro ano da conta | 0,04 |
| IoT Core, conexão | 43.800 min | só no primeiro ano da conta | menos de 0,01 |
| DynamoDB | cerca de 40 MB novos, capacidade fixa de 5 leituras e 10 gravações por segundo | 25 GB e 25 + 25, para sempre | 0,00 |
| Lambda | 43.800 execuções | 1 milhão, para sempre | 0,00 |
| SNS | poucos e-mails | 1.000 e-mails, para sempre | 0,00 |
| EventBridge Scheduler | 43.800 chamadas | 14 milhões. A página não diz se expira; sem a cota seriam US$ 0,04 | 0,00 |
| CloudWatch Logs | poucos MB | 5 GB. A página não diz se expira | 0,00 |
| Budgets | 1 orçamento com aviso | avisos são gratuitos | 0,00 |
| **Total** | | | **0,04** |

Sem o Basic Ingest, as mensagens custariam US$ 0,13 e o total seria US$ 0,17. A cota gratuita do DynamoDB só vale com capacidade fixa, não no modo sob demanda, e o modelo já está assim. Se a conta tiver outras tabelas na mesma região, elas dividem a mesma cota.

**Abrir outra conta não resolve.** Pelas regras da AWS, quem já tem ou já teve conta não recebe os créditos nem o plano gratuito.

### Como subir

Nada disto foi executado. O primeiro passo é o alerta de orçamento, porque uma conta antiga pode gerar cobrança. Antes, instale a [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) e entre na sua conta.

1. **Alerta de US$ 1.** No console, em Billing and Cost Management, Budgets, crie um orçamento mensal de US$ 1 com seu e-mail. O modelo do passo 2 cria outro igual, mas este já vale antes de existir qualquer recurso. O alerta avisa, não bloqueia o gasto.
2. **Criar tudo.** Depois, confirme a assinatura no e-mail que o SNS enviar; sem isso nenhum aviso chega.

   ```
   aws cloudformation deploy --region us-east-2 --stack-name tres-fusos \
     --template-file nuvem/modelo.yaml --capabilities CAPABILITY_IAM \
     --parameter-overrides Email=voce@exemplo.com
   ```
3. **Certificado da borda.** A pasta `certs/` está no `.gitignore`. A chave privada não pode ir para o GitHub.

   ```
   mkdir -p certs
   ARN=$(aws iot create-keys-and-certificate --region us-east-2 --set-as-active \
     --certificate-pem-outfile certs/borda.pem --private-key-outfile certs/borda.key \
     --query certificateArn --output text)
   aws iot attach-policy --region us-east-2 --policy-name borda-tres-fusos --target "$ARN"
   aws iot attach-thing-principal --region us-east-2 --thing-name borda-tres-fusos --principal "$ARN"
   curl -o certs/ca.pem https://www.amazontrust.com/repository/AmazonRootCA1.pem
   ```
4. **Ligar o envio.** Coloque o endereço no `.env` e suba com o perfil `nuvem`.

   ```
   echo "MQTT_HOST=$(aws iot describe-endpoint --region us-east-2 --endpoint-type iot:Data-ATS --query endpointAddress --output text)" >> .env
   docker compose --profile nuvem up -d
   ```
5. **Provocar o alarme.** `docker compose --profile nuvem stop nuvem`. Em cerca de 6 minutos chegam três e-mails. `docker compose --profile nuvem start nuvem` manda a fila e chegam os três de volta.

**Para desligar tudo.** O certificado sai antes, senão a política não pode ser apagada. A tabela e os dados vão junto.

```
aws iot detach-thing-principal --region us-east-2 --thing-name borda-tres-fusos --principal "$ARN"
aws iot detach-policy --region us-east-2 --policy-name borda-tres-fusos --target "$ARN"
aws iot update-certificate --region us-east-2 --certificate-id "${ARN##*/}" --new-status INACTIVE
aws iot delete-certificate --region us-east-2 --certificate-id "${ARN##*/}"
aws cloudformation delete-stack --region us-east-2 --stack-name tres-fusos
```

### O que foi testado sem a AWS

- O envio, com certificado nos dois lados, num broker Mosquitto: 12 minutos enviados, broker derrubado, 6 minutos na fila e os 18 gravados na volta, sem repetição. Sem certificado, a conexão é recusada.
- O alarme, com DynamoDB e SNS simulados (`tests/test_nuvem.py`): abre uma vez, fecha uma vez, repete o aviso que falhou.
- O modelo, com o `cfn-lint`, sem erro.

**Falta provar na AWS:** a regra do IoT Core gravando de verdade, as permissões, o e-mail do SNS e a fatura. Se a regra falhar ao gravar, a borda não fica sabendo: a confirmação do MQTT só garante que a regra recebeu. O erro vai para o log `/tres-fusos/regra-erros` e, se durar mais de 5 min, o alarme toca.

## Plano maior: painéis na nuvem

Um servidor pequeno no Lightsail roda o que já existe no `docker-compose.yml`, e o AWS IoT Core recebe os dados dos três sites. **Custa cerca de US$ 15 por mês**, na região de Ohio (`us-east-2`). O IoT SiteWise entra depois, como experimento, por mais US$ 3 por mês.

O PostgreSQL continua sendo o banco. Turno na hora local, meta por turno e paradas por causa são consultas SQL já testadas, e trocar de banco obrigaria a reescrever os painéis sem resolver nenhum problema deste volume.

### Arquitetura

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

### Volume usado na conta

| Item | Valor |
|---|---|
| Leituras | 3 sites × 3 sinais, a cada 5 s, o ritmo do modo ao vivo |
| Pontos por mês | 4.730.400 (730 horas) |
| Mensagens publicadas por mês | 1.095.000. São Paulo e Irlanda mandam uma a cada 5 s com os três sinais; o México manda uma por minuto |
| Mensagens cobradas no IoT Core | 2.190.000, porque a entrega ao consumidor também conta |
| Banco | 50,6 MB por dia, 1,5 GB por mês. Medido com um dia de dados num PostgreSQL 16 |
| Memória | Cerca de 0,5 GB para os contêineres e os dois processos Python, sem carga. Os contêineres foram medidos com `docker stats` recém-iniciados |

### Custo por mês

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

#### Três coisas que mudam a conta

- **Um tópico por sinal triplica as mensagens.** É o que `telemetria/aws.py` faz hoje. O IoT Core passaria de US$ 2,20 para US$ 6,57.
- **Painel lendo o SiteWise direto custa por leitura.** Um painel com 6 horas de dado bruto dos nove sinais, atualizando a cada 30 s, custa perto de US$ 0,09 por hora aberto, ou US$ 68 se ficar aberto o mês inteiro. Com média por minuto cai para menos de US$ 0,01 por hora.
- **Dez vezes mais sorters.** O IoT Core vai a US$ 22 e o SiteWise a US$ 29 por mês. O banco cresce 15 GB por mês e o servidor de 2 GB deixa de servir.

### Alternativas

Mesmo volume, em Ohio.

| Opção | US$ por mês | Por que não agora |
|---|---|---|
| **Servidor + IoT Core (escolhida)** | **15** | |
| SiteWise como banco principal, Grafana gerenciado, servidor só para o Zabbix | 41 | Sem turnos, metas e paradas, que ainda pediriam um banco SQL à parte |
| Lambda, RDS PostgreSQL e Grafana gerenciado, servidor só para o Zabbix | 48 | É o caminho para produção: banco com backup gerenciado e sem servidor de aplicação. Para um estudo, paga o triplo pela mesma tela |
| Igual à anterior, com Timestream for InfluxDB no lugar do RDS | 123 | A menor instância já custa US$ 88 por mês, para 1,5 GB de dado mensal, e as consultas SQL dos painéis teriam que ser reescritas |

O Grafana gerenciado entra com 1 editor (US$ 9) e 2 leitores (US$ 5 cada). As três alternativas mantêm um servidor de US$ 13 porque a AWS não tem Zabbix gerenciado.

**Situação dos serviços em dezembro de 2026.** IoT Core, IoT SiteWise, Timestream for InfluxDB, Managed Grafana e Lightsail não estão nas listas da AWS de serviços em manutenção ou em encerramento. Estão fechados para clientes novos, e ficam fora do plano: Timestream for LiveAnalytics, SiteWise Monitor e o pacote de processamento do SiteWise Edge.

### Região

| | Ohio | Irlanda | São Paulo |
|---|---|---|---|
| Total da opção escolhida | 15,23 | 15,23 | 16,34 |
| IoT SiteWise | sim | sim, 20 % mais caro | **não tem** |
| Grafana gerenciado | sim | sim | **não tem** |

Ohio também é a região que a AWS atribui a quem abre conta pelo cadastro simplificado com endereço no Brasil. Com uma leitura a cada 5 s, a distância não pesa.

**Conta nova.** Quem nunca teve conta na AWS recebe até US$ 200 em créditos, e seis meses deste plano custam US$ 91. Quem já tem conta paga o preço cheio.

### Segurança

- Um certificado X.509 por site, com política que só deixa publicar no tópico daquele site. O consumidor tem o dele e só lê.
- Nenhuma chave da AWS no código. O consumidor troca o certificado por credencial temporária para escrever no SiteWise.
- Só a porta de SSH aberta, e só para o IP de quem administra. Grafana e Zabbix continuam presos em `127.0.0.1` e são abertos por túnel SSH.
- Antes de subir: trocar a senha padrão do Zabbix e as senhas de exemplo do `.env`, e desligar o acesso anônimo do Grafana.
- Alerta de orçamento em US$ 10 e US$ 20, criado antes de qualquer outro recurso.

### O que muda no código

| Arquivo | Mudança |
|---|---|
| `telemetria/ao_vivo.py` | Hoje junta os três sites e grava direto no banco. Separar em bordas que publicam no IoT Core e um consumidor que grava |
| `telemetria/aws.py` | Uma mensagem por leitura com os três sinais, em vez de um tópico por sinal. Agrupar 10 pontos por propriedade no envio ao SiteWise |
| Fila da Irlanda | Hoje fica na memória e some se a borda reiniciar. Gravar em disco |
| `telemetria/sonda.py` | Lê o estado do link e a pasta de FTP no disco local. Se uma borda for para outra máquina, esses dois sinais precisam vir pelo IoT Core |
| Banco | Apagar leituras com mais de 90 dias, o que segura a tabela perto de 4,6 GB |

O SiteWise só aceita dado de até 7 dias atrás e poucos minutos à frente. O cenário de 31/10/2027 continua rodando só no PostgreSQL; para a AWS vai o modo ao vivo.

### Fases

| Fase | Entrega | Pronta quando |
|---|---|---|
| 0. Sem custo | Bordas e consumidor separados, testados com um broker local | Os testes atuais passam e o consumidor pode cair e voltar sem perder dado |
| 1. Base | Conta, alerta de orçamento, servidor, projeto rodando nele | Os quatro painéis abrem pelo túnel SSH e um snapshot foi restaurado |
| 2. IoT Core | Certificados, bordas publicando, consumidor gravando | O link da Irlanda cai por 3 min e nada se perde. O consumidor fica 30 min parado e recupera tudo |
| 3. SiteWise, por 1 semana | Os nove sinais modelados e um painel comparando com o PostgreSQL | Mesma contagem de pontos nos dois lados. Aí se decide se fica |
| 4. E-mail | SES no lugar do Mailpit | Um alarme do Zabbix e um do Grafana chegam numa caixa real. No modo de teste, o SES só envia para endereços verificados |

**Para desligar tudo:** apagar servidor, snapshots, IP fixo, certificados e modelos do SiteWise. Servidor parado no Lightsail continua sendo cobrado; só para de custar quando é apagado.

### O que ainda não foi verificado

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
- Gratuito para sempre: [Lambda, DynamoDB e SNS](https://aws.amazon.com/free/serverless). [IoT Core e SiteWise](https://aws.amazon.com/free/iot/): 12 meses e nada, respectivamente
- [Basic Ingest](https://docs.aws.amazon.com/iot/latest/developerguide/iot-basic-ingest.html), [preço do EventBridge Scheduler](https://aws.amazon.com/eventbridge/pricing), [preço do Budgets](https://aws.amazon.com/aws-cost-management/aws-budgets/pricing)
- Quem já tem conta: [termos do nível gratuito](https://aws.amazon.com/free/terms)
