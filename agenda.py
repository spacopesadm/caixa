# -*- coding: utf-8 -*-
"""
Agenda da loja: entregas, condicionais, atendimentos, lembretes e avisos para um dia e hora.
Cada item: {id, data 'AAAA-MM-DD', hora 'HH:MM', tipo, titulo, detalhe, antes (min), feito (timestamp ou 0), apagado, mod (ms)}.
Itens são mesclados por id; vale o que tem 'mod' maior (serve para vários computadores e para o celular).
"""
import datetime as dt
import re
import time
import uuid

TIPOS_ENTREGA = ["Entrega", "Condicional (Levar)", "Condicional (Buscar)", "Troca"]
BUSCAR = "Vem buscar"        # a cliente (ou alguém por ela) vem buscar na loja: sem endereço, com controle de pagamento
FORMAS_PAGTO = ["Pix", "Cartão de débito", "Cartão de crédito", "Dinheiro", "Link de pagamento", "Outra forma"]
LEMBRETES = ["Lembrete", "Aviso", "Atendimento", "Mandar mensagem", "Ligar", "Cobrar"]
TIPOS_CLIENTE = ["Mandar mensagem", "Ligar", "Cobrar"]          # lembretes ligados a uma cliente (nome e telefone)
TIPOS = TIPOS_ENTREGA + [BUSCAR, "Condicional", "Buscar condicional"] + LEMBRETES
EXTRAS = ("cliente", "bairro", "cep", "telefone", "vendedor", "janela", "zona", "tempo", "endereco", "numero", "complemento", "referencia", "obs", "quem_busca", "pago", "pagamento", "troco", "troco_para", "presente")
ANTES = [0, 5, 10, 15, 30, 60]


def novo_id():
    return "a" + uuid.uuid4().hex[:9]


def parse_data(txt, hoje=None):
    """Aceita 15/11/2026, 15/11/26, 15/11 e 2026-11-15. Devolve 'AAAA-MM-DD'."""
    t = (txt or "").strip().replace(".", "/").replace("-", "/")
    hoje = hoje or dt.date.today()
    m = re.fullmatch(r"(\d{4})/(\d{1,2})/(\d{1,2})", t)
    if m:
        a, mes, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    else:
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", t)
        if not m:
            raise ValueError("Data inválida. Use dia/mês/ano, por exemplo 15/11/2026.")
        d, mes = int(m.group(1)), int(m.group(2))
        a = int(m.group(3)) if m.group(3) else hoje.year
        if a < 100:
            a += 2000
    try:
        return dt.date(a, mes, d).strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Essa data não existe. Use dia/mês/ano, por exemplo 15/11/2026.")


def parse_hora(txt):
    t = (txt or "").strip().lower().replace("h", ":").replace(".", ":")
    if t.endswith(":"):
        t += "00"
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?", t)
    if not m:
        raise ValueError("Hora inválida. Use por exemplo 14:00.")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        raise ValueError("Hora inválida. Use por exemplo 14:00.")
    return "%02d:%02d" % (h, mi)


def data_br(iso):
    try:
        return dt.datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def criar(data, hora, tipo, titulo, detalhe="", antes=0, id_=None, extra=None):
    titulo = (titulo or "").strip()
    if not titulo:
        raise ValueError("Escreva o que é (por exemplo: Condicional para Fulana).")
    it = {"id": id_ or novo_id(), "data": data, "hora": hora, "tipo": tipo if tipo in TIPOS else "Aviso", "titulo": titulo[:120],
            "detalhe": (detalhe or "").strip()[:600], "antes": int(antes) if int(antes) in ANTES else 0, "feito": 0, "apagado": False,
            "mod": int(time.time() * 1000)}
    for k in EXTRAS:
        if extra and extra.get(k) not in (None, ""):
            it[k] = str(extra[k])[:120]
    return it


def prazo(item):
    """Momento (timestamp) em que o aviso deve tocar."""
    return dt.datetime.strptime("%s %s" % (item["data"], item["hora"]), "%Y-%m-%d %H:%M").timestamp()


