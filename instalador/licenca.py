"""licenca.py — licença do Estúdio (22/11). O painel só funciona com compra ativa.

Servidor: Cloudflare Worker (pasta licenca-worker/) que recebe os webhooks das plataformas de venda e guarda as
licenças no KV. Aqui no PC:
  - ativar(email, chave): pergunta ao servidor e prende a licença a ESTE computador (id da máquina);
  - revalidar(): de tempos em tempos confere online; sem internet vale por TOLERANCIA_DIAS desde a última confirmação;
    reembolso/chargeback (status "cancelada") bloqueia na hora;
  - desativar(): solta este PC (para usar em outro computador).
Modo dono: arquivo .licenca-dono na pasta do editor (nunca vai no pacote: arquivos com ponto são pulados).
"""
import re
import base64
import hashlib
import json
import os
import platform
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARQ = ROOT / "licenca.json"
DONO = ROOT / ".licenca-dono"
URL = os.environ.get("ESTUDIO_LICENCA_URL") or "https://licenca.estudioautomatico.app"
# 17/12: endereço reserva (MESMO Worker, domínio workers.dev). Só é usado quando o principal dá DNS/timeout
# (filtro de DNS, antivírus, roteador). A assinatura Ed25519 do token continua sendo conferida com a mesma PUB.
RESERVA = os.environ.get("ESTUDIO_LICENCA_URL_RESERVA",
                         "" if os.environ.get("ESTUDIO_LICENCA_URL") else "https://estudio-licenca.suporteselos.workers.dev")
TOLERANCIA_DIAS = 3   # D-009: 72h (antes 7 dias)
# chave PÚBLICA do servidor de licenças: o painel só aceita licença assinada pelo Worker (o arquivo local não vale sozinho)
PUB = "QlfIjBZmlPNUZdHlPrVfbZNVKd0XZPaSjvvQjexjqqw="
REVALIDAR_HORAS = 12

MSG = {
    "outro_pc": "Essa licença já está ativa em outro computador. No computador antigo, abra ⚙ Ajustes → Licença → "
                "“Desativar neste PC” e tente de novo. Se não tiver mais o computador antigo, fale com o suporte.",
    "nao_achei": "Não achei essa licença. Confira o e-mail da compra e a chave que chegou no e-mail de acesso (copie inteira).",
    "cancelada": "Essa licença foi cancelada (reembolso ou chargeback). Se acha que é engano, fale com o suporte.",
    "offline": f"Não consegui confirmar a licença pela internet há mais de {TOLERANCIA_DIAS} dias. Conecte o computador à internet "
               "e abra o painel de novo. Confira também se a data/hora do computador está certa.",
    "sem_internet": "Não consegui falar com o servidor de licença. Confira a internet e tente de novo. Se a internet "
                    "estiver funcionando, mande o arquivo licenca-erros.log (pasta do Estúdio) para o suporte.",
    # 01/12: causas separadas (antes tudo virava "sem internet")
    "ssl": "A conexão segura com o servidor de licença foi bloqueada (certificado não confere). Normalmente é o antivírus "
           "(verificação de HTTPS/“proteção web”) ou a rede da empresa. Pause a proteção web do antivírus, tente de novo "
           "e, se continuar, mande o arquivo licenca-erros.log (pasta do Estúdio) para o suporte.",
    "relogio": "A data/hora do computador está errada, e por isso a conexão segura e a licença não são aceitas. Acerte em "
               "Configurações do Windows → Hora e idioma → “Definir hora automaticamente” → “Sincronizar agora” e tente de novo.",
    "proxy": "O proxy/VPN deste computador bloqueou o servidor de licença. Desligue a VPN/proxy e tente de novo.",
    "dns": "O computador não encontrou o servidor de licença (DNS). Reinicie o roteador ou troque o DNS para 1.1.1.1/8.8.8.8 "
           "e tente de novo.",
    "timeout": "O servidor de licença demorou demais para responder (rede lenta ou instável). Tentei 3 vezes; tente de novo "
               "em alguns minutos.",
    "bloqueado": "O antivírus ou o firewall bloqueou o Estúdio (python) de acessar a internet. Libere o python.exe / Estúdio "
                 "no antivírus/firewall e tente de novo.",
    "resposta_invalida": "A rede devolveu uma página no lugar da resposta da licença (Wi-Fi com login, filtro ou antivírus). "
                         "Abra o navegador, confira se a internet está liberada e tente de novo.",
    "servidor_fora": "O servidor de licença está instável agora. Tente de novo em alguns minutos.",
    "falta_cryptography": "Falta um componente do Estúdio (cryptography) e não consegui instalar sozinho. Abra o instalador do "
                          "Estúdio de novo (ele instala o que falta) e tente ativar outra vez.",
    "falta": "Ative sua licença: digite o e-mail da compra e a chave que chegou no seu e-mail.",
}
# 23/11: cada resposta leva "cod" (a tela de licença do painel, static/recurso-licenca.js, mostra o texto em PT/EN/ES
# pelo código; "msg" continua em português para quem não traduz).


