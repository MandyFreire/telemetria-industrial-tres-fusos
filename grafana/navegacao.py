"""Atalhos no topo de todos os painéis. Os do dado simulado levam junto o intervalo de tempo escolhido."""


def _atalho(titulo, uid, levar_tempo):
    return {"type": "link", "title": titulo, "url": f"/d/{uid}", "icon": "dashboard", "tags": [], "targetBlank": False,
            "asDropdown": False, "includeVars": False, "keepTime": levar_tempo, "tooltip": ""}


LINKS = [_atalho("Visão geral", "visao-geral", True), _atalho("Supervisor do turno", "supervisor-turno", True),
         _atalho("Integração", "tres-fusos", True),
         _atalho("Plantão", "plantao", False)]      # o plantão é ao vivo, a semana simulada é de 2027
