from datetime import date

from django.db.models import Avg, Count, Q

from core.models import Partida
from core.services.jogo import JogoError


def parse_date_param(raw_value: str | None, field_name: str) -> date | None:
    if not raw_value:
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError as exc:
        raise JogoError(
            "Informe uma data válida no formato YYYY-MM-DD.",
            status_code=400,
            field=field_name,
        ) from exc


def filtrar_partidas_finalizadas(
    *,
    data_de_raw: str | None = None,
    data_ate_raw: str | None = None,
    resultado_raw: str | None = None,
    filme_id_raw: str | None = None,
):
    data_de = parse_date_param(data_de_raw, "data_de")
    data_ate = parse_date_param(data_ate_raw, "data_ate")
    if data_de and data_ate and data_de > data_ate:
        raise JogoError(
            "A data inicial não pode ser maior que a data final.",
            status_code=400,
            field="data_de",
        )

    qs = Partida.objects.filter(
        status__in=[Partida.STATUS_VITORIA, Partida.STATUS_DERROTA]
    )
    if data_de:
        qs = qs.filter(iniciado_em__date__gte=data_de)
    if data_ate:
        qs = qs.filter(iniciado_em__date__lte=data_ate)

    resultado = (resultado_raw or "").strip().upper()
    if resultado:
        if resultado not in (Partida.STATUS_VITORIA, Partida.STATUS_DERROTA):
            raise JogoError(
                "Use VITORIA ou DERROTA.", status_code=400, field="resultado"
            )
        qs = qs.filter(status=resultado)

    filme_str = str(filme_id_raw or "").strip()
    if filme_str:
        if not filme_str.isdigit():
            raise JogoError(
                "Informe um ID de filme numérico.", status_code=400, field="filme_id"
            )
        qs = qs.filter(filme_alvo_id=int(filme_str))

    return qs, data_de, data_ate


def calcular_resumo_partidas(qs) -> dict:
    agg = qs.aggregate(
        total=Count("id"),
        vitorias=Count("id", filter=Q(status=Partida.STATUS_VITORIA)),
        derrotas=Count("id", filter=Q(status=Partida.STATUS_DERROTA)),
        media=Avg("tentativas_utilizadas", filter=Q(status=Partida.STATUS_VITORIA)),
    )
    total = agg["total"] or 0
    vitorias = agg["vitorias"] or 0
    derrotas = agg["derrotas"] or 0
    taxa = round((vitorias / total) * 100, 1) if total > 0 else 0.0
    media = round(float(agg["media"] or 0.0), 2)

    return {
        "total_partidas_finalizadas": total,
        "vitorias": vitorias,
        "derrotas": derrotas,
        "taxa_vitoria_percentual": taxa,
        "media_tentativas": media,
    }


def gerar_relatorio_admin(
    *,
    data_de_raw: str | None = None,
    data_ate_raw: str | None = None,
    resultado_raw: str | None = None,
    filme_id_raw: str | None = None,
) -> dict:
    qs, data_de, data_ate = filtrar_partidas_finalizadas(
        data_de_raw=data_de_raw,
        data_ate_raw=data_ate_raw,
        resultado_raw=resultado_raw,
        filme_id_raw=filme_id_raw,
    )
    resumo = calcular_resumo_partidas(qs)

    dist = {str(n): 0 for n in range(1, 7)}
    for row in (
        qs.filter(status=Partida.STATUS_VITORIA)
        .values("tentativas_utilizadas")
        .annotate(qtd=Count("id"))
    ):
        key = str(row["tentativas_utilizadas"])
        if key in dist:
            dist[key] = row["qtd"]

    dificeis_qs = qs.values(
        "filme_alvo_id", "filme_alvo__titulo", "filme_alvo__ano_lancamento"
    ).annotate(
        total_partidas=Count("id"),
        vitorias=Count("id", filter=Q(status=Partida.STATUS_VITORIA)),
        derrotas=Count("id", filter=Q(status=Partida.STATUS_DERROTA)),
    )

    filmes_mais_dificeis = []
    for item in dificeis_qs:
        tp = item["total_partidas"]
        taxa_derrota = round((item["derrotas"] / tp) * 100, 1) if tp > 0 else 0.0
        filmes_mais_dificeis.append(
            {
                "filme_id": item["filme_alvo_id"],
                "titulo": item["filme_alvo__titulo"],
                "ano_lancamento": item["filme_alvo__ano_lancamento"],
                "partidas": tp,
                "vitorias": item["vitorias"],
                "derrotas": item["derrotas"],
                "taxa_derrota_percentual": taxa_derrota,
            }
        )

    filmes_mais_dificeis.sort(
        key=lambda x: (-x["taxa_derrota_percentual"], -x["partidas"], x["titulo"])
    )

    return {
        "periodo": {
            "data_de": data_de.isoformat() if data_de else None,
            "data_ate": data_ate.isoformat() if data_ate else None,
        },
        **resumo,
        "distribuicao_tentativas": dist,
        "filmes_mais_dificeis": filmes_mais_dificeis,
    }