def _r(cod: str, **kw) -> dict:
    return {**kw, "cod": cod, "msg": kw.get("msg") or MSG.get(cod, "")}


def _id_bruto() -> str:
    try:
        if os.name == "nt":
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0,
                                winreg.KEY_READ | getattr(winreg, "KEY_WOW64_64KEY", 0)) as k:
                return winreg.QueryValueEx(k, "MachineGuid")[0]
        if platform.system() == "Darwin":
            out = subprocess.run(["ioreg", "-rd1", "-c", "IOPlatformExpertDevice"], capture_output=True, text=True, timeout=10).stdout
            return next((ln.split('"')[-2] for ln in out.splitlines() if "IOPlatformUUID" in ln), "")
        for f in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
            if Path(f).exists():
                return Path(f).read_text().strip()
    except Exception:
        pass
    return ""


_MAQ = None


def maquina() -> str:
    """Id estável deste computador (com sal), sem dado pessoal.
    23/11 (Yuri: "a pessoa coloca a chave só uma vez, mesmo reiniciando o PC"): logo depois de ligar o PC a leitura do id
    pode falhar uma vez; antes caía no nome do PC (outro id) e a tela pedia a chave de novo. Agora tenta 3 vezes e só
    guarda o id na memória quando leu o de verdade."""
    global _MAQ
    if _MAQ:
        return _MAQ
    bruto = ""
    for i in range(3):
        bruto = _id_bruto()
        if bruto:
            break
        time.sleep(0.5)
    if not bruto:
        return hashlib.sha256(("estudio-videos:" + platform.node() + platform.machine()).encode()).hexdigest()[:32]
    _MAQ = hashlib.sha256(("estudio-videos:" + bruto).encode()).hexdigest()[:32]
    return _MAQ


