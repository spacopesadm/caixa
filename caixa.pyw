# -*- coding: utf-8 -*-
"""
Painel do Caixa (Windows)
-------------------------
Fica oculto, inicia com o Windows e mostra avisos por cima de qualquer programa.
- Avisos aleatórios em 5 formatos diferentes (para não virar rotina).
- Pendências (caixa de hora em hora, conferências) voltam cada vez mais chamativas
  até serem marcadas como concluídas.
- Ícone perto do relógio do Windows para abrir o checklist, pausar avisos ou sair.

Para mudar textos e horários, edite o arquivo config.json (criado na primeira execução).
"""
import ctypes
import datetime as dt
import json
import math
import os
import queue
import re
import shutil
import uuid
import random
import socket
import subprocess
import sys
import threading
import time
import traceback
import tkinter as tk

try:
    import winsound
except ImportError:  # fora do Windows
    winsound = None

try:
    import relatorio
except Exception:
    relatorio = None

try:
    import envio
except Exception:
    envio = None
try:
    import nuvem
except Exception:
    nuvem = None
try:
    import agenda
except Exception:
    agenda = None
import tema
Btn = tema.botao_generico
try:
    import redelocal as rede_local
except Exception:
    rede_local = None

NUVEM_URL_PADRAO = "https://caixa-spaco-pes-default-rtdb.firebaseio.com"
LIDER_URL_PADRAO = "https://spacopesadm.github.io/caixa/"
PORTA = int(os.environ.get("CAIXA_PORTA", "47653"))
FROZEN = bool(getattr(sys, "frozen", False))      # True quando roda como PainelDoCaixa.exe
if FROZEN:
    BASE = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "PainelDoCaixa")   # dados ficam aqui
    try:
        os.makedirs(BASE, exist_ok=True)
    except OSError:
        BASE = os.path.dirname(sys.executable)
else:
    BASE = os.path.dirname(os.path.abspath(__file__))
if os.environ.get("CAIXA_DADOS"):        # só para testes
    BASE = os.environ["CAIXA_DADOS"]
    os.makedirs(BASE, exist_ok=True)
CONFIG_FILE = os.path.join(BASE, "config.json")
STATE_FILE = os.path.join(BASE, "estado.json")
LOG_FILE = os.path.join(BASE, "erro.log")
PLACAR_FILE = os.path.join(BASE, "placar.json")
ENVIOS_FILE = os.path.join(BASE, "envios_pendentes.json")
AGENDA_FILE = os.path.join(BASE, "agenda.json")
RUAS_FILE = os.path.join(BASE, "ruas.json")
IMPRESSOS_FILE = os.path.join(BASE, "impressos.json")
ARVORE_FILE = os.path.join(BASE, "rede_arvore.json")
PRAZO_MIN, LEVE_MIN = 5, 15          # até 5 min: no prazo; até 15 min: atraso leve
NIVEIS = [(0, "Aprendiz"), (100, "Dedicado"), (300, "Craque do Caixa"), (700, "Mestre do Caixa"), (1500, "Lenda da Loja")]

# ---------------------------------------------------------------- configuração
def _dia_padrao(aberto=True):
    return {"aberto": aberto, "ao_chegar": ["09:00", "10:30"], "tarde": ["13:00", "19:00"],
            "horas": [13, 14, 15, 16, 17, 18]}


DEFAULT_DIAS = {str(i): _dia_padrao(i != 6) for i in range(7)}   # 0 = segunda ... 6 = domingo (fechado)

DEFAULT_CONFIG = {
    "tema_nome": "Azul claro",
    "tema_cor1": "#EAF0FA",
    "tema_cor2": "#C9D9F2",
    "tema_degrade": "vertical",
    "aviso_aleatorio_min_minutos": 5,
    "aviso_aleatorio_max_minutos": 10,
    "pausa_atendimento_minutos": 4,
    "repetir_conferencia_minutos": 120,
    "adiar_minutos": 5,
    "escalonar_apos_minutos": [4, 8],
    "repetir_urgente_minutos": 3,
    "intervalo_entre_conferencias_minutos": 10,
    "som": True,
    # quais avisos receber: tudo ligado por padrão (como sempre foi). "pc" = tela deste computador, "cel" = celular do líder
    "avisos_pc": True,
    "avisos_celular": True,
    "av_pc_tarefas": True,
    "av_pc_agenda": True,
    "av_pc_horarios": True,
    "av_pc_frases": True,
    "av_cel_tarefas": True,
    "av_cel_agenda": True,
    "av_cel_horarios": True,
    "nome_loja": "",
    "nome_caixa": "",
    "pasta_relatorios": "",
    "gerar_relatorio_no_fim": True,
    "chance_aviso_alegre": 25,
    "mostrar_pontos": True,
    "pontos_no_prazo": 2,
    "pontos_atraso_leve": 1,
    "pontos_atrasado": 0,
    "bonus_combo_max": 0,
    "limite_pontos_conferencia_dia": 4,
    "versao_pontos": 2,
    "nuvem_url": NUVEM_URL_PADRAO,
    "nuvem_codigo": "",
    "lider_url": LIDER_URL_PADRAO,
    "ntfy_ativo": True,
    "pin_lider": "885682",
    "pin_padrao_v1": False,
    "maquina_id": "",
    "maquina_nome": "",
    "vendedores_entrega": [],
    "bairros_extra": [],
    "janelas_entrega": ["09:00-11:00", "12:00-13:00", "15:00-16:00", "18:00-19:00"],
    "dias_entrega": [0, 1, 2, 3, 4],
    "entrega_antes": 15,
    "qualquer_repetir_minutos": 120,
    "impressora": "",
    "impressora_colunas": 48,
    "imprimir_auto": False,
    "modo_cliente": False,
    "local_ativo": True,
    "local_pin": "",
    "local_codigo": "",
    "cfg_rev": 0,
    "bonus_dia_completo": 5,
    "meta_semana_pontos": 150,
    "premio_semana": "Prêmio da semana: combine com o patrão!",
    "senha_config": "",
    "lembretes_fixos": [
        ["10:15", "Carregar a maquininha", "Confira a bateria da maquininha e, se precisar, coloque para carregar"],
        ["14:30", "Carregar a maquininha", "Maquininha com bateria? Aproveite um tempo livre e coloque para carregar"],
        ["18:30", "Maquininha para carregar", "Antes de fechar: deixe a maquininha carregando para amanhã"],
        ["17:30", "Tirar o lixo", "O lixeiro passa às 19h (sábado às vezes às 18h): leve o lixo para fora", [1, 3, 5]],
    ],
    "mensagens_alegres": [
        "Boa! Mais uma conferência em dia.",
        "Isso aí, continue assim!",
        "Feito! Obrigado pela atenção.",
        "Caixa em ordem. Parabéns!",
        "Mandou bem!",
        "Show! O patrão vai gostar.",
        "Muito bem, {nome}!",
        "Tarefa cumprida. Que capricho!",
        "Mais uma no bolso!",
        "É assim que se faz!",
        "Atenção de campeão!",
        "Perfeito! Pode seguir tranquilo.",
        "Orgulho de você!",
        "Mais um passo para a meta da semana!",
        "Que beleza de trabalho!",
        "Arrasou! Próxima!",
        "Isso é profissionalismo!",
        "Tudo certo por aqui. Valeu!",
    ],
    "mensagens_dia_completo": [
        "Parabéns! Você cumpriu todas as tarefas de hoje.",
        "Dia completo! Caixa em ordem e tudo conferido.",
        "Missão cumprida! Bom descanso e até amanhã.",
        "Que dia! Nada ficou para trás. Parabéns, {nome}!",
        "Tudo feito, tudo certo. A loja agradece!",
        "Você foi incrível hoje. Descanse, você merece!",
    ],
    "avisos_alegres": [
        "Seu sorriso muda o dia de quem chega na loja!",
        "Respire fundo, ombros para trás e sorria. Você está indo muito bem!",
        "Cliente bem atendido volta sempre. Você é o cartão de visitas da loja!",
        "Um minutinho para se alongar? Gire os ombros e estique o pescoço.",
        "Beba um golinho de água. Cuidar de você também faz parte do trabalho!",
        "Cada tarefa feita é uma preocupação a menos. Continue assim!",
        "Bom trabalho, {nome}! A loja agradece.",
        "Hoje está rendendo, hein? Orgulho de você!",
        "Pense em algo bom que aconteceu hoje e sorria por dentro.",
        "Quem atende com atenção vende com confiança!",
        "A equipe conta com você, e você pode contar com a equipe.",
        "Um cliente feliz é a melhor propaganda da loja. Capriche no sorriso!",
        "Pequenos cuidados, grandes resultados. Você está caprichando!",
        "Que tal um elogio sincero ao próximo cliente? Muda o clima da loja.",
        "Você faz diferença aqui. Obrigado pelo seu esforço!",
        "Ritmo bom! Mantenha o foco e a boa energia.",
        "Se o dia está corrido, respire: uma coisa de cada vez.",
        "Caixa em ordem, cabeça tranquila. Boa, {nome}!",
        "Seu cuidado com o dinheiro da loja é muito valorizado.",
        "Atenção hoje evita dor de cabeça amanhã. Você sabe disso!",
        "Mais um passo para a meta da semana. Vamos!",
        "Cada ponto conta. Você está construindo uma ótima semana!",
        "Pausa rápida: solte a mandíbula e os ombros. Pronto, melhor assim!",
        "Gentileza não custa nada e vale muito. Bom atendimento!",
        "Hoje é um ótimo dia para bater seu recorde de pontos!",
    ],
    "dias_semana": DEFAULT_DIAS,
    "excecoes": [],
    "funcionarios": [],
    "penalidade_ativa": True,
    "penalidade_pontos": 1,
    "penalidade_a_cada_minutos": 10,
    "penalidade_apos_minutos": 15,
    "penalidade_max_por_tarefa": 3,
    "penalidade_nao_feito": 2,
    "conferencia_espera_minutos": 30,
    "email_ativo": False,
    "email_servidor": "smtp.gmail.com",
    "email_porta": 465,
    "email_seguranca": "ssl",
    "email_usuario": "",
    "email_senha": "",
    "email_de": "",
    "email_para": "",
    "email_assunto": "Relatório do Caixa - {data}",
    "ao_chegar_horario": ["09:00", "10:30"],
    "tarde_horario": ["13:00", "19:00"],
    "horas_caixa": [13, 14, 15, 16, 17, 18],
    "ao_chegar": [
        ["pc", "Ligar o computador"],
        ["som", "Ligar o som e a TV"],
        ["caixa", "Conferir o caixa"],
        ["zap", "Olhar o WhatsApp"],
        ["prest", "Conferir as prestações"],
    ],
    "conferencias": [
        ["pix", "Conferir Pix de clientes", "Se for em outro banco, pergunte ao patrão ou ao gerente"],
        ["vendas", "Conferir vendas em aberto", "Vendas e condicional"],
        ["entregas", "Conferir entregas", ""],
        ["prom", "Conferir promissórias", ""],
    ],
    "durante_atendimento": [
        "Sorria para o cliente",
        "Confira os pares antes de entregar: pares trocados ou com defeito?",
        "Confirme com o cliente se é aquela mercadoria mesmo",
        "Antes de cobrar, confirme se a compra é mesmo desse cliente",
        "Atenção ao receber",
        "Atenção ao cobrar",
        "Confira o troco: do cliente e das compras da loja",
        "Confira as notas",
        "A caixa está suja? Limpe antes de entregar ao cliente",
    ],
    "quando_livre": [
        "Tem mercadoria para tirar etiquetas?",
        "Limpe o balcão e o caixa",
        "Caixa organizado? Sem promissórias ou papéis espalhados",
        "Cobrança em dia? Veja quem está atrasado",
        "Tem WhatsApp sem resposta?",
        "Sem cliente agora? Confira as entregas pendentes",
    ],
}

# cores
PINK, ORANGE, RED, BLUE = "#E0246F", "#E8730C", "#C8102E", "#1F46D1"
ROXO = "#6D28D9"          # entregas, condicionais e trocas: cor própria para chamar atenção
INK, PAPER, GREY, GREEN = "#14202E", "#FFFFFF", "#5B6878", "#13805A"
BG = "#E9EDF2"
FONT = "Segoe UI"


def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def load_json(path, default):
    """Lê o arquivo; se ele estiver estragado (queda de energia, disco cheio), usa a cópia de segurança (.bak)."""
    for caminho in (path, path + ".bak"):
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                dados = json.load(f)
            if caminho != path:
                log("arquivo estragado, usei a cópia de segurança: " + path)
            return dados
        except FileNotFoundError:
            if caminho == path and not os.path.exists(path + ".bak"):
                return default
        except Exception:
            pass
    return default


def save_json(path, data):
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        try:
            if os.path.exists(path) and os.path.getsize(path) > 2:
                shutil.copyfile(path, path + ".bak")        # a versão anterior vira cópia de segurança
        except Exception:
            pass
        os.replace(tmp, path)
    except Exception:
        log("falha ao salvar " + path + "\n" + traceback.format_exc())


_BAIRROS = None


def bairros():
    """Tabela de bairros/zonas (lider/bairros.json), por nome em minúsculas."""
    global _BAIRROS
    if _BAIRROS is None:
        _BAIRROS = {}
        try:
            pasta = rede_local.pasta_pagina() if rede_local else os.path.join(os.path.dirname(os.path.abspath(__file__)), "lider")
            for b in load_json(os.path.join(pasta, "bairros.json"), {}).get("bairros", []):
                for nome in [b["bairro"]] + list(b.get("alias") or []):
                    _BAIRROS[agenda.chave_bairro(nome)] = b
        except Exception:
            pass
    return _BAIRROS


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    raw = load_json(CONFIG_FILE, {})
    if not isinstance(raw, dict):
        raw = {}
    cfg.update(raw)
    if not cfg.get("nuvem_url"):
        cfg["nuvem_url"] = NUVEM_URL_PADRAO
    if not cfg.get("lider_url"):
        cfg["lider_url"] = LIDER_URL_PADRAO
    if not cfg.get("maquina_id"):
        cfg["maquina_id"] = uuid.uuid4().hex[:10]
        cfg["maquina_nome"] = os.environ.get("COMPUTERNAME", "") or socket.gethostname()
        if raw:
            save_json(CONFIG_FILE, cfg)
    if not cfg.get("local_pin") or not cfg.get("local_codigo"):
        import secrets as _sec
        cfg["local_pin"] = cfg.get("local_pin") or "%06d" % _sec.randbelow(1000000)
        cfg["local_codigo"] = cfg.get("local_codigo") or "".join(_sec.choice("23456789ABCDEFGHJKLMNPQRSTUVWXYZ") for _ in range(24))
        if raw:
            save_json(CONFIG_FILE, cfg)
    if not raw.get("pin_padrao_v1"):
        cfg["pin_padrao_v1"] = True
        if not str(cfg.get("pin_lider") or "").strip():
            cfg["pin_lider"] = "885682"
        if raw:
            save_json(CONFIG_FILE, cfg)
    if migrar_config(cfg) and raw:
        save_json(CONFIG_FILE, cfg)
    if not raw.get("mig_lixo_v1"):           # lembrete do lixo (terça, quinta e sábado): entra uma vez só; se apagarem, não volta
        cfg["mig_lixo_v1"] = True
        if raw and not any("lixo" in str(r[1]).lower() for r in cfg.get("lembretes_fixos", []) if len(r) > 1):
            usados = {str(r[0]).strip() for r in cfg.get("lembretes_fixos", [])}
            hora = next((h for h in ("17:30", "17:31", "17:29", "17:32") if h not in usados), "17:33")
            cfg.setdefault("lembretes_fixos", []).append([hora, "Tirar o lixo", "O lixeiro passa às 19h (sábado às vezes às 18h): leve o lixo para fora", [1, 3, 5]])
        if raw:
            save_json(CONFIG_FILE, cfg)
    if raw.get("versao_pontos", 1) < 2:      # sistema de pontos antigo (valores altos e combo): troca pelo novo
        for k in ("pontos_no_prazo", "pontos_atraso_leve", "pontos_atrasado", "bonus_combo_max", "bonus_dia_completo",
                  "meta_semana_pontos", "penalidade_pontos", "penalidade_max_por_tarefa", "penalidade_nao_feito",
                  "limite_pontos_conferencia_dia", "versao_pontos"):
            cfg[k] = DEFAULT_CONFIG[k]
        if raw:
            save_json(CONFIG_FILE, cfg)
    if "dias_semana" not in raw:     # config de versão antiga: usa os horários antigos em todos os dias
        cfg["dias_semana"] = {str(i): {"aberto": i != 6, "ao_chegar": list(cfg["ao_chegar_horario"]),
                                       "tarde": list(cfg["tarde_horario"]), "horas": list(cfg["horas_caixa"])}
                              for i in range(7)}
    if not os.path.exists(CONFIG_FILE):
        save_json(CONFIG_FILE, cfg)
    return cfg


def migrar_config(cfg):
    """Ajusta configurações salvas por versões antigas, sem o usuário precisar fazer nada. Pode rodar várias vezes."""
    mudou = False
    # "Limpar caixa" + "Tirar poeira do caixa" viram uma tarefa só
    lista = cfg.get("ao_chegar") or []
    ip = [i for i, r in enumerate(lista) if "poeira" in str(r[1]).lower()]
    il = [i for i, r in enumerate(lista) if re.search(r"limpar\s+(o\s+|a\s+)?(caixa|balc)", str(r[1]).lower())]
    if ip and il and ip[0] != il[0]:
        lista[il[0]] = [lista[il[0]][0], "Limpar o caixa e tirar a poeira"]
        del lista[ip[0]]
        cfg["ao_chegar"] = lista
        mudou = True
    return mudou


def today():
    return dt.date.today().isoformat()


def chave_log(e):
    """Identificador estável de uma tarefa feita (igual em todos os computadores e na página do líder)."""
    c = lambda t: re.sub(r"[^A-Za-z0-9_-]", "-", str(t))
    return "%s_%s_%d" % (c(e["k"]), c(e["id"]), int(e["done"]))


def fresh_state():
    return {"date": today(), "am": {}, "cx": {}, "last": {}, "shown": 0, "ok": 0,
            "log": [], "pausas": 0, "celebrado": False, "lem": {}, "pontos": 0, "combo": 0,
            "marco50": False, "bonus_dia": False, "val_vistas": {}, "rejeitadas": [], "bonus": {}, "removidas": [],
            "pts_func": {}, "penal": [], "func_manual": None, "relatorio_gerado": False, "sched": {}}


def load_state():
    st = load_json(STATE_FILE, None)
    if not isinstance(st, dict) or st.get("date") != today():
        st = fresh_state()
    for k, v in fresh_state().items():
        st.setdefault(k, v)
    return st


def hm_to_min(s):
    h, m = s.split(":")
    return int(h) * 60 + int(m)


def hm(ts):
    return dt.datetime.fromtimestamp(ts).strftime("%H:%M")


