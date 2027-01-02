# -*- coding: utf-8 -*-
"""
Painel de configurações do Painel do Caixa.
Aberto pelo botão "Configurações" do checklist ou pelo ícone perto do relógio.
Tudo o que for salvo aqui vale na hora e fica gravado no config.json.
"""
import copy
import os
import re
import threading
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox, ttk

FONT = "Segoe UI"
GREY = "#5B6878"
DIAS_NOMES = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]
MAX_FUNC = 6
MAX_EXC = 8

# (chave, nome, explicação, existe aviso no celular?) -> config: av_pc_<chave> e av_cel_<chave>
TIPOS_AVISO = [
    ("tarefas", "Tarefas do caixa", "abertura, caixa de hora em hora, conferências e lembretes fixos (e quando ficam atrasados)", True),
    ("agenda", "Entregas e lembretes da agenda", "entrega, condicional, vem buscar, lembretes de cliente e pedidos dos vendedores", True),
    ("horarios", "Horários e resumo do dia", "bom dia, almoço de cada funcionária, fim do expediente e dia completo", True),
    ("frases", "Frases e comemorações", "frases durante o atendimento, \"Concluído\" e \"Dia completo!\"", False),
]

LISTAS = [
    ("ao_chegar", "Tarefas da abertura (uma por linha)"),
    ("conferencias", "Conferências do dia (nome | observação opcional)"),
    ("durante_atendimento", "Avisos durante o atendimento"),
    ("quando_livre", "Avisos para quando estiver livre"),
    ("avisos_alegres", "Avisos alegres (use {nome} para o nome do caixa)"),
    ("mensagens_alegres", "Mensagens ao concluir uma tarefa"),
    ("mensagens_dia_completo", "Mensagens ao completar o dia"),
]


def _hm(nome, texto):
    t = str(texto).strip()
    try:
        h, m = t.split(":")
        h, m = int(h), int(m)
        if not (0 <= h <= 23 and 0 <= m <= 59):
            raise ValueError
    except ValueError:
        raise ValueError("%s: use o formato HH:MM, por exemplo 09:30." % nome)
    return "%02d:%02d" % (h, m)


def _min(t):
    h, m = t.split(":")
    return int(h) * 60 + int(m)


def _num(nome, valor, lo, hi):
    try:
        v = int(str(valor).strip())
    except ValueError:
        raise ValueError("%s: digite um número inteiro." % nome)
    if not lo <= v <= hi:
        raise ValueError("%s: use um valor entre %d e %d." % (nome, lo, hi))
    return v


def _dur(nome, texto):
    """Duração do almoço em minutos: aceita 1:30, 01:30, 1h30, 1h, 90 (minutos) ou 2 (horas)."""
    t = str(texto).strip().lower().replace(" ", "")
    if not t:
        raise ValueError("%s: informe a duração do almoço (ex.: 01:00 ou 01:30)." % nome)
    m = re.match(r"^(\d{1,2})(?::|h)(\d{0,2})(?:min)?$", t)
    if m:
        v = int(m.group(1)) * 60 + int(m.group(2) or 0)
    elif re.match(r"^\d{1,3}(min)?$", t):
        n = int(re.match(r"\d+", t).group())
        v = n * 60 if (n < 10 and "min" not in t) else n
    else:
        raise ValueError("%s: duração inválida. Use por exemplo 01:30 ou 1h30." % nome)
    if not 10 <= v <= 240:
        raise ValueError("%s: o almoço precisa ter entre 10 minutos e 4 horas." % nome)
    return v


def _fmt(mn):
    return "%02d:%02d" % divmod(int(mn), 60)


def _turno(nome, texto):
    """Lê '09:00-13:00' (ou '9-13'). Vazio = folga. Devolve [início, fim] ou None."""
    t = str(texto).strip()
    if not t:
        return None
    m = re.match(r"^(\d{1,2})(?::(\d{2}))?\s*(?:-|–|às|as|a)\s*(\d{1,2})(?::(\d{2}))?$", t)
    if not m:
        raise ValueError("%s: use o formato 09:00-13:00 (ou deixe vazio para folga)." % nome)
    h1, m1, h2, m2 = int(m.group(1)), int(m.group(2) or 0), int(m.group(3)), int(m.group(4) or 0)
    ini, fim = _hm(nome, "%d:%02d" % (h1, m1)), _hm(nome, "%d:%02d" % (h2, m2))
    if _min(fim) <= _min(ini):
        raise ValueError("%s: o fim precisa ser depois do início." % nome)
    return [ini, fim]


def _linhas(txt):
    return [x.strip() for x in txt.replace("\r", "").split("\n") if x.strip()]


_ABREV = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def caixa_dias(dias):
    """[1, 3, 5] -> 'ter, qui, sáb'"""
    return ", ".join(_ABREV[int(i)] for i in sorted(dias) if 0 <= int(i) <= 6)


def caixa_dias_de(txt):
    """'ter, qui, sáb' -> [1, 3, 5]; não entendeu nada -> []"""
    import unicodedata
    base = "".join(c for c in unicodedata.normalize("NFD", str(txt or "").lower()) if unicodedata.category(c) != "Mn")
    out = []
    for w in re.findall(r"[a-z]+", base):
        for i, ab in enumerate(["seg", "ter", "qua", "qui", "sex", "sab", "dom"]):
            if w.startswith(ab) and i not in out:
                out.append(i)
    return sorted(out)


