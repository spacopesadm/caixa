# -*- coding: utf-8 -*-
"""
Relatório do dia do Painel do Caixa.
Gera um PDF (precisa do reportlab) ou, se faltar, uma página HTML.
Usado pelo caixa.pyw; não precisa abrir este arquivo.
"""
import datetime as dt
import html
import json
import os
import time

META_MIN = 5      # até 5 min depois do horário: no prazo
LIMITE_MIN = 15   # acima de 15 min: muito atrasado

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def hm(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M")


def minutos_txt(v):
    v = int(round(v))
    if v < 60:
        return "%d min" % v
    return "%d h %02d min" % (v // 60, v % 60)


def lembretes(cfg):
    """Lembretes fixos como (id, minuto, nome com hora)."""
    out = []
    for row in cfg.get("lembretes_fixos", []):
        try:
            if len(row) > 3 and row[3] and dt.date.today().weekday() not in [int(x) for x in row[3]]:
                continue
            hora, nome = row[0].strip(), row[1]
            out.append(("lem" + hora.replace(":", ""), _to_min(hora), "%s (%s)" % (nome, hora)))
        except Exception:
            pass
    return out


def situacao(delay):
    if delay <= META_MIN:
        return "No prazo"
    if delay <= LIMITE_MIN:
        return "Atrasou"
    return "Muito atrasado"


def _to_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


# ------------------------------------------------------------------ dados
def coletar(state, cfg, agora=None):
    agora = agora or time.time()
    dia = dt.date.fromisoformat(state["date"])
    cfg = dict(cfg)
    sc = state.get("sched") or {}            # horário que valia naquele dia da semana
    for k in ("ao_chegar_horario", "tarde_horario", "horas_caixa"):
        if sc.get(k):
            cfg[k] = sc[k]
    nowd = dt.datetime.fromtimestamp(agora)
    m_agora = nowd.hour * 60 + nowd.minute if nowd.date() == dia else 24 * 60

    linhas = []
    for e in sorted(state.get("log", []), key=lambda x: x["done"]):
        atraso = max(0.0, (e["done"] - e["due"]) / 60.0)
        linhas.append({
            "tipo": e["k"], "id": str(e["id"]), "nome": e["nome"], "previsto": e["due"], "feito": e["done"],
            "atraso": atraso, "situacao": situacao(atraso), "nivel": e.get("nivel", 0), "adiou": e.get("adiou", 0),
            "pts": e.get("pts"), "pen": e.get("pen", 0), "func_id": e.get("func"),
        })

    feitos_am = {l["id"] for l in linhas if l["tipo"] == "am"} | {k for k, v in state.get("am", {}).items() if v}
    feitos_cx = {l["id"] for l in linhas if l["tipo"] == "cx"} | {k for k, v in state.get("cx", {}).items() if v}
    feitos_cf = {l["id"] for l in linhas if l["tipo"] == "conf"} | {k for k, v in state.get("last", {}).items() if v}

    pendentes, total = [], 0
    for iid, nome in cfg["ao_chegar"]:
        total += 1
        if iid not in feitos_am:
            pendentes.append(nome)
    for h in cfg["horas_caixa"]:
        if h * 60 <= m_agora:
            total += 1
            if str(h) not in feitos_cx:
                pendentes.append("Caixa das %dh" % h)
    for row in cfg["conferencias"]:
        total += 1
        if row[0] not in feitos_cf:
            pendentes.append(row[1])
    feitos_lem = {l["id"] for l in linhas if l["tipo"] == "lem"} | {k for k, v in state.get("lem", {}).items() if v}
    for lid, mn, nome in lembretes(cfg):
        if mn <= m_agora:
            total += 1
            if lid not in feitos_lem:
                pendentes.append(nome)
    concluidas = total - len(pendentes)

    atrasos = [l["atraso"] for l in linhas]
    media = sum(atrasos) / len(atrasos) if atrasos else 0.0
    no_prazo = sum(1 for a in atrasos if a <= META_MIN)
    vermelhos = sum(1 for l in linhas if l["nivel"] >= 2)
    adiadas = sum(l["adiou"] for l in linhas)

    horas = []
    for h in cfg["horas_caixa"]:
        l = next((x for x in linhas if x["tipo"] == "cx" and x["id"] == str(h)), None)
        if l:
            horas.append((h, l["atraso"]))
        elif h * 60 <= m_agora:
            horas.append((h, None))      # faltou
        else:
            horas.append((h, -1))        # ainda não chegou a hora

    melhorar, fortes = analisar(linhas, pendentes, vermelhos, adiadas)

    emps = [e for e in cfg.get("funcionarios", []) if str(e.get("nome", "")).strip()]
    nomes = {e["id"]: e["nome"] for e in emps}
    penal = list(state.get("penal", []))
    for l in linhas:
        l["func"] = nomes.get(l["func_id"], "")
    perda_demora = sum(l["pen"] or 0 for l in linhas)
    perda_nao_feito = sum(x.get("pen", 0) for x in penal)
    perdas = [(l["nome"], l["func"], "Demorou %s" % minutos_txt(l["atraso"]), l["pen"]) for l in linhas if l["pen"]]
    perdas += [(x.get("nome", ""), nomes.get(x.get("func"), ""), x.get("motivo", "Não feito"), x.get("pen", 0)) for x in penal]
    por_func = []
    pf = state.get("pts_func", {})
    for e in emps:
        mine = [l for l in linhas if l["func_id"] == e["id"]]
        perd = sum(l["pen"] or 0 for l in mine) + sum(x.get("pen", 0) for x in penal if x.get("func") == e["id"])
        if not mine and not pf.get(e["id"]) and not perd:
            continue
        por_func.append({"nome": e["nome"], "tarefas": len(mine),
                         "media": (sum(l["atraso"] for l in mine) / len(mine)) if mine else None,
                         "pontos": pf.get(e["id"], 0), "perdidos": perd})
    if perda_demora + perda_nao_feito:
        melhorar.append("Pontos perdidos hoje: %d (demora: %d, tarefa não feita: %d)." %
                        (perda_demora + perda_nao_feito, perda_demora, perda_nao_feito))
    pi = state.get("placar_info") or {}
    if pi.get("sequencia", 0) >= 2:
        fortes.append("Sequência de %d dias com todas as tarefas concluídas." % pi["sequencia"])
    if pi.get("meta") and pi.get("semana", 0) >= pi["meta"]:
        fortes.append("Meta da semana batida (%d de %d pontos)." % (pi["semana"], pi["meta"]))

    return {
        "dia": dia, "loja": cfg.get("nome_loja", ""), "caixa": cfg.get("nome_caixa", ""),
        "linhas": linhas, "pendentes": pendentes, "total": total, "concluidas": concluidas,
        "media": media, "no_prazo": no_prazo, "vermelhos": vermelhos, "adiadas": adiadas,
        "horas": horas, "avisos": state.get("shown", 0), "confirmados": state.get("ok", 0),
        "pausas": state.get("pausas", 0), "melhorar": melhorar, "fortes": fortes,
        "gerado": agora, "placar": pi, "emps": emps, "por_func": por_func, "perdas": perdas,
        "perda_total": perda_demora + perda_nao_feito, "perda_demora": perda_demora, "perda_nao_feito": perda_nao_feito,
        "fechado": bool(sc) and sc.get("aberto") is False,
    }


def analisar(linhas, pendentes, vermelhos, adiadas):
    """Gera os textos de 'o que melhorar' e 'pontos fortes' a partir dos números do dia."""
    melhorar, fortes = [], []
    if pendentes:
        melhorar.append("Não foi feito hoje: %s." % ", ".join(pendentes))

    grupos = {}
    for l in linhas:
        nome = "Abertura" if l["tipo"] == "am" else ("Caixa de hora em hora" if l["tipo"] == "cx" else l["nome"])
        grupos.setdefault(nome, []).append(l["atraso"])
    resumo = []
    for nome, v in grupos.items():
        valor = max(v) if nome == "Abertura" else sum(v) / len(v)   # abertura: tempo até ficar completa
        resumo.append((valor, nome))
    resumo.sort(reverse=True)

    leves = []
    for valor, nome in resumo:
        if nome == "Abertura":
            if valor > META_MIN:
                melhorar.append("Abertura: o checklist só ficou completo %s depois do horário de abrir." % minutos_txt(valor))
        elif valor > LIMITE_MIN:
            melhorar.append("%s: demorou em média %s, acima do limite de %d min. Prioridade para melhorar." %
                            (nome, minutos_txt(valor), LIMITE_MIN))
        elif valor > META_MIN:
            leves.append("%s (%s)" % (nome, minutos_txt(valor)))
    if leves:
        melhorar.append("Dá para chegar a até %d min em: %s." % (META_MIN, ", ".join(leves[:4]) + ("..." if len(leves) > 4 else "")))

    cx = [l for l in linhas if l["tipo"] == "cx"]
    if cx:
        pior = max(cx, key=lambda x: x["atraso"])
        if pior["atraso"] > LIMITE_MIN:
            melhorar.append("O caixa mais atrasado foi o das %sh (%s)." % (pior["id"], minutos_txt(pior["atraso"])))
    if vermelhos:
        melhorar.append("%d %s ao aviso vermelho (mais de 8 minutos sem ser feita)." %
                        (vermelhos, "tarefa chegou" if vermelhos == 1 else "tarefas chegaram"))
    if adiadas:
        melhorar.append("O aviso foi adiado %d %s; adiar atrasa o fechamento do caixa." %
                        (adiadas, "vez" if adiadas == 1 else "vezes"))
    if not melhorar:
        melhorar.append("Nenhum ponto crítico hoje. Manter o ritmo.")
    melhorar = melhorar[:6]

    ok = [l for l in linhas if l["atraso"] <= META_MIN]
    if ok:
        fortes.append("%d de %d tarefas feitas em até %d min do horário." % (len(ok), len(linhas), META_MIN))
    if linhas:
        rap = min(linhas, key=lambda x: x["atraso"])
        fortes.append("Mais rápido do dia: %s (%s)." % (rap["nome"], "na hora" if rap["atraso"] < 1 else minutos_txt(rap["atraso"])))
    if linhas and not pendentes:
        fortes.append("Todas as tarefas do dia foram concluídas.")
    return melhorar, fortes


# ------------------------------------------------------------------ PDF
def semana(base_dir, dia, cfg):
    """Resumo dos 6 dias anteriores (lidos de historico/AAAA-MM-DD.json, gravado quando o relatório de cada dia é gerado)."""
    out = []
    for k in range(6, 0, -1):
        dd = dia - dt.timedelta(days=k)
        arq = os.path.join(base_dir, "historico", dd.isoformat() + ".json")
        try:
            with open(arq, "r", encoding="utf-8") as f:
                st = json.load(f)
            x = coletar(st, cfg, dt.datetime.combine(dd, dt.time(23, 59)).timestamp())
            out.append({"dia": dd, "pct": int(round(100.0 * x["concluidas"] / x["total"])) if x["total"] else 0,
                        "media": x["media"] if x["linhas"] else None})
        except Exception:
            continue
    return out


def render_pdf(d, caminho):
    """Relatório do dia em UMA folha: números, 3 gráficos de rosca, o que melhorar, equipe e as tarefas mais demoradas."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from reportlab.graphics.shapes import Circle, Drawing, Rect, String, Wedge
    from reportlab.platypus import HRFlowable, KeepInFrame, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    INK = colors.HexColor("#14202E")
    GREY = colors.HexColor("#5B6878")
    LINE = colors.HexColor("#DDE3EC")
    TRILHO = colors.HexColor("#EEF1F6")
    PINK = colors.HexColor("#E0246F")
    GREEN = colors.HexColor("#13805A")
    AMBER = colors.HexColor("#E0A100")
    RED = colors.HexColor("#C8102E")
    CINZA = colors.HexColor("#C5CCD8")
    PAPER = colors.HexColor("#F3F5F8")

    def cor(v):
        return GREEN if v <= META_MIN else (AMBER if v <= LIMITE_MIN else RED)

    M = 14 * mm
    W = A4[0] - 2 * M
    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
    small = ParagraphStyle("s", parent=base, fontSize=7.8, leading=10, textColor=GREY)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=20, leading=23)
    h2 = ParagraphStyle("h2", parent=base, fontName="Helvetica-Bold", fontSize=10.5, leading=13, spaceAfter=3)
    item = ParagraphStyle("i", parent=base, fontSize=8.6, leading=11, leftIndent=9, bulletIndent=0, spaceAfter=2)

    dia = d["dia"]
    titulo = "%s, %d de %s de %d" % (DIAS[dia.weekday()], dia.day, MESES[dia.month - 1], dia.year)
    quem = " · ".join(x for x in [("Loja: " + d["loja"]) if d["loja"] else "", ("Caixa: " + d["caixa"]) if d["caixa"] else ""] if x)

    def secao(txt):
        hr = HRFlowable(width="100%", thickness=0.6, color=LINE, spaceBefore=7, spaceAfter=6)
        hr.keepWithNext = 1
        return [hr, Paragraph(txt, h2)]

    story = [Paragraph("Relatório do Caixa", h1),
             Paragraph(titulo + (" · " + quem if quem else ""), ParagraphStyle("sub", parent=base, textColor=GREY)),
             HRFlowable(width=34, thickness=3, color=PINK, spaceBefore=3, spaceAfter=8, hAlign="LEFT")]

    # ---- 4 números (cartões separados)
    pct = int(round(100.0 * d["concluidas"] / d["total"])) if d["total"] else 0
    GAP = 7
    TW = (W - 3 * GAP) / 4.0

    def tile(valor, rotulo, cor_v=INK):
        g = Drawing(TW, 44)
        g.add(Rect(0, 0, TW, 44, rx=7, ry=7, fillColor=PAPER, strokeColor=None))
        g.add(String(9, 23, valor, fontName="Helvetica-Bold", fontSize=15, fillColor=cor_v))
        g.add(String(9, 9, rotulo, fontName="Helvetica", fontSize=7, fillColor=GREY))
        return g
    tiles = [tile("%d de %d" % (d["concluidas"], d["total"]), "tarefas concluídas (%d%%)" % pct, GREEN if pct == 100 else INK),
             tile(minutos_txt(d["media"]) if d["linhas"] else "-", "demora média", cor(d["media"]) if d["linhas"] else INK),
             tile("%d de %d" % (d["no_prazo"], len(d["linhas"])), "feitas em até %d min" % META_MIN),
             tile(str(d["vermelhos"]), "avisos vermelhos", RED if d["vermelhos"] else INK)]
    linha_t = []
    for i, tl in enumerate(tiles):
        linha_t.append(tl)
        if i < 3:
            linha_t.append("")
    t = Table([linha_t], colWidths=[TW, GAP, TW, GAP, TW, GAP, TW])
    t.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                           ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(t)
    extra = ["Avisos: %d (confirmados %d)" % (d["avisos"], d["confirmados"]), "pausas: %d" % d["pausas"], "adiamentos: %d" % d["adiadas"]]
    pi = d.get("placar") or {}
    if pi:
        extra.append("pontos do dia: %d" % pi.get("pontos", 0))
        if pi.get("meta"):
            extra.append("semana: %d de %d" % (pi.get("semana", 0), pi["meta"]))
    if d["perda_total"]:
        extra.append("pontos perdidos: %d" % d["perda_total"])
    story.append(Spacer(1, 5))
    story.append(Paragraph(" · ".join(extra), small))

    # ---- 3 gráficos de rosca
    def rosca(titulo_, partes, centro, centro_rot):
        """partes: [(rótulo, quantidade, cor)]. Rosca à esquerda, legenda à direita."""
        cw = (W - 2 * GAP) / 3.0
        g = Drawing(cw, 112)
        g.add(Rect(0, 0, cw, 112, rx=8, ry=8, fillColor=PAPER, strokeColor=None))
        g.add(String(10, 98, titulo_, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
        cx, cy, r, ri = 40, 48, 33, 21
        total = float(sum(q for _, q, _ in partes))
        if total <= 0:
            g.add(Wedge(cx, cy, r, 0, 359.99, radius1=ri, fillColor=CINZA, strokeColor=None))
        else:
            ang = 90.0
            for _, q, c in partes:
                if q <= 0:
                    continue
                fim = ang - 360.0 * q / total
                if q == total:
                    g.add(Wedge(cx, cy, r, 0, 359.99, radius1=ri, fillColor=c, strokeColor=None))
                else:
                    g.add(Wedge(cx, cy, r, fim, ang, radius1=ri, fillColor=c, strokeColor=colors.white, strokeWidth=1.2))
                ang = fim
        g.add(String(cx, cy - 1, centro, fontName="Helvetica-Bold", fontSize=11, fillColor=INK, textAnchor="middle"))
        g.add(String(cx, cy - 10, centro_rot, fontName="Helvetica", fontSize=6, fillColor=GREY, textAnchor="middle"))
        y = 72
        for rot, q, c in partes:
            g.add(Rect(86, y - 1, 7, 7, rx=2, ry=2, fillColor=c, strokeColor=None))
            g.add(String(97, y, "%d  %s" % (q, rot), fontName="Helvetica", fontSize=7.5, fillColor=INK))
            y -= 15
        return g
    leves = sum(1 for l in d["linhas"] if META_MIN < l["atraso"] <= LIMITE_MIN)
    graves = sum(1 for l in d["linhas"] if l["atraso"] > LIMITE_MIN)
    pend = len(d["pendentes"])
    horas_ok = sum(1 for _, v in d["horas"] if v not in (None, -1) and v <= META_MIN)
    horas_at = sum(1 for _, v in d["horas"] if v not in (None, -1) and v > META_MIN)
    horas_fa = sum(1 for _, v in d["horas"] if v is None)
    r1 = rosca("Tarefas do dia", [("feitas", d["concluidas"], GREEN), ("pendentes", max(0, d["total"] - d["concluidas"]), CINZA)],
               "%d%%" % pct, "concluído")
    r2 = rosca("Pontualidade", [("no prazo", d["no_prazo"], GREEN), ("atraso leve", leves, AMBER), ("muito atrasadas", graves, RED), ("não feitas", pend, CINZA)],
               "%d" % len(d["linhas"]), "feitas")
    r3 = rosca("Caixa de hora em hora", [("na hora", horas_ok, GREEN), ("atrasou", horas_at, AMBER), ("faltou", horas_fa, RED)],
               "%d" % len(d["horas"]), "conferências")
    cwid = (W - 2 * GAP) / 3.0
    tr = Table([[r1, "", r2, "", r3]], colWidths=[cwid, GAP, cwid, GAP, cwid])
    tr.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                            ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
    story.append(Spacer(1, 8))
    story.append(tr)

    # ---- melhorar | fortes (lado a lado, resumido)
    def coluna(titulo_, lista):
        return [Paragraph(titulo_, h2)] + [Paragraph(html.escape(x), item, bulletText="•") for x in lista]
    story.extend(secao("Resumo do dia"))
    melhorar = d["melhorar"][:3]
    fortes = d["fortes"][:2]
    colw = (W - 16) / 2.0
    if fortes:
        tb = Table([[coluna("O que melhorar", melhorar), "", coluna("Pontos fortes", fortes)]], colWidths=[colw, 16, colw])
        tb.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                ("LINEBEFORE", (0, 0), (0, 0), 2.2, AMBER), ("LEFTPADDING", (0, 0), (0, 0), 8),
                                ("LINEBEFORE", (2, 0), (2, 0), 2.2, GREEN), ("LEFTPADDING", (2, 0), (2, 0), 8)]))
        story.append(tb)
    else:
        story.extend(coluna("O que melhorar", melhorar))

    # ---- equipe (tabela enxuta)
    cell = ParagraphStyle("c", parent=base, fontSize=8.6, leading=10)
    if d["por_func"]:
        story.extend(secao("Equipe"))
        lf = [["Funcionário", "Tarefas", "Demora média", "Pontos", "Perdidos"]]
        ex = []
        for i, f in enumerate(d["por_func"][:6], start=1):
            lf.append([Paragraph(html.escape(f["nome"]), cell), str(f["tarefas"]),
                       minutos_txt(f["media"]) if f["media"] is not None else "-", str(f["pontos"]),
                       ("-%d" % f["perdidos"]) if f["perdidos"] else "0"])
            if f["perdidos"]:
                ex.append(("TEXTCOLOR", (4, i), (4, i), RED))
        te = Table(lf, colWidths=[W * 0.34, W * 0.14, W * 0.2, W * 0.16, W * 0.16], repeatRows=1)
        te.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 7.5), ("FONTSIZE", (0, 1), (-1, -1), 8.6),
                                ("TEXTCOLOR", (0, 0), (-1, 0), GREY), ("LINEBELOW", (0, 0), (-1, 0), 0.8, LINE), ("LINEBELOW", (0, 1), (-1, -1), 0.3, LINE),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                                ("LEFTPADDING", (0, 0), (-1, -1), 3)] + ex))
        story.append(te)

    # ---- as mais demoradas (barras finas, só as 6 piores)
    barras = []
    for l in d["linhas"]:
        nome = l["nome"]
        if l["tipo"] == "conf" and sum(1 for x in d["linhas"] if x["nome"] == nome and x["tipo"] == "conf") > 1:
            nome = "%s (%s)" % (nome, hm(l["feito"]))
        barras.append((nome, l["atraso"]))
    barras.sort(key=lambda x: x[1], reverse=True)
    barras = ([(n, None) for n in d["pendentes"]][:3] + barras)[:6]
    if barras:
        story.extend(secao("Tarefas mais demoradas / não feitas"))
        row_h, lab_w, val_w = 16, 160, 56
        area = W - lab_w - val_w
        mx = max([v for _, v in barras if v is not None] + [LIMITE_MIN + 5])
        mx = min(int(((mx + 4) // 5) * 5), 60)
        g = Drawing(W, row_h * len(barras) + 2)
        for i, (nome, v) in enumerate(barras):
            y = row_h * len(barras) - (i + 1) * row_h + 4
            txt = nome
            while stringWidth(txt, "Helvetica", 8) > lab_w - 12 and len(txt) > 4:
                txt = txt[:-2]
            if txt != nome:
                txt = txt.rstrip() + "..."
            g.add(String(lab_w - 8, y + 1.5, txt, fontName="Helvetica", fontSize=8, fillColor=INK, textAnchor="end"))
            g.add(Rect(lab_w, y, area, 7, rx=3.5, ry=3.5, fillColor=TRILHO, strokeColor=None))
            if v is None:
                g.add(String(lab_w + area + 8, y + 1, "NÃO FEITO", fontName="Helvetica-Bold", fontSize=7.2, fillColor=RED))
            else:
                w_ = max(7, area * min(v, mx) / float(mx))
                g.add(Rect(lab_w, y, w_, 7, rx=3.5, ry=3.5, fillColor=cor(v), strokeColor=None))
                g.add(String(lab_w + area + 8, y + 1, "na hora" if v < 1 else minutos_txt(v), fontName="Helvetica-Bold", fontSize=7.8, fillColor=INK))
        story.append(g)

    # ---- últimos 7 dias (só aparece quando há dias anteriores guardados)
    sem = list(d.get("semana") or []) + [{"dia": dia, "pct": pct, "media": d["media"] if d["linhas"] else None}]
    if len(sem) >= 2:
        story.extend(secao("Últimos 7 dias · tarefas concluídas"))
        n = len(sem)
        gs = Drawing(W, 70)
        cw_ = W / float(n)
        for i, x in enumerate(sem):
            cx = cw_ * i + cw_ / 2.0
            bw = min(30, cw_ * 0.45)
            gs.add(Rect(cx - bw / 2.0, 16, bw, 42, rx=5, ry=5, fillColor=TRILHO, strokeColor=None))
            hb = max(5, 42 * x["pct"] / 100.0)
            c_ = GREEN if x["pct"] >= 90 else (AMBER if x["pct"] >= 60 else RED)
            gs.add(Rect(cx - bw / 2.0, 16, bw, hb, rx=5, ry=5, fillColor=c_, strokeColor=None))
            gs.add(String(cx, 61, "%d%%" % x["pct"], fontName="Helvetica-Bold", fontSize=8, fillColor=INK, textAnchor="middle"))
            gs.add(String(cx, 5, DIAS[x["dia"].weekday()][:3] + " " + x["dia"].strftime("%d/%m"), fontName="Helvetica", fontSize=7, fillColor=GREY, textAnchor="middle"))
        story.append(gs)

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(PINK)
        canvas.rect(M, A4[1] - 9 * mm, 20 * mm, 2.6 * mm, stroke=0, fill=1)
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(M, 8 * mm, "Painel do Caixa · gerado em %s às %s" %
                          (dt.datetime.fromtimestamp(d["gerado"]).strftime("%d/%m/%Y"), hm(d["gerado"])))
        canvas.restoreState()

    doc = SimpleDocTemplate(caminho, pagesize=A4, leftMargin=M, rightMargin=M, topMargin=15 * mm, bottomMargin=14 * mm,
                            title="Relatório do Caixa " + dia.isoformat(), author="Painel do Caixa")
    # tudo cabe em uma folha: se por acaso passar, o conteúdo é reduzido um pouco em vez de abrir uma segunda página
    quadro = KeepInFrame(W, A4[1] - 29 * mm, story, mode="shrink")
    doc.build([quadro], onFirstPage=rodape, onLaterPages=rodape)


# ------------------------------------------------------------------ HTML (se faltar o reportlab)
def render_html(d, caminho):
    dia = d["dia"]
    def cor(v):
        return "#13805A" if v <= META_MIN else ("#D98A00" if v <= LIMITE_MIN else "#C8102E")
    mx = max([l["atraso"] for l in d["linhas"]] + [LIMITE_MIN + 5])
    barras = ""
    for l in d["linhas"]:
        barras += '<div class="r"><span>%s</span><i style="width:%.0f%%;background:%s"></i><b>%s</b></div>' % (
            html.escape(l["nome"]), max(1, 100 * l["atraso"] / mx), cor(l["atraso"]), minutos_txt(l["atraso"]))
    for n in d["pendentes"]:
        barras += '<div class="r"><span>%s</span><b style="color:#C8102E">NÃO FEITO</b></div>' % html.escape(n)
    lis = lambda xs: "".join("<li>%s</li>" % html.escape(x) for x in xs)
    page = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Relatório do Caixa</title>
<style>body{font:15px/1.5 Segoe UI,Arial,sans-serif;color:#14202E;max-width:760px;margin:24px auto;padding:0 16px}
h1{margin:0}.r{display:flex;align-items:center;gap:10px;margin:4px 0}.r span{width:230px}.r i{display:block;height:12px}
.k{display:flex;gap:12px;flex-wrap:wrap}.k div{border:1px solid #CBD3DE;padding:10px 14px;background:#F3F5F8}.k b{font-size:22px;display:block}</style>
<h1>Relatório do Caixa</h1><p>%s, %d de %s de %d %s</p>
<div class="k"><div><b>%d de %d</b>tarefas concluídas</div><div><b>%s</b>demora média</div><div><b>%d</b>avisos vermelhos</div></div>
<h2>Tempo de demora por tarefa</h2>%s<h2>O que precisa melhorar</h2><ul>%s</ul><h2>Pontos fortes</h2><ul>%s</ul></html>""" % (
        DIAS[dia.weekday()], dia.day, MESES[dia.month - 1], dia.year, html.escape(d["loja"]),
        d["concluidas"], d["total"], minutos_txt(d["media"]) if d["linhas"] else "-", d["vermelhos"],
        barras, lis(d["melhorar"]), lis(d["fortes"]))
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(page)


# ------------------------------------------------------------------ resumo em texto (corpo do e-mail)
def resumo_texto(state, cfg, agora=None):
    d = coletar(state, cfg, agora)
    dia = d["dia"]
    pct = int(round(100.0 * d["concluidas"] / d["total"])) if d["total"] else 0
    L = []
    if d["loja"]:
        L.append(d["loja"])
    L.append("Relatório do caixa - %s, %d de %s de %d" % (DIAS[dia.weekday()], dia.day, MESES[dia.month - 1], dia.year))
    L.append("")
    L.append("Tarefas concluídas: %d de %d (%d%%)" % (d["concluidas"], d["total"], pct))
    if d["linhas"]:
        L.append("Demora média após o horário: %s" % minutos_txt(d["media"]))
        L.append("Feitas em até %d min: %d de %d" % (META_MIN, d["no_prazo"], len(d["linhas"])))
    L.append("Chegaram ao aviso vermelho: %d" % d["vermelhos"])
    if d["perda_total"]:
        L.append("Pontos perdidos: %d" % d["perda_total"])
    for f in d["por_func"]:
        L.append("- %s: %d pontos, %d tarefas, perdeu %d" % (f["nome"], f["pontos"], f["tarefas"], f["perdidos"]))
    if d["pendentes"]:
        L.append("")
        L.append("Não foi feito: " + ", ".join(d["pendentes"]) + ".")
    L.append("")
    L.append("O que precisa melhorar:")
    L += ["- " + x for x in d["melhorar"]]
    if d["fortes"]:
        L.append("")
        L.append("Pontos fortes:")
        L += ["- " + x for x in d["fortes"]]
    L.append("")
    L.append("O relatório completo, com gráficos, está no arquivo em anexo.")
    return "\n".join(L)


# ------------------------------------------------------------------ entrada
def gerar(state, cfg, pasta, base_dir, agora=None):
    """Gera o relatório do dia e devolve o caminho do arquivo."""
    d = coletar(state, cfg, agora)
    try:
        d["semana"] = semana(base_dir, d["dia"], cfg)
    except Exception:
        d["semana"] = []
    os.makedirs(pasta, exist_ok=True)
    nome = "Relatorio-Caixa-%s" % d["dia"].isoformat()
    try:  # cópia dos números do dia, para comparar com outros dias depois
        hist = os.path.join(base_dir, "historico")
        os.makedirs(hist, exist_ok=True)
        with open(os.path.join(hist, d["dia"].isoformat() + ".json"), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception:
        pass
    try:
        caminho = os.path.join(pasta, nome + ".pdf")
        render_pdf(d, caminho)
    except ImportError:
        caminho = os.path.join(pasta, nome + ".html")
        render_html(d, caminho)
    return caminho
