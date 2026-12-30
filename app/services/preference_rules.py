"""Preferências individuais aceitas pelo servidor e interpretadas pelo cliente."""

SCREENS = {
    "visao_geral": "Visão geral",
    "funcionarios": "Funcionários",
    "unidades": "Unidades",
    "cargos": "Cargos",
    "medicos": "Médicos",
    "atestados": "Atestados",
    "cats": "Controle de CAT",
    "relatorios": "Relatórios",
    "backup": "Backup",
    "configuracoes": "Configurações",
    "usuarios": "Usuários",
}
DEFAULTS = {"menu_recolhido": False, "tela_inicial": "visao_geral"}


def normalize(data) -> dict:
    """Valores inválidos ou ausentes caem no padrão, sem impedir o acesso."""
    data = data if isinstance(data, dict) else {}
    screen = data.get("tela_inicial")
    collapsed = data.get("menu_recolhido")
    return {
        "menu_recolhido": collapsed if isinstance(collapsed, bool) else DEFAULTS["menu_recolhido"],
        "tela_inicial": screen if screen in SCREENS else DEFAULTS["tela_inicial"],
    }
