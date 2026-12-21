from fastapi import APIRouter

router = APIRouter(tags=["servico"])


@router.get("/")
def api_root() -> dict:
    return {"status": "ok", "servico": "controle-de-atestados", "versao_api": "v1"}


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "servico": "controle-de-atestados", "versao_api": "v1"}