def _ler() -> dict:
    try:
        return json.loads(ARQ.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _gravar(d: dict):
    """Grava num arquivo temporário e troca de uma vez: se o PC desligar no meio, o licenca.json antigo continua
    inteiro (antes um arquivo pela metade = licença apagada = pedir a chave de novo)."""
    tmp = ARQ.with_name(ARQ.name + ".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, ARQ)


LOG = ROOT / "licenca-erros.log"   # 01/12: o aluno manda este arquivo pro suporte (não vai no pacote: .log é pulado)
TENTATIVAS = 3
TIMEOUT = 30


class ErroLicenca(OSError):
    """Falha ao falar com o servidor de licença, já com a causa (cod) para a tela mostrar a mensagem certa."""
    def __init__(self, cod: str, detalhe: str = ""):
        super().__init__(f"{cod}: {detalhe}")
        self.cod, self.detalhe = cod, detalhe


def _log(rota: str, cod: str, detalhe: str):
    """Registra a falha (sem chave/e-mail) para o aluno mandar ao suporte. Nunca derruba a ativação."""
    try:
        import ssl
        import sys
        linha = (f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {rota} | {cod} | {detalhe[:400]} | url={URL} | "
                 f"py={sys.version.split()[0]} | {ssl.OPENSSL_VERSION} | so={platform.platform()} | "
                 f"proxy={urllib.request.getproxies() or '-'}\n")
        if LOG.exists() and LOG.stat().st_size > 200_000:
            LOG.write_text(LOG.read_text(encoding="utf-8", errors="ignore")[-100_000:], encoding="utf-8")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(linha)
    except Exception:
        pass


def _classificar(e: BaseException) -> str:
    """01/12 (alunos com internet viam "sem internet"): antes QUALQUER exceção virava sem_internet. Agora separa a causa."""
    import socket
    import ssl
    r = getattr(e, "reason", None)
    base = r if isinstance(r, BaseException) else e
    txt = f"{type(base).__name__} {base}".lower()
    if isinstance(base, ssl.SSLCertVerificationError) or "certificate verify failed" in txt:
        if "not yet valid" in txt or "expired" in txt:
            return "relogio"
        return "ssl"
    if isinstance(base, ssl.SSLError) or "ssl" in txt:
        return "ssl"
    if "proxy" in txt or "tunnel connection failed" in txt:
        return "proxy"
    if isinstance(base, socket.gaierror) or "getaddrinfo" in txt or "name or service not known" in txt or "11001" in txt:
        return "dns"
    if isinstance(base, (socket.timeout, TimeoutError)) or "timed out" in txt:
        return "timeout"
    if isinstance(base, (ConnectionResetError, ConnectionAbortedError, ConnectionRefusedError, PermissionError)) \
            or "10013" in txt or "10054" in txt or "10061" in txt or "forcibly closed" in txt or "refused" in txt:
        return "bloqueado"
    return "sem_internet"


def _contexto_ssl(certifi_: bool):
    """Verificação SEMPRE ligada. Fallback: lista de certificados do certifi (Windows com raízes desatualizadas)."""
    import ssl
    if not certifi_:
        return ssl.create_default_context()
    import certifi
    return ssl.create_default_context(cafile=certifi.where())


def _uma(rota: str, corpo: dict, ctx, sem_proxy: bool, base: str | None = None) -> dict:
    req = urllib.request.Request((base or URL).rstrip("/") + rota, data=json.dumps(corpo).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "EstudioVideos/1.0"})
    hs = [urllib.request.HTTPSHandler(context=ctx)]
    if sem_proxy:
        hs.append(urllib.request.ProxyHandler({}))
    op = urllib.request.build_opener(*hs)
    try:
        with op.open(req, timeout=TIMEOUT) as r:
            bruto = r.read().decode("utf-8", errors="replace")
            data_srv = r.headers.get("Date")
    except urllib.error.HTTPError as e:   # 4xx com corpo JSON = resposta do servidor (ex.: outro_pc)
        try:
            d = json.loads(e.read().decode("utf-8") or "{}")
            if isinstance(d, dict) and d:
                return d
        except Exception:
            pass
        raise ErroLicenca("servidor_fora" if e.code >= 500 or e.code in (403, 429) else "resposta_invalida",
                          f"HTTP {e.code}") from e
    try:
        d = json.loads(bruto or "{}")
        if not isinstance(d, dict):
            raise ValueError("não é objeto")
    except ValueError as e:   # página HTML no lugar do JSON = Wi-Fi com login, antivírus ou filtro da rede
        raise ErroLicenca("resposta_invalida", "não-JSON: " + bruto[:120].replace("\n", " ")) from e
    if data_srv:
        d.setdefault("_data_servidor", data_srv)
    return d


def _post(rota: str, corpo: dict) -> dict:
    """Até TENTATIVAS vezes, timeout TIMEOUT s. Erro de certificado -> tenta com certifi; erro de proxy -> tenta direto.
    Falhou tudo: ErroLicenca(cod) com a causa real + linha no licenca-erros.log."""
    certifi_ = sem_proxy = False
    base = URL
    reserva = RESERVA if RESERVA and RESERVA.rstrip("/") != URL.rstrip("/") else ""
    ultimo = None
    for i in range(TENTATIVAS):
        try:
            return _uma(rota, corpo, _contexto_ssl(certifi_), sem_proxy, base)
        except ErroLicenca as e:
            ultimo = e
        except Exception as e:
            ultimo = ErroLicenca(_classificar(e), f"{type(e).__name__}: {e}")
        _log(rota, ultimo.cod, f"tentativa {i + 1}: {ultimo.detalhe}" + ("" if base == URL else f" (reserva {base})"))
        # 17/12: DNS bloqueado/lento no endereço principal -> tenta o endereço reserva (mesmo servidor, mesma assinatura)
        if ultimo.cod in ("dns", "timeout") and reserva and base != reserva:
            base = reserva
            continue
        if ultimo.cod in ("ssl", "relogio") and not certifi_:
            try:
                import certifi  # noqa: F401
                certifi_ = True
                continue
            except ImportError:
                pass
        if ultimo.cod == "proxy" and not sem_proxy:
            sem_proxy = True
            continue
        if i + 1 < TENTATIVAS:
            time.sleep(1.5 * (i + 1))
    raise ultimo


def _relogio_errado(data_srv: str | None) -> bool:
    """True se o relógio deste PC difere mais de 1 h da hora do servidor (cabeçalho Date)."""
    if not data_srv:
        return False
    try:
        from email.utils import parsedate_to_datetime
        return abs(parsedate_to_datetime(data_srv).timestamp() - time.time()) > 3600
    except Exception:
        return False


def _mascara(chave: str) -> str:
    c = str(chave or "")
    return ("•" * max(0, len(c) - 4)) + c[-4:] if len(c) > 4 else "••••"


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _ed25519():
    """Classe da chave pública Ed25519. 22/11 (teste PC de aluno): o requirements.txt do pacote/instalador não trazia a
    biblioteca cryptography e a licença NUNCA ativava ("respondeu sem assinatura válida"). Se faltar, instala uma vez
    (ativar já precisa de internet) e tenta de novo."""
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        return Ed25519PublicKey
    except ImportError:
        if getattr(_ed25519, "tentou", False):
            raise
        _ed25519.tentou = True
        import sys
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "cryptography"],
                       capture_output=True, timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        import importlib
        importlib.invalidate_caches()
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        return Ed25519PublicKey