def valido(it):
    return isinstance(it, dict) and it.get("id") and it.get("titulo") and it.get("data") and it.get("hora")


def mesclar(atual, novos):
    """Une duas listas por id; fica o item de 'mod' maior."""
    por = {}
    for it in list(atual or []) + list(novos or []):
        if not valido(it):
            continue
        a = por.get(it["id"])
        if a is None or int(it.get("mod", 0)) > int(a.get("mod", 0)):
            por[it["id"]] = it
    return sorted(por.values(), key=lambda x: (x["data"], x["hora"], x["id"]))


def limpar(lista, hoje=None, dias=45):
    corte = ((hoje or dt.date.today()) - dt.timedelta(days=dias)).strftime("%Y-%m-%d")
    return [it for it in lista if it.get("data", "") >= corte]


def vivos(lista):
    return [it for it in lista if not it.get("apagado")]


def da_data(lista, iso):
    return [it for it in vivos(lista) if it["data"] == iso]


QUALQUER = "Qualquer horário"      # entrega sem horário marcado: o cliente aceita receber a qualquer hora do dia


def e_qualquer(j):
    import unicodedata
    t = unicodedata.normalize("NFD", str(j or "")).encode("ascii", "ignore").decode().lower().replace(" ", "")
    return t.startswith("qualquer") or t in ("livre", "diatodo", "indiferente")


def janela_inicio(j, padrao="09:00"):
    if e_qualquer(j):
        return parse_hora(padrao)
    return parse_hora((j or "").split("-")[0])


def parse_janela(j):
    """'09:00-11:00' (ou '9h-11h') -> '09:00-11:00'. 'Qualquer horário' também vale."""
    if e_qualquer(j):
        return QUALQUER
    partes = (j or "").replace(" ", "").replace("às", "-").replace("as", "-").split("-")
    if len(partes) != 2:
        raise ValueError("Horário inválido. Use por exemplo 09:00-11:00.")
    a, b = parse_hora(partes[0]), parse_hora(partes[1])
    if a >= b:
        raise ValueError("Horário inválido: o fim tem de ser depois do início (%s)." % j)
    return "%s-%s" % (a, b)


def chave_roteiro(it):
    """Ordem do roteiro: dia, horário, zona (perto primeiro), bairro."""
    try:
        z = int(it.get("zona") or 9)
    except ValueError:
        z = 9
    return (it["data"], it.get("janela") or it["hora"], z, it.get("bairro") or "", it.get("cliente") or it.get("titulo", ""))


def rotulo_janela(j):
    j = str(j or "")
    if e_qualquer(j):
        return QUALQUER
    return j.replace("-", " às ") if "-" in j else "%s (horário específico)" % j


def roteiro_grupos(lista, iso):
    """[(rótulo do horário, [itens])] do dia: horários em ordem; dentro de cada um, zona (perto primeiro), bairro e nome."""
    itens = sorted([x for x in da_data(lista, iso) if x.get("janela")], key=chave_roteiro)
    grupos, ordem = {}, []
    for it in itens:
        if it["janela"] not in grupos:
            grupos[it["janela"]] = []
            ordem.append(it["janela"])
        grupos[it["janela"]].append(it)
    return [(rotulo_janela(j), grupos[j]) for j in ordem]


def linha_cliente(it, caixa=True):
    """Uma linha por cliente: [ ] Nome | Tipo | Bairro (Rn) | Telefone | Vendedor."""
    if it.get("tipo") == BUSCAR:
        partes = [it.get("cliente") or it.get("titulo", ""), it.get("tipo", ""), "Quem busca: %s" % (it.get("quem_busca") or "a cliente"),
                  resumo_pagamento(it), it.get("telefone", "")]
    else:
        partes = [it.get("cliente") or it.get("titulo", ""), it.get("tipo", ""),
                  (it.get("bairro", "") + (" (R%s)" % it["zona"] if it.get("zona") else "")).strip(), it.get("telefone", ""), resumo_pagamento(it)]
    if it.get("vendedor"):
        partes.append("Vend.: %s" % it["vendedor"])
    return ("[X] " if it.get("feito") else "[ ] ") + " | ".join(p for p in partes if p)


