from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.views import exception_handler


class ConflictError(APIException):
    status_code = status.HTTP_409_CONFLICT
    default_detail = "Conflito de dados."
    default_code = "conflict"


def _flatten_validation_errors(data, prefix="") -> list[dict]:
    details = []
    if isinstance(data, dict):
        for key, value in data.items():
            field = key if not prefix else f"{prefix}.{key}"
            details.extend(_flatten_validation_errors(value, field))
    elif isinstance(data, list):
        for item in data:
            if isinstance(item, (dict, list)):
                details.extend(_flatten_validation_errors(item, prefix))
            else:
                details.append({"campo": prefix or "geral", "mensagem": str(item)})
    else:
        details.append({"campo": prefix or "geral", "mensagem": str(data)})
    return details


def custom_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, ValidationError):
        response.data = {
            "error": "Parâmetros inválidos",
            "code": response.status_code,
            "details": _flatten_validation_errors(response.data),
        }
    elif isinstance(exc, NotFound) or response.status_code == status.HTTP_404_NOT_FOUND:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        msg = str(detail) if detail and str(detail) != "Not found." else "Recurso não encontrado"
        response.data = {
            "error": msg,
            "code": status.HTTP_404_NOT_FOUND,
        }
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else response.data
        response.data = {
            "error": str(detail) if detail else "Erro na requisição",
            "code": response.status_code,
        }

    return response
