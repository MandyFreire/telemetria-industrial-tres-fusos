"""Gera nuvem/modelo.yaml, o modelo do CloudFormation, com o código de alarme.py dentro.

    python nuvem/gerar_modelo.py
"""
from pathlib import Path

AQUI = Path(__file__).parent
MODELO = '''# Gerado por nuvem/gerar_modelo.py. Não edite aqui.
AWSTemplateFormatVersion: "2010-09-09"
Description: Telemetria em tres fusos. IoT Core, DynamoDB e alarme de site sem dado. Projeto didatico.
Parameters:
  Email:
    Type: String
    Description: Recebe os avisos do alarme e do orcamento
  LimiteOrcamento:
    Type: Number
    Default: 1
    Description: Aviso de gasto da conta inteira, em dolares por mes
Resources:
  Orcamento:
    Type: AWS::Budgets::Budget
    Properties:
      Budget:
        BudgetName: tres-fusos
        BudgetType: COST
        TimeUnit: MONTHLY
        BudgetLimit: {Amount: !Ref LimiteOrcamento, Unit: USD}
      NotificationsWithSubscribers:
        - Notification: {NotificationType: ACTUAL, ComparisonOperator: GREATER_THAN, Threshold: 50}
          Subscribers: [{SubscriptionType: EMAIL, Address: !Ref Email}]
        - Notification: {NotificationType: FORECASTED, ComparisonOperator: GREATER_THAN, Threshold: 100}
          Subscribers: [{SubscriptionType: EMAIL, Address: !Ref Email}]
  Tabela:
    Type: AWS::DynamoDB::Table
    DeletionPolicy: Delete
    UpdateReplacePolicy: Delete
    Properties:
      TableName: tres-fusos-minuto
      # Capacidade fixa de proposito: a cota gratuita nao cobre o modo sob demanda
      BillingMode: PROVISIONED
      ProvisionedThroughput: {ReadCapacityUnits: 5, WriteCapacityUnits: 10}
      AttributeDefinitions:
        - {AttributeName: site, AttributeType: S}
        - {AttributeName: ts_utc, AttributeType: S}
      KeySchema:
        - {AttributeName: site, KeyType: HASH}
        - {AttributeName: ts_utc, KeyType: RANGE}
  Borda:
    Type: AWS::IoT::Thing
    Properties: {ThingName: borda-tres-fusos}
  PoliticaBorda:
    Type: AWS::IoT::Policy
    Properties:
      PolicyName: borda-tres-fusos
      PolicyDocument:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Action: iot:Connect
            Resource: !Sub "arn:${AWS::Partition}:iot:${AWS::Region}:${AWS::AccountId}:client/borda-tres-fusos"
          - Effect: Allow
            Action: iot:Publish
            Resource: !Sub "arn:${AWS::Partition}:iot:${AWS::Region}:${AWS::AccountId}:topic/$aws/rules/tres_fusos_minuto/tres-fusos/*/minuto"
  LogErros:
    Type: AWS::Logs::LogGroup
    DeletionPolicy: Delete
    UpdateReplacePolicy: Delete
    Properties: {LogGroupName: /tres-fusos/regra-erros, RetentionInDays: 14}
  PapelRegra:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Principal: {Service: iot.amazonaws.com}
            Action: sts:AssumeRole
            Condition: {StringEquals: {"aws:SourceAccount": !Ref AWS::AccountId}}
      Policies:
        - PolicyName: gravar
          PolicyDocument:
            Version: "2012-10-17"
            Statement:
              - {Effect: Allow, Action: "dynamodb:PutItem", Resource: !GetAtt Tabela.Arn}
              - Effect: Allow
                Action: ["logs:CreateLogStream", "logs:DescribeLogStreams", "logs:PutLogEvents"]
                Resource: !GetAtt LogErros.Arn
  Regra:
    Type: AWS::IoT::TopicRule
    Properties:
      RuleName: tres_fusos_minuto
      TopicRulePayload:
        AwsIotSqlVersion: "2016-03-23"
        # O site vem do topico, que o certificado restringe. recebido_ms e a hora da nuvem, para comparar com a da origem
        Sql: "SELECT *, topic(2) AS site, timestamp() AS recebido_ms FROM 'tres-fusos/+/minuto'"
        Actions:
          - DynamoDBv2: {PutItem: {TableName: !Ref Tabela}, RoleArn: !GetAtt PapelRegra.Arn}
        ErrorAction:
          CloudwatchLogs: {LogGroupName: !Ref LogErros, RoleArn: !GetAtt PapelRegra.Arn}
  Avisos:
    Type: AWS::SNS::Topic
    Properties:
      TopicName: tres-fusos-avisos
      Subscription: [{Protocol: email, Endpoint: !Ref Email}]
  LogAlarme:
    Type: AWS::Logs::LogGroup
    DeletionPolicy: Delete
    UpdateReplacePolicy: Delete
    Properties: {LogGroupName: /aws/lambda/tres-fusos-alarme, RetentionInDays: 14}
  PapelAlarme:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - {Effect: Allow, Principal: {Service: lambda.amazonaws.com}, Action: "sts:AssumeRole"}
      Policies:
        - PolicyName: alarme
          PolicyDocument:
            Version: "2012-10-17"
            Statement:
              - {Effect: Allow, Action: ["dynamodb:Query", "dynamodb:GetItem", "dynamodb:PutItem"], Resource: !GetAtt Tabela.Arn}
              - {Effect: Allow, Action: "sns:Publish", Resource: !Ref Avisos}
              - {Effect: Allow, Action: ["logs:CreateLogStream", "logs:PutLogEvents"], Resource: !Sub "${LogAlarme.Arn}"}
  Alarme:
    Type: AWS::Lambda::Function
    DependsOn: LogAlarme
    Properties:
      FunctionName: tres-fusos-alarme
      Runtime: python3.13
      Architectures: [arm64]
      Handler: index.handler
      MemorySize: 128
      Timeout: 15
      Role: !GetAtt PapelAlarme.Arn
      Environment: {Variables: {TABELA: !Ref Tabela, AVISOS: !Ref Avisos, LIMITE_S: "300"}}
      Code:
        ZipFile: |
@@CODIGO@@
  PapelAgenda:
    Type: AWS::IAM::Role
    Properties:
      AssumeRolePolicyDocument:
        Version: "2012-10-17"
        Statement:
          - {Effect: Allow, Principal: {Service: scheduler.amazonaws.com}, Action: "sts:AssumeRole"}
      Policies:
        - PolicyName: chamar
          PolicyDocument:
            Version: "2012-10-17"
            Statement:
              - {Effect: Allow, Action: "lambda:InvokeFunction", Resource: !GetAtt Alarme.Arn}
  Agenda:
    Type: AWS::Scheduler::Schedule
    Properties:
      Name: tres-fusos-alarme
      ScheduleExpression: rate(1 minute)
      FlexibleTimeWindow: {Mode: "OFF"}
      Target:
        Arn: !GetAtt Alarme.Arn
        RoleArn: !GetAtt PapelAgenda.Arn
        RetryPolicy: {MaximumRetryAttempts: 0}
'''


def gerar():
    codigo = "\n".join(("          " + l) if l else "" for l in (AQUI / "alarme.py").read_text().rstrip("\n").split("\n"))
    return MODELO.replace("@@CODIGO@@", codigo)


if __name__ == "__main__":
    (AQUI / "modelo.yaml").write_text(gerar())