def e_sim(v):
    return str(v or "").strip().lower().startswith("s")


def e_presente(it):
    return e_sim(it.get("presente"))


def texto_pagamento(it):
    """'PAGO (Pix)' ou 'A PAGAR na retirada/entrega (Pix)'; vazio se não foi informado (itens antigos)."""
    forma = str(it.get("pagamento") or "").strip()
    if e_sim(it.get("pago")):
        return "PAGO" + (" (%s)" % forma if forma else "")
    if not str(it.get("pago") or "").strip() and it.get("tipo") != BUSCAR:
        return ""
    quando = "na retirada" if it.get("tipo") == BUSCAR else "na entrega"
    return "A PAGAR %s" % quando + (" (%s)" % forma if forma else "")


def texto_troco(it):
    """Só vale para dinheiro ainda não pago: 'Troco para R$ 100' ou 'Sem troco'."""
    if e_sim(it.get("pago")) or "dinheiro" not in str(it.get("pagamento") or "").lower():
        return ""
    t = str(it.get("troco") or "").strip()
    if not t:
        return ""
    if e_sim(t):
        para = str(it.get("troco_para") or "").strip()
        return "Troco para R$ %s" % re.sub(r"(?i)^r\$\s*", "", para) if para else "Precisa de troco"
    return "Sem troco"


def resumo_pagamento(it):
    """Pagamento + troco + presente numa linha, para listas e roteiro."""
    return " | ".join(p for p in (texto_pagamento(it), texto_troco(it), "PRESENTE" if e_presente(it) else "") if p)


def endereco_completo(it):
    """Rua, número e complemento numa linha só (itens antigos têm tudo no campo 'endereco')."""
    t = str(it.get("endereco", "") or "").strip()
    if it.get("numero"):
        t += ", " + str(it["numero"]).strip()
    if it.get("complemento"):
        t += " - " + str(it["complemento"]).strip()
    return t


def linha_endereco(it):
    t = endereco_completo(it)
    if it.get("referencia"):
        t += " - ref.: %s" % it["referencia"]
    if it.get("obs"):
        t += " - obs.: %s" % str(it["obs"]).replace("\n", " / ")
    return t.strip()


_MIUDAS = {"de", "da", "do", "das", "dos", "e"}


def titulo(txt):
    """Primeira letra maiúscula em cada palavra (de/da/do/e ficam minúsculas)."""
    out = []
    for i, w in enumerate(str(txt or "").strip().split()):
        lw = w.lower()
        out.append(lw if (i > 0 and lw in _MIUDAS) else lw[:1].upper() + lw[1:])
    return " ".join(out)


def _sem(x):
    """minúsculas e sem acento, mantendo o mesmo tamanho do texto"""
    import unicodedata
    return "".join(unicodedata.normalize("NFD", ch)[0].lower() for ch in unicodedata.normalize("NFC", str(x or "")))


def _chave_rua(x):
    import re as _re
    return _re.sub(r"^(rua|r|avenida|av|travessa|tv|alameda|estrada|rodovia|praca|beco)\.?\s+", "", chave_bairro(x))