def verificar_token(token: str, email: str, maq: str) -> dict | None:
    """Token do Worker = base64url(json) "." base64url(assinatura Ed25519). Devolve o conteúdo se válido para este e-mail/PC."""
    try:
        Ed25519PublicKey = _ed25519()
        corpo, ass = str(token or "").split(".", 1)
        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUB)).verify(_b64d(ass), corpo.encode())
        d = json.loads(_b64d(corpo).decode("utf-8"))
    except Exception:
        return None
    if d.get("e") != email or d.get("m") != maq or d.get("s") != "ativa":
        return None
    return d


def _dono_valido() -> bool:
    if not DONO.exists():
        return False
    try:
        conteudo = DONO.read_text(encoding="utf-8").strip()
        esperado = hashlib.sha256(f"estudio-dono-{maquina()}".encode()).hexdigest()[:16]
        return conteudo == esperado or conteudo == "dono"  # legado: "dono" aceito até migração
    except Exception:
        return False


def estado() -> dict:
    if _dono_valido():
        return _r("dono", ok=True, dono=True, msg="Modo dono (este PC).")
    d = _ler()
    if not d.get("chave") or not d.get("email"):
        return _r("falta", ok=False, dono=False)
    base = {"dono": False, "email": d["email"], "chave": _mascara(d["chave"])}
    if d.get("maquina") != maquina():
        return _r("falta", **base, ok=False)
    if d.get("status") and d.get("status") != "ativa":   # cancelada, outro_pc, nao_achei: bloqueia na hora
        return _r(d["status"] if d["status"] in MSG else "falta", **base, ok=False)
    tk = verificar_token(d.get("token"), d["email"], maquina())
    if not tk:
        return _r("falta", **base, ok=False)
    if time.time() > float(tk.get("x") or 0):   # o token vale TOLERANCIA_DIAS desde a última conferência online
        return _r("offline", **base, ok=False)
    return _r("ativa", **base, ok=True, msg="Licença ativa.")


def ativar(email: str, chave: str) -> dict:
    email, chave = str(email or "").strip().lower(), str(chave or "").strip()
    _c = re.sub(r"[^A-Z0-9]", "", chave.upper())   # 09/12: "ev ab12 cd34 ef56" / sem traços -> EV-AB12-CD34-EF56
    if re.fullmatch(r"EV[A-Z0-9]{12}", _c):
        chave = f"EV-{_c[2:6]}-{_c[6:10]}-{_c[10:14]}"
    if not email or not chave:
        return _r("falta", ok=False)
    try:
        _ed25519()
    except Exception as e:
        _log("/ativar", "falta_cryptography", repr(e))
        return _r("falta_cryptography", ok=False)
    try:
        # 09/12: aceita_email -> chave certa com e-mail digitado diferente ativa mesmo assim; o servidor devolve o e-mail da licença
        r = _post("/ativar", {"email": email, "chave": chave, "maquina": maquina(), "aceita_email": 1})
    except ErroLicenca as e:
        return _r(e.cod if e.cod in MSG else "sem_internet", ok=False, detalhe=e.detalhe)
    except Exception as e:
        _log("/ativar", "sem_internet", repr(e))
        return _r("sem_internet", ok=False, detalhe=repr(e))
    if r.get("ok") and r.get("email") and verificar_token(r.get("token"), str(r["email"]).strip().lower(), maquina()):
        email = str(r["email"]).strip().lower()   # e-mail da compra (o aluno pode ter digitado outro)
    if r.get("ok") and r.get("status", "ativa") == "ativa" and verificar_token(r.get("token"), email, maquina()):
        _gravar({"email": email, "chave": chave, "maquina": maquina(), "status": "ativa", "token": r["token"]})
        tk = verificar_token(r["token"], email, maquina())
        if _relogio_errado(r.get("_data_servidor")) or time.time() > float(tk.get("x") or 0):
            # 01/12: o servidor ativou, mas com o relógio do PC errado a tela dizia "sem internet/offline"
            _log("/ativar", "relogio", f"servidor={r.get('_data_servidor')} pc={time.strftime('%Y-%m-%d %H:%M:%S')}")
            return _r("relogio", ok=False)
        return _r("ativou", ok=True, msg="✅ Licença ativada neste computador.")
    if r.get("ok"):
        _log("/ativar", "sem_assinatura", str({k: v for k, v in r.items() if k != "token"})[:200])
        return _r("sem_assinatura", ok=False, msg="O servidor de licença respondeu sem assinatura válida. Atualize o Estúdio ou fale com o suporte.")
    erro = r.get("erro") or ("cancelada" if r.get("status") == "cancelada" else "nao_achei")
    return _r(erro if erro in MSG else "nao_achei", ok=False)


