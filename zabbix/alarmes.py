"""Catálogo dos alarmes do Zabbix. Uma fonte só: daqui saem o template, o texto do e-mail e as tabelas de ALARMES.md.

A severidade vem da consequência, não do tipo de falha:
  Alta   o plantão fica cego: enquanto durar, nenhum outro alarme é confiável
  Média  o painel mostra dado errado e ninguém percebe olhando a tela
  Aviso  falta dado, e a falta aparece no painel
"""
PRAZO = {"HIGH": "15 min", "AVERAGE": "1 h", "WARNING": "até o fim do turno"}
NOME_SEVERIDADE = {"HIGH": "Alta", "AVERAGE": "Média", "WARNING": "Aviso"}
RUNBOOK = "https://github.com/MandyFreire/telemetria-industrial-tres-fusos/blob/main/ALARMES.md"

# chave: (título na documentação, severidade, escopo, o que significa, causa provável, ação)
ALARMES = {
    "sonda": ("Sonda de saúde sem resposta", "HIGH", "availability",
              "O Zabbix não lê a sonda há 3 min. Atraso, dado congelado, link, fila e arquivos ficam sem vigilância.",
              "A sonda ou o PostgreSQL parou.",
              "Abra /saude no navegador. Veja `docker compose ps sonda postgres` e reinicie o que estiver parado."),
    "congelado": ("Dado congelado", "AVERAGE", "performance",
                  "O estado diz rodando, mas o contador de caixas não anda há 10 min. O atraso fica normal.",
                  "O CLP parou e o gateway repete o último valor.",
                  "Compare o contador na tela do equipamento com o do painel. Avise o supervisor de que o número não vale e reinicie o CLP ou o gateway."),
    "divergencia": ("Gateway e CLP discordam da velocidade", "AVERAGE", "performance",
                    "A leitura direta do CLP e a do gateway ficaram diferentes por 5 min inteiros.",
                    "Mapa de registradores ou ordem das palavras mudou, ou o CLP congelou para o gateway.",
                    "Confirme a velocidade no equipamento para saber qual lado está certo. Depois reveja a última mudança no CLP ou no gateway."),
    "sem_carimbo": ("Parada sem carimbo do CLP", "AVERAGE", "security",
                    "O sorter de São Paulo aparece parado, mas o CLP não carimbou a hora da parada. O painel mostra uma parada comum.",
                    "Alguém escreveu no registrador de estado pela rede, ou o programa do CLP mudou.",
                    "Confirme no equipamento se ele parou e avise o supervisor. Descubra quem falou com o CLP na porta Modbus e bloqueie o que não for o gateway."
                    " Só religue depois."),
    "clp": ("CLP sem resposta por Modbus", "WARNING", "availability",
            "O Zabbix não lê o CLP de São Paulo há 2 min.",
            "CLP desligado, rede interrompida ou porta 502 bloqueada.",
            "Teste a rede até o CLP e veja se ele está ligado. Se só o Zabbix falha e o painel anda, o problema é o caminho do Zabbix."),
    "broker": ("Nenhuma mensagem no broker", "WARNING", "availability",
               "O broker da Irlanda não recebe nada há 2 min, com o link no ar.",
               "O Node-RED da borda ou o broker parou.",
               "Veja se o broker responde e depois o fluxo do Node-RED."),
    "link": ("Link da borda fora do ar", "WARNING", "availability",
             "A borda da Irlanda perdeu o link e está guardando as mensagens. Elas chegam quando o link voltar.",
             "Falha da operadora ou do roteador.",
             "Acompanhe a fila. Se o link não voltar em 30 min, acione a operadora."),
    "fila": ("Fila da borda alta", "WARNING", "capacity",
             "Há mensagens demais guardadas na borda. Se ela reiniciar, podem se perder.",
             "O link está fora há muito tempo, ou voltou e o reenvio não anda.",
             "Não reinicie a borda. Resolva o link primeiro."),
    "ftp": ("Nenhum arquivo novo do México", "WARNING", "availability",
            "O script do México parou de entregar arquivos na pasta de FTP.",
            "Script parado, disco cheio ou senha do FTP vencida.",
            "Veja o agendamento do script e o espaço em disco. O arquivo atrasado entra sozinho quando ele voltar."),
    "atraso": ("Dado atrasado", "WARNING", "performance",
               "O painel do supervisor está mostrando dado velho deste site.",
               "O gateway deste site parou. As outras causas têm alarme próprio e seguram este.",
               "Veja o log do gateway e se ele consegue gravar no PostgreSQL."),
}


def descricao(chave):
    """O texto que vai no gatilho e, por ele, no e-mail."""
    _, sev, _, significa, causa, acao = ALARMES[chave]
    return f"{significa} Causa provável: {causa} O que fazer: {acao.replace('`', '')} Prazo: {PRAZO[sev]}."


def ancora(chave):
    """O mesmo endereço que o GitHub gera para o título em ALARMES.md."""
    return ALARMES[chave][0].lower().replace(" ", "-")