def parse_endereco(texto, bairros_conhecidos=(), ruas=()):
    """Lê uma mensagem de WhatsApp com endereço e separa: cliente, telefone, rua, numero, complemento, bairro, cep, referencia.
    Só devolve o que achou. (Existe a mesma lógica em lider/entregas.html: mantenha as duas iguais.)"""
    import re as _re
    r = {}
    import unicodedata as _ud
    t = _ud.normalize("NFC", str(texto or "")).replace("\r", "\n")
    # 1) linhas com rótulo ("Bairro: Centro")
    rot = {"nome": "cliente", "cliente": "cliente", "telefone": "telefone", "tel": "telefone", "celular": "telefone", "whatsapp": "telefone", "whats": "telefone",
           "endereco": "rua", "endereço": "rua", "rua": "rua", "bairro": "bairro", "cep": "cep", "complemento": "complemento", "comp": "complemento",
           "numero": "numero", "número": "numero", "n": "numero", "referencia": "referencia", "referência": "referencia", "ponto de referencia": "referencia",
           "ponto de referência": "referencia", "ref": "referencia", "obs": "obs"}
    sobra = []
    for linha in t.split("\n"):
        m = _re.match(r"^\s*([A-Za-zÀ-ú ]{1,22}?)\s*[:\-–]\s*(.+?)\s*$", linha)
        if m and m.group(1).strip().lower() in rot:
            k = rot[m.group(1).strip().lower()]
            v = m.group(2).strip()
            if k == "rua" and m.group(1).strip().lower() == "rua":
                v = "Rua " + v
            r[k] = v
        elif linha.strip():
            sobra.append(linha.strip())
    t = " | ".join(sobra)
    if "rua" in r:                      # endereço rotulado que ainda traz número/bairro
        t = (r.pop("rua") + (" | " + t if t else ""))
    # 2) telefone e CEP
    m = _re.search(r"(^|[^\d])((?:\+?\s*55[\s.-]*)?\(?\d{2}\)?[\s.-]*9?\d{4}[\s.-]?\d{4})(?!\d)", t)
    if m and 10 <= len(limpa_tel(m.group(2))) <= 11:
        r.setdefault("telefone", limpa_tel(m.group(2)))
        t = t[:m.start(2)] + " " + t[m.end(2):]
    m = _re.search(r"\b\d{5}-\d{3}\b", t) or _re.search(r"(?i)\bcep\s*:?\s*(\d{8})\b", t)
    if m:
        r.setdefault("cep", _re.sub(r"\D", "", m.group(0)))
        t = t[:m.start()] + " " + t[m.end():]
    if "telefone" in r:
        r["telefone"] = limpa_tel(r["telefone"])
    if "cep" in r:
        r["cep"] = _re.sub(r"\D", "", r["cep"])[:8]
    # 2a) bairro que já está nos nossos dados (tabela de rotas, bairros guardados, ruas já entregues)
    if "bairro" not in r:
        ts = _sem(t)
        for nome in sorted({b for b in bairros_conhecidos if len(_sem(b)) >= 4}, key=lambda b: -len(b)):
            achou = False
            for m in _re.finditer(r"(?<![a-z0-9])" + _re.escape(_sem(nome)) + r"(?![a-z0-9])", ts):
                antes = ts[:m.start()]
                if _re.search(r"\b(rua|avenida|av|travessa|alameda|estrada|praca|beco|r)\.?\s*$", antes):
                    continue
                pre = _re.search(r"(?:\b(?:no|na|em)\s+)?(?:\bbairro\s+)?(?:\b(?:do|da|de|dos|das)\s+)?$", antes)
                r["bairro"] = nome
                t = t[:pre.start() if pre else m.start()] + " " + t[m.end():]
                achou = True
                break
            if achou:
                break
    # 2b) primeira linha sem número e que não é rua = nome do cliente
    partes = [x.strip() for x in t.split("|") if x.strip(" ,;-")]
    if len(partes) > 1 and "cliente" not in r and not _re.search(r"\d", partes[0]) \
            and not _re.search(r"(?i)\bbairro\b", partes[0]) and len(partes[0].split()) <= 4 \
            and not _re.match(r"(?i)(no|na|em|do|da|de|rua|r\.|avenida|av\.?|travessa|tv\.|alameda|estrada|rodovia|pra[çc]a|beco|via|bairro|pr[óo]ximo|perto|ao lado|em frente)\b", partes[0]):
        # uma palavra só (ou começo típico de bairro) é bairro; duas ou mais palavras = nome do cliente
        if len(partes[0].split()) == 1 or _re.match(r"(?i)(jardim|vila|parque|residencial|loteamento|conjunto|bela|santa|santo|s[ãa]o|nova|novo|alto|bom|boa|centro)\b", partes[0]):
            if "bairro" not in r:
                r["bairro"] = partes.pop(0)
        else:
            r["cliente"] = partes.pop(0)
    t = " | ".join(partes)
    # 3) ponto de referência (do "próximo a..." até o fim)
    m = _re.search(r"(?i)[\s,;|-]*\b(pr[óo]ximo|perto|ao lado|em frente|atr[aá]s d|esquina|do lado|refer[êe]ncia|ref(?=\s*[:.]))\b.*$", t)
    if m:
        ref = m.group(0).strip(" ,;|-")
        ref = _re.sub(r"(?i)^(refer[êe]ncia|ref)\s*[:.]?\s*", "", ref)
        r.setdefault("referencia", ref)
        t = t[:m.start()]
    # 4) condomínio / residencial / edifício
    cond = ""
    m = _re.search(r"(?i)\b(condom[ií]nio|residencial|edif[ií]cio|cond\.)\s+([A-Za-zÀ-ú' ]+?)(?=\s*(?:[,;|(]|\d|\bbairro\b|\bbloco\b|\bapto?\b|\bap\b|$))", t)
    if m:
        palavra = m.group(1).lower()
        palavra = "Residencial" if palavra.startswith("resid") else ("Edifício" if palavra.startswith("edif") else "Condomínio")
        cond = palavra + " " + titulo(m.group(2))
        t = t[:m.start()] + " " + t[m.end():]
    # 5) complemento: bloco, apartamento, casa, torre...
    comp = []
    def _c2(mm):
        txt = mm.group(0).strip().lower()
        comp.append(txt[:1].upper() + txt[1:])
        return " "
    t = _re.sub(r"(?i)\b(?:casa|sobrado|apartamento)\s+(?:de\s+|do\s+|da\s+|dos\s+)?(?:baixo|cima|fundos|fundo|frente|t[ée]rrea)(?![A-Za-zÀ-ú])|\b(?:fundos|t[ée]rreo|embaixo|em cima)(?![A-Za-zÀ-ú])", _c2, t)
    def _c(mm):
        comp.append(titulo(mm.group(1).replace(".", "")) + " " + mm.group(3).upper())
        return " "
    t = _re.sub(r"(?i)\b(bloco|bl|torre|apartamento|apto|apt|ap|casa|sala|loja|lote|quadra|qd|lt)\.?\s*(n[º°o.]?\s*)?(\d+[A-Za-z]?|[A-Za-z])\b", _c, t)
    if comp:
        r["complemento"] = ", ".join(([r["complemento"]] if r.get("complemento") else []) + [c.replace("Apto ", "Ap ").replace("Apt ", "Ap ").replace("Apartamento ", "Ap ").replace("Bl ", "Bloco ") for c in comp])
    t = _re.sub(r"\s+", " ", t).strip(" ,;|-")
    # 6) bairro escrito ("bairro atalaia")
    m = _re.search(r"(?i)[\s,;|-]*\bbairro\s*[:\-]?\s*([^,;|]+)", t)
    if m:
        r.setdefault("bairro", _re.sub(r"(?i)^(do|da|de|dos|das)\s+", "", m.group(1).strip()))
        t = (t[:m.start()] + " " + t[m.end():]).strip(" ,;|-")
    # 7) rua + número (+ bairro que vem depois do número)
    nums = list(_re.finditer(r"(?i)(?:\b(?:n[º°o.]?|n[úu]mero|num\.?)\s*)?\b(\d+[A-Za-z]?|s/n|sem n[úu]mero)\b", t))
    esc = None
    for mm in nums:
        com_rotulo = bool(_re.match(r"(?i)(n[º°o.]?|n[úu]mero|num\.?)\s*\d|(n[º°o.]?|n[úu]mero|num\.?)\s*(s/n|sem)", mm.group(0)))
        if com_rotulo:
            esc = mm
            break
    if esc is None:
        for mm in reversed(nums):
            depois = t[mm.end():mm.end() + 4].lower()
            antes = t[:mm.start()].strip()
            if depois.startswith(" de ") and len(nums) > 1:
                continue
            if antes:
                esc = mm
                break
    if esc is not None:
        rua = t[:esc.start()].strip(" ,;|-")
        rua = _re.sub(r"(?i)[\s,]+(n[º°o.]?|n[úu]mero|num\.?)$", "", rua).strip(" ,;|-")
        resto = t[esc.end():].strip(" ,;|-")
        resto = _re.sub(r"(?i)^(no|na|em|bairro)\s+", "", resto).strip(" ,;|-")
        resto = _re.sub(r"(?i)^(do|da|de|dos|das)\s+", "", resto).strip(" ,;|-") if "bairro" in t.lower() else resto
        r["numero"] = esc.group(1).replace("sem número", "s/n").replace("sem numero", "s/n")
        if rua:
            r["rua"] = rua
        if resto and "bairro" not in r:
            if len(resto.split()) <= 2 or _re.match(r"(?i)(jardim|vila|parque|residencial|loteamento|conjunto|bela|santa|santo|s[ãa]o|nova|novo|alto|bom|boa)\b", resto):
                r["bairro"] = resto
            else:
                r["complemento"] = ", ".join(x for x in (r.get("complemento"), resto[:1].upper() + resto[1:]) if x)
    elif t:
        r.setdefault("rua", t)
    if cond:
        r["numero"] = (r.get("numero", "") + " (" + cond + ")").strip()
    # 8) limpar e padronizar
    if r.get("rua"):                    # "Maria Rua B": o que vem antes da palavra Rua/Avenida... é o nome
        m = _re.match(r"(?i)^(\D+?)\s+((?:rua|avenida|av\.?|travessa|alameda|estrada|rodovia|pra[çc]a|beco)\s.*)$", r["rua"])
        if m and "cliente" not in r:
            r["cliente"], r["rua"] = m.group(1).strip(" ,;|-"), m.group(2)
    if r.get("rua") and not _re.match(r"(?i)^(rua|r\.|avenida|av\.?|travessa|tv\.|alameda|estrada|rodovia|pra[çc]a|beco|via|vila|loteamento)(?![A-Za-zÀ-ú])", r["rua"]):
        r["rua"] = "Rua " + r["rua"]
    if r.get("rua"):
        r["rua"] = titulo(_re.sub(r"(?i)^(r\.?|av\.?)\s+", lambda m: "Rua " if m.group(1).lower().startswith("r") else "Avenida ", r["rua"]))
    if r.get("rua") and ruas:                                       # rua conhecida (cadastro da loja + base de Valadares)
        kr = _chave_rua(r["rua"])
        ach = [x for x in ruas if x and _chave_rua(x[0]) == kr]
        if ach and not r.get("bairro"):
            usu = [x for x in ach if len(x) > 3 and x[3]]
            esc = usu[0] if usu else (ach[0] if len({_sem(x[1]) for x in ach if x[1]}) == 1 else None)
            if esc and esc[1]:
                r["bairro"] = esc[1]
        if ach and "cep" not in r and r.get("bairro"):
            kb = _sem(r["bairro"])
            for x in ach:
                if _sem(x[1]) == kb and len(x) > 2 and x[2]:
                    r["cep"] = x[2]
                    break
    if r.get("bairro"):
        b = r["bairro"].strip()
        for nome in bairros_conhecidos:
            if chave_bairro(nome) == chave_bairro(b):
                b = nome
                break
        else:
            b = titulo(b)
        r["bairro"] = b
    elif r.get("rua") is not None:
        pass
    if r.get("cliente"):
        r["cliente"] = titulo(r["cliente"])
    return {k: v for k, v in r.items() if v not in (None, "")}