_REDE = ("sem_internet", "ssl", "proxy", "dns", "timeout", "bloqueado", "resposta_invalida", "servidor_fora")


def revalidar() -> dict:
    """Confere online. Sem internet: vale o que já estava (até TOLERANCIA_DIAS)."""
    if _dono_valido():
        return estado()
    d = _ler()
    if not d.get("chave"):
        return estado()
    if not estado().get("ok") and d.get("email"):
        # 23/11: a chave já foi digitada neste PC uma vez; se a licença ficou presa (id do PC lido errado num boot,
        # erro gravado numa revalidação, token vencido), ativa de novo sozinho com a chave guardada, sem pedir ao aluno.
        r = ativar(d["email"], d["chave"])
        if r.get("ok") or r.get("cod") in ("cancelada", "relogio", "falta_cryptography") or r.get("cod") in _REDE:
            return estado() if r.get("ok") else r
    try:
        r = _post("/validar", {"email": d["email"], "chave": d["chave"], "maquina": maquina()})
    except Exception:
        return estado()
    if r.get("ok") and r.get("status", "ativa") == "ativa" and verificar_token(r.get("token"), d["email"], maquina()):
        d.update(status="ativa", token=r["token"])
    elif r.get("status") == "cancelada" or r.get("erro") == "cancelada":
        d["status"] = "cancelada"
    elif r.get("erro") in ("outro_pc", "nao_achei"):
        d["status"] = r["erro"]
        _gravar(d)
        return {**estado(), "ok": False, "cod": r["erro"], "msg": MSG[r["erro"]]}
    _gravar(d)
    return estado()


def desativar() -> dict:
    d = _ler()
    if d.get("chave"):
        try:
            _post("/desativar", {"email": d["email"], "chave": d["chave"], "maquina": maquina()})
        except Exception as e:
            return _r("sem_internet_desativar", ok=False, detalhe=getattr(e, "detalhe", repr(e)),
                      msg="Não consegui falar com o servidor para soltar a licença deste PC: "
                          + MSG.get(getattr(e, "cod", ""), MSG["sem_internet"]))
    ARQ.unlink(missing_ok=True)
    return _r("solto", ok=True, msg="Licença solta deste computador. Agora pode ativar em outro.")


def relatar(etapa: str, ok: bool, erro: str = "") -> None:
    """09/12: falha de instalação/IA vai pro servidor (POST /relato) para a gente ver onde os alunos travam.
    Só etapa, erro (sem pasta/nome do aluno), versão do Windows, id da máquina e a chave salva. Nunca trava nem dá erro."""
    if os.environ.get("ESTUDIO_TESTE") and not os.environ.get("ESTUDIO_RELATO_TESTE"):
        return
    try:
        casa = os.path.expanduser("~")
        txt = str(erro or "").replace(casa, "~")
        txt = re.sub(r"(?i)[a-z]:[\\/]+(users|usuarios|usuários)[\\/]+[^\\/\n'\"]+", "~", txt)[-400:]
        corpo = {"etapa": re.sub(r"[^a-z0-9_.-]", "", str(etapa).lower())[:40], "ok": bool(ok), "erro": txt,
                 "so": platform.platform()[:60], "versao": "painel", "maquina": maquina(), "chave": (_ler() or {}).get("chave", "")}
        req = urllib.request.Request(URL.rstrip("/") + "/relato", data=json.dumps(corpo).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": "EstudioPainel/1.0"})
        urllib.request.urlopen(req, timeout=6).read()
    except Exception:
        pass