def ago_txt(seconds):
    n = max(0, int(seconds // 60))
    if n < 60:
        return "%d min" % n
    return "%d h %02d min" % (n // 60, n % 60)


DIAS_ABREV = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]


def dias_de_texto(txt):
    """'ter, qui, sáb' -> [1, 3, 5]. Vazio ou 'todos' -> [] (todos os dias)."""
    import unicodedata
    base = "".join(c for c in unicodedata.normalize("NFD", str(txt or "").lower()) if unicodedata.category(c) != "Mn")
    out = []
    for w in re.findall(r"[a-z]+", base):
        for i, ab in enumerate(["seg", "ter", "qua", "qui", "sex", "sab", "dom"]):
            if w.startswith(ab) and i not in out:
                out.append(i)
    return sorted(out)


def dias_para_texto(dias):
    return ", ".join(DIAS_ABREV[i] for i in sorted(dias or []) if 0 <= int(i) <= 6)


def lembrete_vale(row, data=None):
    """Lembrete com 4ª coluna de dias (ex.: [1, 3, 5]) só vale nesses dias da semana (0 = segunda)."""
    try:
        dias = row[3] if len(row) > 3 else None
    except Exception:
        return True
    if not dias:
        return True
    data = data or dt.date.today()
    return data.weekday() in [int(x) for x in dias]


def lembretes_cfg(cfg, data=None):
    """Lembretes fixos de HOJE: (id, minuto, nome com hora, texto do aviso, nome curto)."""
    out = []
    for row in cfg.get("lembretes_fixos", []):
        try:
            if not lembrete_vale(row, data):
                continue
            hora, nome, texto = (list(row) + ["", ""])[:3]
            hora = hora.strip()
            out.append(("lem" + hora.replace(":", ""), hm_to_min(hora), "%s (%s)" % (nome, hora), texto or nome, nome))
        except Exception:
            log("lembrete inválido: %r" % (row,))
    return out


def nivel_de(total):
    """Devolve (nível atual, próximo nível ou None, pontos que faltam)."""
    atual, prox, falta = NIVEIS[0][1], None, 0
    for i, (lim, nome) in enumerate(NIVEIS):
        if total >= lim:
            atual = nome
            if i + 1 < len(NIVEIS):
                prox, falta = NIVEIS[i + 1][1], NIVEIS[i + 1][0] - total
            else:
                prox, falta = None, 0
    return atual, prox, falta


# ---------------------------------------------------------------- janelas
def noactivate(win):
    """Faz a janela não roubar o foco do programa de vendas."""
    if sys.platform != "win32":
        return
    try:
        win.update_idletasks()
        user32 = ctypes.windll.user32
        hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
        GWL_EXSTYLE, WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW = -20, 0x08000000, 0x00000080
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
    except Exception:
        log("noactivate: " + traceback.format_exc())


def work_area(root):
    if sys.platform == "win32":
        try:
            import ctypes.wintypes as wt
            rect = wt.RECT()
            ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0)
            return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


class Pop:
    """Um aviso na tela (pode ter várias janelas, como a borda piscando)."""

    def __init__(self, app, win, w, h, corner, extra=None):
        self.app, self.win, self.w, self.h, self.corner = app, win, w, h, corner
        self.extra = extra or []
        self.after_id = None
        self.closed = False
        self.on_close = None

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.after_id:
            try:
                self.app.root.after_cancel(self.after_id)
            except Exception:
                pass
        for w in [self.win] + self.extra:
            try:
                w.destroy()
            except Exception:
                pass
        if self in self.app.pops:
            self.app.pops.remove(self)
        self.app.relayout()
        if self.on_close:
            self.on_close()


# ---------------------------------------------------------------- app
class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("Painel do Caixa")
        try:
            tema.estilo_ttk(self.root)
        except Exception:
            pass
        try:
            self._icone = tk.PhotoImage(file=recurso("icone.png"))
            self.root.iconphoto(True, self._icone)      # todas as janelas usam a logo da loja
        except Exception:
            pass
        self.cfg = load_config()
        prev = load_json(STATE_FILE, None)      # dia anterior que ficou sem relatório (computador desligado)
        self.catchup = None
        if (isinstance(prev, dict) and prev.get("date") not in (None, today()) and not prev.get("relatorio_gerado")
                and (prev.get("log") or prev.get("shown"))):
            self.catchup = prev
        self.state = load_state()
        if not self.state.get("pts_func") and self.state.get("pontos"):
            self.state["pts_func"] = {"_": self.state["pontos"]}
        self.day_open = True
        self.envio_busy = False
        self.envio_lock = threading.Lock()
        self.apply_day()
        self.pops = []
        self.pend = {}          # pendências abertas
        self.fired = set()
        self.conf_gate_until = 0
        self.recent = []
        self.queue_hold = []
        self.last_shown = 0
        self.last_fmt = None
        self.last_min = -1
        self.hold_until = 0
        self.cmd_q = queue.Queue()
        self.nuvem = None
        self.ov = None            # marcação feita pelo celular: horário e funcionário reais
        self.enviado = set()
        self.maquinas = {}
        self.fim_alvo = None
        self.snap_agendado = False
        try:
            if nuvem is not None:
                self.nuvem = nuvem.Nuvem(lambda: self.cfg, self.cmd_q, log)
        except Exception:
            log("nuvem: " + traceback.format_exc())
        self.agenda = []
        self.ag_est = {}          # estado dos avisos da agenda neste computador: id -> {next, pre, n, pop}
        self.ag_win = None
        self.impressos = set(load_json(IMPRESSOS_FILE, []))
        try:
            if agenda is not None:
                self.agenda = agenda.limpar(agenda.mesclar([], load_json(AGENDA_FILE, [])))
        except Exception:
            log("agenda: " + traceback.format_exc())
        self.local = None
        self.bridge = False
        self.redescobrindo = False
        try:
            if rede_local is not None and self.cfg.get("local_ativo", True) and not self.cfg.get("modo_cliente"):
                self.local = rede_local.Local(lambda: self.cfg, self.cmd_q, log, arquivo=ARVORE_FILE)
                if self.local.erro:
                    log("rede local: " + self.local.erro)
                elif nuvem is not None:
                    # computador principal: também sincroniza com a própria rede da loja (os outros computadores e os celulares falam com ele)
                    lan = nuvem.Nuvem(lambda: dict(self.cfg, nuvem_url=self.local.url_local(), nuvem_codigo=self.local.codigo(), ntfy_ativo=False),
                                      self.cmd_q, log, intervalo=3)
                    self.nuvem = nuvem.Multi([self.nuvem, lan])
                    self.bridge = True
                    threading.Timer(2.0, self.empurrar_config_forte).start()      # os computadores que se conectarem recebem estas configurações
        except Exception:
            log("rede local: " + traceback.format_exc())
        self.win = None
        self.w = {}
        self.tray = None
        self.settings_win = None
        self.last_award = None
        self.defaults = json.loads(json.dumps(DEFAULT_CONFIG))
        self.placar = load_json(PLACAR_FILE, {})
        if not isinstance(self.placar, dict):
            self.placar = {}
        self.placar.setdefault("dias", {})
        self.placar.setdefault("premios", {})
        self.next_random = self.sched_random()
        self.start_tray()
        self.root.after(1000, self.tick)
        self.root.after(20000, self.checar_versao)
        self.root.after(8000, self.startup_tasks)
        self.root.after(1500, self.primeira_execucao)
        self.root.after(3000, self.push_snapshot)

    # ---- tempo / fases
    def ranges(self):
        a = [hm_to_min(x) for x in self.cfg["ao_chegar_horario"]]
        p = [hm_to_min(x) for x in self.cfg["tarde_horario"]]
        return a, p

    def phase(self, m):
        if not self.day_open:
            return "closed"
        a, p = self.ranges()
        if m < a[0]:
            return "pre"
        if m < a[1]:
            return "am"
        if m < p[0]:
            return "lunch"
        if m < p[1]:
            return "pm"
        return "end"

    def in_work(self, m):
        return self.phase(m) in ("am", "pm")

    def holding(self):
        return time.time() < self.hold_until

    def save(self):
        save_json(STATE_FILE, self.state)
        self.sync_soon()

    # ---- nuvem: líder vê as tarefas ao vivo e valida
    def sync_soon(self):
        if self.snap_agendado or not self.sync_ativo():
            return
        self.snap_agendado = True
        try:
            self.root.after(2500, self.push_snapshot)
        except Exception:
            self.snap_agendado = False

    def sync_ativo(self):
        return bool(self.local is not None or (self.nuvem is not None and self.nuvem.ativo()))

    def push_snapshot(self):
        self.snap_agendado = False
        if not self.sync_ativo():
            return
        try:
            snap = self.build_snapshot()
            if self.nuvem is not None and self.nuvem.ativo():
                self.nuvem.enviar(self.state["date"], snap)
                self.empurrar_estado()
        except Exception:
            log("snapshot: " + traceback.format_exc())

    # ---- vários computadores na mesma loja: cada um grava só o que é novo e lê o que os outros fizeram
    def empurrar_estado(self):
        st, dia = self.state, self.state["date"]
        base, itens, sent = "estado/%s" % dia, [], self.enviado

        def novo(chave, caminho, valor):
            if chave not in sent:
                sent.add(chave)
                itens.append((caminho, valor))
        for e in st["log"]:
            k = chave_log(e)
            novo(("log", dia, k), "%s/log/%s" % (base, k), e)
        for k in st.get("removidas", []):
            novo(("rm", dia, k), "%s/removidas/%s" % (base, k), True)
        for p in st.get("penal", []):
            if not p.get("id"):
                p["id"] = "p" + uuid.uuid4().hex[:10]
            novo(("pn", dia, p["id"]), "%s/penal/%s" % (base, p["id"]), p)
        for f, n in st.get("bonus", {}).items():
            novo(("bn", dia, f, n), "%s/bonus/%s" % (base, nuvem.chave(f)), n)
        for f in ("bonus_dia", "celebrado", "relatorio_gerado", "marco50"):
            if st.get(f):
                novo(("fl", dia, f), "%s/flags/%s" % (base, f), True)
        for r in st.get("rejeitadas", []):
            if r.get("key"):
                novo(("rj", dia, r["key"]), "%s/rejeitadas/%s" % (base, r["key"]), r)
        for k, t in st.get("val_vistas", {}).items():
            novo(("vv", dia, k), "%s/val/%s" % (base, k), t if t is not None else 0)
        self.nuvem.escrever(itens)

    def reflag(self):
        """Refaz os marcadores 'feito' (am/cx/lem/last) a partir do registro."""
        st = self.state
        bucket = {"am": "am", "cx": "cx", "lem": "lem", "conf": "last"}
        mx = {}
        for e in st["log"]:
            b = bucket.get(e["k"])
            if b:
                mx[(b, str(e["id"]))] = max(mx.get((b, str(e["id"])), 0), e["done"])
        for (b, i), t in mx.items():
            if (st[b].get(i) or 0) < t:
                st[b][i] = t
        inv = {v: k for k, v in bucket.items()}
        for b in ("am", "cx", "lem", "last"):
            for i, v in list(st[b].items()):
                if v and (b, str(i)) not in mx:
                    pref = "%s_%s_" % (inv[b], re.sub(r"[^A-Za-z0-9_-]", "-", str(i)))
                    if any(rk.startswith(pref) for rk in st.get("removidas", [])):
                        st[b][i] = 0

    def merge_remoto(self, dia, rem, maquinas):
        novo = dict(getattr(self, "maquinas", None) or {})
        for m, v in (maquinas or {}).items():          # juntando o que vem da rede da loja e da internet: vale a presença mais recente
            if isinstance(v, dict) and (m not in novo or float(v.get("ts", 0)) > float((novo[m] or {}).get("ts", 0))):
                novo[m] = v
        self.maquinas = novo
        if dia != self.state["date"] or not isinstance(rem, dict):
            return
        st, sent, mudou = self.state, self.enviado, False
        rm = st.setdefault("removidas", [])
        for k in (rem.get("removidas") or {}):
            if k not in rm:
                rm.append(k)
                mudou = True
            if not self.bridge:
                sent.add(("rm", dia, k))
        rms = set(rm)
        antes = len(st["log"])
        st["log"] = [e for e in st["log"] if chave_log(e) not in rms]
        mudou = mudou or len(st["log"]) != antes
        tem = {chave_log(e) for e in st["log"]}
        for k, e in (rem.get("log") or {}).items():
            if k in rms or k in tem or not isinstance(e, dict) or "k" not in e or "done" not in e:
                continue
            st["log"].append(e)
            if not self.bridge:
                sent.add(("log", dia, k))
            mudou = True
        st["log"].sort(key=lambda x: x["done"])
        ids = {p.get("id") for p in st.get("penal", [])}
        for i, p in (rem.get("penal") or {}).items():
            if isinstance(p, dict) and i not in ids:
                p.setdefault("id", i)
                st.setdefault("penal", []).append(p)
                if not self.bridge:
                    sent.add(("pn", dia, i))
                mudou = True
        for f, n in (rem.get("bonus") or {}).items():
            try:
                if int(n) > int(st["bonus"].get(f, 0)):
                    st["bonus"][f] = int(n)
                    mudou = True
            except Exception:
                pass
        gerado_antes = bool(st.get("relatorio_gerado"))
        for f in (rem.get("flags") or {}):
            if f in ("bonus_dia", "celebrado", "relatorio_gerado", "marco50") and not st.get(f):
                st[f] = True
                mudou = True
        rj = st.setdefault("rejeitadas", [])
        for k, r in (rem.get("rejeitadas") or {}).items():
            if isinstance(r, dict) and not any(x.get("key") == k for x in rj):
                r.setdefault("key", k)
                rj.append(r)
                mudou = True
        for k, t in (rem.get("val") or {}).items():
            if k not in st["val_vistas"]:
                st["val_vistas"][k] = t
                mudou = True
        if not mudou:
            return
        self.reflag()
        self.recalc_points()
        self.update_placar()
        if st.get("relatorio_gerado") and not gerado_antes:      # outro computador já fechou o dia
            for pid, p in list(self.pend.items()):
                self.close_pending_pop(p)
                self.pend.pop(pid, None)
        save_json(STATE_FILE, st)
        self.refresh()
        self.sync_soon()

    # ---- ligar este computador a uma loja (primeiro computador cria; os outros entram com o código)
    def conectar_loja(self, codigo, criar):
        self.cfg["nuvem_codigo"] = nuvem.normalizar_codigo(codigo)
        self.cfg["cfg_rev"] = int(time.time() * 1000) if criar else 0     # quem entra recebe as configurações da loja
        save_json(CONFIG_FILE, self.cfg)
        self.enviado.clear()
        if criar:
            self.empurrar_config()
        self.push_snapshot()

    # ---- este computador como "cliente": usa a rede da loja do computador principal (pelo PIN)
    def conectar_servidor(self, host, codigo):
        self.cfg["nuvem_url"] = "http://%s" % host
        self.cfg["nuvem_codigo"] = codigo
        self.cfg["modo_cliente"] = True
        self.cfg["local_ativo"] = False
        self.cfg["cfg_rev"] = 0                      # recebe as configurações do computador principal
        save_json(CONFIG_FILE, self.cfg)
        if self.local is not None:
            try:
                self.local.sair()
            except Exception:
                pass
            self.local = None
        if self.bridge and isinstance(self.nuvem, nuvem.Multi):      # volta a uma só sincronização (a primeira é a "internet", agora apontando para o principal)
            for extra in self.nuvem.itens[1:]:
                extra.sair()
            self.nuvem = self.nuvem.itens[0]
        self.bridge = False
        if self.nuvem is not None:
            self.nuvem.ultimo.clear()
        self.enviado.clear()
        self.push_snapshot()

    def desconectar_servidor(self):
        """Volta a ser um computador independente (com a internet/Firebase do jeito de antes, se houver código)."""
        self.cfg["modo_cliente"] = False
        self.cfg["nuvem_url"] = NUVEM_URL_PADRAO
        self.cfg["nuvem_codigo"] = ""
        self.cfg["local_ativo"] = True
        save_json(CONFIG_FILE, self.cfg)

    def redescobrir_servidor(self):
        """O computador principal mudou de endereço na rede? Procura de novo pelo código da loja."""
        if self.redescobrindo or rede_local is None:
            return
        self.redescobrindo = True
        cod = self.cfg.get("nuvem_codigo", "")

        def run():
            try:
                achou = rede_local.descobrir(cod)
                if achou:
                    self.cmd_q.put(("servidor_achado", achou[0]))
            finally:
                self.redescobrindo = False
        threading.Thread(target=run, daemon=True).start()

    def open_conectar_servidor(self):
        """Janela: conectar este computador ao computador principal da loja pelo PIN."""
        if rede_local is None:
            return
        w = tk.Toplevel(self.root)
        w.title("Conectar ao computador principal")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.geometry("+%d+%d" % (max(40, self.root.winfo_screenwidth() // 2 - 240), 90))
        tk.Label(w, text="Conectar ao computador principal", font=(FONT, 15, "bold"), bg=BG, fg=INK).pack(padx=26, pady=(18, 4), anchor="w")
        tk.Label(w, text="No computador principal, abra Configurações > Rede da loja e veja o PIN de 6 números.\n"
                         "Os dois computadores precisam estar na mesma rede (Wi-Fi ou cabo).", font=(FONT, 10), bg=BG, fg=GREY, justify="left").pack(padx=26, anchor="w")
        pin = tk.StringVar()
        manual = tk.StringVar()
        tk.Label(w, text="PIN:", font=(FONT, 11), bg=BG, fg=INK).pack(padx=26, pady=(14, 0), anchor="w")
        e1 = tk.Entry(w, textvariable=pin, font=(FONT, 20, "bold"), width=8, justify="center")
        e1.pack(padx=26, anchor="w")
        tk.Label(w, text="Endereço do principal (só se não achar sozinho, ex.: 192.168.0.10:8765):", font=(FONT, 9), bg=BG, fg=GREY).pack(padx=26, pady=(10, 0), anchor="w")
        tk.Entry(w, textvariable=manual, font=(FONT, 10), width=30).pack(padx=26, anchor="w")
        msg = tk.Label(w, text="", font=(FONT, 10), bg=BG, fg=RED, justify="left", wraplength=420)
        msg.pack(padx=26, pady=(10, 0), anchor="w")
        res = {}

        def conectar():
            p = pin.get().strip()
            if len(p) != 6 or not p.isdigit():
                msg.config(text="Digite o PIN de 6 números.", fg=RED)
                return
            btn.config(state="disabled")
            msg.config(text="Procurando o computador principal na rede...", fg=GREY)
            m = manual.get().strip().replace("http://", "").rstrip("/")

            def run():
                try:
                    host = (m if ":" in m or not m else m + ":%d" % rede_local.PORTA_LOCAL)
                    if not host:
                        achados = rede_local.descobrir()
                        if not achados:
                            raise ValueError("Não achei o computador principal. Confira se ele está ligado, com o programa aberto, na mesma rede. "
                                             "Se o Windows perguntou sobre o Firewall, ele precisa ter permitido (Redes privadas).")
                        host = achados[0]
                    cod, loja = rede_local.parear(host, p)
                    res["ok"] = (host, cod)
                except ValueError as ex:
                    res["erro"] = str(ex)
                except Exception as ex:
                    res["erro"] = "Erro: %s" % ex
            t = threading.Thread(target=run, daemon=True)
            t.start()

            def espera():
                if t.is_alive():
                    w.after(300, espera)
                    return
                btn.config(state="normal")
                if res.get("ok"):
                    self.conectar_servidor(*res["ok"])
                    msg.config(text="Conectado! Este computador agora usa os dados do computador principal.", fg=GREEN)
                    btn.config(text="Fechar", command=w.destroy)
                else:
                    msg.config(text=res.get("erro", "Não deu certo."), fg=RED)
                res.clear()
            w.after(300, espera)
        btn = Btn(w, text="Conectar", command=conectar, font=(FONT, 12, "bold"), bg=INK, fg="white", bd=0, padx=18, pady=8)
        btn.pack(padx=26, pady=(12, 18), anchor="w")
        e1.focus_set()

    def arquivo_loja(self):
        for pasta in (os.path.dirname(sys.executable) if FROZEN else None, BASE, os.getcwd()):
            if pasta and os.path.isfile(os.path.join(pasta, "loja.txt")):
                try:
                    with open(os.path.join(pasta, "loja.txt"), encoding="utf-8-sig") as f:
                        return nuvem.normalizar_codigo(f.read().strip())
                except OSError:
                    pass
        return ""

    def primeira_execucao(self):
        if nuvem is None or self.cfg.get("nuvem_codigo") or self.cfg.get("wizard_adiado"):
            return
        cod = self.arquivo_loja()
        if cod:
            def ver():
                try:
                    ok = nuvem.verificar_loja(self.cfg["nuvem_url"], cod) is not None
                except Exception:
                    ok = False
                self.cmd_q.put(("loja_arquivo", cod, ok))
            threading.Thread(target=ver, daemon=True).start()
            return
        self.open_wizard()

    def open_wizard(self):
        if nuvem is None:
            return
        if getattr(self, "wiz", None) is not None:
            try:
                if self.wiz.winfo_exists():
                    self.wiz.lift()
                    return
            except tk.TclError:
                pass
        w = self.wiz = tk.Toplevel(self.root)
        w.title("Conectar este computador à loja")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.geometry("+%d+%d" % (max(40, self.root.winfo_screenwidth() // 2 - 260), 90))
        tk.Label(w, text="Conectar à loja", font=(FONT, 16, "bold"), bg=BG, fg=INK).pack(padx=28, pady=(20, 4), anchor="w")
        tk.Label(w, text="Assim o líder vê tudo no celular e os computadores da loja ficam sincronizados:\n"
                         "o que for marcado em um aparece nos outros.", font=(FONT, 10), bg=BG, fg=GREY, justify="left").pack(padx=28, anchor="w")
        msg = tk.StringVar(value="")

        def criar():
            cod = nuvem.novo_codigo()
            self.conectar_loja(cod, True)
            msg.set("Loja criada! Código: %s\nNos outros computadores escolha \"Entrar com o código\". Em Configurações > Loja e líder tem o QR code do celular." % nuvem.formatar_codigo(cod))
            Btn(w, text="Fechar", command=w.destroy, font=(FONT, 11, "bold"), bg=INK, fg="white", bd=0, padx=16, pady=8).pack(pady=(0, 18))
            b1.config(state="disabled")
            b2.config(state="disabled")
        b1 = Btn(w, text="Este é o primeiro computador: criar a loja", command=criar, font=(FONT, 12, "bold"), bg=INK, fg="white",
                       bd=0, padx=16, pady=10)
        b1.pack(padx=28, pady=(16, 6), fill="x")
        Btn(w, text="Este é outro computador: conectar ao principal pelo PIN", command=lambda: (w.destroy(), self.open_conectar_servidor()),
                  font=(FONT, 12, "bold"), bg=PINK, fg="white", bd=0, padx=16, pady=10).pack(padx=28, pady=(6, 6), fill="x")
        tk.Label(w, text="Já existe outro computador? Digite o código da loja (ou copie e cole):", font=(FONT, 10), bg=BG, fg=INK).pack(padx=28, pady=(12, 2), anchor="w")
        var = tk.StringVar()
        ent = tk.Entry(w, textvariable=var, font=(FONT, 12), width=44)
        ent.pack(padx=28, anchor="w")

        def entrar():
            cod = nuvem.normalizar_codigo(var.get())
            if len(cod) < 20:
                msg.set("Código muito curto. Copie o código inteiro do outro computador.")
                return
            msg.set("Procurando a loja...")
            res = []

            def run():
                try:
                    res.append(nuvem.verificar_loja(self.cfg["nuvem_url"], cod) is not None)
                except Exception as e:
                    res.append(nuvem.erro_amigavel(e))
            threading.Thread(target=run, daemon=True).start()

            def espera():
                if not res:
                    w.after(300, espera)
                elif res[0] is True:
                    self.conectar_loja(cod, False)
                    self.show("Conectado", "Este computador entrou na loja. As configurações vêm do outro computador em instantes.", "tag", 9000, True)
                    w.destroy()
                else:
                    msg.set("Loja não encontrada. Confira o código." if res[0] is False else res[0])
            espera()
        b2 = Btn(w, text="Entrar com o código", command=entrar, font=(FONT, 11, "bold"), bg=PINK, fg="white", bd=0, padx=14, pady=8)
        b2.pack(padx=28, pady=(8, 0), anchor="w")
        tk.Label(w, textvariable=msg, font=(FONT, 10), bg=BG, fg=INK, wraplength=440, justify="left").pack(padx=28, pady=(10, 4), anchor="w")

        def adiar():
            self.cfg["wizard_adiado"] = True
            save_json(CONFIG_FILE, self.cfg)
            w.destroy()
        Btn(w, text="Agora não (usar só neste computador)", command=adiar, font=(FONT, 9), bg=BG, fg=GREY, bd=0).pack(pady=(0, 14))

    # ---- configurações iguais em todos os computadores
    CFG_LOCAIS = {"nuvem_url", "nuvem_codigo", "lider_url", "maquina_id", "maquina_nome", "cfg_rev", "pasta_relatorios", "local_ativo", "local_pin", "local_codigo", "impressora", "impressora_colunas", "imprimir_auto", "modo_cliente", "tema_nome", "tema_cor1", "tema_cor2", "tema_degrade",
                  "avisos_pc", "av_pc_tarefas", "av_pc_agenda", "av_pc_horarios", "av_pc_frases"}

    def empurrar_config_forte(self):
        """Ao abrir, o principal publica as configurações dele com revisão nova, para sobrescrever qualquer cópia antiga no online."""
        self.cfg["cfg_rev"] = max(int(time.time() * 1000), int(self.cfg.get("cfg_rev", 0)) + 1)
        save_json(CONFIG_FILE, self.cfg)
        self.empurrar_config()

    def empurrar_config(self):
        if self.nuvem is None or not self.nuvem.ativo():
            return
        dados = {k: v for k, v in self.cfg.items() if k not in self.CFG_LOCAIS}
        self.nuvem.escrever([("config", {"rev": int(self.cfg.get("cfg_rev", 0)), "json": json.dumps(dados, ensure_ascii=False)})])

    def config_remota(self, c):
        if self.bridge:
            return                  # computador principal: as configurações daqui valem; quem manda é este computador
        try:
            rev = int(c.get("rev", 0))
            self.rev_visto = max(getattr(self, "rev_visto", 0), rev)
            if rev <= int(self.cfg.get("cfg_rev", 0)):
                return
            dados = json.loads(c.get("json") or "{}")
        except Exception:
            return
        novo = dict(self.cfg)
        novo.update({k: v for k, v in dados.items() if k not in self.CFG_LOCAIS})
        novo["cfg_rev"] = rev
        migrar_config(novo)
        self.apply_config(novo, remoto=True)

    def minha_vez_relatorio(self):
        """Posição deste computador entre os que estão ligados. O primeiro gera o relatório, os outros só entram se ele falhar."""
        agora = time.time() * 1000
        eu = self.cfg.get("maquina_id", "")
        vivos = {eu}
        for m, v in (getattr(self, "maquinas", None) or {}).items():
            if isinstance(v, dict) and agora - float(v.get("ts", 0)) < 150000:
                vivos.add(m)
        return sorted(vivos).index(eu)

    def build_snapshot(self):
        st, cfg = self.state, self.cfg
        nomes = {e["id"]: e["nome"] for e in self.funcionarios()}
        tarefas = []
        for e in sorted(st.get("log", []), key=lambda x: x["done"]):
            tarefas.append({"key": nuvem.chave_tarefa(e["k"], e["id"], e["done"]), "tipo": e["k"], "nome": e["nome"],
                            "previsto": int(e["due"] * 1000), "feito": int(e["done"] * 1000),
                            "atraso": round(max(0.0, (e["done"] - e["due"]) / 60.0), 1), "func": nomes.get(e.get("func"), ""),
                            "pts": e.get("pts", 0), "pen": e.get("pen", 0), "via": e.get("via", "")})
        faltando, total = [], 0
        if relatorio is not None:
            try:
                d = relatorio.coletar(st, cfg)
                faltando, total = d["pendentes"], d["total"]
            except Exception:
                log("snapshot coletar: " + traceback.format_exc())
        urg = [{"nome": p.get("text") or p.get("label", ""), "desde": int(p["start"] * 1000), "nivel": p.get("maxlevel", 0)}
               for p in self.pend.values()]
        return {"loja": cfg.get("nome_loja", ""), "data": st["date"], "atualizado": int(time.time() * 1000),
                "aberto": bool(self.day_open), "funcionario": self.emp_nome(self.emp_id()) if self.funcionarios() else cfg.get("nome_caixa", ""),
                "pontos": st.get("pontos", 0), "pts_func": {nomes.get(k, k): v for k, v in st.get("pts_func", {}).items()},
                "tarefas": tarefas, "faltando": faltando, "total": total, "urgentes": urg,
                "rejeitadas": st.get("rejeitadas", []), "relatorio": bool(st.get("relatorio_gerado")),
                "funcionarios": [{"id": e["id"], "nome": e["nome"]} for e in self.funcionarios()],
                "lista": self.lista_snapshot(), "agenda": self.agenda_snapshot(), "entregas": self.entregas_cfg()}

    def agenda_snapshot(self):
        if agenda is None:
            return []
        corte = (dt.date.today() - dt.timedelta(days=1)).isoformat()
        itens = sorted([it for it in agenda.vivos(self.agenda) if it["data"] >= corte], key=agenda.chave_roteiro)
        campos = ("id", "data", "hora", "tipo", "titulo", "detalhe", "antes", "feito", "mod") + agenda.EXTRAS
        return [{k: it.get(k) for k in campos if it.get(k) not in (None, "")} for it in itens[:300]]

    def lista_snapshot(self):
        bucket = {"am": "am", "cx": "cx", "lem": "lem", "conf": "last"}
        out = []
        for kind, iid, nome in self.lista_tarefas():
            try:
                prev = int(self.due_ts(kind, iid) * 1000)
            except Exception:
                prev = 0
            out.append({"k": kind, "id": iid, "nome": nome, "previsto": prev, "feito": int((self.state[bucket[kind]].get(iid) or 0) * 1000)})
        return out

    def lista_tarefas(self):
        """Todas as tarefas de hoje: (tipo, id, nome)."""
        out = [("am", r[0], r[1]) for r in self.cfg["ao_chegar"]]
        out += [("cx", str(h), "Caixa das %sh" % h) for h in self.cfg["horas_caixa"]]
        out += [("conf", r[0], r[1]) for r in self.cfg["conferencias"]]
        out += [("lem", lid, nome) for lid, mn, nome, texto, curto in lembretes_cfg(self.cfg)]
        return out

    def aplicar_pedido(self, p):
        """Marcação feita no celular do funcionário. A hora e o autor vêm do pedido, então todos os computadores chegam ao mesmo resultado."""
        if p.get("k") == "ag":
            return self.pedido_agenda(p)
        kind, iid = p.get("k"), str(p.get("id"))
        try:
            ts = float(p.get("ts", 0)) / 1000.0
        except (TypeError, ValueError):
            return False
        if not ts or kind not in ("am", "cx", "lem", "conf") or not any(t == kind and i == iid for t, i, _ in self.lista_tarefas()):
            return False
        if abs(time.time() - ts) > 36 * 3600:
            return False
        st = self.state
        bucket = {"am": "am", "cx": "cx", "lem": "lem", "conf": "last"}[kind]
        if kind != "conf" and st[bucket].get(iid):
            return False
        if kind == "conf":
            ult = st["last"].get(iid) or 0
            if "conf-" + iid not in self.pend and ult and ts - ult < int(self.cfg.get("conferencia_espera_minutos", 30)) * 60:
                return False
        fid = p.get("fid") if any(e["id"] == p.get("fid") for e in self.funcionarios()) else None
        self.ov = {"ts": ts, "fid": fid}
        try:
            self.record(kind, iid, "celular")
        finally:
            self.ov = None
        st[bucket][iid] = max(ts, st[bucket].get(iid) or 0)
        if kind == "conf":
            self.conf_gate_until = time.time() + self.cfg["intervalo_entre_conferencias_minutos"] * 60
        q = self.pend.get({"cx": "cx" + iid, "conf": "conf-" + iid, "lem": iid}.get(kind, ""))
        if q:
            st["ok"] += 1
            self.close_pending_pop(q)
            self.pend.pop({"cx": "cx" + iid, "conf": "conf-" + iid, "lem": iid}[kind], None)
        self.save()
        self.refresh()
        self.check_celebrate()
        return True

    def on_pedidos(self, dia, ped):
        if dia != self.state["date"]:
            # pedidos de agenda feitos de dias em que este computador estava desligado (celular/iPhone pela internet)
            try:
                idade = (dt.date.today() - dt.datetime.strptime(dia, "%Y-%m-%d").date()).days
            except ValueError:
                return
            if not 0 < idade <= 7:
                return
            for pid, p in sorted(ped.items(), key=lambda kv: (kv[1] or {}).get("ts", 0) if isinstance(kv[1], dict) else 0):
                if isinstance(p, dict) and p.get("k") == "ag":
                    try:
                        self.aplicar_pedido(dict(p, pid=pid, atrasado=True))
                    except Exception:
                        log("pedido antigo: " + traceback.format_exc())
            return
        vistos = self.state.setdefault("pedidos_vistos", [])
        for pid, p in sorted(ped.items(), key=lambda kv: (kv[1] or {}).get("ts", 0) if isinstance(kv[1], dict) else 0):
            if pid in vistos or not isinstance(p, dict):
                continue
            vistos.append(pid)
            try:
                self.aplicar_pedido(dict(p, pid=pid))
            except Exception:
                log("pedido: " + traceback.format_exc())

    # ---- quais avisos receber (tela do computador e celular)
    def mudo(self):
        """Segundos que faltam do "silenciar por 1 hora" (0 = não está silenciado)."""
        return max(0, int(getattr(self, "mudo_ate", 0) - time.time()))

    def avisa_pc(self, cat):
        """Pode aparecer na tela deste computador um aviso deste tipo? (tarefas, agenda, horarios, frases)"""
        if self.mudo():
            return False
        return bool(self.cfg.get("avisos_pc", True)) and bool(self.cfg.get("av_pc_" + cat, True))

    def avisa_cel(self, cat):
        """Pode ser enviado ao celular um aviso deste tipo? (tarefas, agenda, horarios)"""
        return bool(self.cfg.get("avisos_celular", True)) and bool(self.cfg.get("av_cel_" + cat, True))

    def alternar_mudo(self):
        """Bandeja: silencia os avisos da tela por 1 hora (ou volta a receber). O celular não é afetado."""
        if self.mudo():
            self.mudo_ate = 0
            self.show("Avisos", "Voltou a receber os avisos neste computador", "tag", 4500, True)
        else:
            self.show("Avisos", "Avisos silenciados neste computador por 1 hora", "tag", 4500, True)
            self.mudo_ate = time.time() + 3600
        self.refresh()

    def texto_avisos(self):
        """Linha de estado no painel: só aparece quando os avisos NÃO estão todos ligados."""
        falta = self.mudo()
        if falta:
            return "Avisos silenciados por mais %d min" % ((falta + 59) // 60)
        if not self.cfg.get("avisos_pc", True):
            return "Avisos da tela desligados"
        return ""

    def avisar_lider(self, titulo, texto, prio=3, cat="tarefas"):
        if not self.avisa_cel(cat):
            return
        if self.local is not None:
            self.local.avisar(titulo, texto, prio)
        if self.nuvem is not None and not self.cfg.get("modo_cliente"):
            self.nuvem.avisar(titulo, texto, prio)

    def on_validacoes(self, dia, novas):
        if dia != self.state["date"]:
            return
        vistas = self.state.setdefault("val_vistas", {})
        mudou = False
        for k, v in novas.items():
            if k in vistas:
                continue
            vistas[k] = v.get("ts")
            lg = self.state["log"]
            idx = next((i for i, e in enumerate(lg) if nuvem.chave_tarefa(e["k"], e["id"], e["done"]) == k), None)
            if idx is None:
                continue
            e = lg[idx]
            mudou = True
            if v.get("ok"):
                e["val"] = "ok"
                self.show("O líder conferiu", "%s: conferido. Obrigado!" % e["nome"], "tag", 7000, True)
                continue
            # o líder disse que NÃO estava feito: tira os pontos, desconta a penalidade e reabre a tarefa
            fid = e.get("func")
            self.marcar_removida(e)
            del lg[idx]
            pen = int(self.cfg.get("penalidade_nao_feito", 2))
            self.penalize(e["nome"], pen, "Líder: não estava feito", fid, "rej-" + k)
            self.add_points(0, fid or "_")
            kind, iid = e["k"], str(e["id"])
            bucket = {"am": "am", "cx": "cx", "lem": "lem", "conf": "last"}.get(kind)
            if bucket:
                self.state[bucket][iid] = 0
            rj = self.state.setdefault("rejeitadas", [])
            if not any(x.get("key") == k for x in rj):
                rj.append({"key": k, "nome": e["nome"], "func": fid, "quando": int(time.time() * 1000),
                           "nota": v.get("nota", ""), "pts": max(0, int(e.get("pts", 0))) + pen})
            nota = (" Motivo: %s." % v["nota"]) if v.get("nota") else ""
            self.show("Líder: não estava feito", "%s. Faça de verdade e marque de novo. -%d pontos.%s" % (e["nome"], max(0, int(e.get("pts", 0))) + pen, nota),
                      "banner", 20000, True)
        if self.nuvem is not None:
            self.nuvem.confirmar(novas)
        if mudou:
            self.save()
            self.refresh()

    def day_sched(self, d=None):
        d = d or dt.date.today()
        iso = d.isoformat()
        for ex in self.cfg.get("excecoes") or []:          # datas especiais (campanhas, sábado diferente...) valem mais que o dia da semana
            try:
                if ex.get("de", "") <= iso <= (ex.get("ate") or ex.get("de", "")):
                    return ex
            except Exception:
                continue
        base = (self.cfg.get("dias_semana") or {}).get(str(d.weekday()))
        if not isinstance(base, dict):
            base = DEFAULT_DIAS[str(d.weekday())]
        return base

    @staticmethod
    def horas_auto(tarde):
        """Sem horas definidas: confere o caixa a cada hora cheia da tarde (da abertura até 1 hora antes do fim)."""
        ini, fim = hm_to_min(tarde[0]), hm_to_min(tarde[1])
        h0 = (ini + 59) // 60
        return list(range(h0, max(h0 + 1, fim // 60)))

    def apply_day(self):
        """Aplica o horário do dia da semana de hoje (cada dia pode ter o seu)."""
        s = self.day_sched()
        ref = DEFAULT_DIAS["0"]
        self.day_open = bool(s.get("aberto", True))
        self.cfg["ao_chegar_horario"] = list(s.get("ao_chegar") or ref["ao_chegar"])
        self.cfg["tarde_horario"] = list(s.get("tarde") or ref["tarde"])
        horas = s.get("horas") or self.horas_auto(self.cfg["tarde_horario"])
        self.cfg["horas_caixa"] = sorted(int(h) for h in horas)
        self.state["sched"] = {"aberto": self.day_open, "ao_chegar_horario": self.cfg["ao_chegar_horario"],
                               "tarde_horario": self.cfg["tarde_horario"], "horas_caixa": self.cfg["horas_caixa"]}

    # ---- som
    def beep(self, kind):
        if not self.cfg.get("som"):
            return
        seqs = [[(660, 110), (880, 150)], [(520, 110), (780, 110), (660, 150)], [(740, 120), (590, 160)]]
        seq = seqs[kind % 3]

        def run():
            try:
                if winsound:
                    for f, d in seq:
                        winsound.Beep(f, d)
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def alarm(self, level):
        if not self.cfg.get("som"):
            return
        seq = [(880, 160), (880, 160)] if level == 1 else [(988, 180), (740, 180), (988, 180), (740, 180)]

        def run():
            try:
                if winsound:
                    for f, d in seq:
                        winsound.Beep(f, d)
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    # ---- criação de janelas
    def new_win(self, bg, alpha=None):
        w = tk.Toplevel(self.root)
        w.withdraw()
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=bg)
        if alpha is not None:
            w.attributes("-alpha", alpha)
        return w

    def finish(self, win, w, h, corner, extra=None):
        win.update_idletasks()
        noactivate(win)
        win.geometry("%dx%d+0+0" % (w, h))
        pop = Pop(self, win, w, h, corner, extra)
        self.pops.append(pop)
        self.relayout()
        win.deiconify()
        win.attributes("-topmost", True)
        noactivate(win)
        return pop

    def relayout(self):
        l, t, r, b = work_area(self.root)
        m = 16
        off = {"br": 0, "bl": 0, "tr": 0, "tl": 0}
        banner_h = sum(p.h for p in self.pops if p.corner == "tc")
        for p in self.pops:
            c = p.corner
            if c == "tc":
                x, y = l, t
                p.win.geometry("%dx%d+%d+%d" % (r - l, p.h, x, y))
            elif c == "bc":
                x, y = l + (r - l - p.w) // 2, b - m - p.h
                p.win.geometry("%dx%d+%d+%d" % (p.w, p.h, x, y))
            else:
                x = (r - p.w - m) if c in ("br", "tr") else (l + m)
                if c in ("br", "bl"):
                    y = b - m - off[c] - p.h
                else:
                    y = t + m + banner_h + off[c]
                off[c] += p.h + 10
                p.win.geometry("%dx%d+%d+%d" % (p.w, p.h, x, y))

    def card(self, corner, w, bg, fg, label, text, buttons, ms=None, progress=False,
             text_size=13, border=None, pause_link=False, click_close=False):
        win = self.new_win(border or bg)
        outer = tk.Frame(win, bg=bg)
        outer.pack(fill="both", expand=True, padx=3 if border else 0, pady=3 if border else 0)
        frm = tk.Frame(outer, bg=bg)
        frm.pack(fill="both", expand=True, padx=14, pady=(10, 8))
        tk.Label(frm, text=label.upper(), font=(FONT, 9, "bold"), bg=bg, fg=fg, anchor="w").pack(fill="x")
        tk.Label(frm, text=text, font=(FONT, text_size, "bold"), bg=bg, fg=fg, wraplength=w - 50,
                 justify="left", anchor="w").pack(fill="x", pady=(2, 10))
        bar = tk.Frame(frm, bg=bg)
        bar.pack(fill="x")
        holder = {}

        def wrap(cb):
            def f():
                try:
                    if cb:
                        cb()
                finally:
                    if holder.get("pop"):
                        holder["pop"].close()
            return f
        for txt, cb in buttons:
            Btn(bar, text=txt, command=wrap(cb), bg=fg, fg=bg, activebackground=fg, activeforeground=bg,
                      relief="flat", font=(FONT, 10, "bold"), padx=14, pady=5, cursor="hand2").pack(side="left", padx=(0, 8))
        if pause_link:
            Btn(bar, text="pausar %d min" % self.cfg["pausa_atendimento_minutos"],
                      command=wrap(lambda: self.set_hold(True)), bg=bg, fg=fg, activebackground=bg,
                      activeforeground=fg, relief="flat", bd=0, font=(FONT, 9, "underline"),
                      cursor="hand2").pack(side="right")
        bar_prog = None
        if progress and ms:
            bar_prog = tk.Frame(outer, bg=fg, height=4)
            bar_prog.place(x=0, rely=1.0, y=-4, relwidth=1.0, height=4)
        win.update_idletasks()
        h = win.winfo_reqheight()
        pop = self.finish(win, w, h, corner)
        holder["pop"] = pop
        if click_close:
            def walk(wd):
                wd.bind("<Button-1>", lambda e: pop.close())
                for ch in wd.winfo_children():
                    walk(ch)
            walk(win)
        if ms:
            pop.after_id = self.root.after(ms, pop.close)
            if bar_prog is not None:
                t0 = time.time()

                def step():
                    if pop.closed:
                        return
                    frac = max(0.0, 1 - (time.time() - t0) * 1000 / ms)
                    bar_prog.place_configure(relwidth=frac)
                    self.root.after(200, step)
                step()
        return pop

    def edge_flash(self, color, ms=5000):
        l, t, r, b = 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        th = 10
        rects = [(l, t, r - l, th), (l, b - th, r - l, th), (l, t, th, b - t), (r - th, t, th, b - t)]
        wins = []
        for (x, y, w, h) in rects:
            win = self.new_win(color)
            win.update_idletasks()
            noactivate(win)
            win.geometry("%dx%d+%d+%d" % (w, h, x, y))
            win.deiconify()
            win.attributes("-topmost", True)
            wins.append(win)
        state = {"on": True, "n": 0, "dead": False}

        def blink():
            if state["dead"]:
                return
            state["n"] += 1
            state["on"] = not state["on"]
            for w in wins:
                try:
                    w.attributes("-alpha", 0.95 if state["on"] else 0.0)
                except Exception:
                    pass
            if state["n"] < 8:
                self.root.after(480, blink)
        blink()

        def kill():
            state["dead"] = True
            for w in wins:
                try:
                    w.destroy()
                except Exception:
                    pass
        self.root.after(ms, kill)
        return kill

    # ---- formatos de aviso
    def pick_fmt(self):
        opts = [f for f in ("tag", "banner", "edge", "ask", "blink") if f != self.last_fmt]
        self.last_fmt = random.choice(opts)
        return self.last_fmt

    def show(self, label, text, fmt=None, ms=None, test=False):
        fmt = fmt or self.pick_fmt()
        self.last_shown = time.time()
        if not test:
            self.state["shown"] += 1
            self.save()
        order = ["tag", "banner", "edge", "ask", "blink"]
        if fmt == "joy":
            self.chime()
        else:
            self.beep(order.index(fmt))

        def ok():
            if not test:
                self.state["ok"] += 1
                self.save()

        def later():
            self.root.after(120000, lambda: self.show(label, text, "tag"))

        if fmt == "joy":
            self.card(random.choice(["br", "bl", "tr", "tl"]), 400, GREEN, "#FFFFFF", label, text, [],
                      ms=ms or 9000, text_size=14, click_close=True)
        elif fmt == "tag":
            self.card(random.choice(["br", "br", "bl", "tr"]), 380, PINK, "#FFFFFF", label, text,
                      [("Ok", ok)], ms=ms or 10000, progress=True, pause_link=True)
        elif fmt == "banner":
            self.card("tc", 900, BLUE, "#FFFFFF", label, text, [("Ok", ok)], ms=ms or 7000, text_size=14)
        elif fmt == "edge":
            kill = self.edge_flash(PINK, (ms or 6500))
            pop = self.card("bc", 520, PINK, "#FFFFFF", label, text, [("Ok", ok)], ms=ms or 6500)
            pop.on_close = kill
        elif fmt == "ask":
            self.card(random.choice(["br", "tr", "bl"]), 400, PAPER, INK, label, text,
                      [("Feito", ok), ("Lembrar depois", later)], ms=ms or 16000,
                      text_size=14, border=PINK, pause_link=True)
        else:
            self.blink_pill(text, ms or 7500, ok)

    def blink_pill(self, text, ms, ok):
        win = self.new_win(INK)
        frm = tk.Frame(win, bg=INK)
        frm.pack(fill="both", expand=True, padx=12, pady=8)
        cv = tk.Canvas(frm, width=16, height=16, bg=INK, highlightthickness=0)
        dot = cv.create_oval(2, 2, 14, 14, fill=PINK, outline="")
        cv.pack(side="left", padx=(0, 10))
        lbl = tk.Label(frm, text=text, font=(FONT, 12, "bold"), bg=INK, fg="#FFFFFF", wraplength=330, justify="left")
        lbl.pack(side="left")
        win.update_idletasks()
        w, h = max(220, win.winfo_reqwidth()), win.winfo_reqheight()
        pop = self.finish(win, w, h, random.choice(["br", "bl", "tr", "tl"]))

        def click(_e=None):
            ok()
            pop.close()
        for wd in (win, frm, cv, lbl):
            wd.bind("<Button-1>", click)
        n = {"i": 0}

        def blink():
            if pop.closed:
                return
            n["i"] += 1
            cv.itemconfigure(dot, fill=PINK if n["i"] % 2 else INK)
            if n["i"] < 14:
                self.root.after(300, blink)
        blink()
        pop.after_id = self.root.after(ms, pop.close)

    # ---- pendências com escalonamento
    def add_pending(self, pid, label, text, kind, arg, until_min):
        if pid in self.pend:
            self.pend[pid]["text"] = text
            return
        self.pend[pid] = {"label": label, "text": text, "kind": kind, "arg": arg, "until": until_min,
                          "start": time.time(), "next_at": 0, "pop": None, "level": -1,
                          "maxlevel": 0, "snoozes": 0, "fid": self.emp_id()}

    def resolved(self, p, m):
        k, a = p["kind"], p["arg"]
        if k == "cx":
            return bool(self.state["cx"].get(str(a)))
        if k == "conf":
            return not self.is_stale(a, m)
        if k == "am":
            return all(self.state["am"].get(i) for i, _ in self.cfg["ao_chegar"])
        if k == "lem":
            return bool(self.state["lem"].get(a))
        return False

    def close_pending_pop(self, p):
        if p.get("pop") and not p["pop"].closed:
            p["pop"].close()
        p["pop"] = None

    def complete(self, pid):
        p = self.pend.get(pid)
        if not p:
            return
        now = time.time()
        kind, arg = p["kind"], p["arg"]
        if kind in ("cx", "conf", "lem"):
            self.record(kind, arg, "aviso")
        if kind == "cx":
            self.state["cx"][str(arg)] = now
        elif kind == "conf":
            self.state["last"][arg] = now
            self.conf_gate_until = now + self.cfg["intervalo_entre_conferencias_minutos"] * 60
        elif kind == "lem":
            self.state["lem"][arg] = now
        self.state["ok"] += 1
        self.save()
        self.close_pending_pop(p)
        self.pend.pop(pid, None)
        self.refresh()
        if kind in ("cx", "conf", "lem"):
            self.after_done(kind, arg)

    def snooze(self, pid):
        p = self.pend.get(pid)
        if p:
            p["snoozes"] = p.get("snoozes", 0) + 1
            p["next_at"] = time.time() + self.cfg["adiar_minutos"] * 60
            self.close_pending_pop(p)

    def show_pending(self, pid, p):
        elapsed = time.time() - p["start"]
        e1, e2 = [x * 60 for x in self.cfg["escalonar_apos_minutos"]]
        level = 0 if elapsed < e1 else (1 if elapsed < e2 else 2)
        self.close_pending_pop(p)
        p["level"] = level
        p["maxlevel"] = max(p.get("maxlevel", 0), level)
        # celular: vale a escolha "Enviar avisos para o celular", mesmo que a tela do computador esteja sem avisos
        if self.local is not None and not p.get("local_n%d" % level) and self.avisa_cel("tarefas"):
            p["local_n%d" % level] = True
            self.local.avisar(("Caixa: " if level < 2 else "URGENTE: ") + p["label"], p["text"], 3 + level)
        if level == 2 and not p.get("lider_avisado") and self.avisa_cel("tarefas"):
            p["lider_avisado"] = True
            self.avisar_lider("Caixa: tarefa atrasada", "%s está pendente há %s." % (p["label"], ago_txt(elapsed)), 4)
        if not self.avisa_pc("tarefas"):
            # tela deste computador sem avisos de tarefa: nada aparece, mas o relógio dos próximos níveis segue normal
            if not self.state.get("silenciados"):
                self.state["silenciados"] = 1
                self.save()
            if level == 0:
                p["next_at"] = p["start"] + e1
            elif level == 1:
                p["next_at"] = p["start"] + e2
            else:
                p["next_at"] = time.time() + self.cfg["repetir_urgente_minutos"] * 60
            return
        self.last_shown = time.time()
        self.state["shown"] += 1
        self.save()
        if p["kind"] == "am":
            btns = [("Abrir a lista", self.open_window), ("Adiar", lambda: self.snooze(pid))]
        else:
            btns = [("Concluído", lambda: self.complete(pid)), ("Adiar %d min" % self.cfg["adiar_minutos"], lambda: self.snooze(pid))]
        if level == 0:
            self.beep(0)
            p["pop"] = self.card("br", 400, PINK, "#FFFFFF", p["label"], p["text"], btns, text_size=14)
            p["next_at"] = p["start"] + e1
        elif level == 1:
            self.alarm(1)
            p["pop"] = self.card("br", 460, ORANGE, "#FFFFFF", "Ainda pendente · " + p["label"], p["text"], btns, text_size=17)
            self.root.after(0, lambda: self.edge_flash(ORANGE, 3500))
            p["next_at"] = p["start"] + e2
        else:
            self.alarm(2)
            p["pop"] = self.card("tc", 900, RED, "#FFFFFF", "URGENTE · " + p["label"],
                                 p["text"] + "  (pendente há %s)" % ago_txt(elapsed) + self.pen_txt(elapsed), btns, text_size=20)
            self.root.after(0, lambda: self.edge_flash(RED, 6000))
            p["next_at"] = time.time() + self.cfg["repetir_urgente_minutos"] * 60

    def p_done(self, p):
        k, a = p["kind"], p["arg"]
        if k == "cx":
            return bool(self.state["cx"].get(str(a)))
        if k == "lem":
            return bool(self.state["lem"].get(a))
        if k == "conf":
            return (self.state["last"].get(a) or 0) >= p["start"]
        return False

    def tick_pending(self, m):
        for pid, p in list(self.pend.items()):
            res = self.resolved(p, m)
            if m >= p["until"] or res:
                if m >= p["until"] and p["kind"] != "am" and not self.p_done(p):
                    self.penalize(self.task_name(p["kind"], p["arg"]), self.cfg.get("penalidade_nao_feito", 2), "Não feito", p.get("fid"), "nf-%s-%s" % (p["kind"], p["arg"]))
                self.close_pending_pop(p)
                self.pend.pop(pid, None)
                continue
            if time.time() >= p["next_at"] and not self.holding():
                self.show_pending(pid, p)

    # ---- conferências
    def is_stale(self, cid, m):
        _, p = self.ranges()
        last = self.state["last"].get(cid)
        if m >= p[1]:
            return False
        if not last:
            return m >= p[0] + 30
        return time.time() - last > self.cfg["repetir_conferencia_minutos"] * 60

    # ---- eventos por minuto
    def once(self, key):
        if key in self.fired:
            return False
        self.fired.add(key)
        return True

    def notify(self, label, text, fmt="tag", ms=14000, cat="horarios"):
        if not self.avisa_pc(cat):
            return
        if self.holding():
            if all(q[1] != text for q in self.queue_hold):
                self.queue_hold.append((label, text, fmt, ms))
            return
        self.show(label, text, fmt, ms)

    def on_minute(self, d):
        if d.minute % 5 == 0:        # sinal de vida: o líder vê que o programa do caixa está ligado
            self.push_snapshot()
        if today() != self.state["date"]:
            self.state = fresh_state()
            self.fired.clear()
            self.conf_gate_until = 0
            self.pend.clear()
            self.apply_day()
            self.save()
            try:
                if getattr(self, "win", None) is not None and self.win.winfo_exists():
                    vis = self.win.state() != "withdrawn"
                    self.win.destroy()
                    self.win = None
                    self.open_window()
                    if not vis and self.win is not None:
                        self.win.withdraw()
            except Exception:
                log("recriar janela: " + traceback.format_exc())
        try:
            self.tick_agenda()
        except Exception:
            log("tick_agenda: " + traceback.format_exc())
        if self.cfg.get("modo_cliente") and self.nuvem is not None and self.nuvem.ultimo_erro and time.time() - self.nuvem.ultimo_ok > 90:
            self.redescobrir_servidor()
        m = d.hour * 60 + d.minute
        a, p = self.ranges()
        ph = self.phase(m)
        if not self.day_open:
            return
        self.checar_quem(d)
        if m % 10 == 0:
            self.process_envios()
        if m == a[0] and self.once("open"):
            self.notify("Bom dia", "Hora de abrir: comece pelo checklist da abertura")
        for off in (40, 75):
            if m == a[0] + off and ph == "am":
                n = sum(1 for i, _ in self.cfg["ao_chegar"] if not self.state["am"].get(i))
                if n and self.once("am%d" % off):
                    self.add_pending("am", "Abertura", "Faltam %d %s do checklist de abertura" % (n, "itens" if n > 1 else "item"),
                                     "am", None, a[1])
        if m == a[1] - 5 and self.once("prel"):
            self.notify("Quase hora do almoço", "Confira o caixa antes de sair")
        if (ph == "end" and self.cfg.get("gerar_relatorio_no_fim", True) and not self.state.get("relatorio_gerado")
                and (self.state["log"] or self.state.get("shown") or self.state.get("silenciados")) and self.once("fim")):
            self.fim_alvo = time.time() + 25 * self.minha_vez_relatorio()
        if m == a[1] and self.once("lunch"):
            self.notify("Almoço", "Bom almoço! Volta às %s" % self.cfg["tarde_horario"][0], "banner", 7000)
        # caixa de hora em hora (também pega quem abre o app no meio da hora)
        for h in self.cfg["horas_caixa"]:
            if h * 60 <= m < h * 60 + 60 and ph in ("am", "pm") and not self.state["cx"].get(str(h)):
                if self.once("cx%d" % h):
                    txt = ("De volta do almoço! Confira o caixa das %dh" % h) if h * 60 == p[0] \
                        else "Hora de conferir o caixa das %dh" % h
                    self.add_pending("cx%d" % h, "Caixa", txt, "cx", h, min(h * 60 + 90, p[1]))
        # lembretes fixos (maquininha etc.)
        for lid, mn, nome, texto, curto in lembretes_cfg(self.cfg):
            if ph in ("am", "lunch", "pm", "end") and mn <= m < mn + 90 and not self.state["lem"].get(lid) and self.once(lid):
                self.add_pending(lid, curto, texto, "lem", lid, max(min(mn + 90, p[1] + 30), mn + 45))
        # conferências vencidas: uma de cada vez, com intervalo entre elas
        if ph == "pm" and time.time() >= self.conf_gate_until \
                and not any(k.startswith("conf-") for k in self.pend):
            for cid, name, *_ in self.cfg["conferencias"]:
                if self.is_stale(cid, m):
                    last = self.state["last"].get(cid)
                    extra = " (já faz %s)" % ago_txt(time.time() - last) if last else ""
                    self.add_pending("conf-" + cid, "Conferência", name + extra, "conf", cid, p[1])
                    break

    # ---- avisos aleatórios
    def sched_random(self):
        a, b = self.cfg["aviso_aleatorio_min_minutos"], self.cfg["aviso_aleatorio_max_minutos"]
        return time.time() + random.uniform(a, max(a, b)) * 60

    def fill_name(self, text):
        e = self.current_emp()
        nome = (e["nome"] if e else (self.cfg.get("nome_caixa") or "")).strip()
        if nome:
            return text.replace("{nome}", nome)
        return text.replace(", {nome}", "").replace("{nome}", "").replace("  ", " ").strip()

    def pick_text(self, arr):
        txt = random.choice(arr)
        for _ in range(12):
            if txt not in self.recent or len(arr) < 2:
                break
            txt = random.choice(arr)
        self.recent.append(txt)
        self.recent = self.recent[-8:]
        return txt

    def pick_random(self):
        joy = [x for x in self.cfg.get("avisos_alegres", []) if x.strip()]
        try:
            chance = float(self.cfg.get("chance_aviso_alegre", 25))
        except Exception:
            chance = 25
        if joy and random.random() * 100 < chance:
            return "Pra alegrar o dia", self.fill_name(self.pick_text(joy)), "joy"
        att = [x for x in self.cfg["durante_atendimento"] if x.strip()]
        free = [x for x in self.cfg["quando_livre"] if x.strip()]
        use_att = random.random() < 0.55
        if not att:
            use_att = False
        if not free:
            use_att = True
        arr = att if use_att else free
        if not arr:
            return None
        return ("Atenção" if use_att else "Se estiver livre"), self.pick_text(arr), None

    def tick_random(self, m):
        if time.time() < self.next_random:
            return
        busy = any(p.get("pop") and not p["pop"].closed for p in self.pend.values())
        if not self.avisa_pc("frases"):
            self.next_random = self.sched_random()
        elif not self.in_work(m):
            self.next_random = self.sched_random()
        elif self.holding() or busy or time.time() - self.last_shown < 90:
            self.next_random = time.time() + 45
        else:
            r = self.pick_random()
            if r:
                self.show(*r)
            self.next_random = self.sched_random()

    # ---- funcionários
    def funcionarios(self):
        return [e for e in self.cfg.get("funcionarios", []) if str(e.get("nome", "")).strip()]

    def emp_nome(self, fid):
        for e in self.funcionarios():
            if e["id"] == fid:
                return e["nome"]
        return "Sem funcionário" if fid in (None, "_") else str(fid)

    @staticmethod
    def shift_of(e, wd):
        v = (e.get("dias") or {}).get(str(wd))
        try:
            return hm_to_min(v[0]), hm_to_min(v[1])
        except Exception:
            return None

    @staticmethod
    def lunch_of(e, wd):
        """Almoço do funcionário no dia: (saída, volta) em minutos, ou None."""
        v = (e.get("almoco") or {}).get(str(wd))
        try:
            ini = hm_to_min(v[0])
            return ini, ini + int(v[1])
        except Exception:
            return None

    def current_emp(self):
        """Quem está no caixa agora: o escolhido à mão ou quem está no turno."""
        emps = self.funcionarios()
        if not emps:
            return None
        man = self.state.get("func_manual")
        if man:
            for e in emps:
                if e["id"] == man:
                    return e
        d = dt.datetime.now()
        m = d.hour * 60 + d.minute
        shifts = [(e, self.shift_of(e, d.weekday())) for e in emps]
        shifts = [(e, sh) for e, sh in shifts if sh]
        on = [e for e, (a, b) in shifts if a <= m < b]
        for e in on:
            al = self.lunch_of(e, d.weekday())
            if not (al and al[0] <= m < al[1]):
                return e
        if on:
            return on[0]
        if shifts:
            past = [(b, e) for e, (a, b) in shifts if b <= m]
            if past:
                return max(past, key=lambda x: x[0])[1]
            return min(shifts, key=lambda x: x[1][0])[0]
        return emps[0]

    def emp_id(self):
        e = self.current_emp()
        return e["id"] if e else "_"

    def score_fid(self):
        return self.emp_id() if self.funcionarios() else None

    def set_func_manual(self, fid):
        self.state["func_manual"] = fid or None
        self.state["combo"] = 0
        self.save()
        self.refresh()

    # ---- registro das tarefas, pontos e prêmio
    def task_name(self, kind, arg):
        if kind == "cx":
            return "Caixa das %sh" % arg
        if kind == "lem":
            for lid, mn, nome, texto, curto in lembretes_cfg(self.cfg):
                if lid == arg:
                    return nome
            return str(arg)
        for row in (self.cfg["ao_chegar"] if kind == "am" else self.cfg["conferencias"]):
            if row[0] == arg:
                return row[1]
        return str(arg)

    def due_ts(self, kind, arg):
        """Horário em que a tarefa deveria ter sido feita."""
        t0 = dt.datetime.combine(dt.date.today(), dt.time()).timestamp()
        a, p = self.ranges()
        if kind == "am":
            return t0 + a[0] * 60
        if kind == "cx":
            return t0 + int(arg) * 3600
        if kind == "lem":
            pend = self.pend.get(arg)
            if pend:
                return pend["start"]
            for lid, mn, nome, texto, curto in lembretes_cfg(self.cfg):
                if lid == arg:
                    return t0 + mn * 60
            return time.time()
        pend = self.pend.get("conf-" + str(arg))
        if pend:
            return pend["start"]
        last = self.state["last"].get(arg)
        if last:
            return last + self.cfg["repetir_conferencia_minutos"] * 60
        return t0 + (p[0] + 30) * 60

    # penalidades
    def penalty_for(self, atraso):
        """Pontos perdidos por demorar demais (atraso em minutos)."""
        c = self.cfg
        if not c.get("penalidade_ativa", True):
            return 0
        late = atraso - float(c.get("penalidade_apos_minutos", 15))
        if late <= 0:
            return 0
        step = max(1, int(c.get("penalidade_a_cada_minutos", 10)))
        pen = math.ceil(late / step) * int(c.get("penalidade_pontos", 2))
        return min(pen, int(c.get("penalidade_max_por_tarefa", 10)))

    def pen_txt(self, elapsed_seconds):
        pen = self.penalty_for(elapsed_seconds / 60.0)
        return "  ·  já perdeu %d pontos" % pen if pen > 0 else ""

    def penalize(self, nome, n, motivo, fid=None, pid=None):
        n = int(n or 0)
        if n <= 0 or not self.cfg.get("penalidade_ativa", True):
            return
        fid = fid or "_"
        pid = pid or "p" + uuid.uuid4().hex[:10]
        pl = self.state.setdefault("penal", [])
        if any(x.get("id") == pid for x in pl):      # já aplicada (aqui ou em outro computador)
            return
        pl.append({"id": pid, "nome": nome, "pen": n, "motivo": motivo, "func": fid, "t": time.time()})
        self.add_points(0, fid)
        self.save()

    def settle_pendings(self, m):
        """No fim do dia: o que ficou pendente perde pontos e as pendências fecham."""
        for pid, p in list(self.pend.items()):
            if p["kind"] != "am" and not self.p_done(p):
                self.penalize(self.task_name(p["kind"], p["arg"]), self.cfg.get("penalidade_nao_feito", 2), "Não feito", p.get("fid"), "nf-%s-%s" % (p["kind"], p["arg"]))
            self.close_pending_pop(p)
            self.pend.pop(pid, None)

    def record(self, kind, arg, via):
        now = self.ov["ts"] if self.ov else time.time()
        pid = {"cx": "cx%s" % arg, "conf": "conf-%s" % arg, "lem": arg}.get(kind)
        p = self.pend.get(pid) if pid else None
        due = min(self.due_ts(kind, arg), now)
        atraso = max(0.0, (now - due) / 60.0)
        c = self.cfg
        if atraso <= PRAZO_MIN:
            base = int(c.get("pontos_no_prazo", 2))
        else:
            base = int(c.get("pontos_atraso_leve", 1)) if atraso <= LEVE_MIN else int(c.get("pontos_atrasado", 0))
        self.state["combo"] = 0
        if kind == "conf":     # anti-burla: cada conferência só pontua algumas vezes por dia
            lim = int(c.get("limite_pontos_conferencia_dia", 4))
            if sum(1 for x in self.state["log"] if x["k"] == "conf" and x["id"] == str(arg) and x.get("base", 0) > 0) >= lim:
                base = 0
        pen = self.penalty_for(atraso)
        pts = base - pen
        fid = (self.ov or {}).get("fid") or self.emp_id()
        self.state["log"].append({
            "k": kind, "id": str(arg), "nome": self.task_name(kind, arg), "due": due, "done": now,
            "nivel": p.get("maxlevel", 0) if p else 0, "adiou": p.get("snoozes", 0) if p else 0,
            "via": via, "pts": pts, "base": base, "pen": pen, "func": fid})
        self.last_award = (pts, self.state["combo"], pen)
        self.add_points(0, fid)
        self.save()

    def marcar_removida(self, e):
        k = chave_log(e)
        rm = self.state.setdefault("removidas", [])
        if k not in rm:
            rm.append(k)

    def unrecord(self, kind, arg):
        lg = self.state["log"]
        for i in range(len(lg) - 1, -1, -1):
            if lg[i]["k"] == kind and lg[i]["id"] == str(arg):
                pts, fid = lg[i].get("pts", 0), lg[i].get("func") or "_"
                self.marcar_removida(lg[i])
                del lg[i]
                self.state["combo"] = 0
                self.add_points(0, fid)
                break
        self.save()

    # pontos, sequência e meta da semana (por funcionário)
    def recalc_points(self):
        """Pontos = soma do que está no registro do dia - penalidades + bônus. Assim todos os computadores chegam ao mesmo número."""
        st, pf = self.state, {}
        for e in st["log"]:
            f = e.get("func") or "_"
            pf[f] = pf.get(f, 0) + int(e.get("pts", 0))
        for p in st.get("penal", []):
            f = p.get("func") or "_"
            pf[f] = pf.get(f, 0) - int(p.get("pen", 0))
        for f, n in st.get("bonus", {}).items():
            pf[f] = pf.get(f, 0) + int(n)
        st["pts_func"] = {f: max(0, v) for f, v in pf.items()}
        st["pontos"] = sum(st["pts_func"].values())

    def add_points(self, n=0, fid=None):
        fid = fid or self.emp_id()
        antes = self.state.get("pts_func", {}).get(fid, 0)
        self.recalc_points()
        self.update_placar()
        if self.state["pts_func"].get(fid, 0) > antes:
            self.check_goal(fid)

    def update_placar(self):
        self.placar["dias"][today()] = {"pontos": self.state.get("pontos", 0), "completo": bool(self.state.get("bonus_dia")),
                                        "func": dict(self.state.get("pts_func", {}))}
        save_json(PLACAR_FILE, self.placar)

    @staticmethod
    def week_key(iso):
        y, w, _ = dt.date.fromisoformat(iso).isocalendar()
        return "%d-W%02d" % (y, w)

    @staticmethod
    def _pts(entry, fid):
        if fid is None:
            return entry.get("pontos", 0)
        return entry.get("func", {}).get(fid, 0)

    def week_points(self, fid=None):
        wk = self.week_key(today())
        return sum(self._pts(v, fid) for k, v in self.placar["dias"].items() if self.week_key(k) == wk)

    def total_points(self, fid=None):
        return sum(self._pts(v, fid) for v in self.placar["dias"].values())

    def streak(self, fid=None):
        dias, t, n = self.placar["dias"], today(), 0
        for k in sorted((k for k in dias if k < t), reverse=True):
            e = dias[k]
            if fid is not None and fid not in e.get("func", {}):
                continue                      # folga do funcionário: não conta e não quebra
            if e.get("completo"):
                n += 1
            else:
                break
        e = dias.get(t, {})
        if e.get("completo") and (fid is None or fid in e.get("func", {})):
            n += 1
        return n

    def streak_txt(self, fid=None):
        n = self.streak(fid)
        return "%d dia%s" % (n, "" if n == 1 else "s")

    def score_info(self):
        fid = self.score_fid()
        nivel, prox, falta = nivel_de(self.total_points(fid))
        wk = self.week_key(today())
        return {"pontos": self.state.get("pts_func", {}).get(fid, 0) if fid else self.state.get("pontos", 0),
                "func": self.emp_nome(fid) if fid else "", "sequencia": self.streak(fid), "semana": self.week_points(fid),
                "meta": int(self.cfg.get("meta_semana_pontos", 0) or 0), "premio": self.cfg.get("premio_semana", ""),
                "premio_ganho": (wk if fid is None else wk + ":" + fid) in self.placar["premios"], "nivel": nivel,
                "proximo": prox, "falta": falta}

    def check_goal(self, fid=None):
        try:
            meta = int(self.cfg.get("meta_semana_pontos", 0) or 0)
        except Exception:
            meta = 0
        sf = fid if self.funcionarios() else None
        wk = self.week_key(today())
        key = wk if sf is None else wk + ":" + sf
        if meta <= 0 or key in self.placar["premios"] or self.week_points(sf) < meta:
            return
        self.placar["premios"][key] = today()
        save_json(PLACAR_FILE, self.placar)
        quem = (", " + self.emp_nome(sf)) if sf else ""
        txt = (self.cfg.get("premio_semana") or "Meta batida!") + "  Mostre ao patrão!"
        self.root.after(5000, lambda: self.celebrate("Meta da semana batida%s!" % quem, txt, "tr"))

    def award_day(self):
        """Dia completo: bônus de pontos para quem trabalhou. Devolve um texto para a comemoração."""
        if self.state.get("bonus_dia"):
            return ""
        self.state["bonus_dia"] = True
        self.state["celebrado"] = True
        b = int(self.cfg.get("bonus_dia_completo", 5))
        rec = [f for f, v in self.state.get("pts_func", {}).items() if v > 0] or [self.emp_id()]
        bn = self.state.setdefault("bonus", {})
        for f in rec:
            bn[f] = b
            self.add_points(0, f)
        self.save()
        return "  +%d pontos de bônus%s! Sequência: %s." % (b, " para cada um" if len(rec) > 1 else "", self.streak_txt(self.score_fid()))

    def counts(self):
        st, done, total = self.state, 0, 0
        for i, _ in self.cfg["ao_chegar"]:
            total += 1
            done += 1 if st["am"].get(i) else 0
        for h in self.cfg["horas_caixa"]:
            total += 1
            done += 1 if st["cx"].get(str(h)) else 0
        for r in self.cfg["conferencias"]:
            total += 1
            done += 1 if st["last"].get(r[0]) else 0
        for lid, *_ in lembretes_cfg(self.cfg):
            total += 1
            done += 1 if st["lem"].get(lid) else 0
        return done, total

    def all_done(self):
        done, total = self.counts()
        return total > 0 and done == total

    def after_done(self, kind, arg):
        aw, self.last_award = self.last_award, None
        pts, combo, pen = (aw if aw else (None, 0, 0))
        if kind == "am":
            if all(self.state["am"].get(i) for i, _ in self.cfg["ao_chegar"]) and self.once("am_ok"):
                self.cheer("Abertura", "Abertura completa! Que o dia seja ótimo.", pts, combo, pen)
        else:
            self.cheer(self.task_name(kind, arg), None, pts, combo, pen)
        done, total = self.counts()
        if total and done * 2 >= total and not self.state.get("marco50"):
            self.state["marco50"] = True
            self.save()
            self.root.after(2500, lambda: self.cheer("Metade do dia", "Metade das tarefas já está pronta. Continue assim!"))
        self.check_celebrate()

    def check_celebrate(self):
        d = dt.datetime.now()
        m = d.hour * 60 + d.minute
        if self.state.get("bonus_dia") or m < max(self.cfg["horas_caixa"]) * 60 or not self.all_done():
            return
        if any(not self.resolved(p, m) for p in self.pend.values()):
            return
        extra = self.award_day()
        self.avisar_lider("Caixa: dia completo", "Todas as tarefas de hoje foram feitas.", 3, "horarios")
        base = self.fill_name(random.choice(self.cfg["mensagens_dia_completo"] or ["Parabéns! Tudo certo hoje."]))
        self.celebrate("Dia completo!", base + extra)

    def chime(self, big=False):
        if not self.cfg.get("som"):
            return
        seq = [(784, 90), (988, 90), (1175, 120), (1568, 220)] if big else [(784, 80), (1047, 140)]

        def run():
            try:
                if winsound:
                    for f, d in seq:
                        winsound.Beep(f, d)
            except Exception:
                pass
        threading.Thread(target=run, daemon=True).start()

    def cheer(self, nome, msg=None, pts=None, combo=0, pen=0):
        if not self.avisa_pc("frases"):
            return
        msg = self.fill_name(msg or random.choice(self.cfg["mensagens_alegres"] or ["Muito bem!"]))
        if pts is not None and self.cfg.get("mostrar_pontos", True):
            msg += "\n%+d pontos" % pts  + (" · demora: -%d" % pen if pen else "")
        self.chime()
        self.card("br", 380, GREEN if not pen else ORANGE, "#FFFFFF", "Concluído · " + nome, msg, [], ms=5000, text_size=13, click_close=True)

    def celebrate(self, title="Dia completo!", text=None, corner="bc"):
        if not self.avisa_pc("frases"):
            return
        text = text or self.fill_name(random.choice(self.cfg["mensagens_dia_completo"] or ["Parabéns! Tudo certo hoje."]))
        self.chime(True)
        W, H = 540, 170
        win = self.new_win(GREEN)
        cv = tk.Canvas(win, width=W, height=H, bg=GREEN, highlightthickness=0)
        cv.pack()
        cores = ["#FFFFFF", "#FFD23F", "#FF5C9A", "#B8F2E6", "#FFB347"]
        parts = []
        for _ in range(46):
            x, y, sz = random.randint(0, W), random.randint(-H, 0), random.randint(5, 9)
            it = cv.create_rectangle(x, y, x + sz, y + sz, fill=random.choice(cores), outline="")
            parts.append((it, random.uniform(2.0, 4.5), random.uniform(-1.0, 1.0)))
        cv.create_text(W // 2, 56, text=title, font=(FONT, 22, "bold"), fill="#FFFFFF", width=W - 40)
        cv.create_text(W // 2, 108, text=text, font=(FONT, 12), fill="#FFFFFF", width=W - 60)
        bar = tk.Frame(win, bg=GREEN)
        bar.pack(fill="x", pady=(0, 12))
        holder = {}

        def fechar():
            if holder.get("pop"):
                holder["pop"].close()

        def rel():
            fechar()
            self.generate_report()
        for txt, cb in (("Gerar relatório do dia", rel), ("Fechar", fechar)):
            Btn(bar, text=txt, command=cb, bg="#FFFFFF", fg=GREEN, activebackground="#FFFFFF",
                      relief="flat", font=(FONT, 10, "bold"), padx=14, pady=5, cursor="hand2").pack(side="left", padx=(18, 0))
        win.update_idletasks()
        pop = self.finish(win, W, win.winfo_reqheight(), corner)
        holder["pop"] = pop
        t0 = time.time()

        def step():
            if pop.closed or time.time() - t0 > 7:
                return
            for it, vy, vx in parts:
                cv.move(it, vx, vy)
                if cv.coords(it)[1] > H:
                    cv.move(it, 0, -H - 20)
            self.root.after(40, step)
        step()
        pop.after_id = self.root.after(30000, pop.close)

    def reports_folder(self):
        f = self.cfg.get("pasta_relatorios") or ""
        if not f:
            desk = os.path.join(os.path.expanduser("~"), "Desktop")
            f = os.path.join(desk if os.path.isdir(desk) else BASE, "Relatorios do Caixa")
        os.makedirs(f, exist_ok=True)
        return f

    def open_path(self, path):
        try:
            if hasattr(os, "startfile"):
                os.startfile(path)
            else:
                subprocess.Popen(["xdg-open", path])
        except Exception:
            log("open_path: " + traceback.format_exc())

    def make_report(self):
        if relatorio is None:
            self.show("Relatório", "O relatório não está disponível: falta o arquivo relatorio.py na mesma pasta.",
                      "tag", 12000, test=True)
            return None
        try:
            self.state["placar_info"] = self.score_info()
            return relatorio.gerar(self.state, self.cfg, self.reports_folder(), BASE)
        except Exception:
            log("relatorio: " + traceback.format_exc())
            self.show("Relatório", "Não consegui gerar o relatório. Veja o arquivo erro.log.", "tag", 12000, test=True)
            return None

    def report_card(self, path, label, text):
        self.card("br", 440, BLUE, "#FFFFFF", label, text,
                  [("Abrir", lambda: self.open_path(path)),
                   ("Abrir pasta", lambda: self.open_path(os.path.dirname(path)))], ms=90000, text_size=13)

    def generate_report(self):
        path = self.make_report()
        if path:
            self.report_card(path, "Relatório pronto", os.path.basename(path))

    def end_of_day(self):
        d = dt.datetime.now()
        self.settle_pendings(d.hour * 60 + d.minute)
        completo = self.all_done()
        extra = self.award_day() if completo and not self.state.get("bonus_dia") else ""
        path = self.make_report()
        if not path:
            return
        self.state["relatorio_gerado"] = True
        self.save()
        self.avisar_lider("Caixa: fim do expediente", "Relatório do dia gerado%s." % ("" if completo else ". Ficaram tarefas sem fazer"), 3, "horarios")
        mandar = bool(self.cfg.get("email_ativo")) and envio is not None
        if mandar:
            self.queue_email(path, self.state)
        fim = " e enviado por e-mail" if mandar else ""
        if not self.avisa_pc("horarios"):
            return          # o relatório já foi gerado (e enviado); só o cartão na tela fica de fora
        if completo and extra and self.avisa_pc("frases"):
            self.celebrate("Expediente completo!", "Tudo feito hoje. Parabéns! O relatório foi gerado%s." % fim + extra)
        elif completo:
            self.report_card(path, "Fim do expediente", "Parabéns pelo dia! O relatório foi gerado%s." % fim)
        else:
            self.report_card(path, "Fim do expediente", "O relatório do dia foi gerado%s. Veja o que ficou pendente." % fim)

    # ---- envio do relatório por e-mail (em segundo plano, com nova tentativa)
    def queue_email(self, path, state):
        try:
            dia = dt.date.fromisoformat(state["date"]).strftime("%d/%m/%Y")
        except Exception:
            dia = state.get("date", "")
        assunto = (self.cfg.get("email_assunto") or "Relatório do Caixa - {data}").replace("{data}", dia) \
            .replace("{loja}", self.cfg.get("nome_loja", ""))
        try:
            corpo = relatorio.resumo_texto(state, self.cfg)
        except Exception:
            log("resumo: " + traceback.format_exc())
            corpo = "Segue em anexo o relatório do caixa de %s." % dia
        with self.envio_lock:
            lst = load_json(ENVIOS_FILE, [])
            if not isinstance(lst, list):
                lst = []
            lst = [x for x in lst if x.get("path") != path]
            lst.append({"path": path, "assunto": assunto, "corpo": corpo, "tent": 0, "prox": 0})
            save_json(ENVIOS_FILE, lst)
        self.process_envios()

    def process_envios(self):
        if envio is None or self.envio_busy or not self.cfg.get("email_ativo"):
            return
        with self.envio_lock:
            lst = load_json(ENVIOS_FILE, [])
        if not isinstance(lst, list) or not lst:
            return
        self.envio_busy = True
        threading.Thread(target=self._envio_worker, args=(dict(self.cfg), lst), daemon=True).start()

    def _envio_worker(self, cfg, lst):
        sent, upd = set(), {}
        try:
            for it in lst:
                if it.get("prox", 0) > time.time():
                    continue
                try:
                    envio.enviar(cfg, it["assunto"], it["corpo"], [it["path"]])
                    sent.add(it["path"])
                    self.cmd_q.put(("info", "E-mail enviado", "Relatório enviado: " + os.path.basename(it["path"])))
                except Exception as e:
                    msg = envio.erro_amigavel(e)
                    it["tent"] = it.get("tent", 0) + 1
                    it["prox"] = time.time() + 600
                    it["erro"] = msg
                    log("email tentativa %d: %s | %r" % (it["tent"], msg, e))
                    if it["tent"] == 1:
                        self.cmd_q.put(("info", "E-mail não enviado", msg + " Vou tentar de novo sozinho."))
                    if it["tent"] >= 72:         # cerca de 12 horas
                        sent.add(it["path"])
                        self.cmd_q.put(("info", "E-mail desistido", "Não consegui enviar o relatório %s. Envie à mão." % os.path.basename(it["path"])))
                    else:
                        upd[it["path"]] = it
            with self.envio_lock:
                cur = load_json(ENVIOS_FILE, [])
                out = [upd.get(x["path"], x) for x in (cur if isinstance(cur, list) else []) if x.get("path") not in sent]
                save_json(ENVIOS_FILE, out)
        except Exception:
            log("envio_worker: " + traceback.format_exc())
        finally:
            self.envio_busy = False

    def startup_tasks(self):
        """Ao abrir o app: gera o relatório de um dia que ficou sem (computador desligado) e reenvia e-mails pendentes."""
        try:
            if self.catchup and relatorio is not None and self.cfg.get("gerar_relatorio_no_fim", True):
                prev, self.catchup = self.catchup, None
                path = relatorio.gerar(prev, self.cfg, self.reports_folder(), BASE)
                self.save()                       # grava o estado de hoje por cima do dia antigo
                if path:
                    if self.cfg.get("email_ativo") and envio is not None:
                        self.queue_email(path, prev)
                    self.report_card(path, "Relatório do dia anterior", "O dia %s ficou sem relatório; gerei agora." % prev.get("date", ""))
        except Exception:
            log("catchup: " + traceback.format_exc())
        self.process_envios()

    def on_message(self, c):
        if c[0] == "remoto":
            try:
                self.merge_remoto(c[1], c[2], c[3])
            except Exception:
                log("remoto: " + traceback.format_exc())
        elif c[0] == "loja_arquivo":
            if c[2]:
                self.conectar_loja(c[1], False)
                self.show("Conectado", "Este computador entrou na loja pelo arquivo loja.txt.", "tag", 9000, True)
            else:
                self.open_wizard()
        elif c[0] == "config_remota":
            try:
                self.config_remota(c[1])
            except Exception:
                log("config_remota: " + traceback.format_exc())
        elif c[0] == "pedidos":
            self.on_pedidos(c[1], c[2])
        elif c[0] == "servidor_achado":
            if self.cfg.get("modo_cliente") and "http://" + c[1] != self.cfg.get("nuvem_url"):
                self.cfg["nuvem_url"] = "http://" + c[1]
                save_json(CONFIG_FILE, self.cfg)
                log("servidor principal agora em %s" % c[1])
        elif c[0] == "agenda_remota":
            try:
                self.ag_remota(c[1])
            except Exception:
                log("agenda_remota: " + traceback.format_exc())
        elif c[0] == "validacoes":
            try:
                self.on_validacoes(c[1], c[2])
            except Exception:
                log("validacoes: " + traceback.format_exc())
        elif c[0] == "info":
            self.show(c[1], c[2], "tag", 14000, True)

    # ---- trocar quem está no caixa
    def open_switch(self):
        emps = self.funcionarios()
        if not emps:
            self.show("Funcionários", "Nenhum funcionário cadastrado. Cadastre em Configurações > Funcionários.", "tag", 10000, True)
            return
        w = tk.Toplevel(self.root)
        w.title("Quem está no caixa?")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.geometry("+%d+%d" % (max(60, self.root.winfo_screenwidth() // 2 - 180), 120))
        tk.Label(w, text="Quem está no caixa agora?", font=(FONT, 13, "bold"), bg=BG, fg=INK).pack(padx=24, pady=(18, 8), anchor="w")
        var = tk.StringVar(value=self.state.get("func_manual") or "")
        tk.Radiobutton(w, text="Automático (pelo horário de cada um)", variable=var, value="", bg=BG, font=(FONT, 11),
                       activebackground=BG, anchor="w").pack(fill="x", padx=24)
        for e in emps:
            tk.Radiobutton(w, text=e["nome"], variable=var, value=e["id"], bg=BG, font=(FONT, 11),
                           activebackground=BG, anchor="w").pack(fill="x", padx=24)

        def ok():
            self.set_func_manual(var.get() or None)
            w.destroy()
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", padx=24, pady=16)
        Btn(row, text="OK", command=ok, bg=BLUE, fg="#FFFFFF", relief="flat", font=(FONT, 11, "bold"), padx=22, pady=5,
                  cursor="hand2").pack(side="right")
        Btn(row, text="Cancelar", command=w.destroy, relief="flat", font=(FONT, 10), padx=12, pady=5,
                  cursor="hand2").pack(side="right", padx=8)

    # ---- horário só de hoje (campanha, dia diferente) sem mexer na configuração geral
    # ---- agenda: entregas, condicionais, atendimentos, lembretes e avisos para um dia e hora
    def ag_gravar(self, it):
        """Guarda o item (aqui, nos outros computadores e no celular)."""
        it["mod"] = int(time.time() * 1000)
        self.agenda = agenda.limpar(agenda.mesclar(self.agenda, [it]))
        save_json(AGENDA_FILE, self.agenda)
        if self.nuvem is not None and self.nuvem.ativo():
            self.nuvem.escrever([("agenda/" + it["id"], it)])
        self.sync_soon()

    def ag_remota(self, dados):
        if agenda is None or not isinstance(dados, dict):
            return
        antes = json.dumps(self.agenda, sort_keys=True)
        ids_antes = {x["id"] for x in self.agenda}
        prev = {x["id"]: x for x in self.agenda}
        novo = agenda.limpar(agenda.mesclar(self.agenda, list(dados.values())))
        if json.dumps(novo, sort_keys=True) == antes:
            return
        self.agenda = novo
        save_json(AGENDA_FILE, self.agenda)
        self.sync_soon()
        self.ag_atualizar_janela()
        novos = [it for it in novo if it["id"] not in ids_antes]
        for it in novos:
            self.auto_imprimir(it)
        if self.bridge and self.nuvem is not None:         # repassa para a outra sincronização (rede da loja <-> internet)
            self.nuvem.escrever([("agenda/" + it["id"], it) for it in novo if prev.get(it["id"]) != it][-60:])

    def pedido_agenda(self, p):
        """Item novo ou 'feito' vindo do celular. O id vem do pedido, então vários computadores chegam ao mesmo resultado."""
        if agenda is None:
            return False
        try:
            if p.get("op") == "apagar":
                it = next((x for x in self.agenda if x["id"] == str(p.get("id"))), None)
                if not it or it.get("apagado"):
                    return False
                self.ag_fechar(it["id"])
                it = dict(it, apagado=True, mod=int(p.get("ts", 0)) or int(time.time() * 1000))
                self.agenda = agenda.mesclar(self.agenda, [it])
            elif p.get("op") == "editar":
                velho = next((x for x in self.agenda if x["id"] == str(p.get("id"))), None)
                if not velho or velho.get("apagado"):
                    return False
                i = dict(p.get("item") or {})
                i["data"] = i.get("data") or velho["data"]
                novo = self.item_busca(i, velho["id"]) if velho.get("tipo") == agenda.BUSCAR else self.item_entrega(i, velho["id"])
                novo["feito"] = velho.get("feito", 0)
                novo["mod"] = int(p.get("ts", 0)) or int(time.time() * 1000)
                self.ag_fechar(velho["id"])
                self.ag_est.pop(velho["id"], None)
                it = novo
                self.agenda = agenda.mesclar(self.agenda, [it])
            elif p.get("op") == "feito":
                it = next((x for x in self.agenda if x["id"] == str(p.get("id"))), None)
                if not it or it.get("feito"):
                    return False
                it = dict(it, feito=float(p.get("ts", 0)) / 1000.0 or time.time(), mod=int(p.get("ts", 0)) or int(time.time() * 1000))
                self.agenda = agenda.mesclar(self.agenda, [it])
            else:
                i = p.get("item") or {}
                iid = "a" + re.sub(r"[^A-Za-z0-9]", "", str(p.get("pid", "")))[-9:]
                if any(x["id"] == iid for x in self.agenda):
                    return False
                if i.get("tipo") == agenda.BUSCAR:
                    it = self.item_busca(i, iid)
                elif i.get("tipo") in agenda.TIPOS_ENTREGA:
                    it = self.item_entrega(i, iid)
                else:
                    it = agenda.criar(agenda.parse_data(i.get("data", "")), agenda.parse_hora(i.get("hora", "")), i.get("tipo", "Aviso"),
                                      i.get("titulo", ""), i.get("detalhe", ""), int(i.get("antes", 0) or 0), id_=iid,
                                      extra={"cliente": str(i.get("cliente") or "")[:80], "telefone": agenda.limpa_tel(i.get("telefone", ""))} if i.get("tipo") in agenda.TIPOS_CLIENTE else None)
                it["mod"] = int(p.get("ts", 0)) or it["mod"]
                self.agenda = agenda.mesclar(self.agenda, [it])
        except Exception as e:
            log("pedido agenda: %r" % (e,))
            if isinstance(e, ValueError):
                i = p.get("item") or {}
                try:
                    self.show("Pedido NÃO aceito", "%s (%s): %s. Peça para %s agendar de novo." % (i.get("cliente", "?"), i.get("tipo", ""), e, i.get("vendedor") or "a vendedora"), "tag", 20000, True)
                    self.avisar_lider("Pedido de agendamento recusado", "%s: %s" % (i.get("cliente", "?"), e), 4, "agenda")
                except Exception:
                    pass
            return False
        try:
            dup = self.achar_duplicado(it)
            if dup and p.get("op") not in ("feito", "apagar", "editar"):
                self.show("Possível agendamento repetido", "%s já tinha %s para %s. Confira na Agenda e exclua um dos dois se for o caso." % (it.get("cliente", ""), dup.get("tipo", ""), dup["data"][8:10] + "/" + dup["data"][5:7]), "tag", 15000, True)
        except Exception:
            pass
        save_json(AGENDA_FILE, self.agenda)
        if self.nuvem is not None and self.nuvem.ativo():
            self.nuvem.escrever([("agenda/" + it["id"], it)])
        self.sync_soon()
        self.ag_atualizar_janela()
        if p.get("op") not in ("feito", "apagar", "editar"):
            self.auto_imprimir(it, recente=False)       # imprime mesmo que o pedido tenha chegado com o computador desligado
        return True

    def achar_duplicado(self, it):
        """Outro agendamento vivo do mesmo cliente (telefone igual, ou mesmo nome) no mesmo dia e tipo."""
        if not it or it.get("tipo") not in (list(agenda.TIPOS_ENTREGA) + [agenda.BUSCAR]):
            return None
        tel = agenda.limpa_tel(it.get("telefone", ""))
        nome = agenda.chave_bairro(str(it.get("cliente", "")))
        for x in agenda.da_data(self.agenda, it["data"]):
            if x["id"] == it["id"] or x.get("tipo") != it.get("tipo"):
                continue
            t2 = agenda.limpa_tel(x.get("telefone", ""))
            if (tel and t2 and tel == t2) or (nome and nome == agenda.chave_bairro(str(x.get("cliente", "")))):
                return x
        return None

    def lista_vendedores(self):
        """Nomes de vendedores guardados (cadastrados + os que já agendaram), sem repetir."""
        vistos, out = set(), []
        for n in list(self.cfg.get("vendedores_entrega") or []) + [f.get("nome", "") for f in self.cfg.get("funcionarios", [])]:
            n = str(n or "").strip()
            k = agenda.chave_bairro(n) if agenda else n.lower()
            if n and k not in vistos:
                vistos.add(k)
                out.append(n)
        return sorted(out, key=lambda x: x.lower())

    def entregas_cfg(self):
        return {"janelas": list(self.cfg.get("janelas_entrega") or []), "dias": list(self.cfg.get("dias_entrega") or []),
                "vendedores": self.lista_vendedores(),
                "bairros_extra": [dict(e) for e in (self.cfg.get("bairros_extra") or []) if isinstance(e, dict) and e.get("bairro")],
                "ruas": [[r["rua"], r.get("bairro", ""), r.get("cep", "")] for r in sorted(self.ruas_lista(), key=lambda r: (-int(r.get("n", 1)), r["rua"]))[:400]]}

    def ruas_todas(self):
        """Ruas da loja (já usadas/cadastradas, u=1) + base de Valadares (u=0), prontas para sugerir."""
        if getattr(self, "_ruas_todas", None) is None or getattr(self, "_ruas_n", -1) != len(self.ruas_lista()):
            base = []
            try:
                pasta = rede_local.pasta_pagina() if rede_local else os.path.join(os.path.dirname(os.path.abspath(__file__)), "lider")
                base = load_json(os.path.join(pasta, "ruas_base.json"), [])
            except Exception:
                log("ruas_base: " + traceback.format_exc())
            tudo = [{"rua": r["rua"], "bairro": r.get("bairro", ""), "cep": r.get("cep", ""), "u": 1, "n": int(r.get("n", 1))} for r in self.ruas_lista()]
            tudo += [{"rua": x[0], "bairro": x[1], "cep": x[2] if len(x) > 2 else "", "u": 0, "n": 0} for x in base if isinstance(x, list) and len(x) >= 2]
            for r in tudo:
                r["_k"] = agenda.chave_bairro(r["rua"])
            self._ruas_todas, self._ruas_n = tudo, len(self.ruas_lista())
        return self._ruas_todas

    def ruas_lista(self):
        """Cadastro de ruas já usadas nas entregas (rua, bairro, CEP): sugere e preenche na próxima vez."""
        if getattr(self, "_ruas", None) is None:
            self._ruas = [r for r in load_json(RUAS_FILE, []) if isinstance(r, dict) and r.get("rua")]
            if not self._ruas and agenda is not None:                        # primeira vez: aproveita o que já está na agenda
                try:
                    for x in self.agenda:
                        if x.get("tipo") in agenda.TIPOS_ENTREGA and x.get("endereco") and x.get("bairro"):
                            d = agenda.parse_endereco(x["endereco"]) if not x.get("numero") else {"rua": x["endereco"], "numero": x["numero"]}
                            if d.get("rua") and d.get("numero"):
                                self.aprender_rua(d["rua"], x["bairro"], x.get("cep", ""), salvar=False)
                    save_json(RUAS_FILE, self._ruas)
                except Exception:
                    log("ruas seed: " + traceback.format_exc())
        return self._ruas

    def aprender_rua(self, rua, bairro, cep="", salvar=True):
        rua = agenda.titulo(rua) if rua == rua.lower() else str(rua).strip()
        if len(rua) < 3:
            return
        lista = self.ruas_lista() if salvar else (self._ruas if getattr(self, "_ruas", None) is not None else [])
        chave = agenda.chave_bairro(rua) + "|" + agenda.chave_bairro(bairro)
        for r in lista:
            if agenda.chave_bairro(r["rua"]) + "|" + agenda.chave_bairro(r.get("bairro", "")) == chave:
                r["n"] = int(r.get("n", 1)) + 1
                if cep and not r.get("cep"):
                    r["cep"] = cep
                break
        else:
            lista.append({"rua": rua, "bairro": str(bairro or "").strip(), "cep": cep or "", "n": 1})
        if len(lista) > 1500:
            lista.sort(key=lambda r: -int(r.get("n", 1)))
            del lista[1500:]
        if salvar:
            save_json(RUAS_FILE, lista)

    def todos_bairros(self):
        """[(nome, info|None)] da tabela de rotas + bairros guardados (sem região)."""
        vistos, out = set(), []
        for b in bairros().values():
            if b["bairro"] not in vistos:
                vistos.add(b["bairro"])
                out.append((b["bairro"], b))
        for e in self.cfg.get("bairros_extra") or []:
            if isinstance(e, dict) and e.get("bairro") and e["bairro"] not in vistos:
                vistos.add(e["bairro"])
                out.append((e["bairro"], None))
        return sorted(out, key=lambda x: agenda.chave_bairro(x[0]))

    def aprender_entrega(self, it):
        """Guarda o vendedor, o bairro e a rua novos (que ainda não estavam nas listas) para sugerir da próxima vez."""
        try:
            if it.get("numero") and it.get("endereco"):
                self.aprender_rua(it["endereco"], it.get("bairro", ""), it.get("cep", ""))
        except Exception:
            log("aprender_rua: " + traceback.format_exc())
        try:
            novo = {}
            v = str(it.get("vendedor") or "").strip()
            if v and agenda.chave_bairro(v) not in {agenda.chave_bairro(x) for x in self.lista_vendedores()}:
                novo["vendedores_entrega"] = list(self.cfg.get("vendedores_entrega") or []) + [v]
            b = str(it.get("bairro") or "").strip()
            extras = list(self.cfg.get("bairros_extra") or [])
            if b and agenda.chave_bairro(b) not in bairros() and agenda.chave_bairro(b) not in {agenda.chave_bairro(e.get("bairro", "")) for e in extras if isinstance(e, dict)}:
                novo["bairros_extra"] = extras + [{"bairro": b}]
            if novo:
                self.apply_config(dict(self.cfg, **novo))
        except Exception:
            log("aprender_entrega: " + traceback.format_exc())

    def campos_pagto(self, i, obrigatorio):
        """Pagamento e presente de uma entrega/retirada: devolve (campos do item, linhas do detalhe). Valida a mesma coisa que a página do celular."""
        def pega(k):
            return str(i.get(k) or "").strip()
        pago = ("Sim" if pega("pago").lower().startswith("s") else "Não") if pega("pago") else ""
        if obrigatorio and not pago:
            raise ValueError("falta se já está pago")
        forma = pega("pagamento")[:60]
        if pago == "Sim" and not forma:
            raise ValueError("falta como foi o pagamento")
        troco, troco_para = "", ""
        if pago == "Não" and "dinheiro" in forma.lower():
            troco = "Sim" if pega("troco").lower().startswith("s") else ("Não" if pega("troco") else "")
            if troco == "Sim":
                troco_para = pega("troco_para")[:20]
        presente = "Sim" if pega("presente").lower().startswith("s") else "Não"
        campos = {"pago": pago, "pagamento": forma, "troco": troco, "troco_para": troco_para, "presente": presente}
        vis = dict(campos, tipo=i.get("tipo"))
        linhas = []
        if pago:
            linhas.append("Pagamento: " + (agenda.texto_pagamento(vis) or "-") + ((" - " + agenda.texto_troco(vis)) if agenda.texto_troco(vis) else ""))
        if presente == "Sim":
            linhas.append("PRESENTE: embalar para presente")
        return campos, linhas

    def item_entrega(self, i, iid=None):
        """Entrega / condicional / troca pedida pelo vendedor. Valida tudo de novo aqui (a página já validou, mas o celular não é de confiança)."""
        def pega(k):
            return str(i.get(k) or "").strip()
        for k, rot in (("cliente", "nome do cliente"), ("endereco", "endereço"), ("bairro", "bairro"), ("telefone", "telefone"), ("vendedor", "vendedor"), ("janela", "horário")):
            if not pega(k):
                raise ValueError("falta " + rot)
        data = agenda.parse_data(pega("data"))
        try:
            janela = agenda.parse_janela(pega("janela"))
            if janela != agenda.QUALQUER and janela not in (self.cfg.get("janelas_entrega") or []):
                janela = agenda.parse_hora(pega("janela").split("-")[0])        # horário fora das janelas: vale como horário específico
        except ValueError:
            janela = agenda.parse_hora(pega("janela"))                         # horário específico (ex.: 14:30)
        if dt.datetime.strptime(data, "%Y-%m-%d").weekday() not in (self.cfg.get("dias_entrega") or []):
            raise ValueError("dia sem entregas")
        tel = agenda.limpa_tel(pega("telefone"))
        if len(tel) < 10 or len(tel) > 11:
            raise ValueError("telefone inválido")
        tel_fmt = "(%s) %s-%s" % (tel[:2], tel[2:-4], tel[-4:])
        cep = re.sub(r"\D", "", pega("cep"))
        if cep and len(cep) != 8:
            raise ValueError("CEP inválido")
        b = bairros().get(agenda.chave_bairro(pega("bairro")))
        nome_b = b["bairro"] if b else next((e["bairro"] for e in (self.cfg.get("bairros_extra") or []) if isinstance(e, dict)
                                             and agenda.chave_bairro(e.get("bairro", "")) == agenda.chave_bairro(pega("bairro"))), pega("bairro"))
        tipo = i["tipo"]
        det = ["Cliente: %s - Tel: %s" % (pega("cliente"), tel_fmt),
               "Endereço: %s" % pega("endereco")] + (["Número: %s" % pega("numero")] if pega("numero") else []) + (["Complemento: %s" % pega("complemento")] if pega("complemento") else []) + [
               "Bairro: %s%s" % (nome_b, (" (Região %d, %s, ~%s)" % (b["zona"], b["dist"], b["tempo"])) if b else " (fora da tabela de rotas)")]
        if cep:
            det.append("CEP: %s-%s" % (cep[:5], cep[5:]))
        if pega("referencia"):
            det.append("Referência: %s" % pega("referencia"))
        pg, linhas_pg = self.campos_pagto(i, tipo == "Entrega")
        det += linhas_pg
        if pega("detalhe"):
            det.append("Obs.: %s" % pega("detalhe"))
        det.append("Vendedor: %s - Horário: %s" % (pega("vendedor"), janela.replace("-", " às ")))
        primeira = sorted(str(j).split("-")[0] for j in (self.cfg.get("janelas_entrega") or ["09:00-11:00"]))[0]
        it = agenda.criar(data, agenda.janela_inicio(janela, primeira), tipo, "%s - %s (%s)" % (tipo, pega("cliente"), nome_b), "\n".join(det)[:800],
                          0 if janela == agenda.QUALQUER else int(self.cfg.get("entrega_antes", 15) or 0), id_=iid,
                          extra={"cliente": pega("cliente"), "bairro": nome_b, "endereco": pega("endereco"), "numero": pega("numero")[:60], "complemento": pega("complemento")[:80], "referencia": pega("referencia"),
                                 "obs": pega("detalhe"), "cep": cep, "telefone": tel_fmt, "vendedor": pega("vendedor"),
                                 "janela": janela, "zona": b["zona"] if b else "", "tempo": b["tempo"] if b else "", **pg})
        try:
            if pega("rua_alt"):                              # nome antigo/novo da mesma rua: vira outra entrada no cadastro (mesmo bairro e CEP)
                self.aprender_rua(pega("rua_alt"), nome_b, cep)
                self.aprender_rua(pega("endereco"), nome_b, cep)
        except Exception:
            log("rua_alt: " + traceback.format_exc())
        self.aprender_entrega(it)
        return it

    def item_busca(self, i, iid=None):
        """'Vem buscar': cliente, quem vem pegar, se já está pago e como foi o pagamento. Sem endereço."""
        def pega(k):
            return str(i.get(k) or "").strip()
        for k, rot in (("cliente", "nome do cliente"), ("vendedor", "vendedor"), ("pago", "se já está pago")):
            if not pega(k):
                raise ValueError("falta " + rot)
        data = agenda.parse_data(pega("data")) if pega("data") else today()      # sem dia marcado: vale o dia em que foi lançado
        janela = agenda.QUALQUER                                                # quem busca vem quando puder
        pg, linhas_pg = self.campos_pagto(dict(i, tipo=agenda.BUSCAR), True)
        tel = agenda.limpa_tel(pega("telefone"))
        if tel and not (10 <= len(tel) <= 11):
            raise ValueError("telefone inválido")
        tel_fmt = ("(%s) %s-%s" % (tel[:2], tel[2:-4], tel[-4:])) if tel else ""
        quem = pega("quem_busca") or "a própria cliente"
        det = ["Cliente: %s%s" % (pega("cliente"), (" - Tel: " + tel_fmt) if tel_fmt else ""),
               "Quem vem buscar: %s" % quem,
               ] + linhas_pg
        if pega("detalhe"):
            det.append("Obs.: %s" % pega("detalhe"))
        det.append("Vendedor: %s - Horário: %s" % (pega("vendedor"), janela.replace("-", " às ")))
        primeira = sorted(str(j).split("-")[0] for j in (self.cfg.get("janelas_entrega") or ["09:00-11:00"]))[0]
        return agenda.criar(data, agenda.janela_inicio(janela, primeira), agenda.BUSCAR, "Vem buscar - %s (%s)" % (pega("cliente"), quem), "\n".join(det)[:800],
                            0 if janela == agenda.QUALQUER else int(self.cfg.get("entrega_antes", 15) or 0), id_=iid,
                            extra={"cliente": pega("cliente"), "bairro": "Retirada na loja", "obs": pega("detalhe"), "telefone": tel_fmt,
                                   "vendedor": pega("vendedor"), "janela": janela, "quem_busca": quem, **pg})

    def ag_imprimir(self, it):
        """Imprime o endereço da entrega na impressora térmica (Epson TM-T20x)."""
        try:
            import impressao
            col = self.cfg.get("impressora_colunas", 48)
            if it.get("tipo") in agenda.LEMBRETES:
                cupom, rot, ok = impressao.montar_lembrete(it, col), "Lembrete", "Lembrete"
            elif it.get("tipo") == agenda.BUSCAR:
                cupom, rot, ok = impressao.montar_retirada(it, col), "Entrega", "Endereço"
            else:
                cupom, rot, ok = impressao.montar_endereco(it, col), "Entrega", "Endereço"
            alvo = impressao.enviar(self.cfg.get("impressora", ""), cupom, rot)
            self.show("Impressão", "%s enviado para %s." % (ok, alvo), "joy", 3500, True)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Não consegui imprimir", str(e))

    def auto_imprimir(self, it, recente=True, tentativa=1):
        """Impressão automática do endereço quando o vendedor agenda (só no computador onde isso está ligado)."""
        busca = it.get("tipo") == (agenda.BUSCAR if agenda else "")
        if not self.cfg.get("imprimir_auto") or (it.get("tipo") not in (agenda.TIPOS_ENTREGA if agenda else []) and not busca) or (not busca and not it.get("endereco")):
            return
        if it["id"] in self.impressos or it.get("apagado") or it.get("feito"):
            return
        if str(it.get("data", "")) < today():
            return                         # agendamento de dia que já passou (ex.: pedidos antigos ao instalar num computador novo): não imprime
        if recente and time.time() * 1000 - int(it.get("mod", 0)) > 15 * 60 * 1000:
            return                         # item antigo (sincronização ao abrir o programa): não imprime de novo
        self.impressos.add(it["id"])
        save_json(IMPRESSOS_FILE, sorted(self.impressos)[-500:])
        dados = dict(it)
        colunas, nome = self.cfg.get("impressora_colunas", 48), self.cfg.get("impressora", "")

        def trabalho():
            try:
                import impressao
                if dados.get("tipo") == agenda.BUSCAR:
                    impressao.enviar(nome, impressao.montar_retirada(dados, colunas), "Retirada")
                else:
                    impressao.enviar(nome, impressao.montar_endereco(dados, colunas), "Entrega")
                self.root.after(0, lambda: self.show("Impresso", "%s - %s (%s)" % (dados["tipo"], dados.get("cliente", ""), dados.get("bairro", "")), "joy", 5000, True))
            except Exception as e:
                msg = str(e)
                if tentativa < 3:                        # impressora desligada/sem papel: tenta de novo em 1 minuto, até 3 vezes
                    def de_novo():
                        self.impressos.discard(dados["id"])
                        self.auto_imprimir(dados, recente=False, tentativa=tentativa + 1)
                    self.root.after(0, lambda: self.show("Impressora não respondeu", "%s. Vou tentar de novo em 1 minuto (%d de 3)." % (msg, tentativa), "tag", 8000, True))
                    self.root.after(60000, de_novo)
                else:
                    self.root.after(0, lambda: self.show("Não consegui imprimir", "%s. Use \"Imprimir\" na Agenda quando a impressora estiver pronta." % msg, "tag", 15000, True))
        threading.Thread(target=trabalho, daemon=True).start()

    def ag_whatsapp(self, it):
        link = agenda.link_whatsapp(it, self.cfg.get("nome_loja") or "Spaço Pés")
        if not link:
            raise ValueError("Esse item não tem telefone válido.")
        import webbrowser
        webbrowser.open(link)

    def ag_imprimir_roteiro(self, iso):
        try:
            import impressao
            alvo = impressao.enviar(self.cfg.get("impressora", ""), impressao.montar_roteiro(agenda.roteiro_texto(self.agenda, iso), self.cfg.get("impressora_colunas", 48)), "Roteiro")
            self.show("Impressão", "Roteiro enviado para %s." % alvo, "joy", 3500, True)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Não consegui imprimir", str(e))

    def ag_imprimir_lembretes_dia(self, iso):
        itens = sorted([x for x in self.agenda if x.get("tipo") in agenda.LEMBRETES and not x.get("apagado") and x.get("data") == iso],
                       key=lambda x: x.get("hora", ""))
        try:
            import impressao
            alvo = impressao.enviar(self.cfg.get("impressora", ""), impressao.montar_lembretes_dia(itens, iso, self.cfg.get("impressora_colunas", 48)), "Lembretes")
            self.show("Impressão", "%d lembrete(s) enviados para %s." % (len(itens), alvo), "joy", 3500, True)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Não consegui imprimir", str(e))

    def ag_fechar(self, iid):
        e = self.ag_est.get(iid)
        if e and e.get("pop") and not e["pop"].closed:
            e["pop"].close()
        if e:
            e["pop"] = None

    def ag_feito(self, iid):
        it = next((x for x in self.agenda if x["id"] == iid), None)
        if it:
            self.ag_fechar(iid)
            self.ag_gravar(dict(it, feito=time.time()))
            self.ag_atualizar_janela()

    def ag_adiar(self, iid):
        e = self.ag_est.setdefault(iid, {"next": 0, "pre": False, "n": 0, "pop": None})
        e["next"] = time.time() + self.cfg.get("adiar_minutos", 5) * 60
        self.ag_fechar(iid)

    def min_para(self, it):
        """Minutos que faltam de verdade para o horário do item (nunca negativo)."""
        try:
            alvo = dt.datetime.strptime(it["data"] + " " + it["hora"], "%Y-%m-%d %H:%M")
            return max(0, int(round((alvo - dt.datetime.now()).total_seconds() / 60.0)))
        except Exception:
            return int(it.get("antes", 0))

    def ag_mostrar(self, it, pre=False, atraso=0.0):
        e = self.ag_est[it["id"]]
        self.ag_fechar(it["id"])
        corpo_completo = it["titulo"] + ("\n" + it["detalhe"] if it.get("detalhe") else "")
        # na tela do caixa só o essencial (nome e hora); o texto completo continua indo para o celular do líder
        if it.get("tipo") == agenda.BUSCAR:
            corpo = "%s\nQuem busca: %s · %s" % (it.get("cliente") or it["titulo"], it.get("quem_busca") or "a própria cliente", agenda.resumo_pagamento(it))
        elif it.get("tipo") in agenda.TIPOS_ENTREGA:
            corpo = (it.get("cliente") or it["titulo"]) + (("\n" + it["bairro"]) if it.get("bairro") else "") + (("  ·  " + it["vendedor"]) if it.get("vendedor") else "")
        else:
            corpo = it["titulo"]
        iid = it["id"]
        hora_txt = "qualquer horário" if agenda.e_qualquer(it.get("janela")) else it["hora"]
        # celular primeiro: vale a escolha "Enviar avisos para o celular", mesmo com a tela do computador sem avisos
        if pre:
            self.avisar_lider("Agenda: %s" % it["tipo"], "Daqui a %d min (%s): %s" % (self.min_para(it), it["hora"], corpo_completo), 3, "agenda")
        elif e["n"] == 1:
            self.avisar_lider("Agenda: %s agora" % it["tipo"], corpo_completo, 4, "agenda")
        if not self.avisa_pc("agenda"):
            return
        if pre:
            self.beep(0)
            e["pop"] = self.card("br", 340, ROXO if it.get("janela") else BLUE, "#FFFFFF", "Daqui a %d min · %s · %s" % (self.min_para(it), it["tipo"], hora_txt), corpo,
                                 [("Ok", None), ("Já fiz", lambda: self.ag_feito(iid))], text_size=12)
            return
        cor = RED if atraso >= 15 else (ROXO if it.get("janela") else PINK)
        if atraso >= 15:
            self.alarm(2)
        else:
            self.alarm(1)
        botoes = [("Feito", lambda: self.ag_feito(iid)), ("Adiar %d min" % self.cfg.get("adiar_minutos", 5), lambda: self.ag_adiar(iid))]
        if it.get("endereco") or it.get("tipo") == agenda.BUSCAR:
            botoes.insert(1, ("Imprimir", lambda: (self.ag_imprimir(it), self.ag_adiar(iid))))
        e["pop"] = self.card("br", 340, cor, "#FFFFFF", "%s · %s%s" % (it["tipo"], hora_txt, " (atrasado %d min)" % int(atraso) if atraso >= 2 else ""), corpo,
                             botoes, text_size=12)
        if atraso >= 15:
            self.root.after(0, lambda: self.edge_flash(cor, 2500))

    def backup_diario(self):
        """Uma cópia por dia dos arquivos de dados em <pasta do programa>/backups/AAAA-MM-DD (guarda 14 dias)."""
        hoje = today()
        if getattr(self, "_bk_dia", "") == hoje:
            return
        self._bk_dia = hoje
        try:
            destino = os.path.join(BASE, "backups", hoje)
            if not os.path.isdir(destino):
                os.makedirs(destino, exist_ok=True)
            for arq in (CONFIG_FILE, STATE_FILE, AGENDA_FILE, PLACAR_FILE, RUAS_FILE):
                if os.path.exists(arq):
                    shutil.copyfile(arq, os.path.join(destino, os.path.basename(arq)))
            raiz = os.path.join(BASE, "backups")
            for nome in sorted(os.listdir(raiz))[:-14]:
                shutil.rmtree(os.path.join(raiz, nome), ignore_errors=True)
        except Exception:
            log("backup diario: " + traceback.format_exc())

    def checar_versao(self):
        """Pergunta ao GitHub se existe versão mais nova e avisa uma vez por versão (o exe se instala sozinho ao abrir)."""
        atual = versao_atual()
        if not atual:
            return

        def trabalho():
            try:
                import urllib.request
                req = urllib.request.Request("https://api.github.com/repos/spacopesadm/caixa/releases/latest",
                                             headers={"User-Agent": "PainelDoCaixa", "Accept": "application/vnd.github+json"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    nova = int(str(json.loads(r.read().decode("utf-8")).get("tag_name", "v0")).lstrip("v"))
                if nova > atual and nova != getattr(self, "versao_avisada", 0):
                    self.versao_avisada = nova

                    def mostrar():
                        import webbrowser
                        self.card("br", 340, BLUE, "#FFFFFF", "Nova versão do painel", "Versão %d disponível (você está na %d). Baixe, dê dois cliques e pronto: ele se atualiza sozinho." % (nova, atual),
                                  [("Baixar", lambda: webbrowser.open("https://github.com/spacopesadm/caixa/releases/latest/download/PainelDoCaixa.exe")), ("Depois", None)], text_size=12)
                    self.root.after(0, mostrar)
            except Exception:
                pass
        threading.Thread(target=trabalho, daemon=True).start()
        self.root.after(6 * 3600 * 1000, self.checar_versao)

    def tick_pendencias(self):
        """Entregas/retiradas de dias anteriores que ninguém marcou como feitas: um resumo de tempos em tempos (não some sozinho)."""
        if time.time() < getattr(self, "pend_next", 0):
            return
        if not self.avisa_pc("agenda"):
            self.pend_next = time.time() + 300
            return
        hoje = dt.date.today()
        limite = (hoje - dt.timedelta(days=7)).isoformat()
        tipos = list(agenda.TIPOS_ENTREGA) + [agenda.BUSCAR]
        antigos = [x for x in agenda.vivos(self.agenda) if limite <= x["data"] < hoje.isoformat() and not x.get("feito") and x.get("tipo") in tipos]
        if not antigos:
            self.pend_next = time.time() + 600
            return
        antigos.sort(key=lambda x: x["data"])
        self.pend_next = time.time() + max(15, int(self.cfg.get("qualquer_repetir_minutos", 120))) * 60
        nomes = ["%s (%s/%s)" % ((x.get("cliente") or x["titulo"])[:22], x["data"][8:10], x["data"][5:7]) for x in antigos[:4]]
        txt = ", ".join(nomes) + (" e mais %d" % (len(antigos) - 4) if len(antigos) > 4 else "")
        self.alarm(1)
        self.card("br", 340, PINK, "#FFFFFF", "%d pendente(s) de dias anteriores" % len(antigos), txt,
                  [("Abrir Agenda", self.open_agenda), ("Depois", None)], text_size=12)

    def tick_agenda(self):
        if agenda is None:
            return
        try:
            self.backup_diario()
            self.tick_pendencias()
        except Exception:
            log("pendencias: " + traceback.format_exc())
        agora = time.time()
        for it in agenda.da_data(self.agenda, today()):
            if it.get("feito"):
                self.ag_fechar(it["id"])
                continue
            try:
                t = agenda.prazo(it)
            except Exception:
                continue
            e = self.ag_est.setdefault(it["id"], {"next": 0, "pre": False, "n": 0, "pop": None})
            antes = int(it.get("antes", 0) or 0) * 60
            if antes and not e["pre"] and t - antes <= agora < t:
                e["pre"] = True
                self.ag_mostrar(it, pre=True)
            elif agora >= t and agora >= e["next"]:
                e["n"] += 1
                if agenda.e_qualquer(it.get("janela")):
                    # sem horário marcado: avisa de tempos em tempos (padrão 2 em 2 horas), nunca em vermelho nem "atrasado"
                    e["next"] = agora + max(15, int(self.cfg.get("qualquer_repetir_minutos", 120))) * 60
                    self.ag_mostrar(it, atraso=0.0)
                else:
                    e["next"] = agora + max(1, int(self.cfg.get("repetir_urgente_minutos", 5))) * 60
                    self.ag_mostrar(it, atraso=(agora - t) / 60.0)

    def ag_atualizar_janela(self):
        try:
            if self.ag_win is not None and self.ag_win.winfo_exists():
                self.ag_win.recarregar()
        except Exception:
            pass

    def open_agenda(self):
        if agenda is None:
            return
        from tkinter import ttk, messagebox
        if self.ag_win is not None and self.ag_win.winfo_exists():
            self.ag_win.lift()
            self.ag_win.focus_force()
            return
        w = tk.Toplevel(self.root)
        self.ag_win = w
        w.title("Agenda")
        w.configure(bg=BG)
        sw_, sh_ = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        gw_, gh_ = min(1040, sw_ - 60), min(780, sh_ - 110)
        w.geometry("%dx%d+%d+%d" % (gw_, gh_, max(10, (sw_ - gw_) // 2), 20))
        edit = {"id": None}
        ENT = list(agenda.TIPOS_ENTREGA)
        V = {"tipo": tk.StringVar(value=ENT[0]), "data": tk.StringVar(), "hora": tk.StringVar(value="14:00"),
             "antes": tk.StringVar(value="15"), "titulo": tk.StringVar()}
        E = {k: tk.StringVar() for k in ("vendedor", "cliente", "tel", "bairro", "end", "num", "comp", "ref", "alt", "cep", "jan", "esp", "quem", "pago", "forma", "troco", "troco_para", "presente")}
        E["presente"].set("Não")
        V["data"].set(agenda.data_br(today()))
        OUTRO = "Outro horário (digitar)"
        janelas = list(self.cfg.get("janelas_entrega") or []) + [agenda.QUALQUER, OUTRO]
        E["jan"].set(janelas[0])
        w.minsize(860, 520)
        c1_, c2_, dg_ = tema.cores(self.cfg)
        mid_ = tema.cor_media(self.cfg)
        tema.estilo_ttk(w)
        fundoc = tk.Canvas(w, bg=mid_, highlightthickness=0)
        fundoc.pack(fill="both", expand=True)
        gid = fundoc.create_image(0, 0, anchor="nw", tags=("fundo",))
        sombra_ = tema.retangulo_arredondado(fundoc, 0, 0, 10, 10, 18, fill=tema.mistura(mid_, "#000000", 0.20 if tema.luminosidade(mid_) >= 0.45 else 0.45), outline="")
        cartao_ = tema.retangulo_arredondado(fundoc, 0, 0, 10, 10, 18, fill=BG, outline=tema.mistura(mid_, "#FFFFFF", 0.55))
        card = tk.Frame(fundoc, bg=BG)
        cjan = fundoc.create_window(0, 0, window=card, anchor="nw")
        fest = {"t": None, "img": None}

        def pinta_fundo():
            fest["t"] = None
            try:
                im = tema.imagem_degrade(tk, fundoc.winfo_width(), fundoc.winfo_height(), c1_, c2_, dg_)
                fest["img"] = im
                if im is not None:
                    fundoc.itemconfigure(gid, image=im)
                    fundoc.tag_lower("fundo")
            except Exception:
                pass

        def ajusta(e):
            m, pd = 14, 6
            fundoc.coords(sombra_, *tema._pontos_arredondados(m, m + 3, e.width - m, e.height - m + 3, 18))
            fundoc.coords(cartao_, *tema._pontos_arredondados(m, m, e.width - m, e.height - m, 18))
            fundoc.coords(cjan, m + pd, m + pd)
            fundoc.itemconfigure(cjan, width=max(100, e.width - 2 * (m + pd)), height=max(100, e.height - 2 * (m + pd)))
            if fest["t"]:
                w.after_cancel(fest["t"])
            fest["t"] = w.after(150, pinta_fundo)
        fundoc.bind("<Configure>", ajusta)
        rodape = tk.Frame(card, bg=BG)
        rodape.pack(side="bottom", fill="x", padx=10, pady=(0, 8))
        Btn(rodape, text="Fechar", command=w.destroy, relief="flat", font=(FONT, 10), padx=14, pady=4, cursor="hand2").pack(side="right")
        st = ttk.Style(w)
        st.configure("Ag.Treeview", rowheight=28, font=(FONT, 10))
        st.configure("Ag.Treeview.Heading", font=(FONT, 10, "bold"))
        nb = ttk.Notebook(card)
        nb.pack(fill="both", expand=True, padx=2, pady=(4, 4))
        tab_a, tab_l, tab_r = tk.Frame(nb, bg=BG), tk.Frame(nb, bg=BG), tk.Frame(nb, bg=BG)
        nb.add(tab_a, text="  Agendar  ")
        nb.add(tab_l, text="  Agendados  ")
        nb.add(tab_r, text="  Roteiro do dia  ")
        acoes = tk.Frame(tab_a, bg=BG)                                  # Adicionar / Limpar / avisos: sempre visíveis, fora da rolagem
        acoes.pack(side="bottom", fill="x", padx=16, pady=(4, 8))
        sb_a = ttk.Scrollbar(tab_a, orient="vertical")
        sb_a.pack(side="right", fill="y", pady=(4, 0))
        cv_a = tk.Canvas(tab_a, bg=BG, highlightthickness=0, yscrollcommand=sb_a.set)
        cv_a.pack(side="left", fill="both", expand=True)
        sb_a.configure(command=cv_a.yview)
        f = tk.Frame(cv_a, bg=BG)
        jf_ = cv_a.create_window(16, 12, window=f, anchor="nw")

        def f_mudou(_e=None):
            cv_a.configure(scrollregion=(0, 0, 1, f.winfo_reqheight() + 24))
            if f.winfo_reqheight() + 24 <= cv_a.winfo_height():
                cv_a.yview_moveto(0)
        f.bind("<Configure>", f_mudou)
        cv_a.bind("<Configure>", lambda e: (cv_a.itemconfigure(jf_, width=max(200, e.width - 32)), f_mudou()))
        LEMB = list(agenda.LEMBRETES)
        PAGINA_E = ENT + [agenda.BUSCAR]
        pag = {"v": "e"}
        sw = tk.Frame(f, bg=BG)
        sw.grid(row=0, column=0, columnspan=6, sticky="w")
        b_pe = Btn(sw, text="Entregas e condicional", font=(FONT, 10, "bold"), relief="flat", padx=14, pady=5, cursor="hand2", command=lambda: ir_pagina("e"))
        b_pm = Btn(sw, text="Lembretes e avisos", font=(FONT, 10, "bold"), relief="flat", padx=14, pady=5, cursor="hand2", command=lambda: ir_pagina("m"))
        b_pe.pack(side="left")
        b_pm.pack(side="left", padx=(8, 0))
        tk.Label(f, text="O que é", font=(FONT, 9), bg=BG, fg=GREY).grid(row=1, column=0, sticky="w", pady=(8, 0))
        cb_tipo = ttk.Combobox(f, textvariable=V["tipo"], values=PAGINA_E, width=24, state="readonly")
        cb_tipo.grid(row=2, column=0, sticky="w")

        def lab(par, txt, r, c, span=1):
            tk.Label(par, text=txt, font=(FONT, 9), bg=BG, fg=GREY).grid(row=r, column=c, columnspan=span, sticky="w", padx=(0, 8), pady=(6, 0))

        # ---- formulário de ENTREGA / CONDICIONAL / TROCA (igual ao do site dos vendedores)
        fe = tk.Frame(f, bg=BG)
        lab(fe, "Vendedor(a) *", 2, 0)
        cb_vend = ttk.Combobox(fe, textvariable=E["vendedor"], values=self.lista_vendedores(), width=24)
        cb_vend.grid(row=3, column=0, sticky="w", padx=(0, 8))
        lab(fe, "Dia * (dd/mm/aaaa)", 2, 1)
        ttk.Entry(fe, textvariable=V["data"], width=14).grid(row=3, column=1, sticky="w", padx=(0, 8))
        lab(fe, "Horário *", 2, 2)
        cb_jan = ttk.Combobox(fe, textvariable=E["jan"], values=janelas, width=22, state="readonly")
        cb_jan.grid(row=3, column=2, sticky="w")
        lab(fe, "Horário específico (HH:MM)", 2, 3)
        ent_esp = ttk.Entry(fe, textvariable=E["esp"], width=8, state="disabled")
        ent_esp.grid(row=3, column=3, sticky="w", padx=(8, 0))
        lab(fe, "Nome do cliente *", 4, 0)
        ttk.Entry(fe, textvariable=E["cliente"], width=34).grid(row=5, column=0, columnspan=2, sticky="w")
        lab(fe, "Telefone * (DDD + número; pode colar com +55)", 4, 2, 2)
        ttk.Entry(fe, textvariable=E["tel"], width=22).grid(row=5, column=2, sticky="w")
        lab(fe, "Bairro * (digite o começo: cen, sant...)", 6, 0, 2)
        ent_b = ttk.Entry(fe, textvariable=E["bairro"], width=34)
        ent_b.grid(row=7, column=0, columnspan=2, sticky="w")
        binfo = tk.Label(fe, text="", font=(FONT, 9), bg=BG, fg=GREY, anchor="w", justify="left")
        binfo.grid(row=7, column=2, columnspan=2, sticky="w")
        sug = tk.Listbox(fe, height=0, font=(FONT, 10), exportselection=False, activestyle="none", relief="flat", highlightthickness=1, highlightbackground="#CBD3DE", selectbackground=BLUE, selectforeground="#FFFFFF", bg="#FFFFFF", fg=INK)
        lab(fe, "Endereço * (só a rua)", 9, 0, 2)
        ent_rua = ttk.Entry(fe, textvariable=E["end"], width=44)
        ent_rua.grid(row=10, column=0, columnspan=2, sticky="we", padx=(0, 8))
        lab(fe, "Número * (ou s/n; pode incluir o condomínio)", 9, 2, 2)
        ttk.Entry(fe, textvariable=E["num"], width=34).grid(row=10, column=2, columnspan=2, sticky="w")
        rinfo = tk.Label(fe, text="", font=(FONT, 9), bg=BG, fg=GREY, anchor="w", justify="left", wraplength=300)
        rinfo.grid(row=11, column=2, columnspan=2, sticky="w")
        rinfo.grid_remove()
        sug_r = tk.Listbox(fe, height=0, font=(FONT, 10), exportselection=False, activestyle="none", relief="flat", highlightthickness=1, highlightbackground="#CBD3DE", selectbackground=BLUE, selectforeground="#FFFFFF", bg="#FFFFFF", fg=INK)
        lab(fe, "Complemento (bloco, apartamento, casa...)", 12, 0, 2)
        ttk.Entry(fe, textvariable=E["comp"], width=44).grid(row=13, column=0, columnspan=2, sticky="we", padx=(0, 8))
        lab(fe, "CEP (opcional)", 12, 2)
        ttk.Entry(fe, textvariable=E["cep"], width=12).grid(row=13, column=2, sticky="w")
        lab(fe, "Ponto de referência", 14, 0, 2)
        ttk.Entry(fe, textvariable=E["ref"], width=44).grid(row=15, column=0, columnspan=2, sticky="we", padx=(0, 8))
        lab(fe, "Outro nome da rua (antigo/novo, opcional)", 14, 2, 2)
        ttk.Entry(fe, textvariable=E["alt"], width=34).grid(row=15, column=2, columnspan=2, sticky="w")
        trocos = []                                                     # (rótulo, caixa) do troco de cada formulário

        def atualiza_troco(*_a):
            dinheiro = E["pago"].get() == "Não" and "dinheiro" in E["forma"].get().lower()
            if dinheiro and not E["troco"].get():
                E["troco"].set("Não")
            for l1, c1, l2, e2 in trocos:
                if dinheiro:
                    l1.grid(); c1.grid()
                    if E["troco"].get() == "Sim":
                        l2.grid(); e2.grid()
                    else:
                        l2.grid_remove(); e2.grid_remove()
                else:
                    for x in (l1, c1, l2, e2):
                        x.grid_remove()

        def bloco_pagto(fr, r, obrig, tel=False):
            lab(fr, "Já está pago?%s" % (" *" if obrig else ""), r, 0)
            ttk.Combobox(fr, textvariable=E["pago"], values=["Sim", "Não"], width=10, state="readonly").grid(row=r + 1, column=0, sticky="w", padx=(0, 8))
            lab(fr, "Forma de pagamento (ou como vai pagar)", r, 1)
            ttk.Combobox(fr, textvariable=E["forma"], values=agenda.FORMAS_PAGTO, width=24).grid(row=r + 1, column=1, sticky="w", padx=(0, 8))
            lab(fr, "É presente?", r, 2)
            ttk.Combobox(fr, textvariable=E["presente"], values=["Não", "Sim"], width=10, state="readonly").grid(row=r + 1, column=2, sticky="w")
            l1 = tk.Label(fr, text="Precisa de troco?", font=(FONT, 9), bg=BG, fg=GREY)
            l1.grid(row=r + 2, column=0, sticky="w", pady=(8, 0))
            c1 = ttk.Combobox(fr, textvariable=E["troco"], values=["Não", "Sim"], width=10, state="readonly")
            c1.grid(row=r + 3, column=0, sticky="w", padx=(0, 8))
            l2 = tk.Label(fr, text="Troco para quanto? (R$)", font=(FONT, 9), bg=BG, fg=GREY)
            l2.grid(row=r + 2, column=1, sticky="w", pady=(8, 0))
            e2 = ttk.Entry(fr, textvariable=E["troco_para"], width=14)
            e2.grid(row=r + 3, column=1, sticky="w", padx=(0, 8))
            trocos.append((l1, c1, l2, e2))

        bloco_pagto(fe, 16, True)
        lab(fe, "Observações", 20, 0, 3)
        obs = tk.Text(fe, height=2, width=70, font=(FONT, 10), wrap="word", relief="flat", highlightthickness=1, highlightbackground="#CBD3DE", highlightcolor=BLUE)
        obs.grid(row=21, column=0, columnspan=4, sticky="we")

        # ---- preencher sozinho a partir da mensagem copiada do WhatsApp
        pbar = tk.Frame(f, bg=BG)                                       # ao lado do "O que é": só aparece nas entregas
        pbar.grid(row=2, column=1, columnspan=5, sticky="w", padx=(14, 0))
        pinfo = tk.Label(pbar, text="Copiou a mensagem do cliente no WhatsApp? Clique ao lado e o endereço é separado sozinho.", font=(FONT, 9), bg=BG, fg=GREY, anchor="w", justify="left", wraplength=560)

        def aplicar_texto(txt):
            ruas_c = [[r["rua"], r["bairro"], r["cep"], r["u"]] for r in self.ruas_todas()]
            conhecidos = [n for n, _b in self.todos_bairros()] + sorted({x[1] for x in ruas_c if x[1]})
            d = agenda.parse_endereco(txt, conhecidos, ruas_c)
            if not d:
                pinfo.configure(text="Não achei endereço nesse texto. Preencha à mão.", fg=RED)
                return
            if d.get("rua") and not d.get("bairro") or d.get("rua") and not d.get("cep"):
                for r in self.ruas_lista():                                 # rua já conhecida: completa bairro e CEP
                    if agenda.chave_bairro(r["rua"]) == agenda.chave_bairro(d["rua"]):
                        if not d.get("bairro") and r.get("bairro"):
                            d["bairro"] = r["bairro"]
                        if not d.get("cep") and r.get("cep"):
                            d["cep"] = r["cep"]
                        break
            for k, chave in (("cliente", "cliente"), ("telefone", "tel"), ("rua", "end"), ("numero", "num"), ("complemento", "comp"),
                             ("bairro", "bairro"), ("cep", "cep"), ("referencia", "ref")):
                if d.get(k):
                    E[chave].set(d[k])
            if d.get("obs"):
                obs.delete("1.0", "end")
                obs.insert("1.0", d["obs"])
            sugerir()
            sug.grid_remove()
            sug_r.grid_remove()
            falta = [n for k, n in (("rua", "rua"), ("numero", "número"), ("bairro", "bairro")) if not d.get(k)]
            pinfo.configure(text="Preenchido. Confira antes de salvar." + (" Falta: %s." % ", ".join(falta) if falta else ""), fg=(RED if falta else GREEN))

        def colar_whatsapp():
            try:
                txt = w.clipboard_get()
            except Exception:
                txt = ""
            if not txt.strip():
                pinfo.configure(text="Não há nada copiado. Copie a mensagem do cliente no WhatsApp e tente de novo.", fg=RED)
                return
            aplicar_texto(txt)
        Btn(pbar, text="Colar mensagem do WhatsApp", command=colar_whatsapp, bg=ROXO, fg="#FFFFFF", relief="flat", font=(FONT, 9, "bold"), padx=10, pady=3, cursor="hand2").pack(side="left")
        pinfo.pack(side="left", padx=(10, 0))

        def depois_colar(_e=None):
            # colou a mensagem inteira direto no campo da rua: separa tudo
            def ver():
                txt = E["end"].get()
                if len(txt) > 28 and re.search(r"\d", txt):
                    aplicar_texto(txt)
            w.after(60, ver)
        ent_rua.bind("<<Paste>>", depois_colar)

        def sugerir_rua(_e=None):
            t = agenda.chave_bairro(E["end"].get())
            t = re.sub(r"^(rua|r|avenida|av|travessa|tv|alameda|estrada|rodovia|praca|beco)\.?\s+", "", t)
            b = agenda.chave_bairro(E["bairro"].get())
            ach = []
            exata = False
            if len(t) >= 2:
                for r in self.ruas_todas():
                    k = re.sub(r"^(rua|r|avenida|av|travessa|tv|alameda|estrada|rodovia|praca|beco)\.?\s+", "", r["_k"])
                    if k == t:
                        exata = True
                    if k.startswith(t) or (" " + t) in (" " + k):
                        ach.append((0 if b and agenda.chave_bairro(r["bairro"]) == b else 1, 0 if r["u"] else 1, -r["n"], r["_k"], r))
            ach = [x[4] for x in sorted(ach, key=lambda x: x[:4])[:8]]
            sug_r.delete(0, "end")
            sug_r._itens = ach
            if ach and not (exata and len(ach) == 1):
                for r in ach:
                    sug_r.insert("end", r["rua"] + ("  ·  " + r["bairro"] if r["bairro"] else ""))
                sug_r.configure(height=len(ach))
                sug_r.grid(row=11, column=0, columnspan=2, sticky="we")
            else:
                sug_r.grid_remove()
            if len(t) >= 3 and not ach:
                rinfo.configure(text="Rua fora da lista: ao salvar ela fica cadastrada para as próximas vezes.", fg=GREY)
                rinfo.grid()
            else:
                rinfo.configure(text="")
                rinfo.grid_remove()

        def escolher_rua(_e=None):
            sel = sug_r.curselection()
            if sel:
                r = sug_r._itens[sel[0]]
                E["end"].set(r["rua"])
                if r.get("bairro") and (not E["bairro"].get().strip() or r["u"] == 0):
                    E["bairro"].set(r["bairro"])
                    sugerir()
                if r.get("cep"):
                    E["cep"].set(r["cep"])
                sug_r.grid_remove()
        ent_rua.bind("<KeyRelease>", sugerir_rua)
        sug_r.bind("<<ListboxSelect>>", escolher_rua)

        # ---- formulário de VEM BUSCAR (retirada na loja)
        fb = tk.Frame(f, bg=BG)
        lab(fb, "Vendedor(a) *", 0, 0)
        ttk.Combobox(fb, textvariable=E["vendedor"], values=self.lista_vendedores(), width=24).grid(row=1, column=0, sticky="w", padx=(0, 8))
        tk.Label(fb, text="Fica agendado para hoje (dia do lançamento): não precisa marcar dia nem horário.", font=(FONT, 9), bg=BG, fg=GREY).grid(row=1, column=1, columnspan=3, sticky="w")
        lab(fb, "Nome da cliente *", 2, 0)
        ttk.Entry(fb, textvariable=E["cliente"], width=34).grid(row=3, column=0, columnspan=2, sticky="w")
        lab(fb, "Quem vem pegar (vazio = a própria cliente)", 2, 2, 2)
        ttk.Entry(fb, textvariable=E["quem"], width=30).grid(row=3, column=2, columnspan=2, sticky="w")
        bloco_pagto(fb, 4, True)
        lab(fb, "Telefone (opcional)", 4, 3)
        ttk.Entry(fb, textvariable=E["tel"], width=18).grid(row=5, column=3, sticky="w")
        lab(fb, "Observações", 8, 0, 3)
        obs2 = tk.Text(fb, height=2, width=70, font=(FONT, 10), wrap="word", relief="flat", highlightthickness=1, highlightbackground="#CBD3DE", highlightcolor=BLUE)
        obs2.grid(row=9, column=0, columnspan=4, sticky="we")

        # ---- formulário de lembrete / aviso / atendimento
        fg = tk.Frame(f, bg=BG)
        for c, txt in enumerate(("Dia (dd/mm/aaaa)", "Hora", "Avisar antes (min)")):
            lab(fg, txt, 0, c)
        ttk.Entry(fg, textvariable=V["data"], width=14).grid(row=1, column=0, sticky="w", padx=(0, 8))
        ttk.Entry(fg, textvariable=V["hora"], width=7).grid(row=1, column=1, sticky="w", padx=(0, 8))
        ttk.Combobox(fg, textvariable=V["antes"], values=[str(x) for x in agenda.ANTES], width=6, state="readonly").grid(row=1, column=2, sticky="w")
        fc = tk.Frame(fg, bg=BG)                                       # só para mandar mensagem / ligar / cobrar
        lab(fc, "Nome da cliente", 0, 0)
        ttk.Entry(fc, textvariable=E["cliente"], width=34).grid(row=1, column=0, sticky="w", padx=(0, 8))
        lab(fc, "Telefone (DDD + número)", 0, 1)
        ttk.Entry(fc, textvariable=E["tel"], width=22).grid(row=1, column=1, sticky="w")
        lab(fg, "Título (ex.: Ligar para a Maria)", 4, 0, 3)
        ttk.Entry(fg, textvariable=V["titulo"], width=70).grid(row=5, column=0, columnspan=3, sticky="we")
        ldet = tk.Label(fg, text="Detalhes (o que explicar, telefone...)", font=(FONT, 9), bg=BG, fg=GREY)
        ldet.grid(row=6, column=0, columnspan=3, sticky="w", pady=(8, 0))
        det = tk.Text(fg, height=4, width=70, font=(FONT, 10), wrap="word")
        det.grid(row=7, column=0, columnspan=3, sticky="we")
        dica = tk.Label(fg, text="", font=(FONT, 9), bg=BG, fg=GREY, anchor="w", justify="left", wraplength=620)
        dica.grid(row=8, column=0, columnspan=3, sticky="w")

        bar = tk.Frame(acoes, bg=BG)
        bar.pack(side="left")
        msg = tk.Label(acoes, text="", font=(FONT, 9, "bold"), bg=BG, fg=RED, anchor="w", justify="left", wraplength=560)
        msg.pack(side="left", padx=(14, 0))

        def mostrar_form(_e=None):
            for fr in (fe, fb, fg):
                fr.grid_remove()
            t = V["tipo"].get()
            if t in ENT:
                pbar.grid()
            else:
                pbar.grid_remove()
            if t == agenda.BUSCAR:
                fb.grid(row=3, column=0, columnspan=6, sticky="w")
            elif t in ENT:
                fe.grid(row=3, column=0, columnspan=6, sticky="w")
            else:
                fg.grid(row=3, column=0, columnspan=6, sticky="w")
                if t in agenda.TIPOS_CLIENTE:
                    fc.grid(row=2, column=0, columnspan=3, sticky="w")
                else:
                    fc.grid_remove()
                ldet.configure(text="Mensagem para enviar (aparece pronta no WhatsApp)" if t == "Mandar mensagem" else "Detalhes (o que explicar, telefone...)")
                dica.configure(text={"Mandar mensagem": "Na hora marcada o caixa avisa; em Agendados, o botão WhatsApp abre a conversa com este texto pronto.",
                                     "Ligar": "Na hora marcada o caixa avisa para ligar para a cliente.",
                                     "Cobrar": "Na hora marcada o caixa avisa; o botão WhatsApp em Agendados traz uma mensagem de lembrete de pagamento.",
                                     "Atendimento": "Compromisso com horário (a cliente vem à loja, visita etc.).",
                                     "Aviso": "Aviso simples para a equipe na hora marcada.",
                                     "Lembrete": "Lembrete para quem está no caixa na hora marcada."}.get(t, ""))
            msg.configure(text="")
        cb_tipo.bind("<<ComboboxSelected>>", mostrar_form)

        def ir_pagina(p, tipo=None):
            pag["v"] = p
            vals = PAGINA_E if p == "e" else LEMB
            cb_tipo.configure(values=vals)
            V["tipo"].set(tipo if tipo in vals else vals[0])
            b_pe.configure(bg=ROXO if p == "e" else "#E5E7EB", fg="#FFFFFF" if p == "e" else INK, activebackground=ROXO if p == "e" else "#D1D5DB")
            b_pm.configure(bg=ROXO if p == "m" else "#E5E7EB", fg="#FFFFFF" if p == "m" else INK, activebackground=ROXO if p == "m" else "#D1D5DB")
            mostrar_form()

        def jan_mudou(_e=None):
            esp = E["jan"].get() == OUTRO
            ent_esp.configure(state="normal" if esp else "disabled")
            if not esp:
                E["esp"].set("")
        cb_jan.bind("<<ComboboxSelected>>", jan_mudou)

        def sugerir(_e=None):
            t = agenda.chave_bairro(E["bairro"].get())
            exato = bairros().get(t)
            sug.delete(0, "end")
            if exato:
                binfo.configure(text="Região %s · %s · %s" % (exato["zona"], exato["dist"], exato["tempo"]), fg=GREEN)
            elif t:
                binfo.configure(text="Bairro fora da tabela: será guardado para as próximas vezes.", fg=GREY)
            else:
                binfo.configure(text="")
            if len(t) >= 2 and not exato:
                ach = [n for n, _b in self.todos_bairros() if agenda.chave_bairro(n).startswith(t) or (" " + t) in (" " + agenda.chave_bairro(n))][:6]
            else:
                ach = []
            if ach:
                for n in ach:
                    sug.insert("end", n)
                sug.configure(height=len(ach))
                sug.grid(row=8, column=0, columnspan=2, sticky="we")
            else:
                sug.grid_remove()

        def escolher_bairro(_e=None):
            sel = sug.curselection()
            if sel:
                E["bairro"].set(sug.get(sel[0]))
                sug.grid_remove()
                sugerir()
        ent_b.bind("<KeyRelease>", sugerir)
        sug.bind("<<ListboxSelect>>", escolher_bairro)

        # ---------------- aba AGENDADOS: lista com caixa de seleção (☐/☑ = feito)
        fl = tk.Frame(tab_l, bg=BG)
        fl.pack(fill="x", padx=16, pady=(12, 4))
        tk.Label(fl, text="Mostrar:", bg=BG, fg=GREY, font=(FONT, 10)).pack(side="left")
        FILTROS = ["Hoje, próximos e atrasados", "Só hoje", "Só amanhã", "Últimos 3 dias e próximos", "Só os não feitos"]
        filtro = tk.StringVar(value=FILTROS[0])
        cbf = ttk.Combobox(fl, textvariable=filtro, values=FILTROS, width=28, state="readonly")
        cbf.pack(side="left", padx=8)
        resumo = tk.Label(fl, text="", bg=BG, fg=GREY, font=(FONT, 10, "bold"))
        resumo.pack(side="right")
        tk.Label(tab_l, text="Clique na caixinha ☐ para marcar como feito (☑). Clique de novo para desmarcar. Dê 2 cliques numa linha para editar.",
                 bg=BG, fg=GREY, font=(FONT, 9)).pack(anchor="w", padx=16)
        cols = ("ok", "quando", "tipo", "cliente", "bairro", "tel", "vend")
        tvf = tk.Frame(tab_l, bg=BG)
        tvf.pack(fill="both", expand=True, padx=16, pady=(6, 4))
        tv = ttk.Treeview(tvf, columns=cols, show="headings", height=12, selectmode="browse", style="Ag.Treeview")
        sbv = ttk.Scrollbar(tvf, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sbv.set)
        for c, t, wd, an in (("ok", "Feito", 56, "center"), ("quando", "Horário", 140, "w"), ("tipo", "Tipo", 130, "w"), ("cliente", "Cliente / assunto", 230, "w"),
                             ("bairro", "Bairro", 130, "w"), ("tel", "Telefone", 120, "w"), ("vend", "Vendedor(a)", 100, "w")):
            tv.heading(c, text=t)
            tv.column(c, width=wd, anchor=an, stretch=(c == "cliente"))
        tv.tag_configure("dia", background="#2D2A4A", foreground="#FFFFFF", font=(FONT, 10, "bold"))
        tv.tag_configure("entrega", background="#F1EAFF")
        tv.tag_configure("atrasado", background="#FDE2E2")
        tv.tag_configure("feito", foreground="#9AA3AF", background="#F3F4F6")
        tv.pack(side="left", fill="both", expand=True)
        sbv.pack(side="right", fill="y")
        msgl = tk.Label(tab_l, text="", font=(FONT, 9), bg=BG, fg=RED, anchor="w", justify="left", wraplength=800)
        msgl.pack(fill="x", padx=16)
        DIAS_P = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

        def nome_dia(iso):
            d = dt.date.fromisoformat(iso)
            h = dt.date.today()
            ref = "Hoje" if d == h else ("Amanhã" if d == h + dt.timedelta(days=1) else ("Ontem" if d == h - dt.timedelta(days=1) else DIAS_P[d.weekday()].capitalize()))
            return "%s · %s" % (ref, agenda.data_br(iso))

        def quando_txt(it):
            if it.get("janela"):
                return agenda.rotulo_janela(it["janela"]).replace(" às ", "–").replace(" (horário específico)", "")
            return it["hora"]

        def recarregar_lista():
            tv.delete(*tv.get_children())
            hoje = today()
            amanha = (dt.date.today() + dt.timedelta(days=1)).isoformat()
            corte = (dt.date.today() - dt.timedelta(days=3)).isoformat()
            agora = time.time()
            modo = filtro.get()
            pend = feitos = 0
            ultimo = None
            itens = []
            for it in sorted(agenda.vivos(self.agenda), key=agenda.chave_roteiro):
                d, fe_ = it["data"], bool(it.get("feito"))
                if modo == FILTROS[0]:
                    ok = d >= hoje or (not fe_ and d >= corte)
                elif modo == FILTROS[1]:
                    ok = d == hoje
                elif modo == FILTROS[2]:
                    ok = d == amanha
                elif modo == FILTROS[3]:
                    ok = d >= corte
                else:
                    ok = not fe_ and d >= corte
                if ok:
                    itens.append(it)
            contagem = {}
            for it in itens:
                contagem[it["data"]] = contagem.get(it["data"], 0) + 1
            for it in itens:
                if it["data"] != ultimo:
                    ultimo = it["data"]
                    tv.insert("", "end", iid="dia-" + ultimo, tags=("dia",), values=("", nome_dia(ultimo) + "   (%d)" % contagem[ultimo], "", "", "", "", ""))
                if it.get("feito"):
                    feitos += 1
                    tag = "feito"
                else:
                    pend += 1
                    atras = it["data"] < hoje or (it["data"] == hoje and agenda.prazo(it) < agora)
                    tag = "atrasado" if atras else ("entrega" if it.get("janela") else "")
                tv.insert("", "end", iid=it["id"], tags=(tag,) if tag else (),
                          values=("☑" if it.get("feito") else "☐", quando_txt(it), it["tipo"], it.get("cliente") or it["titulo"], ("Na loja · " + agenda.resumo_pagamento(it)) if it.get("tipo") == agenda.BUSCAR else it.get("bairro", ""),
                                  it.get("telefone", ""), it.get("vendedor", "")))
            resumo.configure(text="%d a fazer · %d feitos" % (pend, feitos))
        filtro.trace_add("write", lambda *_: recarregar_lista())

        def alternar(iid):
            it = next((x for x in self.agenda if x["id"] == iid), None)
            if not it:
                return
            if it.get("feito"):
                self.ag_est.pop(iid, None)
                self.ag_gravar(dict(it, feito=False))
            else:
                self.ag_feito(iid)
            recarregar()

        def clique(e):
            if tv.identify_region(e.x, e.y) == "cell" and tv.identify_column(e.x) == "#1":
                row = tv.identify_row(e.y)
                if row and not row.startswith("dia-"):
                    alternar(row)
                    return "break"
        tv.bind("<Button-1>", clique, add="+")

        # ---------------- aba ROTEIRO DO DIA: por horário, um cliente por linha
        fr = tk.Frame(tab_r, bg=BG)
        fr.pack(fill="x", padx=16, pady=(12, 4))
        rdata = tk.StringVar(value=agenda.data_br(today()))

        def rd_dia():
            try:
                return agenda.parse_data(rdata.get())
            except ValueError:
                return today()

        def mover(n):
            rdata.set(agenda.data_br((dt.date.fromisoformat(rd_dia()) + dt.timedelta(days=n)).isoformat()))
            roteiro_view()
        Btn(fr, text="◀", command=lambda: mover(-1), relief="flat", font=(FONT, 11, "bold"), width=3, cursor="hand2").pack(side="left")
        er = ttk.Entry(fr, textvariable=rdata, width=12, font=(FONT, 12, "bold"), justify="center")
        er.pack(side="left", padx=6)
        er.bind("<Return>", lambda _e: roteiro_view())
        Btn(fr, text="▶", command=lambda: mover(1), relief="flat", font=(FONT, 11, "bold"), width=3, cursor="hand2").pack(side="left")
        Btn(fr, text="Hoje", command=lambda: (rdata.set(agenda.data_br(today())), roteiro_view()), relief="flat", font=(FONT, 10), padx=10, cursor="hand2").pack(side="left", padx=8)
        rres = tk.Label(fr, text="", bg=BG, fg=GREY, font=(FONT, 10, "bold"))
        rres.pack(side="right")
        rtf = tk.Frame(tab_r, bg=BG)
        rtf.pack(fill="both", expand=True, padx=16, pady=(4, 4))
        rtx = tk.Text(rtf, wrap="word", font=(FONT, 11), bg="#FFFFFF", relief="flat", padx=14, pady=10, cursor="arrow", height=16)
        rsb = ttk.Scrollbar(rtf, orient="vertical", command=rtx.yview)
        rtx.configure(yscrollcommand=rsb.set)
        rtx.pack(side="left", fill="both", expand=True)
        rsb.pack(side="right", fill="y")
        rtx.tag_configure("h", font=(FONT, 13, "bold"), foreground="#FFFFFF", background=ROXO, spacing1=12, spacing3=4, lmargin1=4, lmargin2=4)
        rtx.tag_configure("n", font=(FONT, 11, "bold"), foreground=INK)
        rtx.tag_configure("m", foreground=GREY, font=(FONT, 10))
        rtx.tag_configure("e", foreground="#4B5563", font=(FONT, 10), lmargin1=36, lmargin2=36, spacing3=6)
        rtx.tag_configure("f", foreground="#9AA3AF", overstrike=True)
        rtx.tag_configure("box", font=(FONT, 14), foreground=ROXO)

        def roteiro_view():
            iso = rd_dia()
            rtx.configure(state="normal")
            rtx.delete("1.0", "end")
            grupos = agenda.roteiro_grupos(self.agenda, iso)
            tot = sum(len(g) for _r, g in grupos)
            fei = sum(1 for _r, g in grupos for x in g if x.get("feito"))
            rres.configure(text="%d agendamentos · %d feitos" % (tot, fei) if tot else "")
            if not grupos:
                rtx.insert("end", "\nNenhuma entrega, condicional ou troca agendada para %s." % agenda.data_br(iso), "m")
            n = 0
            for rot, its in grupos:
                rtx.insert("end", " %s  (%d) \n" % (rot, len(its)), "h")
                for it in its:
                    n += 1
                    tg = "cb%d" % n
                    rtx.insert("end", "☑ " if it.get("feito") else "☐ ", ("box", tg))
                    rtx.tag_bind(tg, "<Button-1>", lambda _e, i=it["id"]: alternar(i))
                    rtx.tag_bind(tg, "<Enter>", lambda _e: rtx.configure(cursor="hand2"))
                    rtx.tag_bind(tg, "<Leave>", lambda _e: rtx.configure(cursor="arrow"))
                    ft = ("f",) if it.get("feito") else ()
                    rtx.insert("end", it.get("cliente") or it.get("titulo", ""), ("n",) + ft)
                    resto = "   %s · %s%s%s" % (it.get("tipo", ""), ("quem busca: %s · %s" % (it.get("quem_busca") or "a cliente", agenda.resumo_pagamento(it))) if it.get("tipo") == agenda.BUSCAR else (it.get("bairro", "") + (" (R%s)" % it["zona"] if it.get("zona") else "") + (("  ·  " + agenda.resumo_pagamento(it)) if agenda.resumo_pagamento(it) else "")),
                                                ("  ·  " + it["telefone"]) if it.get("telefone") else "", ("  ·  " + it["vendedor"]) if it.get("vendedor") else "")
                    rtx.insert("end", resto + "\n", ("m",) + ft)
                    end = agenda.linha_endereco(it)
                    if end:
                        rtx.insert("end", end + "\n", ("e",) + ft)
            rtx.configure(state="disabled")

        def recarregar():
            recarregar_lista()
            roteiro_view()
        ordem = []

        def limpar_form():
            edit["id"] = None
            V["tipo"].set(cb_tipo.cget("values")[0] if False else (PAGINA_E[0] if pag["v"] == "e" else LEMB[0]))
            V["data"].set(agenda.data_br(today()))
            V["hora"].set("14:00")
            V["antes"].set("15")
            V["titulo"].set("")
            det.delete("1.0", "end")
            obs.delete("1.0", "end")
            obs2.delete("1.0", "end")
            vend = E["vendedor"].get()
            for k in E:
                E[k].set("")
            E["vendedor"].set(vend)                 # mantém o vendedor para o próximo cadastro
            E["presente"].set("Não")
            E["jan"].set(janelas[0])
            jan_mudou()
            cb_vend.configure(values=self.lista_vendedores())
            sug.grid_remove()
            binfo.configure(text="")
            btn_add.configure(text="Adicionar")
            mostrar_form()

        w.recarregar = recarregar

        def adicionar():
            try:
                if V["tipo"].get() == agenda.BUSCAR:
                    pedido = {"tipo": agenda.BUSCAR, "vendedor": E["vendedor"].get(), "cliente": E["cliente"].get(), "telefone": E["tel"].get(),
                              "quem_busca": E["quem"].get(), "pago": E["pago"].get(), "pagamento": E["forma"].get(),
                              "troco": E["troco"].get(), "troco_para": E["troco_para"].get(), "presente": E["presente"].get(),
                              "data": (V["data"].get() if edit["id"] else ""), "janela": agenda.QUALQUER, "detalhe": obs2.get("1.0", "end").strip()}
                    try:
                        novo = self.item_busca(pedido, edit["id"])
                    except ValueError as ex:
                        t = str(ex)
                        if t.startswith("falta "):
                            t = "Preencha: " + t[6:] + "."
                        elif t == "telefone inválido":
                            t = "Telefone inválido: use DDD + número ou deixe vazio."
                        raise ValueError(t)
                elif V["tipo"].get() in ENT:
                    jan = E["jan"].get()
                    if jan == OUTRO:
                        if not E["esp"].get().strip():
                            raise ValueError("Digite o horário específico (ex.: 14:30).")
                        jan = E["esp"].get().strip()
                    if E["end"].get().strip() and not E["num"].get().strip():
                        raise ValueError("Preencha o número da casa (ou s/n se não tiver).")
                    pedido = {"tipo": V["tipo"].get(), "vendedor": E["vendedor"].get(), "cliente": E["cliente"].get(), "telefone": E["tel"].get(),
                              "bairro": E["bairro"].get(), "endereco": E["end"].get(), "numero": E["num"].get(), "complemento": E["comp"].get(), "rua_alt": E["alt"].get(), "referencia": E["ref"].get(), "cep": E["cep"].get(),
                              "data": V["data"].get(), "janela": jan, "detalhe": obs.get("1.0", "end").strip(),
                              "pago": E["pago"].get(), "pagamento": E["forma"].get(), "troco": E["troco"].get(), "troco_para": E["troco_para"].get(), "presente": E["presente"].get()}
                    try:
                        novo = self.item_entrega(pedido, edit["id"])
                    except ValueError as ex:
                        t = str(ex)
                        if t.startswith("falta "):
                            t = "Preencha: " + t[6:] + "."
                        elif t == "dia sem entregas":
                            t = "Nesse dia não há entregas (veja os dias em Configurações > Entregas)."
                        elif t == "telefone inválido":
                            t = "Telefone inválido: use DDD + número (10 ou 11 números)."
                        elif t == "CEP inválido":
                            t = "CEP inválido: use 8 números ou deixe vazio."
                        raise ValueError(t)
                else:
                    d = agenda.parse_data(V["data"].get())
                    h = agenda.parse_hora(V["hora"].get())
                    tp = V["tipo"].get()
                    extra = None
                    titulo = V["titulo"].get().strip()
                    if tp in agenda.TIPOS_CLIENTE:
                        tel = agenda.limpa_tel(E["tel"].get())
                        if tel and not (10 <= len(tel) <= 11):
                            raise ValueError("Telefone inválido: use DDD + número (10 ou 11 números) ou deixe vazio.")
                        if tp == "Mandar mensagem" and not tel:
                            raise ValueError("Para mandar mensagem, preencha o telefone da cliente.")
                        extra = {"cliente": E["cliente"].get().strip(), "telefone": ("(%s) %s-%s" % (tel[:2], tel[2:-4], tel[-4:])) if tel else ""}
                        if not titulo and extra["cliente"]:
                            titulo = "%s - %s" % (tp, extra["cliente"])
                    novo = agenda.criar(d, h, tp, titulo, det.get("1.0", "end"), int(V["antes"].get() or 0), id_=edit["id"], extra=extra)
            except ValueError as ex:
                msg.configure(text=str(ex), fg=RED)
                return
            if not edit["id"]:
                dup = self.achar_duplicado(novo)
                if dup and not messagebox.askyesno("Já existe um parecido", "%s já tem %s agendado para esse dia (%s).\n\nAgendar mesmo assim?" %
                                                   (novo.get("cliente", ""), dup.get("tipo", "").lower(), dup.get("janela") or dup.get("hora", "")), parent=w):
                    return
            if edit["id"]:
                self.ag_est.pop(edit["id"], None)
            self.ag_gravar(novo)
            if (novo.get("tipo") in ENT or novo.get("tipo") == agenda.BUSCAR) and not edit["id"]:
                self.auto_imprimir(novo, recente=False)
            limpar_form()
            recarregar()
            msg.configure(text="Salvo.", fg=GREEN)
            w.after(2500, lambda: msg.configure(text="", fg=RED))

        def selecionado():
            s = tv.selection()
            return next((x for x in self.agenda if s and x["id"] == s[0]), None)

        def editar(_e=None):
            it = selecionado()
            if not it:
                return
            limpar_form()
            edit["id"] = it["id"]
            V["tipo"].set(it["tipo"])
            V["data"].set(agenda.data_br(it["data"]))
            if it["tipo"] == agenda.BUSCAR:
                E["vendedor"].set(it.get("vendedor", ""))
                E["cliente"].set(it.get("cliente", ""))
                E["tel"].set(it.get("telefone", ""))
                E["quem"].set(it.get("quem_busca", ""))
                E["pago"].set(it.get("pago", ""))
                E["forma"].set(it.get("pagamento", ""))
                E["troco"].set(it.get("troco", ""))
                E["troco_para"].set(it.get("troco_para", ""))
                E["presente"].set(it.get("presente") or "Não")
                obs2.insert("1.0", it.get("obs", ""))
                j = it.get("janela") or ""
                if j in janelas:
                    E["jan"].set(j)
                elif j:
                    E["jan"].set(OUTRO)
                    E["esp"].set(j.split("-")[0])
                jan_mudou()
            elif it["tipo"] in ENT:
                E["vendedor"].set(it.get("vendedor", ""))
                E["cliente"].set(it.get("cliente", ""))
                E["tel"].set(it.get("telefone", ""))
                E["bairro"].set(it.get("bairro", ""))
                E["end"].set(it.get("endereco", ""))
                E["num"].set(it.get("numero", ""))
                E["comp"].set(it.get("complemento", ""))
                E["ref"].set(it.get("referencia", ""))
                E["cep"].set(it.get("cep", ""))
                E["pago"].set(it.get("pago", ""))
                E["forma"].set(it.get("pagamento", ""))
                E["troco"].set(it.get("troco", ""))
                E["troco_para"].set(it.get("troco_para", ""))
                E["presente"].set(it.get("presente") or "Não")
                obs.insert("1.0", it.get("obs", ""))
                j = it.get("janela") or ""
                if j in janelas:
                    E["jan"].set(j)
                elif j:
                    E["jan"].set(OUTRO)
                    E["esp"].set(j.split("-")[0])
                jan_mudou()
                sugerir()
                if not it.get("endereco"):
                    msg.configure(text="Esta entrega está sem endereço/dados. Preencha os campos e salve para poder imprimir.", fg=RED)
            else:
                V["hora"].set(it["hora"])
                V["antes"].set(str(it.get("antes", 0)))
                V["titulo"].set(it["titulo"])
                E["cliente"].set(it.get("cliente", ""))
                E["tel"].set(it.get("telefone", ""))
                det.insert("1.0", it.get("detalhe", ""))
            ir_pagina("e" if (it["tipo"] in PAGINA_E) else "m", it["tipo"])
            btn_add.configure(text="Salvar alteração")
            mostrar_form()
            nb.select(tab_a)

        def marcar():
            it = selecionado()
            if it:
                self.ag_feito(it["id"])

        def excluir():
            it = selecionado()
            if it and messagebox.askyesno("Excluir", "Excluir \"%s\"?" % it["titulo"], parent=w):
                self.ag_fechar(it["id"])
                self.ag_gravar(dict(it, apagado=True))
                if edit["id"] == it["id"]:
                    limpar_form()
                recarregar()
        tv.bind("<Double-1>", lambda e: clique(e) or editar(e))      # 2 cliques na caixinha = marca/desmarca; no resto da linha = editar
        for v_ in (E["pago"], E["forma"], E["troco"]):
            v_.trace_add("write", atualiza_troco)
        atualiza_troco()

        # ---- rolagem: roda do mouse em qualquer campo do formulário, e Tab leva o campo para dentro da vista
        def rolar(e):
            if f.winfo_reqheight() + 24 > cv_a.winfo_height():
                cv_a.yview_scroll((int(-e.delta / 120) or (-1 if e.delta > 0 else 1)) * 3, "units")
            return "break"

        def foco_visivel(e):
            try:
                wd = e.widget
                topo = wd.winfo_rooty() - f.winfo_rooty() + 12
                alt = wd.winfo_height()
                vis0 = cv_a.canvasy(0)
                vis1 = vis0 + cv_a.winfo_height()
                tot = max(1, f.winfo_reqheight() + 24)
                if topo < vis0 + 4:
                    cv_a.yview_moveto(max(0, (topo - 30) / tot))
                elif topo + alt > vis1 - 4:
                    cv_a.yview_moveto(min(1, (topo + alt + 30 - cv_a.winfo_height()) / tot))
            except Exception:
                pass
        w.bind_class("AgRola", "<MouseWheel>", rolar)
        w.bind_class("AgRola", "<FocusIn>", foco_visivel, add="+")

        def marca_rolagem(par):
            for ch in par.winfo_children():
                ch.bindtags(("AgRola",) + tuple(ch.bindtags()))
                marca_rolagem(ch)
        marca_rolagem(f)
        cv_a.bindtags(("AgRola",) + tuple(cv_a.bindtags()))
        btn_add = Btn(bar, text="Adicionar", command=adicionar, bg=BLUE, fg="#FFFFFF", relief="flat", font=(FONT, 10, "bold"), padx=16, pady=4, cursor="hand2")
        btn_add.pack(side="left")
        Btn(bar, text="Limpar", command=limpar_form, relief="flat", font=(FONT, 10), padx=10, pady=4, cursor="hand2").pack(side="left", padx=8)
        b2 = tk.Frame(tab_l, bg=BG)
        b2.pack(fill="x", padx=16, pady=(0, 10))
        Btn(b2, text="Editar (ou 2 cliques)", command=editar, relief="flat", font=(FONT, 10), padx=10, pady=4, cursor="hand2").pack(side="left")
        def copiar_roteiro():
            iso = rd_dia()
            self.root.clipboard_clear()
            self.root.clipboard_append(agenda.roteiro_texto(self.agenda, iso))
            rres.configure(text="Roteiro de %s copiado. Cole no WhatsApp." % agenda.data_br(iso), fg=GREEN)
        def imprimir_sel():
            it = selecionado()
            if not it:
                msgl.configure(text="Escolha um item da lista para imprimir.", fg=RED)
            elif it.get("tipo") not in agenda.LEMBRETES and not it.get("endereco") and it.get("tipo") != agenda.BUSCAR:
                msgl.configure(text="Esse item não tem endereço. Dê 2 cliques nele, preencha o endereço e salve.", fg=RED)
            else:
                msgl.configure(text="")
                self.ag_imprimir(it)

        def imprimir_dia():
            self.ag_imprimir_roteiro(rd_dia())
        def zap_sel():
            it = selecionado()
            if not it:
                msgl.configure(text="Escolha um item da lista.", fg=RED)
                return
            try:
                self.ag_whatsapp(it)
                msgl.configure(text="Abrindo o WhatsApp com a mensagem pronta...", fg=GREY)
            except Exception as ex:
                msgl.configure(text=str(ex), fg=RED)
        Btn(b2, text="WhatsApp", command=zap_sel, bg="#1FA855", fg="#FFFFFF", relief="flat", font=(FONT, 10, "bold"), padx=10, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
        Btn(b2, text="Imprimir", command=imprimir_sel, bg=BLUE, fg="#FFFFFF", relief="flat", font=(FONT, 10, "bold"), padx=10, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
        Btn(b2, text="Excluir", command=excluir, relief="flat", font=(FONT, 10), padx=10, pady=4, cursor="hand2").pack(side="left", padx=8)
        br = tk.Frame(tab_r, bg=BG)
        br.pack(fill="x", padx=16, pady=(0, 10))
        Btn(br, text="Imprimir roteiro do dia", command=imprimir_dia, bg=BLUE, fg="#FFFFFF", relief="flat", font=(FONT, 10, "bold"), padx=14, pady=5, cursor="hand2").pack(side="left")
        Btn(br, text="Imprimir lembretes do dia", command=lambda: self.ag_imprimir_lembretes_dia(rd_dia()), relief="flat", font=(FONT, 10, "bold"), padx=12, pady=5, cursor="hand2").pack(side="left", padx=8)
        Btn(br, text="Copiar para o WhatsApp", command=copiar_roteiro, relief="flat", font=(FONT, 10), padx=12, pady=5, cursor="hand2").pack(side="left", padx=8)
        recarregar()
        ir_pagina("e")
        tema.polir(w)

    def open_hoje(self):
        hoje = dt.date.today()
        iso = hoje.isoformat()
        s = self.day_sched(hoje)
        w = tk.Toplevel(self.root)
        w.title("Horário de hoje")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.geometry("+%d+%d" % (max(60, self.root.winfo_screenwidth() // 2 - 220), 100))
        tk.Label(w, text="Horário só de hoje (%s)" % hoje.strftime("%d/%m"), font=(FONT, 14, "bold"), bg=BG, fg=INK).pack(padx=24, pady=(18, 2), anchor="w")
        tk.Label(w, text="Vale apenas para hoje. Amanhã volta ao horário normal.", font=(FONT, 10), bg=BG, fg=GREY).pack(padx=24, anchor="w")
        fechado = tk.BooleanVar(value=not bool(s.get("aberto", True)))
        tk.Checkbutton(w, text="A loja está fechada hoje", variable=fechado, bg=BG, activebackground=BG, font=(FONT, 11)).pack(padx=24, pady=(10, 4), anchor="w")
        g = tk.Frame(w, bg=BG)
        g.pack(padx=24, pady=4, anchor="w")
        ao, ta = s.get("ao_chegar") or ["09:00", "10:30"], s.get("tarde") or ["13:00", "19:00"]
        campos = {}
        for r, (rot, k, val) in enumerate([("Abertura: começa", "a0", ao[0]), ("Abertura: termina", "a1", ao[1]),
                                           ("Expediente: volta do almoço", "p0", ta[0]), ("Fecha às", "p1", ta[1])]):
            tk.Label(g, text=rot, bg=BG, font=(FONT, 11)).grid(row=r, column=0, sticky="w", pady=3)
            campos[k] = tk.StringVar(value=val)
            tk.Entry(g, textvariable=campos[k], width=8, font=(FONT, 12)).grid(row=r, column=1, padx=12)
        erro = tk.StringVar()
        tk.Label(w, textvariable=erro, bg=BG, fg=RED, font=(FONT, 10), wraplength=380, justify="left").pack(padx=24, anchor="w")

        def salvar():
            try:
                def hm(t):
                    t = t.strip()
                    h, m = t.split(":")
                    if not (0 <= int(h) <= 23 and 0 <= int(m) <= 59):
                        raise ValueError
                    return "%02d:%02d" % (int(h), int(m))
                a0, a1, p0, p1 = (hm(campos[k].get()) for k in ("a0", "a1", "p0", "p1"))
                if not fechado.get() and not (hm_to_min(a0) < hm_to_min(a1) <= hm_to_min(p0) < hm_to_min(p1)):
                    erro.set("Horários fora de ordem. Use: chegada < fim da chegada <= volta < fechamento.")
                    return
            except Exception:
                erro.set("Use o formato HH:MM, por exemplo 09:00.")
                return
            novo = json.loads(json.dumps(self.cfg))
            novo["excecoes"] = [x for x in novo.get("excecoes", []) if x.get("id") != "hoje-" + iso]
            novo["excecoes"].append({"id": "hoje-" + iso, "nome": "Hoje", "de": iso, "ate": iso, "aberto": not fechado.get(),
                                     "ao_chegar": [a0, a1], "tarde": [p0, p1], "horas": []})
            self.apply_config(novo)
            self.show("Horário de hoje", "Pronto. Hoje: %s e %s às %s." % (a0, p0, p1) if not fechado.get() else "Loja marcada como fechada hoje.", "tag", 8000, True)
            w.destroy()

        def normal():
            novo = json.loads(json.dumps(self.cfg))
            novo["excecoes"] = [x for x in novo.get("excecoes", []) if x.get("id") != "hoje-" + iso]
            self.apply_config(novo)
            w.destroy()
        row = tk.Frame(w, bg=BG)
        row.pack(fill="x", padx=24, pady=14)
        Btn(row, text="Salvar", command=salvar, bg=BLUE, fg="#FFFFFF", relief="flat", font=(FONT, 11, "bold"), padx=22, pady=5, cursor="hand2").pack(side="right")
        Btn(row, text="Cancelar", command=w.destroy, relief="flat", font=(FONT, 10), padx=12, pady=5, cursor="hand2").pack(side="right", padx=8)
        if any(x.get("id") == "hoje-" + iso for x in self.cfg.get("excecoes", [])):
            Btn(row, text="Voltar ao normal", command=normal, relief="flat", font=(FONT, 10), padx=8, pady=5, cursor="hand2").pack(side="left")

    # ---- quem está no caixa: pergunta no começo do dia e na troca de turno
    def pedir_funcionario(self, titulo="Quem está no caixa agora?"):
        emps = self.funcionarios()
        if not emps:
            return
        try:
            if getattr(self, "quem_win", None) is not None and self.quem_win.winfo_exists():
                self.quem_win.lift()
                return
        except tk.TclError:
            pass
        atual = self.current_emp()
        w = self.quem_win = tk.Toplevel(self.root)
        w.title("Quem está no caixa?")
        w.configure(bg=BG)
        w.attributes("-topmost", True)
        w.geometry("+%d+%d" % (max(40, self.root.winfo_screenwidth() // 2 - 200), 110))
        tk.Label(w, text=titulo, font=(FONT, 16, "bold"), bg=BG, fg=INK).pack(padx=30, pady=(22, 4), anchor="w")
        tk.Label(w, text="Toque no seu nome. Os pontos e as tarefas ficam no seu nome.", font=(FONT, 10), bg=BG, fg=GREY).pack(padx=30, anchor="w")

        def escolher(e):
            self.set_func_manual(e["id"])
            self.state["func_confirmado"] = True
            self.save()
            self.show("Bom trabalho, %s!" % e["nome"].split()[0], "Você está no caixa agora.", "tag", 6000, True)
            w.destroy()
        for e in emps:
            sug = atual is not None and e["id"] == atual["id"]
            Btn(w, text=e["nome"] + ("   (turno agora)" if sug else ""), command=lambda e=e: escolher(e),
                      font=(FONT, 15, "bold"), bg=PINK if sug else INK, fg="#FFFFFF", activebackground=BLUE, activeforeground="#FFFFFF",
                      relief="flat", cursor="hand2", padx=20, pady=12).pack(fill="x", padx=30, pady=(12, 0))
        Btn(w, text="Agora não", command=w.destroy, relief="flat", font=(FONT, 10), bg=BG, fg=GREY, cursor="hand2").pack(pady=(12, 16))

    def checar_quem(self, d):
        """Pergunta quem está no caixa ao abrir o programa e no começo do turno de cada funcionário."""
        if not self.funcionarios() or not self.day_open:
            return
        m = d.hour * 60 + d.minute
        if not self.state.get("func_confirmado") and self.once("quem-inicio"):
            self.pedir_funcionario()
            return
        for e in self.funcionarios():
            sh = self.shift_of(e, d.weekday())
            if sh and m == sh[0] and self.once("turno-" + e["id"]):
                self.pedir_funcionario("Começou o turno de %s. Quem está no caixa?" % e["nome"].split()[0])
                return
            al = self.lunch_of(e, d.weekday())
            if sh and al:
                pn = e["nome"].split()[0]
                if m == al[0] and self.once("alm-" + e["id"]):
                    self.notify("Almoço de %s" % pn, "%s saiu para o almoço. Volta às %s" % (pn, "%02d:%02d" % divmod(al[1], 60)), "banner", 7000)
                elif m == al[1] and self.once("alv-" + e["id"]):
                    self.notify("%s voltou" % pn, "Fim do almoço de %s" % pn, "banner", 7000)

    # ---- pausa "cliente na frente"
    def set_hold(self, on):
        if on:
            self.hold_until = time.time() + self.cfg["pausa_atendimento_minutos"] * 60
            self.state["pausas"] = self.state.get("pausas", 0) + 1
            self.save()
        else:
            self.hold_until = 0
            items, self.queue_hold = self.queue_hold[:2], []
            if not self.avisa_pc("horarios"):
                items = []
            for i, (label, text, fmt, ms) in enumerate(items):
                self.root.after(6000 + i * 8000, lambda a=(label, text, fmt, ms): self.show(*a))
        self.refresh()

    def tick_hold(self):
        if self.hold_until and time.time() >= self.hold_until:
            self.set_hold(False)

    # ---- bandeja do Windows
    def start_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
        except Exception:
            self.tray = None
            self.make_pill()
            return
        try:
            img = Image.open(recurso("icone.png")).convert("RGBA").resize((64, 64), Image.LANCZOS)
        except Exception:
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            d.polygon([(16, 6), (58, 6), (58, 58), (16, 58), (4, 32)], fill=(224, 36, 111, 255))
        put = lambda c: (lambda icon=None, item=None: self.cmd_q.put(c))
        menu = pystray.Menu(
            pystray.MenuItem("Abrir checklist", put("open"), default=True),
            pystray.MenuItem("Cliente na frente (pausar avisos)", put("hold")),
            pystray.MenuItem(lambda item: "Voltar a receber os avisos" if self.mudo() else "Silenciar avisos por 1 hora", put("mudo")),
            pystray.MenuItem("Trocar funcionário", put("switch")),
            pystray.MenuItem("Agenda", put("agenda")),
            pystray.MenuItem("Horário de hoje", put("hoje")),
            pystray.MenuItem("Configurações", put("settings")),
            pystray.MenuItem("Ver os formatos de aviso", put("test")),
            pystray.MenuItem("Gerar relatório do dia", put("report")),
            pystray.MenuItem("Sair", put("quit")),
        )
        self.tray = pystray.Icon("caixa", img, "Painel do Caixa", menu)
        self.tray.run_detached()

    def make_pill(self):
        """Sem bandeja: um botãozinho discreto no canto para abrir o checklist."""
        win = self.new_win(INK)
        Btn(win, text="Caixa", command=self.open_window, bg=INK, fg="#FFFFFF", relief="flat",
                  font=(FONT, 9, "bold"), cursor="hand2", padx=8, pady=2).pack()
        win.update_idletasks()
        noactivate(win)
        l, t, r, b = work_area(self.root)
        win.geometry("+%d+%d" % (l + 4, b - 34))
        win.deiconify()
        win.attributes("-topmost", True)

    def process_cmds(self):
        while True:
            try:
                c = self.cmd_q.get_nowait()
            except queue.Empty:
                return
            if isinstance(c, tuple):
                self.on_message(c)
                continue
            if c == "open":
                self.open_window()
            elif c == "hold":
                self.set_hold(not self.holding())
            elif c == "mudo":
                self.alternar_mudo()
            elif c == "test":
                self.demo()
            elif c == "report":
                self.generate_report()
            elif c == "settings":
                self.open_settings()
            elif c == "switch":
                self.open_switch()
            elif c == "hoje":
                self.open_hoje()
            elif c == "agenda":
                self.open_agenda()
            elif c == "quem":
                self.pedir_funcionario()
            elif c == "quit":
                self.quit()

    def demo(self):
        ex = {"tag": "Sorria para o cliente", "banner": "Confira o troco antes de entregar",
              "edge": "Atenção ao receber", "ask": "Tem mercadoria para tirar etiquetas?",
              "blink": "Limpe o balcão e o caixa", "joy": "Seu sorriso muda o dia de quem chega na loja!"}
        for i, f in enumerate(("tag", "banner", "edge", "ask", "blink", "joy")):
            self.root.after(i * 2800, lambda f=f: self.show("Teste · " + f, ex[f], f, 5000, True))

    def quit(self):
        try:
            if self.local is not None:
                self.local.sair()
        except Exception:
            pass
        try:
            if self.nuvem is not None:
                self.nuvem.sair()
        except Exception:
            pass
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        self.root.destroy()

    # ---- janela do checklist
    def open_window(self):
        if self.win is not None and self.win.winfo_exists():
            self.win.deiconify()
            self.win.lift()
            self.refresh()
            return
        w = tk.Toplevel(self.root)
        self.win = w
        w.title("Painel do Caixa")
        h = max(420, min(880, w.winfo_screenheight() - 100))
        w.geometry("720x%d+40+20" % h)
        w.minsize(660, 420)
        w.configure(bg=BG)
        w.protocol("WM_DELETE_WINDOW", w.withdraw)
        W = self.w = {"am": {}, "cx": {}, "conf": {}, "lem": {}, "lem_btn": {}}

        # --- aparência (cores e degradê escolhidos em Configurações > Aparência)
        c1, c2, dg = tema.cores(self.cfg)
        mid = tema.cor_media(self.cfg)
        escuro = tema.luminosidade(mid) < 0.45
        fundo_txt = "#E8EDF5" if escuro else "#4A5668"
        sombra = tema.mistura(mid, "#000000", 0.20 if not escuro else 0.45)
        borda = tema.mistura(mid, "#FFFFFF", 0.55) if not escuro else "#46526A"
        SOFT = "#EEF2F8"
        solido = c1 if dg == "nenhum" else mid
        w.configure(bg=solido)
        estilo = dict(cartao=PAPER, sombra=sombra, borda=borda)
        K = {"c1": c1, "c2": c2, "dg": dg}

        def botao(pai, texto, cmd, tipo="suave", **kw):
            cores_ = {"escuro": (INK, "#FFFFFF"), "roxo": (ROXO, "#FFFFFF"), "azul": (BLUE, "#FFFFFF"),
                      "suave": (SOFT, BLUE), "neutro": (SOFT, INK)}
            bgc, fgc = cores_[tipo]
            opts = dict(text=texto, command=cmd, font=(FONT, 10, "bold"), bg=bgc, fg=fgc, padx=14, pady=5, fundo=PAPER)
            opts.update(kw)
            return tema.Pilula(pai, **opts)

        def cartao(pai):
            f = tk.Frame(pai, bg=PAPER)
            return f, f

        # --- topo fixo: três cartões lado a lado (relógio | agenda de hoje | botões)
        topc = tk.Canvas(w, bg=solido, highlightthickness=0, height=10)
        topc.pack(side="top", fill="x")
        g1 = topc.create_image(0, 0, anchor="nw", tags=("fundo",))
        ptop = tema.Colunas(topc, (27, 46, 27), sombra=sombra, borda=borda, margem=12, gap=6, topo=4, pad=6, raio=12,
                            ao_medir=lambda y: topc.configure(height=y) if int(topc.cget("height")) != y else None)

        # cartão 1 (escuro): relógio, fase, funcionário e botão de pausa
        c_rel = tk.Frame(topc, bg=INK)
        ptop.add(c_rel, INK)
        W["date"] = tk.Label(c_rel, text="", font=(FONT, 9), bg=INK, fg="#AEB8C6", anchor="w", wraplength=165, justify="left")
        W["date"].pack(fill="x")
        W["clock"] = tk.Label(c_rel, text="", font=(FONT, 24, "bold"), bg=INK, fg="#FFFFFF", anchor="w")
        W["clock"].pack(fill="x")
        W["phase"] = tk.Label(c_rel, text="", font=(FONT, 10, "bold"), bg=INK, fg="#FFD0E3", anchor="w")
        W["phase"].pack(fill="x")
        W["emp"] = tk.Label(c_rel, text="", font=(FONT, 10), bg=INK, fg="#FFFFFF", anchor="w", wraplength=170, justify="left")
        W["emp"].pack(fill="x", pady=(2, 0))
        W["pts"] = tk.Label(c_rel, text="", font=(FONT, 9, "bold"), bg=INK, fg="#FFD0E3", anchor="w", wraplength=170, justify="left")
        W["nivel"] = tk.Label(c_rel, text="", font=(FONT, 9), bg=INK, fg=GREY, anchor="w")
        W["hold"] = tema.Pilula(c_rel, text="", command=lambda: self.set_hold(not self.holding()), bg="#2D3B50", fg="#FFFFFF",
                                font=(FONT, 9, "bold"), pady=5, raio=12, fundo=INK)
        W["hold"].pack(side="bottom", fill="x", pady=(6, 0))

        # cartão 2: botão Agenda grande + lista "Agenda de hoje" com caixinhas
        c_ag = tk.Frame(topc, bg=PAPER)
        ptop.add(c_ag)
        tema.Pilula(c_ag, text="AGENDA", command=self.open_agenda, bg=ROXO, fg="#FFFFFF", font=(FONT, 16, "bold"),
                    pady=7, raio=16, fundo=PAPER).pack(fill="x")
        tk.Label(c_ag, text="Agenda de hoje", font=(FONT, 10, "bold"), bg=PAPER, fg=INK, anchor="w").pack(fill="x", pady=(8, 0))
        W["ag_hoje"] = tk.Frame(c_ag, bg=PAPER)
        W["ag_hoje"].pack(fill="both", expand=True)
        W["ag_sig"] = None

        # cartão 3: botões em coluna
        c_bt = tk.Frame(topc, bg=PAPER)
        ptop.add(c_bt)
        for txt, cmd in (("Relatório do dia", self.generate_report), ("Horário de hoje", self.open_hoje)):
            botao(c_bt, txt, cmd, "roxo", font=(FONT, 10, "bold"), pady=6, raio=14).pack(fill="x", pady=(0, 6))
        W["btn_emp"] = botao(c_bt, "Troca de funcionário", self.open_switch, "roxo", font=(FONT, 10, "bold"), pady=6, raio=14)
        W["btn_emp"].pack(fill="x")
        W["btn_emp_pai"] = c_bt
        W["bar"] = tk.Canvas(w, height=1, highlightthickness=0)      # (barra semanal antiga: não é mais exibida)

        # --- rodapé: só a linha de progresso do dia + textos pequenos
        rod = tk.Frame(w, bg=solido)
        rod.pack(side="bottom", fill="x")
        W["dbar"] = tk.Canvas(rod, height=4, bg=tema.mistura(mid, "#FFFFFF", 0.35) if not escuro else "#3A455C", highlightthickness=0)
        W["dbar"].pack(fill="x", padx=18, pady=(4, 0))
        W["dbar_cor"] = (tema.mistura(mid, "#FFFFFF", 0.35) if not escuro else "#3A455C")
        linha = tk.Frame(rod, bg=solido)
        linha.pack(fill="x", padx=18, pady=(2, 5))
        W["prog"] = tk.Label(linha, text="", font=(FONT, 9), bg=solido, fg=fundo_txt, anchor="w")
        W["prog"].pack(side="left")
        W["week"] = tk.Label(linha, text="", font=(FONT, 9), bg=solido, fg=fundo_txt, anchor="w")
        W["week"].pack(side="left", padx=(14, 0))
        W["gear"] = tema.Engrenagem(linha, self.open_settings, cor=fundo_txt, fundo=solido)
        W["gear"].pack(side="right", padx=(10, 0))
        W["stats"] = tk.Label(linha, text="", font=(FONT, 9), bg=solido, fg=fundo_txt, anchor="e")
        W["stats"].pack(side="right")

        # --- área com rolagem (os cartões flutuam sobre o fundo)
        body = tk.Frame(w, bg=solido)
        body.pack(fill="both", expand=True)
        cv = tk.Canvas(body, bg=solido, highlightthickness=0)
        sb = tk.Scrollbar(body, orient="vertical", command=cv.yview)
        g2 = cv.create_image(0, 0, anchor="nw", tags=("fundo",))

        def rolou(a, b):
            sb.set(a, b)
            cv.coords(g2, 0, cv.canvasy(0))
        cv.configure(yscrollcommand=rolou)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)

        def medido(y):
            cv.configure(scrollregion=(0, 0, max(1, cv.winfo_width()), y))
        pila = tema.Pilha(cv, ao_medir=medido, gap=5, margem=12, pad=5, raio=12, **estilo)
        imgs = {}

        def pintar():
            imgs["t"] = None
            try:
                if not w.winfo_exists():
                    return
                LW, LH = w.winfo_width(), w.winfo_height()
                full = tema.imagem_degrade(tk, LW, LH, K["c1"], K["c2"], K["dg"])
                if full is None:
                    return
                ht = max(1, topc.winfo_height())
                p1, p2 = tk.PhotoImage(), tk.PhotoImage()
                p1.tk.call(p1, "copy", full, "-from", 0, 0, LW, min(ht, LH))
                p2.tk.call(p2, "copy", full, "-from", 0, min(ht, LH - 1), LW, LH)
                imgs["p"] = (full, p1, p2)
                topc.itemconfigure(g1, image=p1)
                cv.itemconfigure(g2, image=p2)
                cv.coords(g2, 0, cv.canvasy(0))
            except Exception:
                pass

        def repintar(e=None):
            if e is not None and e.widget is not w and e.widget is not topc:
                return
            if imgs.get("t"):
                try:
                    w.after_cancel(imgs["t"])
                except Exception:
                    pass
            imgs["t"] = w.after(150, pintar)
        w.bind("<Configure>", repintar, add="+")
        topc.bind("<Configure>", repintar, add="+")
        w.after(250, pintar)

        def recolorir():
            """Tema 'Muda com o dia': a cada minuto confere se as cores mudaram e repinta o fundo."""
            try:
                if not w.winfo_exists():
                    return
                if self.cfg.get("tema_nome") == tema.AUTO:
                    n1, n2, _d = tema.cores(self.cfg)
                    if (n1, n2) != (K["c1"], K["c2"]):
                        K["c1"], K["c2"] = n1, n2
                        m = tema.cor_media(self.cfg)
                        esc = tema.luminosidade(m) < 0.45
                        txt = "#E8EDF5" if esc else "#4A5668"
                        for wd in (w, body, cv, topc, rod, linha):
                            wd.configure(bg=m)
                        for k in ("prog", "week", "stats"):
                            W[k].configure(bg=m, fg=txt)
                        W["gear"].recolorir(m, txt)
                        W["dbar"].configure(bg=tema.mistura(m, "#FFFFFF", 0.35) if not esc else "#3A455C")
                        sb_ = tema.mistura(m, "#000000", 0.20 if not esc else 0.45)
                        bd_ = tema.mistura(m, "#FFFFFF", 0.55) if not esc else "#46526A"
                        for pl in (ptop, pila):
                            pl.recolorir(sb_, bd_)
                        pintar()
                w.after(60000, recolorir)
            except Exception:
                pass
        if self.cfg.get("tema_nome") == tema.AUTO:
            w.after(60000, recolorir)

        def wheel(e):
            step = -1 if (getattr(e, "delta", 0) > 0 or getattr(e, "num", 0) == 4) else 1
            cv.yview_scroll(step * 2, "units")
        w.bind("<MouseWheel>", wheel)
        w.bind("<Button-4>", wheel)
        w.bind("<Button-5>", wheel)

        def section(title, hours, cor=PINK, chave=None):
            f, corpo = cartao(cv)
            pila.add(f)
            hdr = tk.Frame(corpo, bg=PAPER)
            hdr.pack(fill="x", padx=4, pady=(0, 1))
            tk.Label(hdr, text=title, font=(FONT, 10, "bold"), bg=PAPER, fg=INK).pack(side="left")
            lh = tk.Label(hdr, text=hours, font=(FONT, 9), bg=SOFT, fg=GREY, padx=9, pady=1)
            lh.pack(side="left", padx=10)
            if chave:
                W[chave] = lh
            return corpo
        a, p = self.cfg["ao_chegar_horario"], self.cfg["tarde_horario"]
        fa = section("Abertura", "%s – %s" % tuple(a), ORANGE)
        grade = tk.Frame(fa, bg=PAPER)
        grade.pack(fill="x", padx=4, pady=(0, 2))
        grade.columnconfigure(0, weight=1, uniform="ac")
        grade.columnconfigure(1, weight=1, uniform="ac")
        for n_, (iid, name) in enumerate(self.cfg["ao_chegar"]):
            var = tk.BooleanVar(value=bool(self.state["am"].get(iid)))
            tema.Marca(grade, text=name, variable=var, font=(FONT, 10), fundo=PAPER, fg=INK, cor=GREEN, alt=20,
                       command=lambda i=iid, v=var: self.set_am(i, v.get())).grid(row=n_ // 2, column=n_ % 2, sticky="we", padx=2)
            W["am"][iid] = var

        # Conferências: um cartão só, sem separar manhã e tarde. Só aparece o que está na hora; o que foi feito some e fica a próxima, com o horário.
        fp = section("Conferências", self.texto_faixa_conf(), BLUE, "conf_hdr")
        chips = tk.Frame(fp, bg=PAPER)
        chips.pack(fill="x", padx=4, pady=(0, 2))
        tk.Label(chips, text="Caixa", font=(FONT, 9), bg=PAPER, fg=GREY).pack(side="left", padx=(0, 6))
        W["cx_fim"] = tk.Label(chips, text="", font=(FONT, 9), bg=PAPER, fg=GREEN)
        for hh in self.cfg["horas_caixa"]:
            b = tema.Pilula(chips, text="", font=(FONT, 8, "bold"), minw=70, pady=3, padx=8, raio=10, fundo=PAPER,
                            command=lambda hh=hh: self.toggle_cx(hh))
            W["cx"][hh] = b                       # quem aparece é decidido no refresh()
        W["cx_chips"] = chips
        W["cx_sig"] = None
        rows_conf = tk.Frame(fp, bg=PAPER)
        rows_conf.pack(fill="x")
        W["conf_row"], W["conf_ordem"], W["conf_sig"] = {}, [], None
        for cid, name, note in self.cfg["conferencias"]:
            row = tk.Frame(rows_conf, bg=PAPER)
            lf = tk.Frame(row, bg=PAPER)
            lf.pack(side="left", fill="x", expand=True)
            l1 = tk.Frame(lf, bg=PAPER)
            l1.pack(fill="x")
            tk.Label(l1, text=name, font=(FONT, 10, "bold"), bg=PAPER, fg=INK, anchor="w").pack(side="left")
            st = tk.Label(l1, text="", font=(FONT, 8), bg=PAPER, fg=GREY, anchor="w")
            st.pack(side="left", padx=(8, 0))
            if note:
                tk.Label(lf, text=note, font=(FONT, 8), bg=PAPER, fg="#8A96A6", anchor="w", wraplength=420, justify="left").pack(fill="x")
            botao(row, "Conferi", lambda c=cid: self.set_conf(c), "azul", font=(FONT, 9, "bold"), padx=12, pady=3, raio=10).pack(side="right")
            W["conf"][cid] = st
            W["conf_row"][cid] = row
            W["conf_ordem"].append(cid)
        foot = tk.Frame(fp, bg=PAPER)
        foot.pack(fill="x", padx=4, pady=(4, 0))
        W["conf_prox"] = tk.Label(foot, text="", font=(FONT, 9), bg=PAPER, fg=GREY, anchor="w")
        W["conf_prox"].pack(side="left")
        W["desf"] = tk.Label(foot, text="", font=(FONT, 8, "underline"), bg=PAPER, fg=GREY, cursor="hand2")
        W["desf"].bind("<Button-1>", lambda e: self.desfazer_ultima())
        W["desf_pai"] = foot

        lems = lembretes_cfg(self.cfg)
        if lems:
            fl = section("Lembretes", "maquininha e outros", ROXO)
            for lid, mn, nome, texto, curto in lems:
                row = tk.Frame(fl, bg=PAPER)
                row.pack(fill="x", padx=4, pady=1)
                l1 = tk.Frame(row, bg=PAPER)
                l1.pack(side="left", fill="x", expand=True)
                tk.Label(l1, text=nome, font=(FONT, 10, "bold"), bg=PAPER, fg=INK, anchor="w").pack(side="left")
                st = tk.Label(l1, text="", font=(FONT, 8), bg=PAPER, fg=GREY, anchor="w")
                st.pack(side="left", padx=(8, 0))
                bt = botao(row, "Feito", lambda i=lid: self.set_lem(i), "azul", font=(FONT, 9, "bold"), padx=10, pady=1, raio=9)
                bt.pack(side="right")
                W["lem"][lid] = st
                W["lem_btn"][lid] = bt
        tema.polir(w)
        self.refresh()

    def texto_faixa_conf(self):
        a, p = self.ranges()
        ini = min([p[0]] + [int(h) * 60 for h in self.cfg["horas_caixa"]])
        return "%02d:%02d – %02d:%02d" % (ini // 60, ini % 60, p[1] // 60, p[1] % 60)

    def conf_visivel(self, cid, m):
        """A conferência está na hora (ou atrasada)? Se acabou de ser feita, ou ainda não chegou a hora, fica escondida."""
        if not self.day_open:
            return False
        q = self.pend.get("conf-" + str(cid))
        if q:
            return not self.p_done(q)
        a, p = self.ranges()
        if not self.state["last"].get(cid):
            return m >= p[0] + 30
        return self.is_stale(cid, m)

    def conf_proxima(self, cid):
        """Quando essa conferência volta a ser pedida (timestamp), ou None se não volta mais hoje."""
        if not self.day_open:
            return None
        a, p = self.ranges()
        last = self.state["last"].get(cid)
        if last:
            t = last + self.cfg["repetir_conferencia_minutos"] * 60
        else:
            t = dt.datetime.combine(dt.date.today(), dt.time()).timestamp() + (p[0] + 30) * 60
        d = dt.datetime.fromtimestamp(t)
        if d.date() != dt.date.today() or d.hour * 60 + d.minute >= p[1]:
            return None
        return t

    def desfazer_ultima(self):
        u = self.state.get("ult")
        if not u or time.time() - u.get("ts", 0) > 600:
            return
        if u["k"] == "cx":
            self.unrecord("cx", u["id"])
            self.state["cx"][str(u["id"])] = 0
        elif u["k"] == "conf":
            self.unrecord("conf", u["id"])
            self.state["last"][u["id"]] = u.get("prev") or 0
        self.state["ult"] = None
        self.save()
        self.refresh()

    def set_am(self, iid, val):
        if val:
            self.record("am", iid, "lista")
            self.state["am"][iid] = time.time()
        else:
            self.unrecord("am", iid)
            self.state["am"][iid] = 0
        self.save()
        self.refresh()
        if val:
            self.after_done("am", iid)

    def toggle_cx(self, h):
        k = str(h)
        agora = dt.datetime.now()
        if not self.state["cx"].get(k) and int(h) * 60 > agora.hour * 60 + agora.minute:
            self.show("Ainda não é a hora", "O caixa das %dh só pode ser conferido a partir das %02d:00." % (h, h), "tag", 6000, True)
            return
        if self.state["cx"].get(k):
            self.unrecord("cx", h)
            self.state["cx"][k] = 0
        else:
            self.record("cx", h, "lista")
            self.state["cx"][k] = time.time()
            self.state["ult"] = {"k": "cx", "id": k, "ts": time.time(), "nome": "Caixa das %dh" % h}
        self.save()
        self.refresh()
        if self.state["cx"].get(k):
            self.after_done("cx", h)

    def set_lem(self, lid):
        if not self.state["lem"].get(lid):
            for i, mn, nome, *_ in lembretes_cfg(self.cfg):
                agora = dt.datetime.now()
                if i == lid and mn > agora.hour * 60 + agora.minute:
                    self.show("Ainda não é a hora", "%s só pode ser marcado a partir das %02d:%02d." % (nome.split(" (")[0], mn // 60, mn % 60), "tag", 6000, True)
                    return
        if self.state["lem"].get(lid):
            self.unrecord("lem", lid)
            self.state["lem"][lid] = 0
        else:
            self.record("lem", lid, "lista")
            self.state["lem"][lid] = time.time()
        self.save()
        self.refresh()
        if self.state["lem"].get(lid):
            self.after_done("lem", lid)

    def set_conf(self, cid):
        # anti-spam: sem aviso pendente, repetir a mesma conferência logo em seguida não vale nada
        pid = "conf-%s" % cid
        espera = int(self.cfg.get("conferencia_espera_minutos", 30))
        ult = self.state["last"].get(cid) or 0
        agora = dt.datetime.now()
        if pid not in self.pend and not self.conf_visivel(cid, agora.hour * 60 + agora.minute):
            prox = self.conf_proxima(cid)
            self.show("Ainda não é a hora", "Essa conferência só vale a partir das %s." % (hm(prox) if prox else "próxima vez"), "tag", 6000, True)
            return
        if pid not in self.pend and ult and time.time() - ult < espera * 60:
            falta = int(espera - (time.time() - ult) / 60.0) + 1
            self.show("Já conferido", "Essa conferência foi feita às %s. Só vale de novo daqui a uns %d min, ou quando o aviso aparecer."
                      % (dt.datetime.fromtimestamp(ult).strftime("%H:%M"), falta), "tag", 7000, True)
            return
        self.record("conf", cid, "lista")
        self.state["ult"] = {"k": "conf", "id": cid, "ts": time.time(), "prev": ult, "nome": self.task_name("conf", cid)}
        self.state["last"][cid] = time.time()
        self.conf_gate_until = time.time() + self.cfg["intervalo_entre_conferencias_minutos"] * 60
        self.save()
        self.refresh()
        self.after_done("conf", cid)

    def atualiza_agenda_hoje(self):
        """Mini-lista 'Agenda de hoje' no topo do painel (caixinha marca como feito)."""
        try:
            W = self.w
            fr = W.get("ag_hoje")
            if fr is None or not fr.winfo_exists() or agenda is None:
                return
            todos = [x for x in agenda.da_data(self.agenda, today()) if not x.get("apagado")]
            todos.sort(key=lambda x: (1 if x.get("feito") else 0, x.get("hora", "")))
            sig = tuple((x["id"], bool(x.get("feito")), x.get("cliente") or x.get("titulo"), x.get("hora")) for x in todos)
            if sig == W.get("ag_sig"):
                return
            W["ag_sig"] = sig
            for c in fr.winfo_children():
                c.destroy()
            if not todos:
                tk.Label(fr, text="Nada agendado para hoje.", font=(FONT, 9), bg=PAPER, fg=GREY, anchor="w").pack(fill="x", pady=(4, 0))
                return
            for x in todos[:4]:
                var = tk.BooleanVar(value=bool(x.get("feito")))
                quando = "Qualquer" if agenda.e_qualquer(x.get("janela")) else x.get("hora", "")
                nome = (x.get("cliente") or x.get("titulo") or "")[:26]

                def alterna(i=x["id"], v=var):
                    it = next((y for y in self.agenda if y["id"] == i), None)
                    if not it:
                        return
                    if v.get():
                        self.ag_fechar(i)
                        self.ag_gravar(dict(it, feito=time.time()))
                    else:
                        self.ag_gravar(dict(it, feito=0))
                    self.ag_atualizar_janela()
                tema.Marca(fr, text="%s  %s" % (quando, nome), variable=var, font=(FONT, 10), fundo=PAPER, fg=INK,
                           cor=GREEN, alt=22, command=alterna).pack(fill="x")
            if len(todos) > 4:
                tk.Label(fr, text="+ %d na Agenda" % (len(todos) - 4), font=(FONT, 9), bg=PAPER, fg=GREY, anchor="w").pack(fill="x")
        except Exception:
            pass

    def refresh(self):
        self.atualiza_agenda_hoje()
        try:
            if self.win is not None and not self.win.winfo_exists():
                self.win = None
        except tk.TclError:
            return
        if self.win is None or not self.w:
            return
        W = self.w
        d = dt.datetime.now()
        m = d.hour * 60 + d.minute
        ph = self.phase(m)
        meses = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]
        dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
        W["date"].config(text="CAIXA · %s%s, %d de %s" % (dias[d.weekday()], "-feira" if d.weekday() < 5 else "", d.day, meses[d.month - 1]))
        W["clock"].config(text=d.strftime("%H:%M"))
        W["phase"].config(text={"pre": "Antes de abrir", "am": "Abertura", "lunch": "Almoço", "pm": "Expediente", "end": "Expediente encerrado", "closed": "Loja fechada hoje"}[ph])
        for iid, var in W["am"].items():
            var.set(bool(self.state["am"].get(iid)))
        # Conferências: some o que foi feito; aparece só o que está na hora, e a próxima com o horário
        if W.get("conf_hdr") is not None:
            W["conf_hdr"].config(text=self.texto_faixa_conf())
        vis, proximo = [], None
        for h in sorted(W["cx"]):
            b = W["cx"][h]
            if self.state["cx"].get(str(h)) or not self.day_open:
                continue
            if m >= h * 60 + 60:
                b.config(text="%dh · faltou" % h, bg="#FFF1DD", fg="#B25E00")
                vis.append(h)
            elif m >= h * 60:
                b.config(text="%dh · conferir" % h, bg=PINK, fg="#FFFFFF")
                vis.append(h)
            elif proximo is None:
                proximo = h
                b.config(text="%dh · libera às %02d:00" % (h, h), bg="#E9EDF2", fg=GREY)
                vis.append(h)
        chave = (tuple(vis), self.day_open)
        if chave != W.get("cx_sig"):
            W["cx_sig"] = chave
            for b in W["cx"].values():
                b.pack_forget()
            for h in vis:
                W["cx"][h].pack(side="left", padx=(0, 4))
            W["cx_fim"].pack_forget()
            if not vis and self.day_open:
                W["cx_fim"].config(text="tudo conferido por hoje")
                W["cx_fim"].pack(side="left")
        visc = [cid for cid in W["conf_ordem"] if self.conf_visivel(cid, m)]
        if tuple(visc) != W.get("conf_sig"):
            W["conf_sig"] = tuple(visc)
            for r in W["conf_row"].values():
                r.pack_forget()
            for cid in W["conf_ordem"]:
                if cid in visc:
                    W["conf_row"][cid].pack(fill="x", padx=4, pady=2)
        for cid in visc:
            last = self.state["last"].get(cid)
            if last:
                W["conf"][cid].config(text="última às %s · há %s · conferir de novo" % (hm(last), ago_txt(time.time() - last)), fg="#B25E00")
            else:
                W["conf"][cid].config(text="ainda não conferido hoje", fg="#B25E00")
        futuros = []
        for cid, nome, *_ in self.cfg["conferencias"]:
            if cid not in visc:
                t = self.conf_proxima(cid)
                if t:
                    futuros.append((t, nome))
        if futuros:
            t, nome = min(futuros)
            W["conf_prox"].config(text="Próxima: %s às %s" % (nome, hm(t)))
        elif not visc and self.day_open:
            W["conf_prox"].config(text="Conferências de hoje concluídas")
        else:
            W["conf_prox"].config(text="")
        u = self.state.get("ult")
        if u and time.time() - u.get("ts", 0) <= 600:
            W["desf"].config(text="Desfazer: %s" % u.get("nome", ""))
            if not W["desf"].winfo_ismapped():
                W["desf"].pack(side="right")
        elif W["desf"].winfo_ismapped():
            W["desf"].pack_forget()
        for lid, mn, nome, texto, curto in lembretes_cfg(self.cfg):
            lbl, bt = W["lem"].get(lid), W["lem_btn"].get(lid)
            if lbl is None:
                continue
            ts = self.state["lem"].get(lid)
            if ts:
                lbl.config(text="feito às %s" % hm(ts), fg=GREEN)
                bt.config(text="Desfazer", bg="#E9EDF2", fg=GREY)
            elif m >= mn and ph in ("am", "lunch", "pm", "end"):
                lbl.config(text="pendente desde %02d:%02d" % (mn // 60, mn % 60), fg="#B25E00")
                bt.config(text="Feito", bg=BLUE, fg="#FFFFFF")
            elif m >= mn:
                lbl.config(text="às %02d:%02d" % (mn // 60, mn % 60), fg=GREY)
                bt.config(text="Feito", bg=BLUE, fg="#FFFFFF")
            else:
                lbl.config(text="libera às %02d:%02d" % (mn // 60, mn % 60), fg=GREY)
                bt.config(text="Feito", bg="#E9EDF2", fg="#9AA5B4")
        done, total = self.counts()
        W["prog"].config(text="%d de %d tarefas do dia" % (done, total))
        try:
            db = W["dbar"]
            db.delete("all")
            wd = max(db.winfo_width(), 10)
            frac = (done / float(total)) if total else 0
            db.create_rectangle(0, 0, int(wd * frac), 4, fill=GREEN if frac >= 1 else PINK, outline="")
        except Exception:
            pass
        if self.holding():
            left = int(self.hold_until - time.time())
            W["hold"].config(text="Em pausa %d:%02d · voltar" % (left // 60, left % 60), bg=BLUE, fg="#FFFFFF")
        else:
            W["hold"].config(text="Cliente na frente", bg="#2D3B50", fg="#FFFFFF")
        W["stats"].config(text=self.texto_avisos() or ("Avisos hoje: %d · Confirmados: %d" % (self.state["shown"], self.state["ok"])))
        # placar
        emp = self.current_emp()
        W["emp"].config(text=("No caixa agora: %s%s" % (emp["nome"], " (escolhido à mão)" if self.state.get("func_manual") else "")) if emp else "")
        if emp:
            W["btn_emp"].pack(fill="x")
        else:
            W["btn_emp"].pack_forget()
        if self.cfg.get("mostrar_pontos", True):
            si = self.score_info()
            W["pts"].config(text="%sHoje: %d pontos  ·  Sequência: %s" % (si["func"] + " · " if si["func"] else "", si["pontos"], self.streak_txt(self.score_fid())))
            W["nivel"].config(text=("Nível: %s" % si["nivel"]) + (" · faltam %d pontos para %s" % (si["falta"], si["proximo"]) if si["proximo"] else ""))
            meta = si["meta"]
            if meta > 0:
                frac = min(1.0, si["semana"] / float(meta))
                bar = W["bar"]
                bar.delete("all")
                wd = max(bar.winfo_width(), 10)
                bar.create_rectangle(0, 0, int(wd * frac), 12, fill=GREEN if frac >= 1 else PINK, outline="")
                W["week"].config(text="Semana: %d de %d pontos%s" % (si["semana"], meta, " (meta batida!)" if frac >= 1 else ""))
            else:
                W["bar"].delete("all")
                W["week"].config(text="")
        else:
            for k in ("pts", "nivel", "week"):
                W[k].config(text="")
            W["bar"].delete("all")
        for k in ("pts",):
            try:
                if W[k].cget("text") and not W[k].winfo_ismapped():
                    W[k].pack(fill="x")
                elif not W[k].cget("text") and W[k].winfo_ismapped():
                    W[k].pack_forget()
            except Exception:
                pass

    # ---- configurações
    def open_settings(self):
        pw = self.cfg.get("senha_config") or ""
        if pw:
            from tkinter import simpledialog
            parent = self.win if (self.win is not None and self.win.winfo_exists()) else self.root
            if simpledialog.askstring("Configurações", "Digite a senha:", show="*", parent=parent) != pw:
                return
        try:
            import configuracoes
            configuracoes.abrir(self)
        except Exception:
            log("configuracoes: " + traceback.format_exc())
            self.show("Configurações", "Não consegui abrir as configurações. Veja o arquivo erro.log.", "tag", 12000, test=True)

    def apply_config(self, new, remoto=False):
        self.cfg = new
        if not remoto:
            # a revisão tem de ser maior que qualquer uma já vista, mesmo que o relógio deste computador esteja atrasado
            self.cfg["cfg_rev"] = max(int(time.time() * 1000), int(getattr(self, "rev_visto", 0)) + 1, int(new.get("cfg_rev", 0)) + 1)
        save_json(CONFIG_FILE, self.cfg)             # primeiro grava no disco; o resto pode falhar sem perder a alteração
        try:
            self.apply_day()
            if not remoto:
                self.empurrar_config()
            self.sync_soon()
            self.next_random = self.sched_random()
            self.fired = {k for k in self.fired if not k.startswith("lem")}
            if self.win is not None and self.win.winfo_exists():
                self.win.destroy()
                self.win, self.w = None, {}
                self.open_window()
            self.refresh()
        except Exception:
            log("apply_config: " + traceback.format_exc())
            if not remoto:
                raise

    # ---- laço principal
    def tick(self):
        try:
            self.process_cmds()
            d = dt.datetime.now()
            m = d.hour * 60 + d.minute
            if m != self.last_min:
                self.last_min = m
                self.on_minute(d)
            if self.fim_alvo and time.time() >= self.fim_alvo:
                self.fim_alvo = None
                if not self.state.get("relatorio_gerado"):
                    self.end_of_day()
            self.tick_pending(m)
            self.tick_random(m)
            self.tick_hold()
            self.refresh()
        except Exception:
            log("tick: " + traceback.format_exc())
        try:
            self.root.after(1000, self.tick)
        except Exception:
            pass


def pasta_instalacao():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "PainelDoCaixa")


def falar_com_instancia(msg, espera=0.0):
    """Manda uma palavra para o programa que já está rodando. Devolve True se havia um."""
    try:
        c = socket.create_connection(("127.0.0.1", PORTA), timeout=2)
        c.sendall(msg)
        c.close()
        if espera:
            time.sleep(espera)
        return True
    except OSError:
        return False


def versao_atual():
    try:
        with open(recurso("versao.txt"), "r", encoding="utf-8") as f:
            return int(f.read().strip())
    except Exception:
        return 0                                   # rodando pelo código-fonte: sem verificação


def recurso(nome):
    """Caminho de um arquivo que acompanha o programa (funciona no .exe e no código-fonte)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, nome)


def instalar_e_abrir():
    """Versão .exe: ao abrir de qualquer pasta, copia-se para AppData, registra o início com o Windows e abre dali.
    Assim basta baixar o .exe e dar dois cliques; baixar uma versão nova e abrir também atualiza."""
    if not (FROZEN and sys.platform == "win32") or os.environ.get("CAIXA_DADOS"):
        return False
    try:
        import shutil
        destino_dir = pasta_instalacao()
        destino = os.path.join(destino_dir, "PainelDoCaixa.exe")
        atual = os.path.abspath(sys.executable)
        if os.path.normcase(atual) == os.path.normcase(destino):
            return False
        os.makedirs(destino_dir, exist_ok=True)
        if falar_com_instancia(b"sair"):          # fecha a versão antiga para poder trocar o arquivo
            for _ in range(20):
                time.sleep(0.5)
                try:
                    probe = socket.socket()
                    probe.bind(("127.0.0.1", PORTA))
                    probe.close()
                    break
                except OSError:
                    continue
        for _ in range(10):
            try:
                shutil.copy2(atual, destino)
                break
            except OSError:
                time.sleep(0.5)
        else:
            return False
        subprocess.Popen([destino], cwd=destino_dir, creationflags=0x00000008 | 0x00000200)
        return True
    except Exception:
        log("instalar: " + traceback.format_exc())
        return False


def ensure_autostart():
    """Versão .exe: registra o programa para abrir sozinho com o Windows."""
    if not (FROZEN and sys.platform == "win32"):
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "PainelDoCaixa", 0, winreg.REG_SZ, '"%s"' % sys.executable)
    except Exception:
        log("autostart: " + traceback.format_exc())


def ouvir_instancia(lock, app):
    """O socket de instância única também recebe pedidos de outras cópias: 'abrir' (mostra a janela) e 'sair' (atualização)."""
    def run():
        try:
            lock.listen(5)
            while True:
                conn, _ = lock.accept()
                try:
                    conn.settimeout(1)
                    dado = conn.recv(16)
                    conn.close()
                except OSError:
                    continue
                app.cmd_q.put("quit" if dado.startswith(b"sair") else "open")
        except OSError:
            return
    threading.Thread(target=run, daemon=True).start()


def main():
    if instalar_e_abrir():
        return
    try:  # uma cópia só
        lock = socket.socket()
        lock.bind(("127.0.0.1", PORTA))
    except OSError:
        falar_com_instancia(b"abrir")          # já está rodando: só mostra a janela
        return
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    ensure_autostart()
    try:
        app = App()
        ouvir_instancia(lock, app)
        app.root.mainloop()
    except Exception:
        log("main: " + traceback.format_exc())
    finally:
        lock.close()


if __name__ == "__main__":
    main()