def roteiro_texto(lista, iso):
    """Roteiro do dia para imprimir/copiar: por horário, um cliente por linha (com o endereço logo abaixo)."""
    grupos = roteiro_grupos(lista, iso)
    if not grupos:
        return "Nenhuma entrega/condicional/troca agendada para %s." % data_br(iso)
    total = sum(len(g) for _r, g in grupos)
    out = ["ROTEIRO %s - %d %s" % (data_br(iso), total, "agendamento" if total == 1 else "agendamentos")]
    for rot, its in grupos:
        out += ["", "== %s (%d) ==" % (rot, len(its))]
        for it in its:
            out.append(linha_cliente(it))
            end = linha_endereco(it)
            if end:
                out.append("      " + end)
    return "\n".join(out)


def chave_bairro(s):
    """Para comparar bairros sem acento e sem maiúsculas."""
    import unicodedata
    t = unicodedata.normalize("NFD", str(s or "")).encode("ascii", "ignore").decode().lower()
    return " ".join(t.split())


def limpa_tel(txt):
    """Só os números do telefone, sem o +55 (vindo do WhatsApp, ex.: +55 33 98706-3310) nem o 0 da frente."""
    import re as _re
    d = _re.sub(r"\D", "", str(txt or ""))
    d = d.lstrip("0") if len(d) > 11 else d
    if len(d) > 11 and d.startswith("55"):
        d = d[2:]
    return d


