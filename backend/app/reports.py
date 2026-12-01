import io
from datetime import date, timedelta

import pandas as pd

RESULT_LABELS = {"COMPLETED": "Sucesso", "FAILED": "Falha"}


def _fmt_duration(seconds) -> str | None:
    if pd.isna(seconds):
        return None
    seconds = int(round(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes}:{secs:02d}"


def history_table(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Data": df["started_at"].dt.strftime("%d/%m/%Y %H:%M:%S"),
        "Link": df["url"],
        "Título": df["title"],
        "Duração": df["duration_seconds"].map(_fmt_duration),
        "Tamanho (MB)": (df["size_bytes"].astype("Float64") / 1_048_576).round(2),
        "Resultado": df["status"].map(RESULT_LABELS).fillna(df["status"]),
        "Erro": df["error"],
        "Tempo de conversão (s)": df["elapsed_seconds"].astype("Float64").round(1),
        "Lote": df["batch_id"],
    })


def build_report(df: pd.DataFrame, days: int | None, today: date, top: int = 10) -> dict:
    total = len(df)
    ok = df[df["status"] == "COMPLETED"]
    failures = total - len(ok)

    if ok.empty:
        top_songs = []
    else:
        key = ok["video_id"].fillna(ok["url"])
        grouped = (
            ok.assign(_key=key)
            .groupby("_key", sort=False)
            .agg(titulo=("title", "first"), link=("url", "first"), downloads=("id", "size"))
            .sort_values("downloads", ascending=False, kind="stable")
            .head(top)
        )
        top_songs = [
            {"titulo": r.titulo, "link": r.link, "downloads": int(r.downloads)}
            for r in grouped.itertuples()
        ]

    if days:
        start = today - timedelta(days=days - 1)
    elif total:
        start = df["started_at"].min().date()
    else:
        start = today
    day_index = pd.date_range(start, today, freq="D").date
    per_day = (
        df.assign(dia=df["started_at"].dt.date, sucesso=df["status"].eq("COMPLETED"))
        .groupby("dia")
        .agg(total=("id", "size"), sucessos=("sucesso", "sum"))
        .reindex(day_index, fill_value=0)
    )
    por_dia = [
        {
            "data": d.isoformat(),
            "total": int(r.total),
            "sucessos": int(r.sucessos),
            "falhas": int(r.total - r.sucessos),
        }
        for d, r in zip(per_day.index, per_day.itertuples())
    ]

    def mean(series: pd.Series) -> float | None:
        value = series.mean()
        return None if pd.isna(value) else round(float(value), 1)

    return {
        "periodoDias": days,
        "inicio": start.isoformat(),
        "fim": today.isoformat(),
        "total": total,
        "sucessos": len(ok),
        "falhas": failures,
        "taxaFalha": round(failures / total * 100, 1) if total else 0.0,
        "tempoMedioConversao": mean(ok["elapsed_seconds"]),
        "duracaoMedia": mean(ok["duration_seconds"]),
        "tamanhoTotalMb": round(float(ok["size_bytes"].fillna(0).sum()) / 1_048_576, 1),
        "maisBaixadas": top_songs,
        "porDia": por_dia,
    }


def to_csv(table: pd.DataFrame) -> bytes:
    return table.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")


def to_excel(sheets: dict[str, pd.DataFrame]) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for name, frame in sheets.items():
            frame.to_excel(writer, sheet_name=name, index=False)
            ws = writer.sheets[name]
            for column in ws.columns:
                width = max((len(str(c.value)) for c in column if c.value is not None), default=8)
                ws.column_dimensions[column[0].column_letter].width = min(max(width + 2, 10), 60)
            ws.freeze_panes = "A2"
    return buffer.getvalue()


def report_sheets(report: dict, history: pd.DataFrame) -> dict[str, pd.DataFrame]:
    resumo = pd.DataFrame([
        ("Período", f"{report['inicio']} a {report['fim']}"),
        ("Total de downloads", report["total"]),
        ("Sucessos", report["sucessos"]),
        ("Falhas", report["falhas"]),
        ("Taxa de falha (%)", report["taxaFalha"]),
        ("Tempo médio de conversão (s)", report["tempoMedioConversao"]),
        ("Duração média das músicas", _fmt_duration(report["duracaoMedia"]) if report["duracaoMedia"] else None),
        ("Tamanho total baixado (MB)", report["tamanhoTotalMb"]),
    ], columns=["Indicador", "Valor"])
    top = pd.DataFrame(report["maisBaixadas"], columns=["titulo", "link", "downloads"])
    top.columns = ["Título", "Link", "Downloads"]
    per_day = pd.DataFrame(report["porDia"], columns=["data", "total", "sucessos", "falhas"])
    per_day.columns = ["Data", "Total", "Sucessos", "Falhas"]
    return {
        "Resumo": resumo,
        "Mais baixadas": top,
        "Por dia": per_day,
        "Histórico": history_table(history),
    }