def abrir(app):
    old = getattr(app, "settings_win", None)
    try:
        if old is not None and old.winfo_exists():
            old.deiconify()
            old.lift()
            return
    except Exception:
        pass

    cfg = copy.deepcopy(app.cfg)
    w = tk.Toplevel(app.root)
    app.settings_win = w
    w.title("Configurações do Painel do Caixa")
    sh = w.winfo_screenheight()
    w.geometry("860x%d+60+30" % max(480, min(720, sh - 100)))
    w.minsize(780, 460)
    w.configure(bg="#E9EDF2")

    import tema as _t
    BRANCO, SUAVE, TINTA, AZUL = "#FFFFFF", "#EEF2F8", "#14202E", "#1F46D1"
    c1_, c2_, dg_ = _t.cores(cfg)
    mid_ = _t.cor_media(cfg)
    _t.estilo_ttk(w)

    # fundo em degradê com um cartão arredondado onde ficam as abas (mesmo visual do painel)
    fundoc = tk.Canvas(w, bg=mid_, highlightthickness=0)
    fundoc.pack(fill="both", expand=True)
    gid = fundoc.create_image(0, 0, anchor="nw", tags=("fundo",))
    sombra_ = _t.retangulo_arredondado(fundoc, 0, 0, 10, 10, 18, fill=_t.mistura(mid_, "#000000", 0.20 if _t.luminosidade(mid_) >= 0.45 else 0.45), outline="")
    cartao_ = _t.retangulo_arredondado(fundoc, 0, 0, 10, 10, 18, fill=BRANCO, outline=_t.mistura(mid_, "#FFFFFF", 0.55))
    card = ttk.Frame(fundoc)
    cjan = fundoc.create_window(0, 0, window=card, anchor="nw")
    est = {"img": None, "t": None}

    def pinta_fundo():
        est["t"] = None
        try:
            LW, LH = fundoc.winfo_width(), fundoc.winfo_height()
            im = _t.imagem_degrade(tk, LW, LH, c1_, c2_, dg_)
            est["img"] = im
            if im is not None:
                fundoc.itemconfigure(gid, image=im)
                fundoc.tag_lower("fundo")
        except Exception:
            pass

    def ajusta(e):
        m, p = 16, 8
        LW, LH = e.width, e.height
        fundoc.coords(sombra_, *_t._pontos_arredondados(m, m + 3, LW - m, LH - m + 3, 18))
        fundoc.coords(cartao_, *_t._pontos_arredondados(m, m, LW - m, LH - m, 18))
        fundoc.coords(cjan, m + p, m + p)
        fundoc.itemconfigure(cjan, width=max(100, LW - 2 * (m + p)), height=max(100, LH - 2 * (m + p)))
        if est["t"]:
            w.after_cancel(est["t"])
        est["t"] = w.after(150, pinta_fundo)
    fundoc.bind("<Configure>", ajusta)

    # a barra com Salvar/Cancelar é empacotada ANTES das abas, no rodapé: assim ela nunca some, mesmo com abas altas
    bar = ttk.Frame(card, padding=(4, 6, 4, 2))
    bar.pack(side="bottom", fill="x")
    nb = ttk.Notebook(card)
    nb.pack(side="top", fill="both", expand=True, pady=(0, 6))
    V = {}

    grupos = {}
    abas = []

    def roda(e):
        # uma única rolagem para a janela toda: rola a aba visível, mesmo com o mouse sobre campos
        try:
            d = getattr(e, "delta", 0)
            wd = e.widget
            if isinstance(wd, tk.Text) and wd.yview() != (0.0, 1.0):
                return None  # caixa de texto com rolagem própria
            for ext, cv in abas:
                if ext.winfo_ismapped():
                    bb = cv.bbox("all")
                    if bb and bb[3] > cv.winfo_height():
                        passo = -1 * (d // 120) if d else (1 if getattr(e, "num", 0) == 5 else -1)
                        cv.yview_scroll(passo, "units")
                    break
        except Exception:
            pass
        return "break"

    w.bind_class("CfgRola", "<MouseWheel>", roda)
    w.bind("<MouseWheel>", roda)

    def liga_rolagem(pai):
        for c in pai.winfo_children():
            if c.winfo_class() in ("TCombobox", "TSpinbox", "Spinbox", "TScale", "Scale"):
                c.bindtags(("CfgRola",) + tuple(c.bindtags()))
            liga_rolagem(c)

    def tab(titulo, grupo=None):
        """Aba com rolagem. Com 'grupo', a aba vira uma sub-aba dentro de um grupo (menos abas na janela)."""
        pai = nb
        if grupo:
            if grupo not in grupos:
                gf = ttk.Frame(nb)
                sn = ttk.Notebook(gf)
                sn.pack(fill="both", expand=True, pady=(6, 0))
                nb.add(gf, text=grupo)
                grupos[grupo] = sn
            pai = grupos[grupo]
        ext = ttk.Frame(pai)
        cv = tk.Canvas(ext, highlightthickness=0, bg=ttk.Style(w).lookup("TFrame", "background") or "#F5F6F8", height=200)
        sb = ttk.Scrollbar(ext, orient="vertical", command=cv.yview)
        f = ttk.Frame(cv, padding=16)
        f.columnconfigure(0, weight=1)
        jan = cv.create_window((0, 0), window=f, anchor="nw")
        cv.configure(yscrollcommand=sb.set)
        cv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        f.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>", lambda e: cv.itemconfigure(jan, width=e.width))

        abas.append((ext, cv))
        pai.add(ext, text=titulo)
        return f

    def spin(parent, r, texto, chave, valor, lo, hi, dica=""):
        V[chave] = tk.StringVar(value=str(valor))
        ttk.Label(parent, text=texto, wraplength=400, justify="left").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Spinbox(parent, from_=lo, to=hi, textvariable=V[chave], width=7).grid(row=r, column=1, sticky="w", padx=10)
        if dica:
            ttk.Label(parent, text=dica, foreground=GREY).grid(row=r, column=2, sticky="w")

    def campo(parent, r, texto, chave, valor, largura=30, show=None):
        V[chave] = tk.StringVar(value=str(valor))
        ttk.Label(parent, text=texto, wraplength=300, justify="left").grid(row=r, column=0, sticky="w", pady=4)
        ttk.Entry(parent, textvariable=V[chave], width=largura, show=show).grid(row=r, column=1, columnspan=2, sticky="w", padx=10)

    def marca(parent, r, texto, chave, valor):
        V[chave] = tk.BooleanVar(value=bool(valor))
        ttk.Checkbutton(parent, text=texto, variable=V[chave]).grid(row=r, column=0, columnspan=3, sticky="w", pady=4)

    # ---------------- Quais avisos receber (tela do computador e celular)
    tr = tab("Receber avisos", "Avisos e frases")
    ttk.Label(tr, text="Quais avisos você quer receber", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(tr, text="Tudo vem ligado, como sempre foi. Desmarque o que não quiser. Erros e confirmações de algo que você mandou fazer "
                       "(impressão, relatório) continuam aparecendo.",
              foreground=GREY, wraplength=640, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 6))
    marca(tr, 2, "Mostrar avisos na tela deste computador", "avisos_pc", cfg.get("avisos_pc", True))
    V["som"] = tk.BooleanVar(value=bool(cfg.get("som", True)))
    c_som = ttk.Checkbutton(tr, text="Tocar sons junto com os avisos", variable=V["som"])
    c_som.grid(row=3, column=0, columnspan=3, sticky="w", pady=4, padx=(24, 0))
    marca(tr, 4, "Enviar avisos para o celular", "avisos_celular", cfg.get("avisos_celular", True))
    quadro = ttk.Frame(tr)
    quadro.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
    ttk.Label(quadro, text="Tipo de aviso", foreground=GREY, font=(FONT, 9, "bold")).grid(row=0, column=0, sticky="w")
    ttk.Label(quadro, text="Neste computador", foreground=GREY, font=(FONT, 9, "bold")).grid(row=0, column=1, padx=16)
    ttk.Label(quadro, text="No celular", foreground=GREY, font=(FONT, 9, "bold")).grid(row=0, column=2, padx=16)
    filhos_pc, filhos_cel = [c_som], []
    for i, (cat, nome, dica, tem_cel) in enumerate(TIPOS_AVISO, start=1):
        cx = ttk.Frame(quadro)
        cx.grid(row=i, column=0, sticky="w", pady=3)
        ttk.Label(cx, text=nome).pack(anchor="w")
        ttk.Label(cx, text=dica, foreground=GREY, font=(FONT, 9), wraplength=380, justify="left").pack(anchor="w")
        V["av_pc_" + cat] = tk.BooleanVar(value=bool(cfg.get("av_pc_" + cat, True)))
        c1 = ttk.Checkbutton(quadro, variable=V["av_pc_" + cat])
        c1.grid(row=i, column=1)
        filhos_pc.append(c1)
        if tem_cel:
            V["av_cel_" + cat] = tk.BooleanVar(value=bool(cfg.get("av_cel_" + cat, True)))
            c2 = ttk.Checkbutton(quadro, variable=V["av_cel_" + cat])
            c2.grid(row=i, column=2)
            filhos_cel.append(c2)
        else:
            ttk.Label(quadro, text="—", foreground=GREY).grid(row=i, column=2)

    def liga_filhos(mestre, filhos):
        """Com o botão geral desmarcado, as caixinhas de cada tipo ficam cinza (e voltam ao ligar)."""
        def aplicar(*_):
            for c in filhos:
                c.state(["!disabled" if V[mestre].get() else "disabled"])
        V[mestre].trace_add("write", aplicar)
        aplicar()
    liga_filhos("avisos_pc", filhos_pc)
    liga_filhos("avisos_celular", filhos_cel)
    ttk.Label(tr, text="Silenciar rapidinho: botão direito no ícone do programa (perto do relógio) > \"Silenciar avisos por 1 hora\" (só a tela deste "
                       "computador). No celular, o botão \"Avisos neste celular\", dentro do aplicativo, liga e desliga só aquele aparelho. "
                       "Para receber também fora do Wi-Fi da loja, veja a aba Loja (app ntfy).",
              foreground=GREY, wraplength=640, justify="left").grid(row=6, column=0, columnspan=3, sticky="w", pady=(10, 0))

    # ---------------- Avisos
    t1 = tab("Avisos", "Avisos e frases")
    ttk.Label(t1, text="Com que frequência os avisos aparecem", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))
    spin(t1, 1, "Aviso aleatório a cada, no mínimo", "min", cfg["aviso_aleatorio_min_minutos"], 1, 240, "minutos")
    spin(t1, 2, "Aviso aleatório a cada, no máximo", "max", cfg["aviso_aleatorio_max_minutos"], 1, 240, "minutos (o app sorteia entre os dois)")
    spin(t1, 3, "Chance de o aviso ser alegre", "chance", cfg.get("chance_aviso_alegre", 25), 0, 100, "% dos avisos aleatórios")
    spin(t1, 4, "Botão Cliente na frente pausa por", "pausa", cfg["pausa_atendimento_minutos"], 1, 60, "minutos")
    ttk.Label(t1, text="Quando uma tarefa fica pendente", font=(FONT, 11, "bold")).grid(row=5, column=0, columnspan=3, sticky="w", pady=(14, 6))
    esc = cfg.get("escalonar_apos_minutos", [4, 8])
    spin(t1, 6, "Aviso fica laranja (maior, com som) depois de", "esc1", esc[0], 1, 120, "minutos")
    spin(t1, 7, "Aviso fica vermelho (faixa no topo) depois de", "esc2", esc[1], 2, 240, "minutos")
    spin(t1, 8, "Aviso vermelho se repete a cada", "urg", cfg["repetir_urgente_minutos"], 1, 60, "minutos")
    spin(t1, 9, "Botão Adiar espera", "adiar", cfg["adiar_minutos"], 1, 60, "minutos")
    ttk.Label(t1, text="Conferências (Pix, vendas, entregas, promissórias)", font=(FONT, 11, "bold")).grid(row=10, column=0, columnspan=3, sticky="w", pady=(14, 6))
    spin(t1, 11, "Pedir cada conferência de novo a cada", "rep", cfg["repetir_conferencia_minutos"], 20, 600, "minutos")
    spin(t1, 12, "Intervalo entre uma conferência e a próxima", "gap", cfg["intervalo_entre_conferencias_minutos"], 0, 120, "minutos")

    # ---------------- Horários por dia da semana
    t2 = tab("Horários", "Horários e equipe")
    ttk.Label(t2, text="Horário de cada dia da semana (formato HH:MM)", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=8, sticky="w")
    ttk.Label(t2, text="Dias sem a opção Aberto ficam em silêncio e sem relatório (por exemplo, domingo).",
              foreground=GREY).grid(row=1, column=0, columnspan=8, sticky="w", pady=(0, 8))
    for c, tx in enumerate(["Dia", "Aberto", "Abre", "Sai p/ almoço", "Volta do almoço", "Fecha", "Horas do caixa", "Almoço"]):
        ttk.Label(t2, text=tx, foreground=GREY, font=(FONT, 9, "bold")).grid(row=2, column=c, sticky="w", padx=4)
    dias_cfg = cfg.get("dias_semana") or {}
    for i in range(7):
        d = dias_cfg.get(str(i)) or {}
        ao, ta = d.get("ao_chegar") or ["09:00", "10:30"], d.get("tarde") or ["13:00", "19:00"]
        V["d%d_on" % i] = tk.BooleanVar(value=bool(d.get("aberto", i != 6)))
        ttk.Label(t2, text=DIAS_NOMES[i], font=(FONT, 10, "bold")).grid(row=3 + i, column=0, sticky="w", padx=4, pady=3)
        ttk.Checkbutton(t2, variable=V["d%d_on" % i]).grid(row=3 + i, column=1, sticky="w", padx=4)
        for c, (k, val, wd) in enumerate([("a0", ao[0], 7), ("a1", ao[1], 7), ("p0", ta[0], 7), ("p1", ta[1], 7)], start=2):
            V["d%d_%s" % (i, k)] = tk.StringVar(value=val)
            ttk.Entry(t2, textvariable=V["d%d_%s" % (i, k)], width=wd).grid(row=3 + i, column=c, sticky="w", padx=4)
        V["d%d_h" % i] = tk.StringVar(value=", ".join(str(h) for h in (d.get("horas") or [13, 14, 15, 16, 17, 18])))
        ttk.Entry(t2, textvariable=V["d%d_h" % i], width=22).grid(row=3 + i, column=6, sticky="w", padx=4)
        V["d%d_dur" % i] = tk.StringVar(value="")
        ttk.Label(t2, textvariable=V["d%d_dur" % i], foreground=GREY).grid(row=3 + i, column=7, sticky="w", padx=4)

        def _atualiza_dur(*_a, i=i):
            try:
                v = _min(_hm("x", V["d%d_p0" % i].get())) - _min(_hm("x", V["d%d_a1" % i].get()))
                V["d%d_dur" % i].set(_fmt(v) if v > 0 else "?")
            except Exception:
                V["d%d_dur" % i].set("?")
        for k_ in ("a1", "p0"):
            V["d%d_%s" % (i, k_)].trace_add("write", _atualiza_dur)
        _atualiza_dur()

    def copiar_segunda():
        for i in range(1, 7):
            for k in ("on", "a0", "a1", "p0", "p1", "h"):
                V["d%d_%s" % (i, k)].set(V["d0_%s" % k].get())
    ttk.Button(t2, text="Copiar a segunda para todos os dias", command=copiar_segunda).grid(row=11, column=0, columnspan=4, sticky="w", pady=(12, 0), padx=4)
    ttk.Label(t2, text="Todo dia aberto precisa ter horário de almoço (saída e volta). O almoço de cada funcionário fica na aba Equipe.",
              foreground=GREY, wraplength=760, justify="left").grid(row=13, column=0, columnspan=8, sticky="w", pady=(6, 0), padx=4)
    ttk.Label(t2, text="Horas do caixa: deixe VAZIO para conferir a cada hora cheia da tarde automaticamente. Para escolher, separe por vírgula (ex.: 13, 14, 15).\n"
                       "Sábado curto: Volta 13:00, Fecha 17:00 e horas vazias. Campanhas e datas específicas: aba Datas especiais.",
              foreground=GREY, wraplength=760, justify="left").grid(row=12, column=0, columnspan=8, sticky="w", pady=(10, 0), padx=4)

    # ---------------- Datas especiais (campanhas, feriados, sábado diferente)
    tx = tab("Datas", "Horários e equipe")
    ttk.Label(tx, text="Horários diferentes em datas específicas (Black Friday, Natal, feriado...)", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=9, sticky="w")
    ttk.Label(tx, text="Vale no lugar do horário do dia da semana. Datas no formato DD/MM/AAAA. Para um dia só, deixe 'Até' vazio. "
                       "Horas do caixa vazias = a cada hora cheia da tarde. Para só o dia de hoje, use o botão Horário de hoje.",
              foreground=GREY, wraplength=800, justify="left").grid(row=1, column=0, columnspan=9, sticky="w", pady=(0, 8))
    for ci, tx_ in enumerate(["Nome", "De", "Até", "Aberto", "Abre", "Sai p/ almoço", "Volta do almoço", "Fecha", "Horas (opcional)"]):
        ttk.Label(tx, text=tx_, foreground=GREY, font=(FONT, 9, "bold")).grid(row=2, column=ci, sticky="w", padx=3)
    exs = [x for x in cfg.get("excecoes", []) if not str(x.get("id", "")).startswith("hoje-")]
    hoje_ex = [x for x in cfg.get("excecoes", []) if str(x.get("id", "")).startswith("hoje-")]

    def br(iso):
        try:
            a_, m_, d_ = iso.split("-")
            return "%s/%s/%s" % (d_, m_, a_)
        except Exception:
            return ""
    for r in range(MAX_EXC):
        x = exs[r] if r < len(exs) else {}
        ao, ta = x.get("ao_chegar") or ["09:00", "10:30"], x.get("tarde") or ["13:00", "19:00"]
        V["x%d_nome" % r] = tk.StringVar(value=x.get("nome", ""))
        V["x%d_de" % r] = tk.StringVar(value=br(x.get("de", "")))
        V["x%d_ate" % r] = tk.StringVar(value=br(x.get("ate", "")) if x.get("ate") != x.get("de") else "")
        V["x%d_on" % r] = tk.BooleanVar(value=bool(x.get("aberto", True)))
        for ci, (k, wd) in enumerate([("nome", 16), ("de", 11), ("ate", 11)]):
            ttk.Entry(tx, textvariable=V["x%d_%s" % (r, k)], width=wd).grid(row=3 + r, column=ci, sticky="w", padx=3, pady=2)
        ttk.Checkbutton(tx, variable=V["x%d_on" % r]).grid(row=3 + r, column=3, sticky="w", padx=3)
        for ci, (k, val) in enumerate([("a0", ao[0]), ("a1", ao[1]), ("p0", ta[0]), ("p1", ta[1])], start=4):
            V["x%d_%s" % (r, k)] = tk.StringVar(value=val)
            ttk.Entry(tx, textvariable=V["x%d_%s" % (r, k)], width=7).grid(row=3 + r, column=ci, sticky="w", padx=3, pady=2)
        V["x%d_h" % r] = tk.StringVar(value=", ".join(str(h) for h in (x.get("horas") or [])))
        ttk.Entry(tx, textvariable=V["x%d_h" % r], width=16).grid(row=3 + r, column=8, sticky="w", padx=3, pady=2)
    ttk.Label(tx, text="Linhas sem nome e sem data são ignoradas. Datas passadas podem ser apagadas.", foreground=GREY).grid(row=3 + MAX_EXC, column=0, columnspan=9, sticky="w", pady=(8, 0))

    # ---------------- Funcionários
    tf = tab("Equipe", "Horários e equipe")
    ttk.Label(tf, text="Funcionários do caixa, turno e almoço de cada um", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=6, sticky="w")
    ttk.Label(tf, text="Escreva o nome e clique em Editar turnos. Para cada dia: Entrada, Saída, hora que sai para o almoço e quanto tempo dura. "
                       "Dia sem Entrada e Saída é folga. Exemplo: Gabriele 09:00 às 19:00, almoço 10:30 com duração 01:30 (volta 12:00).",
              foreground=GREY, wraplength=780, justify="left").grid(row=1, column=0, columnspan=6, sticky="w", pady=(0, 8))
    emps = cfg.get("funcionarios", [])
    emp_ids = []
    V["f_sel"] = tk.IntVar(value=0)
    quadros = []
    ttk.Label(tf, text="Nome", foreground=GREY, font=(FONT, 9, "bold")).grid(row=2, column=0, sticky="w", padx=3)

    def mostrar_emp():
        for k, q in enumerate(quadros):
            if k == V["f_sel"].get():
                q.grid()
            else:
                q.grid_remove()
    for r in range(MAX_FUNC):
        e = emps[r] if r < len(emps) else {}
        emp_ids.append(e.get("id") or "")
        V["f%d_nome" % r] = tk.StringVar(value=e.get("nome", ""))
        ttk.Entry(tf, textvariable=V["f%d_nome" % r], width=22).grid(row=3 + r, column=0, sticky="w", padx=3, pady=3)
        ttk.Radiobutton(tf, text="Editar turnos", value=r, variable=V["f_sel"], command=mostrar_emp).grid(row=3 + r, column=1, sticky="w", padx=8)
        q = ttk.Frame(tf)
        q.grid(row=4 + MAX_FUNC, column=0, columnspan=6, sticky="w", pady=(10, 0))
        quadros.append(q)
        ttk.Label(q, text="Turnos de quem está na linha %d" % (r + 1), font=(FONT, 10, "bold")).grid(row=0, column=0, columnspan=6, sticky="w", pady=(0, 4))
        for c, tx_ in enumerate(["Dia", "Entrada", "Sai p/ almoço", "Duração", "Saída", "Volta"]):
            ttk.Label(q, text=tx_, foreground=GREY, font=(FONT, 9, "bold")).grid(row=1, column=c, sticky="w", padx=4)
        for i in range(7):
            sh_ = (e.get("dias") or {}).get(str(i))
            al_ = (e.get("almoco") or {}).get(str(i))
            ent, sai, ai, du = "", "", "", ""
            if sh_:
                ent, sai = sh_[0], sh_[1]
                if al_:
                    ai, du = al_[0], _fmt(al_[1])
                else:  # turno antigo sem almoço: sugere 12:00 por 1h se couber, o dono confere
                    try:
                        if _min(sai) - _min(ent) >= 360:
                            ai, du = "12:00", "01:00"
                    except Exception:
                        pass
            for c, (k, val, wd) in enumerate([("in", ent, 7), ("al", ai, 8), ("du", du, 7), ("out", sai, 7)], start=1):
                V["f%d_d%d_%s" % (r, i, k)] = tk.StringVar(value=val)
            ttk.Label(q, text=DIAS_NOMES[i], font=(FONT, 10, "bold")).grid(row=2 + i, column=0, sticky="w", padx=4, pady=2)
            for c, k in enumerate(("in", "al", "du", "out"), start=1):
                ttk.Entry(q, textvariable=V["f%d_d%d_%s" % (r, i, k)], width=9).grid(row=2 + i, column=c, sticky="w", padx=4, pady=2)
            V["f%d_d%d_vol" % (r, i)] = tk.StringVar(value="")
            ttk.Label(q, textvariable=V["f%d_d%d_vol" % (r, i)], foreground=GREY).grid(row=2 + i, column=5, sticky="w", padx=4)

            def _volta(*_a, r=r, i=i):
                try:
                    v = _min(_hm("x", V["f%d_d%d_al" % (r, i)].get())) + _dur("x", V["f%d_d%d_du" % (r, i)].get())
                    V["f%d_d%d_vol" % (r, i)].set("volta " + _fmt(v))
                except Exception:
                    V["f%d_d%d_vol" % (r, i)].set("")
            for k_ in ("al", "du"):
                V["f%d_d%d_%s" % (r, i, k_)].trace_add("write", _volta)
            _volta()

        def copiar_seg(r=r):
            for i in range(1, 7):
                for k in ("in", "al", "du", "out"):
                    V["f%d_d%d_%s" % (r, i, k)].set(V["f%d_d0_%s" % (r, k)].get())
        ttk.Button(q, text="Copiar a segunda para todos os dias", command=copiar_seg).grid(row=9, column=0, columnspan=4, sticky="w", pady=(8, 0), padx=4)
    mostrar_emp()
    ttk.Label(tf, text="Todo dia de trabalho com 6 horas ou mais precisa ter almoço. Sem nenhum funcionário cadastrado, o app funciona como antes, com um placar único.\n"
                       "No caixa, o botão Trocar funcionário permite escolher quem está atendendo se alguém cobrir o outro.",
              foreground=GREY, wraplength=780, justify="left").grid(row=5 + MAX_FUNC, column=0, columnspan=6, sticky="w", pady=(12, 0), padx=3)

    # ordem: Horários, Equipe, Datas (dentro do grupo) e Horários e equipe como primeiro grupo
    sn_h = grupos["Horários e equipe"]
    sn_h.insert(1, sn_h.tabs()[2])
    nb.insert(0, nb.tabs()[1])

    # ---------------- Maquininha e lembretes
    t3 = tab("Maquininha", "Avisos e frases")
    ttk.Label(t3, text="Lembretes por horário", font=(FONT, 11, "bold")).grid(row=0, column=0, sticky="w")
    ttk.Label(t3, text="Um por linha, neste formato:   HH:MM | nome curto | texto do aviso | dias (opcional)\n"
                       "Exemplo:   10:15 | Carregar a maquininha | Confira a bateria e coloque para carregar\n"
                       "Só em alguns dias:   17:30 | Tirar o lixo | Leve o lixo para fora | ter, qui, sáb   (sem dias = todos os dias)\n"
                       "Cada lembrete fica pendente e aparece cada vez mais chamativo até ser marcado como feito.",
              foreground=GREY, wraplength=620, justify="left").grid(row=1, column=0, sticky="w", pady=(2, 8))
    t3.rowconfigure(2, weight=1)
    fr3 = ttk.Frame(t3)
    fr3.grid(row=2, column=0, sticky="nsew")
    fr3.rowconfigure(0, weight=1)
    fr3.columnconfigure(0, weight=1)
    tx_lem = tk.Text(fr3, wrap="word", font=(FONT, 11), height=10, undo=True)
    sb3 = ttk.Scrollbar(fr3, orient="vertical", command=tx_lem.yview)
    tx_lem.configure(yscrollcommand=sb3.set)
    tx_lem.grid(row=0, column=0, sticky="nsew")
    sb3.grid(row=0, column=1, sticky="ns")
    tx_lem.insert("1.0", "\n".join(" | ".join([str(x) for x in r[:3]] + ([caixa_dias(r[3])] if len(r) > 3 and r[3] else []))
                                   for r in cfg.get("lembretes_fixos", [])))

    # ---------------- Frases e tarefas
    t4 = tab("Frases", "Avisos e frases")
    ttk.Label(t4, text="Escolha a lista que quer editar:", font=(FONT, 11, "bold")).grid(row=0, column=0, sticky="w")
    nomes = [n for _, n in LISTAS]
    sel = tk.StringVar(value=nomes[0])
    cb = ttk.Combobox(t4, textvariable=sel, values=nomes, state="readonly", width=60)
    cb.grid(row=1, column=0, sticky="w", pady=(4, 8))
    t4.rowconfigure(2, weight=1)
    fr4 = ttk.Frame(t4)
    fr4.grid(row=2, column=0, sticky="nsew")
    fr4.rowconfigure(0, weight=1)
    fr4.columnconfigure(0, weight=1)
    tx_l = tk.Text(fr4, wrap="word", font=(FONT, 11), height=12, undo=True)
    sb4 = ttk.Scrollbar(fr4, orient="vertical", command=tx_l.yview)
    tx_l.configure(yscrollcommand=sb4.set)
    tx_l.grid(row=0, column=0, sticky="nsew")
    sb4.grid(row=0, column=1, sticky="ns")

    def para_texto(chave):
        if chave == "ao_chegar":
            return "\n".join(r[1] for r in cfg["ao_chegar"])
        if chave == "conferencias":
            return "\n".join(r[1] + ((" | " + r[2]) if len(r) > 2 and r[2] else "") for r in cfg["conferencias"])
        return "\n".join(cfg.get(chave, []))
    buf = {c: para_texto(c) for c, _ in LISTAS}
    atual = {"k": LISTAS[0][0]}
    tx_l.insert("1.0", buf[atual["k"]])

    def trocar(_e=None):
        buf[atual["k"]] = tx_l.get("1.0", "end").rstrip("\n")
        novo = next(c for c, n in LISTAS if n == sel.get())
        atual["k"] = novo
        tx_l.delete("1.0", "end")
        tx_l.insert("1.0", buf[novo])
    cb.bind("<<ComboboxSelected>>", trocar)
    ttk.Label(t4, text="Dica: mudar o nome de uma tarefa da abertura ou conferência cria uma tarefa nova no dia. "
                       "Prefira mexer nisso antes do expediente.", foreground=GREY, wraplength=620,
              justify="left").grid(row=3, column=0, sticky="w", pady=(8, 0))

    # ---------------- Pontos e prêmio
    t5 = tab("Pontos", "Pontos e penalidades")
    marca(t5, 0, "Mostrar pontos e mensagens de pontos para o caixa", "mostrar", cfg.get("mostrar_pontos", True))
    spin(t5, 1, "Pontos por tarefa feita em até 5 min do horário", "p_ok", cfg.get("pontos_no_prazo", 2), 0, 100)
    spin(t5, 2, "Pontos por tarefa feita em até 15 min", "p_leve", cfg.get("pontos_atraso_leve", 1), 0, 100)
    spin(t5, 3, "Pontos por tarefa feita com mais de 15 min", "p_atr", cfg.get("pontos_atrasado", 0), 0, 100)
    spin(t5, 4, "Quantas vezes por dia a mesma conferência pontua", "combo", cfg.get("limite_pontos_conferencia_dia", 4), 1, 20)
    spin(t5, 5, "Bônus por completar todas as tarefas do dia", "p_dia", cfg.get("bonus_dia_completo", 5), 0, 500)
    spin(t5, 6, "Meta de pontos da semana (0 = sem meta)", "meta", cfg.get("meta_semana_pontos", 150), 0, 20000)
    campo(t5, 7, "Prêmio quando bater a meta da semana", "premio", cfg.get("premio_semana", ""), 46)
    ttk.Label(t5, text="Cada tarefa dá poucos pontos conforme a rapidez (feita na hora vale mais). Não existe combo: o que vale é fazer de verdade. "
                       "Se o líder marcar uma tarefa como não feita, os pontos dela são tirados. Completar o dia dá o bônus e conta na sequência. Ao chegar na meta da semana, aparece "
                       "uma comemoração com o prêmio que você escrever acima.",
              foreground=GREY, wraplength=620, justify="left").grid(row=8, column=0, columnspan=3, sticky="w", pady=(14, 0))

    # ---------------- Penalidades
    t7 = tab("Penalidades", "Pontos e penalidades")
    marca(t7, 0, "Descontar pontos de quem demora demais para fazer uma tarefa", "pen_on", cfg.get("penalidade_ativa", True))
    spin(t7, 1, "Começa a descontar depois de", "pen_apos", cfg.get("penalidade_apos_minutos", 15), 1, 240, "minutos de atraso")
    spin(t7, 2, "Desconta a cada", "pen_cada", cfg.get("penalidade_a_cada_minutos", 10), 1, 240, "minutos a mais")
    spin(t7, 3, "Pontos descontados em cada período", "pen_pts", cfg.get("penalidade_pontos", 1), 0, 100, "pontos")
    spin(t7, 4, "Máximo descontado por tarefa", "pen_max", cfg.get("penalidade_max_por_tarefa", 3), 0, 200, "pontos")
    spin(t7, 5, "Tarefa que não foi feita de jeito nenhum", "pen_nf", cfg.get("penalidade_nao_feito", 2), 0, 200, "pontos")
    ttk.Label(t7, text="Exemplo com os valores acima: uma conferência feita 40 minutos atrasada (25 minutos além dos 15) perde 3 períodos de "
                       "10 minutos, ou seja 6 pontos. Uma tarefa que ficou o expediente inteiro sem ser feita perde 5 pontos. "
                       "O aviso vermelho mostra quanto já foi perdido, e o relatório lista cada desconto. "
                       "Os pontos nunca ficam abaixo de zero.",
              foreground=GREY, wraplength=700, justify="left").grid(row=6, column=0, columnspan=3, sticky="w", pady=(14, 0))

    # ---------------- E-mail
    t8 = tab("E-mail", "Loja e conexão")
    marca(t8, 0, "Enviar o relatório do dia por e-mail, sozinho, quando o expediente acabar", "em_on", cfg.get("email_ativo", False))
    ttk.Label(t8, text="Provedor:").grid(row=1, column=0, sticky="w", pady=4)
    prov = ttk.Combobox(t8, values=["Escolha...", "Gmail", "Outlook / Hotmail", "Yahoo", "Outro"], state="readonly", width=22)
    prov.set("Escolha...")
    prov.grid(row=1, column=1, columnspan=2, sticky="w", padx=10)
    campo(t8, 2, "Servidor de e-mail (SMTP)", "em_srv", cfg.get("email_servidor", "smtp.gmail.com"), 30)
    campo(t8, 3, "Porta", "em_port", cfg.get("email_porta", 465), 8)
    ttk.Label(t8, text="Segurança").grid(row=4, column=0, sticky="w", pady=4)
    V["em_seg"] = tk.StringVar(value=cfg.get("email_seguranca", "ssl"))
    ttk.Combobox(t8, textvariable=V["em_seg"], values=["ssl", "starttls", "nenhuma"], state="readonly", width=12).grid(row=4, column=1, sticky="w", padx=10)
    campo(t8, 5, "E-mail de quem envia (usuário)", "em_user", cfg.get("email_usuario", ""), 34)
    campo(t8, 6, "Senha (no Gmail: senha de app)", "em_pass", cfg.get("email_senha", ""), 34, show="*")
    campo(t8, 7, "Mostrar como remetente (vazio = o mesmo)", "em_de", cfg.get("email_de", ""), 34)
    campo(t8, 8, "E-mail de quem recebe (vários: separe por vírgula)", "em_para", cfg.get("email_para", ""), 34)
    campo(t8, 9, "Assunto  ({data} vira a data)", "em_ass", cfg.get("email_assunto", "Relatório do Caixa - {data}"), 34)

    def escolher_prov(_e=None):
        mapa = {"Gmail": ("smtp.gmail.com", 465, "ssl"), "Outlook / Hotmail": ("smtp-mail.outlook.com", 587, "starttls"),
                "Yahoo": ("smtp.mail.yahoo.com", 465, "ssl")}
        if prov.get() in mapa:
            V["em_srv"].set(mapa[prov.get()][0])
            V["em_port"].set(str(mapa[prov.get()][1]))
            V["em_seg"].set(mapa[prov.get()][2])
    prov.bind("<<ComboboxSelected>>", escolher_prov)
    res_teste = tk.StringVar(value="")
    ttk.Label(t8, textvariable=res_teste, wraplength=620, justify="left").grid(row=11, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def testar():
        try:
            import envio
        except Exception:
            res_teste.set("O arquivo envio.py não está na pasta do programa.")
            return
        c = {"email_servidor": V["em_srv"].get().strip(), "email_porta": V["em_port"].get().strip() or "465",
             "email_seguranca": "none" if V["em_seg"].get() == "nenhuma" else V["em_seg"].get(),
             "email_usuario": V["em_user"].get().strip(), "email_senha": V["em_pass"].get(),
             "email_de": V["em_de"].get().strip(), "email_para": V["em_para"].get()}
        res_teste.set("Enviando o e-mail de teste...")
        saida = []

        def run():
            try:
                envio.enviar(c, "Teste do Painel do Caixa", "Se você recebeu este e-mail, o envio automático do relatório está funcionando.", [])
                saida.append("Enviado! Confira a caixa de entrada (e o spam) de: " + c["email_para"])
            except Exception as e:
                saida.append("Não funcionou: " + envio.erro_amigavel(e))
        threading.Thread(target=run, daemon=True).start()

        def espera():
            if saida:
                res_teste.set(saida[0])
            else:
                w.after(300, espera)
        espera()
    ttk.Button(t8, text="Enviar e-mail de teste", command=testar).grid(row=10, column=0, sticky="w", pady=(12, 0))
    ttk.Label(t8, text="Gmail: ligue a verificação em duas etapas e crie uma senha de app em Conta Google > Segurança > Senhas de app. "
                       "A senha fica gravada no arquivo config.json deste computador, então use um e-mail só para isso, se puder. "
                       "O computador precisa estar ligado e com internet na hora do fechamento. Se estiver sem internet, o app tenta de novo "
                       "a cada 10 minutos.",
              foreground=GREY, wraplength=700, justify="left").grid(row=12, column=0, columnspan=4, sticky="w", pady=(10, 0))

    # ---------------- Loja e líder (nuvem automática)
    t9 = tab("Loja", "Loja e conexão")
    try:
        import nuvem as _nv
    except Exception:
        _nv = None
    cod_atual = (cfg.get("nuvem_codigo") or "").strip()
    res_nv = tk.StringVar(value="")
    ttk.Label(t9, text="Conexão da loja", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=4, sticky="w")
    if not cod_atual:
        ttk.Label(t9, text="Este computador ainda não está conectado à loja. Conecte para o líder ver as tarefas no celular "
                           "e para os computadores da loja ficarem sincronizados.", foreground=GREY, wraplength=720,
                  justify="left").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 8))
        ttk.Button(t9, text="Conectar agora", command=lambda: (w.destroy(), app.open_wizard())).grid(row=2, column=0, sticky="w")
    else:
        ttk.Label(t9, text="Código da loja (use em outros computadores):").grid(row=1, column=0, columnspan=4, sticky="w", pady=(2, 2))
        cod_txt = _nv.formatar_codigo(cod_atual) if _nv else cod_atual
        ec = ttk.Entry(t9, width=60)
        ec.insert(0, cod_txt)
        ec.configure(state="readonly")
        ec.grid(row=2, column=0, columnspan=3, sticky="w")

        def copiar_cod():
            w.clipboard_clear()
            w.clipboard_append(cod_atual)
            w.update()
            res_nv.set("Código copiado. Cole no outro computador, na tela Conectar à loja.")

        def salvar_txt():
            try:
                desk = os.path.join(os.path.expanduser("~"), "Desktop")
                pasta = desk if os.path.isdir(desk) else os.path.expanduser("~")
                with open(os.path.join(pasta, "loja.txt"), "w", encoding="utf-8") as f:
                    f.write(cod_atual)
                res_nv.set("Arquivo loja.txt salvo na Área de Trabalho. Coloque-o na mesma pasta do PainelDoCaixa.exe no outro computador "
                           "e ele conecta sozinho.")
            except OSError as e:
                res_nv.set("Não consegui salvar: %s" % e)
        ttk.Button(t9, text="Copiar código", command=copiar_cod).grid(row=3, column=0, sticky="w", pady=(6, 0))
        ttk.Button(t9, text="Salvar arquivo loja.txt", command=salvar_txt).grid(row=3, column=1, sticky="w", pady=(6, 0), padx=8)
        ttk.Button(t9, text="Entrar em outra loja...", command=lambda: (w.destroy(), app.open_wizard())).grid(row=3, column=2, sticky="w", pady=(6, 0))

        link = _nv.link_lider(cfg) if _nv else ""
        ttk.Label(t9, text="Celular do líder", font=(FONT, 11, "bold")).grid(row=4, column=0, columnspan=4, sticky="w", pady=(16, 2))
        ttk.Label(t9, text="Aponte a câmera do celular para o QR code. A página abre já conectada. Depois toque nos 3 pontinhos do "
                           "Chrome > Adicionar à tela inicial.", foreground=GREY, wraplength=480, justify="left").grid(row=5, column=0, columnspan=2, sticky="nw")
        el = ttk.Entry(t9, width=60)
        el.insert(0, link)
        el.configure(state="readonly")
        el.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def copiar_link():
            w.clipboard_clear()
            w.clipboard_append(link)
            w.update()
            res_nv.set("Link copiado. Mande para o líder pelo WhatsApp.")

        def abrir_link():
            import webbrowser
            webbrowser.open(link)
        ttk.Button(t9, text="Copiar link", command=copiar_link).grid(row=7, column=0, sticky="w", pady=(6, 0))
        ttk.Button(t9, text="Abrir a página aqui", command=abrir_link).grid(row=7, column=1, sticky="w", pady=(6, 0), padx=8)
        link_e = _nv.link_entregas(cfg) if _nv else ""
        ttk.Label(t9, text="Agendar entregas pelo iPhone ou Android (sem instalar)", font=(FONT, 11, "bold")).grid(row=20, column=0, columnspan=4, sticky="w", pady=(16, 2))
        ttk.Label(t9, text="Mande este link por WhatsApp para quem precisa cadastrar entrega ou condicional. No iPhone: abra no Safari > botão "
                           "Compartilhar > Adicionar à Tela de Início. Funciona de qualquer lugar. Se o computador estiver desligado, o pedido fica guardado "
                           "e entra na Agenda (e imprime) assim que o programa abrir. Quem tem o link consegue agendar: não divulgue.",
                  foreground=GREY, wraplength=480, justify="left").grid(row=21, column=0, columnspan=3, sticky="nw")
        ee = ttk.Entry(t9, width=60)
        ee.insert(0, link_e or "(indisponível: gere o link no computador principal, depois de criar/entrar na loja online)")
        ee.configure(state="readonly")
        ee.grid(row=22, column=0, columnspan=3, sticky="w", pady=(8, 0))

        def copiar_e():
            w.clipboard_clear()
            w.clipboard_append(link_e)
            w.update()
            res_nv.set("Link das entregas copiado. Mande pelo WhatsApp.")
        ttk.Button(t9, text="Copiar link das entregas", command=copiar_e).grid(row=23, column=0, sticky="w", pady=(6, 0))
        try:
            import base64
            import io
            import qrcode
            img = qrcode.make(link, box_size=4, border=2)
            png = io.BytesIO()
            img.save(png, format="PNG")
            w._qr = tk.PhotoImage(data=base64.b64encode(png.getvalue()).decode("ascii"))
            tk.Label(t9, image=w._qr, bd=0).grid(row=4, column=3, rowspan=4, sticky="ne", padx=(24, 0))
        except Exception:
            pass
    marca(t9, 9, "Mandar os avisos do celular também pela internet (app ntfy), para chegarem fora do Wi-Fi da loja", "nt_on", cfg.get("ntfy_ativo", True))
    campo(t9, 12, "PIN do líder (4 a 8 números; vazio = sem PIN)", "pin", cfg.get("pin_lider", ""), 12)
    ttk.Label(t9, text="Sem o PIN, o funcionário que abrir o link no celular não consegue entrar na área do líder para conferir as próprias tarefas. "
                       "É uma proteção simples, não substitui não compartilhar o link do líder.", foreground=GREY, wraplength=720,
              justify="left").grid(row=13, column=0, columnspan=4, sticky="w", pady=(2, 0))
    ttk.Label(t9, textvariable=res_nv, wraplength=720, justify="left").grid(row=10, column=0, columnspan=4, sticky="w", pady=(10, 0))
    ttk.Label(t9, text="Para receber os avisos, o líder abre a página, toca em \"Receber avisos\" e permite as notificações. "
                       "As configurações (horários, funcionários, avisos, e-mail) são as mesmas em todos os computadores da loja: "
                       "mude em um e os outros atualizam sozinhos.", foreground=GREY, wraplength=720, justify="left").grid(row=11, column=0, columnspan=4, sticky="w", pady=(10, 0))

    # ---------------- Entregas (horários que os vendedores podem agendar)
    t11 = tab("Entregas", "Entregas e vendedores")
    ttk.Label(t11, text="Horários de entrega que os vendedores podem escolher", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(t11, text="Um horário por linha, no formato 09:00-11:00. Nesses horários as entregas, condicionais e trocas saem juntas, "
                        "agrupadas por bairro.", foreground=GREY, wraplength=640, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 6))
    tx_jan = tk.Text(t11, height=7, width=22, font=(FONT, 11))
    tx_jan.grid(row=2, column=0, sticky="nw")
    tx_jan.insert("1.0", "\n".join(cfg.get("janelas_entrega") or []))
    fd = ttk.Frame(t11)
    fd.grid(row=2, column=1, sticky="nw", padx=24)
    ttk.Label(fd, text="Dias com entrega:").pack(anchor="w")
    for i in range(7):
        V["ent_d%d" % i] = tk.BooleanVar(value=i in (cfg.get("dias_entrega") or []))
        ttk.Checkbutton(fd, text=DIAS_NOMES[i], variable=V["ent_d%d" % i]).pack(anchor="w")
    campo(t11, 3, "Avisar no caixa quantos minutos antes", "ent_antes", cfg.get("entrega_antes", 15), 6)
    spin(t11, 40, "Entrega com \"Qualquer horário\": repetir o aviso a cada", "qualq_rep", cfg.get("qualquer_repetir_minutos", 120), 15, 600, "minutos (120 = de 2 em 2 horas)")
    ttk.Label(t11, text="Impressora térmica (Epson TM-T20x)", font=(FONT, 11, "bold")).grid(row=4, column=0, columnspan=3, sticky="w", pady=(16, 0))
    try:
        import impressao as _imp
        _lista = _imp.listar_impressoras()
        _auto = _imp.escolher("")
    except Exception:
        _lista, _auto = [], ""
    V["imp"] = tk.StringVar(value=cfg.get("impressora", ""))
    ttk.Label(t11, text="Impressora (vazio = automática: %s)" % (_auto or "nenhuma encontrada"), wraplength=300, justify="left").grid(row=5, column=0, sticky="w", pady=4)
    ttk.Combobox(t11, textvariable=V["imp"], values=[""] + _lista, width=32).grid(row=5, column=1, columnspan=2, sticky="w", padx=10)
    campo(t11, 6, "Colunas do papel (80 mm = 48; se cortar o texto, use 42)", "imp_col", cfg.get("impressora_colunas", 48), 6)

    def _testar_imp():
        try:
            import impressao
            colunas = _num("Colunas", V["imp_col"].get(), 24, 64)
            alvo = impressao.enviar(V["imp"].get().strip(), impressao.montar_teste(colunas), "Teste")
            messagebox.showinfo("Teste de impressão", "Enviei um teste para \"%s\". Saiu o papel?" % alvo, parent=w)
        except Exception as ex:
            messagebox.showerror("Não consegui imprimir", str(ex), parent=w)
    ttk.Button(t11, text="Imprimir teste", command=_testar_imp).grid(row=7, column=0, sticky="w", pady=(8, 0))
    V["imp_auto"] = tk.BooleanVar(value=bool(cfg.get("imprimir_auto")))
    ttk.Checkbutton(t11, text="Imprimir o endereço automaticamente quando o vendedor agendar (marque só no computador da impressora)",
                    variable=V["imp_auto"]).grid(row=8, column=0, columnspan=3, sticky="w", pady=(12, 0))

    # ---------------- Vendedores e bairros guardados
    t12 = tab("Vendedores", "Entregas e vendedores")
    ttk.Label(t12, text="Vendedores e bairros guardados", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    ttk.Label(t12, text="Os nomes de vendedores e os bairros novos digitados nos agendamentos são guardados sozinhos e sugeridos da próxima vez. "
                        "Aqui você corrige, acrescenta ou apaga (um por linha).", foreground=GREY, wraplength=640, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(2, 8))
    ttk.Label(t12, text="Vendedores").grid(row=2, column=0, sticky="w")
    ttk.Label(t12, text="Bairros novos (fora da tabela de rotas)").grid(row=2, column=1, sticky="w", padx=16)
    tx_vend = tk.Text(t12, height=11, width=28, font=(FONT, 11))
    tx_vend.grid(row=3, column=0, sticky="nw")
    _vend = []
    try:
        _vend = app.lista_vendedores()
    except Exception:
        _vend = list(cfg.get("vendedores_entrega") or [])
    tx_vend.insert("1.0", "\n".join(_vend))
    tx_bai = tk.Text(t12, height=11, width=30, font=(FONT, 11))
    tx_bai.grid(row=3, column=1, sticky="nw", padx=16)
    tx_bai.insert("1.0", "\n".join(e.get("bairro", "") for e in (cfg.get("bairros_extra") or []) if isinstance(e, dict) and e.get("bairro")))
    _tab = []
    try:
        _tab = [n for n, _b in app.todos_bairros() if _b is not None]
    except Exception:
        pass
    ttk.Label(t12, text="Já estão na tabela de rotas (%d bairros, não precisa digitar):" % len(_tab), foreground=GREY).grid(row=4, column=0, columnspan=3, sticky="w", pady=(10, 2))
    tx_tab = tk.Text(t12, height=4, width=70, font=(FONT, 9), wrap="word")
    tx_tab.grid(row=5, column=0, columnspan=3, sticky="we")
    tx_tab.insert("1.0", ", ".join(_tab))
    tx_tab.configure(state="disabled")

    # ---------------- Celular pelo Wi-Fi da loja
    t10 = tab("Rede", "Loja e conexão")
    ttk.Label(t10, text="Rede da loja: celulares e outros computadores", font=(FONT, 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
    lc = getattr(app, "local", None)
    end = lc.endereco() if lc else ""
    if cfg.get("modo_cliente"):
        ttk.Label(t10, text="Este computador está conectado ao computador principal da loja (%s).\n"
                            "Os dados e as configurações vêm de lá. Para mudar as configurações, use o computador principal."
                            % (cfg.get("nuvem_url", "").replace("http://", "")), foreground=GREY, wraplength=720,
                  justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 10))
        ttk.Button(t10, text="Conectar a outro computador principal...", command=app.open_conectar_servidor).grid(row=2, column=0, sticky="w")
        ttk.Button(t10, text="Voltar a ser independente", command=lambda: (app.desconectar_servidor(), messagebox.showinfo(
            "Painel do Caixa", "Pronto. Feche o programa (ícone da bandeja > Sair) e abra de novo.", parent=w))).grid(row=2, column=1, sticky="w", padx=8)
    elif not lc or not end:
        ttk.Label(t10, text="A conexão pelo Wi-Fi não está ativa neste computador (%s). Confira se o computador está na rede e se o Windows "
                            "não bloqueou o programa." % (getattr(lc, "erro", "") or "sem rede"), foreground=GREY, wraplength=720,
                  justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
    else:
        ttk.Label(t10, text="1) Instale o app (PainelDoCaixa.apk, na mesma página de onde você baixou o programa) no celular.\n"
                            "2) Conecte o celular no MESMO Wi-Fi deste computador.\n"
                            "3) Abra o app: ele acha este computador sozinho e pede só o PIN abaixo.\n"
                            "Funciona sem internet. O computador do caixa precisa estar ligado com o programa aberto.",
                  foreground=GREY, wraplength=720, justify="left").grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 10))
        ttk.Label(t10, text="PIN para conectar o celular:", font=(FONT, 11)).grid(row=2, column=0, sticky="w")
        ttk.Label(t10, text=cfg.get("local_pin", ""), font=(FONT, 22, "bold")).grid(row=2, column=1, sticky="w", padx=10)
        ttk.Label(t10, text="Endereço deste computador na rede:", font=(FONT, 11)).grid(row=3, column=0, sticky="w", pady=(12, 0))
        ttk.Label(t10, text=end, font=(FONT, 11, "bold")).grid(row=3, column=1, sticky="w", padx=10, pady=(12, 0))
        ttk.Label(t10, text="Se o Windows perguntar sobre o Firewall na primeira vez, marque \"Redes privadas\" e clique em Permitir acesso. "
                            "Se o app não achar o computador, digite o endereço acima na tela do app. "
                            "Dica: no roteador, reserve este endereço para este computador para ele não mudar.",
                  foreground=GREY, wraplength=720, justify="left").grid(row=4, column=0, columnspan=3, sticky="w", pady=(14, 0))
        ttk.Button(t10, text="Este é um computador secundário: conectar a outro principal...", command=app.open_conectar_servidor).grid(row=6, column=0, columnspan=2, sticky="w", pady=(12, 0))
        cod_l = (cfg.get("local_codigo") or "")
        link_l = "%s/#u=%s&t=%s" % (end, end, cod_l)

        def abrir_l():
            import webbrowser
            webbrowser.open(link_l)
        ttk.Button(t10, text="Abrir a página do celular aqui (teste)", command=abrir_l).grid(row=5, column=0, sticky="w", pady=(12, 0))

    # ---------------- Aparência
    import tema as _tema
    ta = tab("Aparência", "Aparência e geral")
    ttk.Label(ta, text="Escolha o visual do painel do caixa. A mudança aparece quando você salvar. \"Muda com o dia\" troca as cores sozinho: amanhecer, manhã, tarde, entardecer e noite.", foreground=GREY,
              wraplength=560, justify="left").grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))
    V["tema_nome"] = tk.StringVar(value=cfg.get("tema_nome", "Azul claro"))
    V["tema_cor1"] = tk.StringVar(value=_tema.cores(cfg)[0])
    V["tema_cor2"] = tk.StringVar(value=_tema.cores(cfg)[1])
    V["tema_degrade"] = tk.StringVar(value=_tema.cores(cfg)[2])
    ttk.Label(ta, text="Tema pronto").grid(row=1, column=0, sticky="w", pady=4)
    cb_t = ttk.Combobox(ta, textvariable=V["tema_nome"], values=[_tema.AUTO] + list(_tema.TEMAS.keys()) + ["Personalizado"], state="readonly", width=22)
    cb_t.grid(row=1, column=1, sticky="w", padx=10)
    ttk.Label(ta, text="Degradê").grid(row=2, column=0, sticky="w", pady=4)
    nomes_dir = {"Vertical (de cima para baixo)": "vertical", "Horizontal (da esquerda para a direita)": "horizontal",
                 "Diagonal": "diagonal", "Sem degradê (cor lisa)": "nenhum"}
    V["_dir_txt"] = tk.StringVar(value=[k for k, v in nomes_dir.items() if v == V["tema_degrade"].get()][0])
    cb_d = ttk.Combobox(ta, textvariable=V["_dir_txt"], values=list(nomes_dir.keys()), state="readonly", width=34)
    cb_d.grid(row=2, column=1, columnspan=2, sticky="w", padx=10)
    prev = tk.Canvas(ta, width=420, height=90, highlightthickness=1, highlightbackground="#CBD3DE")
    prev.grid(row=5, column=0, columnspan=4, sticky="w", pady=(14, 0))
    sw = {}

    def pinta_previa(*_):
        try:
            c1, c2 = V["tema_cor1"].get(), V["tema_cor2"].get()
            d = nomes_dir.get(V["_dir_txt"].get(), "vertical")
            for k, c in (("tema_cor1", c1), ("tema_cor2", c2)):
                if _tema._hex_ok(c):
                    sw[k].configure(bg=c)
            prev.delete("all")
            if not (_tema._hex_ok(c1) and _tema._hex_ok(c2)):
                return
            prev._img = _tema.imagem_degrade(tk, 420, 90, c1, c2, d)
            if prev._img is None:
                prev.configure(bg=c1)
            else:
                prev.create_image(0, 0, image=prev._img, anchor="nw")
            prev.create_rectangle(20, 18, 200, 72, fill="#FFFFFF", outline="#CBD3DE")
            prev.create_rectangle(20, 18, 25, 72, fill="#E0246F", outline="")
            prev.create_text(36, 30, text="AO CHEGAR", anchor="w", font=("Segoe UI", 9, "bold"), fill="#14202E")
            prev.create_rectangle(36, 46, 96, 64, fill="#1F46D1", outline="")
            prev.create_text(66, 55, text="Conferi", font=("Segoe UI", 8, "bold"), fill="#FFFFFF")
        except Exception:
            pass

    def escolhe(chave):
        from tkinter import colorchooser
        r = colorchooser.askcolor(color=V[chave].get(), parent=w, title="Escolha a cor")
        if r and r[1]:
            V[chave].set(r[1].upper())
            V["tema_nome"].set("Personalizado")
            pinta_previa()

    for i, (chave, txt) in enumerate((("tema_cor1", "Cor 1 (início do degradê)"), ("tema_cor2", "Cor 2 (fim do degradê)"))):
        ttk.Label(ta, text=txt).grid(row=3 + i, column=0, sticky="w", pady=4)
        sw[chave] = tk.Label(ta, width=6, relief="solid", bd=1, bg=V[chave].get())
        sw[chave].grid(row=3 + i, column=1, sticky="w", padx=10)
        ttk.Button(ta, text="Escolher cor...", command=lambda c=chave: escolhe(c)).grid(row=3 + i, column=2, sticky="w")

    def aplica_tema(_e=None):
        t = _tema.TEMAS.get(V["tema_nome"].get())
        if V["tema_nome"].get() == _tema.AUTO:
            t = _tema.cores_do_dia()
        if t:
            V["tema_cor1"].set(t[0])
            V["tema_cor2"].set(t[1])
        pinta_previa()
    cb_t.bind("<<ComboboxSelected>>", aplica_tema)
    cb_d.bind("<<ComboboxSelected>>", pinta_previa)
    pinta_previa()

    # ---------------- Geral
    t6 = tab("Geral", "Aparência e geral")
    campo(t6, 0, "Nome da loja (aparece no relatório)", "loja", cfg.get("nome_loja", ""), 34)
    campo(t6, 1, "Nome do caixa (aparece no relatório e nas frases)", "caixa", cfg.get("nome_caixa", ""), 34)
    campo(t6, 2, "Pasta dos relatórios (vazio = Área de Trabalho)", "pasta", cfg.get("pasta_relatorios", ""), 34)
    ttk.Button(t6, text="Procurar...", command=lambda: V["pasta"].set(filedialog.askdirectory(parent=w) or V["pasta"].get())).grid(row=2, column=3, padx=4)
    marca(t6, 3, "Gerar o relatório sozinho no fim do expediente", "fim", cfg.get("gerar_relatorio_no_fim", True))
    campo(t6, 4, "Senha para abrir estas configurações (vazio = sem senha)", "senha", cfg.get("senha_config", ""), 20, show="*")
    ttk.Label(t6, text="Se você colocar uma senha, só quem souber consegue mudar os avisos. Guarde a senha: "
                       "para recuperar, apague o arquivo config.json (volta tudo ao padrão).",
              foreground=GREY, wraplength=620, justify="left").grid(row=5, column=0, columnspan=4, sticky="w", pady=(14, 0))

    # ---------------- salvar
    def coletar():
        n = copy.deepcopy(cfg)
        n["aviso_aleatorio_min_minutos"] = _num("Aviso aleatório (mínimo)", V["min"].get(), 1, 240)
        n["aviso_aleatorio_max_minutos"] = _num("Aviso aleatório (máximo)", V["max"].get(), 1, 240)
        if n["aviso_aleatorio_max_minutos"] < n["aviso_aleatorio_min_minutos"]:
            raise ValueError("Aviso aleatório: o máximo não pode ser menor que o mínimo.")
        n["chance_aviso_alegre"] = _num("Chance de aviso alegre", V["chance"].get(), 0, 100)
        n["pausa_atendimento_minutos"] = _num("Pausa Cliente na frente", V["pausa"].get(), 1, 60)
        e1 = _num("Aviso laranja", V["esc1"].get(), 1, 120)
        e2 = _num("Aviso vermelho", V["esc2"].get(), 2, 240)
        if e2 <= e1:
            raise ValueError("O aviso vermelho precisa vir depois do laranja.")
        n["escalonar_apos_minutos"] = [e1, e2]
        n["repetir_urgente_minutos"] = _num("Repetir aviso vermelho", V["urg"].get(), 1, 60)
        n["adiar_minutos"] = _num("Adiar", V["adiar"].get(), 1, 60)
        n["repetir_conferencia_minutos"] = _num("Repetir conferências", V["rep"].get(), 20, 600)
        n["intervalo_entre_conferencias_minutos"] = _num("Intervalo entre conferências", V["gap"].get(), 0, 120)
        n["som"] = bool(V["som"].get())
        n["avisos_pc"] = bool(V["avisos_pc"].get())
        n["avisos_celular"] = bool(V["avisos_celular"].get())
        for cat, _nome, _dica, tem_cel in TIPOS_AVISO:
            n["av_pc_" + cat] = bool(V["av_pc_" + cat].get())
            if tem_cel:
                n["av_cel_" + cat] = bool(V["av_cel_" + cat].get())
        n["tema_nome"] = V["tema_nome"].get()
        n["tema_cor1"] = V["tema_cor1"].get().strip().upper()
        n["tema_cor2"] = V["tema_cor2"].get().strip().upper()
        n["tema_degrade"] = nomes_dir.get(V["_dir_txt"].get(), "vertical")

        dias = {}
        for i in range(7):
            nm = DIAS_NOMES[i]
            on = bool(V["d%d_on" % i].get())
            a0, a1 = _hm("%s, abre" % nm, V["d%d_a0" % i].get()), _hm("%s, sai p/ almoço" % nm, V["d%d_a1" % i].get())
            p0, p1 = _hm("%s, volta do almoço" % nm, V["d%d_p0" % i].get()), _hm("%s, fecha" % nm, V["d%d_p1" % i].get())
            if on and not (_min(a0) < _min(a1) < _min(p0) < _min(p1)):
                raise ValueError("%s: precisa ter almoço. Use: Abre < Sai p/ almoço < Volta do almoço < Fecha." % nm)
            horas = set()
            for parte in V["d%d_h" % i].get().replace(";", ",").split(","):
                if parte.strip():
                    horas.add(_num("%s, horas do caixa" % nm, parte, 0, 23))
            dias[str(i)] = {"aberto": on, "ao_chegar": [a0, a1], "tarde": [p0, p1], "horas": sorted(horas)}
        n["dias_semana"] = dias

        exc = []
        import datetime as _dt
        for r in range(MAX_EXC):
            nome = V["x%d_nome" % r].get().strip()
            de_t, ate_t = V["x%d_de" % r].get().strip(), V["x%d_ate" % r].get().strip()
            if not nome and not de_t and not ate_t:
                continue
            rot = "Data especial %d%s" % (r + 1, (" (%s)" % nome) if nome else "")
            try:
                de = _dt.datetime.strptime(de_t, "%d/%m/%Y").date()
                ate = _dt.datetime.strptime(ate_t, "%d/%m/%Y").date() if ate_t else de
            except ValueError:
                raise ValueError("%s: use a data no formato DD/MM/AAAA (ex.: 27/11/2026)." % rot)
            if ate < de:
                raise ValueError("%s: a data final é antes da inicial." % rot)
            on = bool(V["x%d_on" % r].get())
            a0, a1 = _hm(rot + ", chegada início", V["x%d_a0" % r].get()), _hm(rot + ", chegada fim", V["x%d_a1" % r].get())
            p0, p1 = _hm(rot + ", tarde início", V["x%d_p0" % r].get()), _hm(rot + ", tarde fim", V["x%d_p1" % r].get())
            if on and not (_min(a0) < _min(a1) < _min(p0) < _min(p1)):
                raise ValueError("%s: precisa ter almoço. Use: Abre < Sai p/ almoço < Volta do almoço < Fecha." % rot)
            horas = sorted({_num(rot + ", horas", t, 0, 23) for t in V["x%d_h" % r].get().replace(";", ",").split(",") if t.strip()})
            exc.append({"id": "x%d" % (r + 1), "nome": nome or "Data especial", "de": de.isoformat(), "ate": ate.isoformat(),
                        "aberto": on, "ao_chegar": [a0, a1], "tarde": [p0, p1], "horas": horas})
        n["excecoes"] = exc + [x for x in hoje_ex if x.get("de", "") >= _dt.date.today().isoformat()]

        funcs, usados = [], set()
        for r in range(MAX_FUNC):
            nome = V["f%d_nome" % r].get().strip()
            if not nome:
                continue
            turnos, almocos = {}, {}
            for i in range(7):
                rot_ = "%s, %s" % (nome, DIAS_NOMES[i])
                ent_, sai_ = V["f%d_d%d_in" % (r, i)].get().strip(), V["f%d_d%d_out" % (r, i)].get().strip()
                ai_, du_ = V["f%d_d%d_al" % (r, i)].get().strip(), V["f%d_d%d_du" % (r, i)].get().strip()
                if not ent_ and not sai_:
                    if ai_ or du_:
                        raise ValueError("%s: tem almoço mas falta Entrada e Saída (apague o almoço se for folga)." % rot_)
                    continue
                if not ent_ or not sai_:
                    raise ValueError("%s: preencha Entrada e Saída (ou deixe os dois vazios para folga)." % rot_)
                ini, fim = _hm(rot_ + ", entrada", ent_), _hm(rot_ + ", saída", sai_)
                if _min(fim) <= _min(ini):
                    raise ValueError("%s: a saída precisa ser depois da entrada." % rot_)
                turnos[str(i)] = [ini, fim]
                if ai_ or du_ or _min(fim) - _min(ini) >= 360:
                    if not ai_ or not du_:
                        raise ValueError("%s: informe o almoço (hora que sai e duração, ex.: 10:30 e 01:30)." % rot_)
                    a_ = _hm(rot_ + ", sai p/ almoço", ai_)
                    d_ = _dur(rot_ + ", duração do almoço", du_)
                    if not (_min(ini) < _min(a_) and _min(a_) + d_ < _min(fim)):
                        raise ValueError("%s: o almoço precisa ficar dentro do turno (depois da entrada e terminar antes da saída)." % rot_)
                    almocos[str(i)] = [a_, d_]
            fid = emp_ids[r] or "f" + uuid.uuid4().hex[:6]
            if fid in usados:
                fid = "f" + uuid.uuid4().hex[:6]
            usados.add(fid)
            funcs.append({"id": fid, "nome": nome, "dias": turnos, "almoco": almocos})
        n["funcionarios"] = funcs

        lem = []
        for i, lin in enumerate(_linhas(tx_lem.get("1.0", "end")), start=1):
            partes = [x.strip() for x in lin.split("|")]
            if len(partes) < 2:
                raise ValueError("Maquininha, linha %d: use  HH:MM | nome | texto do aviso." % i)
            hora = _hm("Maquininha, linha %d" % i, partes[0])
            texto = partes[2] if len(partes) > 2 and partes[2] else partes[1]
            dias = caixa_dias_de(partes[3]) if len(partes) > 3 and partes[3] else []
            if len(partes) > 3 and partes[3] and not dias and partes[3].strip().lower() not in ("todos", "todo dia", "todos os dias"):
                raise ValueError("Maquininha, linha %d: não entendi os dias \"%s\". Use por exemplo: ter, qui, sáb." % (i, partes[3]))
            lem.append([hora, partes[1], texto] + ([dias] if dias else []))
        n["lembretes_fixos"] = lem

        buf[atual["k"]] = tx_l.get("1.0", "end").rstrip("\n")
        for chave in ("durante_atendimento", "quando_livre", "avisos_alegres", "mensagens_alegres", "mensagens_dia_completo"):
            n[chave] = _linhas(buf[chave])
        for chave, partes_min in (("ao_chegar", 2), ("conferencias", 3)):
            antigos = {r[1]: r[0] for r in cfg[chave]}
            novos, usados = [], set()
            for lin in _linhas(buf[chave]):
                if chave == "conferencias":
                    pedacos = [x.strip() for x in lin.split("|", 1)]
                    nome, obs = pedacos[0], (pedacos[1] if len(pedacos) > 1 else "")
                else:
                    nome, obs = lin, ""
                iid = antigos.get(nome)
                if iid is None or iid in usados:
                    iid = "t" + uuid.uuid4().hex[:6]
                usados.add(iid)
                novos.append([iid, nome, obs] if chave == "conferencias" else [iid, nome])
            if not novos:
                raise ValueError("A lista \"%s\" não pode ficar vazia." % dict(LISTAS)[chave])
            n[chave] = novos

        n["mostrar_pontos"] = bool(V["mostrar"].get())
        n["pontos_no_prazo"] = _num("Pontos no prazo", V["p_ok"].get(), 0, 100)
        n["pontos_atraso_leve"] = _num("Pontos com atraso leve", V["p_leve"].get(), 0, 100)
        n["pontos_atrasado"] = _num("Pontos com atraso", V["p_atr"].get(), 0, 100)
        n["limite_pontos_conferencia_dia"] = _num("Limite de pontos por conferência", V["combo"].get(), 1, 20)
        n["bonus_dia_completo"] = _num("Bônus do dia completo", V["p_dia"].get(), 0, 500)
        n["meta_semana_pontos"] = _num("Meta da semana", V["meta"].get(), 0, 20000)
        n["premio_semana"] = V["premio"].get().strip()

        n["penalidade_ativa"] = bool(V["pen_on"].get())
        n["penalidade_apos_minutos"] = _num("Penalidade: começa depois de", V["pen_apos"].get(), 1, 240)
        n["penalidade_a_cada_minutos"] = _num("Penalidade: a cada", V["pen_cada"].get(), 1, 240)
        n["penalidade_pontos"] = _num("Penalidade: pontos por período", V["pen_pts"].get(), 0, 100)
        n["penalidade_max_por_tarefa"] = _num("Penalidade: máximo por tarefa", V["pen_max"].get(), 0, 200)
        n["penalidade_nao_feito"] = _num("Penalidade: tarefa não feita", V["pen_nf"].get(), 0, 200)

        n["email_ativo"] = bool(V["em_on"].get())
        n["email_servidor"] = V["em_srv"].get().strip()
        n["email_porta"] = _num("E-mail: porta", V["em_port"].get() or "465", 1, 65535)
        n["email_seguranca"] = "none" if V["em_seg"].get() == "nenhuma" else V["em_seg"].get()
        n["email_usuario"] = V["em_user"].get().strip()
        n["email_senha"] = V["em_pass"].get()
        n["email_de"] = V["em_de"].get().strip()
        n["email_para"] = V["em_para"].get().strip()
        n["email_assunto"] = V["em_ass"].get().strip() or "Relatório do Caixa - {data}"
        if n["email_ativo"] and (not n["email_servidor"] or not n["email_para"] or not (n["email_usuario"] or n["email_de"])):
            raise ValueError("E-mail: para enviar sozinho, preencha o servidor, o e-mail de quem envia e o e-mail de quem recebe.")

        jan = []
        for lin in _linhas(tx_jan.get("1.0", "end")):
            try:
                import agenda as _ag
                jj = _ag.parse_janela(lin)
            except ValueError as ex:
                raise ValueError("Entregas: %s" % ex)
            if jj not in jan and jj != _ag.QUALQUER:
                jan.append(jj)
        n["janelas_entrega"] = sorted(jan)
        n["dias_entrega"] = [i for i in range(7) if V["ent_d%d" % i].get()]
        _vs, _vistos = [], set()
        for lin in tx_vend.get("1.0", "end").splitlines():
            lin = " ".join(lin.split())
            if lin and lin.lower() not in _vistos:
                _vistos.add(lin.lower())
                _vs.append(lin)
        n["vendedores_entrega"] = _vs
        _bs, _vistos = [], set()
        for lin in tx_bai.get("1.0", "end").splitlines():
            lin = " ".join(lin.split())
            if lin and lin.lower() not in _vistos:
                _vistos.add(lin.lower())
                _bs.append({"bairro": lin})
        n["bairros_extra"] = _bs
        n["entrega_antes"] = _num("Avisar antes (entregas)", V["ent_antes"].get(), 0, 120)
        n["qualquer_repetir_minutos"] = _num("Aviso de Qualquer horário", V["qualq_rep"].get(), 15, 600)
        n["impressora"] = V["imp"].get().strip()
        n["imprimir_auto"] = bool(V["imp_auto"].get())
        n["impressora_colunas"] = _num("Colunas do papel", V["imp_col"].get(), 24, 64)
        n["ntfy_ativo"] = bool(V["nt_on"].get())
        pin = V["pin"].get().strip()
        if pin and not (pin.isdigit() and 4 <= len(pin) <= 8):
            raise ValueError("PIN do líder: use de 4 a 8 números, ou deixe vazio.")
        n["pin_lider"] = pin

        n["nome_loja"] = V["loja"].get().strip()
        n["nome_caixa"] = V["caixa"].get().strip()
        n["pasta_relatorios"] = V["pasta"].get().strip()
        n["gerar_relatorio_no_fim"] = bool(V["fim"].get())
        n["senha_config"] = V["senha"].get()
        return n

    liga_rolagem(w)

    def salvar():
        try:
            novo = coletar()
        except ValueError as e:
            messagebox.showerror("Confira os dados", str(e), parent=w)
            return
        except Exception as e:
            import traceback
            try:
                open(os.path.join(os.path.dirname(getattr(app, "cfg_path", "")) or ".", "erro.log"), "a", encoding="utf-8").write(traceback.format_exc())
            except Exception:
                pass
            messagebox.showerror("Não consegui ler os campos", "Erro inesperado: %r\nMande o arquivo erro.log." % e, parent=w)
            return
        try:
            app.apply_config(novo)
        except Exception as e:
            import traceback
            messagebox.showerror("Não consegui aplicar", "As alterações foram gravadas no disco, mas deu um erro ao aplicar:\n\n%s\n\n"
                                 "Feche e abra o programa. Se repetir, mande o arquivo erro.log." % e, parent=w)
            return
        w.destroy()
        app.settings_win = None
        app.show("Configurações", "Salvo! As mudanças já estão valendo.", "joy", 4000, True)

    def restaurar():
        if messagebox.askyesno("Restaurar padrões", "Voltar TODAS as configurações ao padrão do programa?\n"
                               "Isso apaga as suas mudanças (e a senha).", parent=w):
            w.destroy()
            app.settings_win = None
            app.apply_config(copy.deepcopy(app.defaults))

    def fechar():
        w.destroy()
        app.settings_win = None

    w.protocol("WM_DELETE_WINDOW", fechar)
    _t.Pilula(bar, text="Salvar", command=salvar, bg=AZUL, fg="#FFFFFF", font=(FONT, 10, "bold"), padx=26, pady=7, raio=14, fundo=BRANCO).pack(side="right")
    _t.Pilula(bar, text="Cancelar", command=fechar, bg=SUAVE, fg=TINTA, font=(FONT, 10, "bold"), padx=18, pady=7, raio=14, fundo=BRANCO).pack(side="right", padx=8)
    _t.Pilula(bar, text="Restaurar padrões", command=restaurar, bg=SUAVE, fg="#5B6878", font=(FONT, 10), padx=14, pady=7, raio=14, fundo=BRANCO).pack(side="left")