def nome_loja_certo(loja):
    """Corrige o nome da loja quando vem digitado sem o 'o' (Spaç Pés / Spac Pes)."""
    import re as _re
    l = str(loja or "").strip()
    if not l or _re.match(r"(?i)^spa[çc]o?\s*p[eé]s$", l):
        return "Spaço Pés"
    return l


def mensagem_whatsapp(it, loja="Spaço Pés"):
    """Texto pronto para mandar à cliente (retirada pronta / entrega / condicional)."""
    loja = nome_loja_certo(loja)
    nome = (it.get("cliente") or "").strip().split(" ")[0].title() or "tudo bem"
    try:
        d = it["data"][8:10] + "/" + it["data"][5:7]
    except Exception:
        d = ""
    tipo = str(it.get("tipo") or "Entrega")
    if tipo in TIPOS_CLIENTE:
        if str(it.get("detalhe") or "").strip():
            return str(it["detalhe"]).strip()
        if tipo == "Cobrar":
            return "Olá, %s! Tudo bem? Passando para lembrar do pagamento pendente na %s. Qualquer dúvida é só chamar! 😊" % (nome, loja)
        return "Olá, %s! Tudo bem? Aqui é da %s. 😊" % (nome, loja)
    if tipo == BUSCAR:
        txt = "Olá, %s! Seu pedido na %s já está pronto para retirada. " % (nome, loja)
        if not str(it.get("pago") or "").lower().startswith("s"):
            txt += "O pagamento será feito na retirada%s. " % (" (%s)" % it["pagamento"] if it.get("pagamento") else "")
        return txt + "Te esperamos! 😊"
    j = str(it.get("janela") or "")
    quando = "durante o dia" if e_qualquer(j) else ("às %s" % j if "-" not in j else "entre %s" % j.replace("-", " e "))
    if tipo == "Condicional (Levar)":
        o = "Vamos levar o seu condicional da %s" % loja
    elif tipo == "Condicional (Buscar)":
        o = "Vamos buscar o seu condicional da %s" % loja
    elif tipo == "Troca":
        o = "Sua troca da %s está agendada" % loja
    else:
        o = "Sua entrega da %s está agendada" % loja
    pagar = ""
    if tipo == "Entrega" and str(it.get("pago") or "").strip() and not e_sim(it.get("pago")):
        pagar = "O pagamento será feito na entrega%s. " % (" (%s)" % it["pagamento"] if it.get("pagamento") else "")
    if o.endswith("agendada"):
        return "Olá, %s! %s para %s, %s. %sQualquer dúvida é só chamar! 😊" % (nome, o, d, quando, pagar)
    return "Olá, %s! %s no dia %s, %s. %sQualquer dúvida é só chamar! 😊" % (nome, o, d, quando, pagar)


def link_whatsapp(it, loja="Spaço Pés"):
    from urllib.parse import quote
    tel = limpa_tel(it.get("telefone", ""))
    if len(tel) < 10:
        return ""
    return "https://wa.me/55%s?text=%s" % (tel, quote(mensagem_whatsapp(it, loja)))
