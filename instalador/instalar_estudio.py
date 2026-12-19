"""instalar_estudio.py - baixa e monta o Estudio de Videos COMPLETO a partir da chave do aluno (prototipo 18/12).

Chamado pelo INSTALAR-ESTUDIO.bat com o Python oficial ja em <destino>/runtime/python.
Nada aqui e o produto: o codigo do Estudio vem do servidor da licenca, so para chave ativa, assim:
  1. ativa a chave neste PC (licenca.py, a MESMA do painel: mesmo id de maquina, mesmo licenca.json);
  2. POST /atualizacao {token} -> manifesto (lista de arquivos + sha256), assinado com Ed25519 pelo dono;
  3. baixa cada arquivo de /atualizacao/obj/<sha256> e confere o sha256 (o mesmo caminho da atualizacao automatica);
  4. bibliotecas e programas de fontes oficiais: PyPI, nodejs.org (SHASUMS256), gyan.dev (sha256), python.org (tkinter);
  5. abre o painel em http://localhost:8780.
Pode rodar de novo: pula o que ja esta certo. Nao mexe no PATH do Windows, no registro nem pede administrador.
"""
import argparse
import base64
import hashlib
import importlib.util
import json
import os
import shutil
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path, PurePosixPath

AQUI = Path(__file__).resolve().parent
TRAVADAS = AQUI / "bibliotecas-travadas.txt"
URL = (os.environ.get("ESTUDIO_LICENCA_URL") or "https://licenca.estudioautomatico.app").rstrip("/")
PUB_MANIFESTO = "b3Er4M5EpBpwLjCZDZhG5fjiRBDzc1r3tVgrhvyyn44="   # a mesma do atualizar.py do painel
LOCAL = URL.startswith(("http://127.0.0.1", "http://localhost"))   # so no teste (servidor de licenca local)
if LOCAL and os.environ.get("ESTUDIO_TESTE_PUB_MANIFESTO"):
    PUB_MANIFESTO = os.environ["ESTUDIO_TESTE_PUB_MANIFESTO"]
PY_VER = "3.12.10"
TCLTK = (f"https://www.python.org/ftp/python/{PY_VER}/amd64/tcltk.msi",
         "55c96ffad69b1c834aa52e11b9ce41637a178ba6ad6607e83956044834276e2a")
NODE_MAJOR = 24
FFMPEG = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
UA = {"User-Agent": "EstudioInstalador/1.0"}
SEM_JANELA = 0x08000000

APP = PY = PYV = None
CTX = None


def diz(t=""):
    print(t, flush=True)


def passo(n, total, t):
    diz(f"\n==> [{n}/{total}] {t}")


def parar(msg):
    diz(f"\n  PAROU: {msg}")
    sys.exit(1)


CTX_COM_CERTIFI = False


def ctx_ssl():
    """Usa a lista de certificados do certifi assim que ele existir (o passo 2 instala no proprio Python).
    Antes disso usa a do Windows. Nao guarda a do Windows para sempre: Windows recem-formatado vem sem raizes."""
    global CTX, CTX_COM_CERTIFI
    if not CTX_COM_CERTIFI:
        try:
            importlib.invalidate_caches()
            import certifi
            CTX, CTX_COM_CERTIFI = ssl.create_default_context(cafile=certifi.where()), True
        except ImportError:
            if CTX is None:
                CTX = ssl.create_default_context()
    return CTX


def _erro_certificado(e):
    """Windows recem-formatado: falta certificado raiz no Windows e o Python recusa a conexao.
    O curl.exe do proprio Windows busca a raiz que falta sozinho, entao usamos ele nesse caso."""
    base = getattr(e, "reason", e)
    return isinstance(base, ssl.SSLCertVerificationError) or "CERTIFICATE_VERIFY_FAILED" in str(e)


def _curl():
    c = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
    return str(c) if c.exists() else shutil.which("curl")


def _curl_args(url, headers):
    a = [_curl(), "-fsSL", "--retry", "3", "--connect-timeout", "30", "--speed-limit", "1000", "--speed-time", "60"]
    for k, v in {**UA, **(headers or {})}.items():
        a += ["-H", f"{k}: {v}"]
    return a + [url]


class _RespCurl:
    def __init__(self, dados):
        import io
        self._b, self.headers = io.BytesIO(dados), {"Content-Length": str(len(dados))}

    def read(self, n=-1):
        return self._b.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def abrir_url(url, dados=None, headers=None, timeout=120, tentativas=3):
    """Abre a URL. Erro de rede: tenta de novo. Erro de certificado: tenta pelo curl.exe do Windows."""
    for i in range(tentativas):
        req = urllib.request.Request(url, data=dados, headers={**UA, **(headers or {})})
        try:
            return urllib.request.urlopen(req, timeout=timeout, context=None if url.startswith("http://") else ctx_ssl())
        except urllib.error.HTTPError:
            raise
        except Exception as e:
            if dados is None and _erro_certificado(e) and _curl():
                try:
                    r = subprocess.run(_curl_args(url, headers), capture_output=True, timeout=180)
                    if r.returncode == 0:
                        return _RespCurl(r.stdout)
                except subprocess.TimeoutExpired:
                    pass
            if i == tentativas - 1:
                raise
            time.sleep(3 * (i + 1))


def _baixar_curl(url, parte: Path, headers=None):
    """Mesmo download, pelo curl.exe do Windows (para arquivo grande, direto no disco)."""
    if not _curl():
        return False
    try:
        r = subprocess.run(_curl_args(url, headers)[:-1] + ["-o", str(parte), url], capture_output=True, timeout=3600)
    except subprocess.TimeoutExpired:
        return False
    return r.returncode == 0 and parte.exists()


def baixar(url, destino: Path, sha=None, headers=None, tentativas=4, mostrar=True):
    """Baixa para destino (via .parte) e confere o sha256 quando dado. True = ok."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    if sha and destino.exists() and sha256(destino) == sha:
        return True
    parte = destino.with_name(destino.name + ".parte")
    for i in range(tentativas):
        try:
            h = hashlib.sha256()
            with abrir_url(url, headers=headers) as r, open(parte, "wb") as f:
                total, feito, ultimo = int(r.headers.get("Content-Length") or 0), 0, time.time()
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
                    h.update(b)
                    feito += len(b)
                    if mostrar and total > 20_000_000 and time.time() - ultimo > 5:
                        diz(f"      {feito / 1e6:.0f} de {total / 1e6:.0f} MB...")
                        ultimo = time.time()
            if sha and h.hexdigest() != sha:
                raise ValueError("sha256 diferente")
            os.replace(parte, destino)
            return True
        except Exception as e:
            if _erro_certificado(e) and _baixar_curl(url, parte, headers):
                if not sha or sha256(parte) == sha:
                    os.replace(parte, destino)
                    return True
                e = ValueError("sha256 diferente (curl)")
            if i == tentativas - 1:
                if mostrar:
                    diz(f"      falhou ({type(e).__name__}: {e})")
                parte.unlink(missing_ok=True)
                return False
            time.sleep(2 * (i + 1))
    return False


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def env_limpo(extra_path=()):
    env = {k: v for k, v in os.environ.items()
           if k.upper() not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV", "PIP_REQUIRE_VIRTUALENV")}
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    # versoes TRAVADAS: toda instalacao de biblioteca (aqui e no garantir.py) pega exatamente as versoes testadas
    if TRAVADAS.exists():
        env["PIP_CONSTRAINT"] = str(TRAVADAS)
    env["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "1"
    if extra_path:
        env["PATH"] = ";".join([str(p) for p in extra_path] + [env.get("PATH", "")])
    return env


def roda(cmd, nome, obrigatorio=True, **kw):
    r = subprocess.run([str(c) for c in cmd], env=kw.pop("env", env_limpo()), **kw)
    if r.returncode != 0 and obrigatorio:
        parar(f"{nome} (codigo {r.returncode}). Rode o INSTALAR-ESTUDIO.bat de novo; se repetir, mande foto ao suporte.")
    return r.returncode == 0


# ------------------------------------------------------------------ 1. Python completo (tkinter + pip)
def python_completo():
    if not (PY.parent / "DLLs" / "_tkinter.pyd").exists():
        diz("   tkinter (janela 'Escolher pasta' do painel), do python.org...")
        msi = APP / "runtime" / "_tcltk.msi"
        if not baixar(TCLTK[0], msi, TCLTK[1]):
            parar("nao consegui baixar o tcltk.msi do python.org")
        tmp = APP / "runtime" / "_tcltk"
        shutil.rmtree(tmp, ignore_errors=True)
        # /a = so EXTRAI os arquivos do instalador oficial (nao instala nada no Windows, nao pede administrador)
        roda(["msiexec.exe", "/a", msi, "/qn", f"TARGETDIR={tmp}"], "extrair o tkinter")
        for sub in ("DLLs", "Lib\\tkinter", "tcl"):
            shutil.copytree(tmp / sub, PY.parent / sub, dirs_exist_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        msi.unlink(missing_ok=True)
    if subprocess.run([str(PY), "-I", "-m", "pip", "--version"], capture_output=True).returncode != 0:
        roda([PY, "-I", "-m", "ensurepip", "--default-pip"], "preparar o pip", stdout=subprocess.DEVNULL)
    if subprocess.run([str(PY), "-I", "-c", "import cryptography, certifi"], capture_output=True).returncode != 0:
        roda([PY, "-I", "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "-q",
              "cryptography>=42", "certifi"], "instalar a verificacao de licenca (cryptography)")
    visual_cpp()


VC_REDIST = "https://aka.ms/vs/17/release/vc_redist.x64.exe"   # endereco oficial da Microsoft


def visual_cpp():
    """Windows recem-formatado vem sem o 'Visual C++' da Microsoft (msvcp140.dll etc.). Sem ele a legenda
    (ctranslate2), o onnxruntime e outras bibliotecas nao abrem. Instala o pacote oficial, so se faltar."""
    s32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if all((s32 / d).exists() for d in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll", "msvcp140_1.dll")):
        return
    diz("   Visual C++ da Microsoft (faltando neste Windows; se aparecer uma janela pedindo permissao, clique SIM)...")
    exe = APP / "runtime" / "vc_redist.x64.exe"
    if not baixar(VC_REDIST, exe):
        parar("nao consegui baixar o Visual C++ do site da Microsoft")
    assin = subprocess.run(["powershell", "-NoProfile", "-Command",
                            f"$s=Get-AuthenticodeSignature -LiteralPath '{exe}'; \"$($s.Status)|$($s.SignerCertificate.Subject)\""],
                           capture_output=True, text=True).stdout.strip()
    if not (assin.startswith("Valid|") and "O=Microsoft Corporation" in assin):
        exe.unlink(missing_ok=True)
        parar(f"o Visual C++ baixado nao tem a assinatura da Microsoft ({assin[:80]})")
    r = subprocess.run([str(exe), "/install", "/quiet", "/norestart"])
    exe.unlink(missing_ok=True)
    if r.returncode not in (0, 1638, 3010):   # 1638 = ja tem versao mais nova; 3010 = pede reiniciar depois
        parar(f"o Visual C++ nao instalou (codigo {r.returncode}). Se apareceu a janela de permissao, clique SIM "
              "e rode o INSTALAR-ESTUDIO.bat de novo.")


# ------------------------------------------------------------------ 2. licenca
def carregar_licenca():
    """A licenca.py do painel, no lugar dela (editor/fabrica/lib): grava o licenca.json onde o painel le."""
    alvo = APP / "editor" / "fabrica" / "lib" / "licenca.py"
    if not alvo.exists():
        alvo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(AQUI / "licenca.py", alvo)
    spec = importlib.util.spec_from_file_location("licenca_estudio", alvo)
    lic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lic)
    if LOCAL and os.environ.get("ESTUDIO_TESTE_PUB_LICENCA"):
        lic.PUB = os.environ["ESTUDIO_TESTE_PUB_LICENCA"]
    return lic


def ativar(lic, email, chave):
    est = lic._ler()
    if est.get("token") and est.get("status") == "ativa" and lic.verificar_token(est["token"], est.get("email", ""), lic.maquina()):
        diz(f"   licenca ja ativa neste PC ({est.get('email')}).")
        return est["token"]
    for tentativa in range(3):
        if not email:
            email = input("   E-mail da compra: ").strip()
        if not chave:
            chave = input("   Chave (EV-XXXX-XXXX-XXXX): ").strip()
        r = lic.ativar(email, chave)
        if r.get("ok"):
            diz("   " + r.get("msg", "Licenca ativada."))
            return lic._ler()["token"]
        diz("   " + (r.get("msg") or "Nao consegui ativar."))
        if r.get("cod") in ("outro_pc", "cancelada") or os.environ.get("ESTUDIO_SEM_PAUSA"):
            break
        email = chave = ""
    parar("a licenca nao ativou. Confira o e-mail e a chave (estao no e-mail de acesso) ou fale com o suporte.")


# ------------------------------------------------------------------ 3. codigo do Estudio
def caminho_seguro(rel: str):
    r = str(rel or "").replace("\\", "/")
    partes = PurePosixPath(r).parts
    if not r or r.startswith("/") or ":" in r or any(p in ("..", ".", "") for p in partes):
        return None
    return APP.joinpath(*partes)


def baixar_estudio(lic, token):
    r = lic._post("/atualizacao", {"token": token})
    if not r.get("ok") or not r.get("versao"):
        parar("o servidor nao liberou o download (licenca inativa?). Fale com o suporte.")
    versao, msha, ass = str(r["versao"]), str(r.get("manifesto") or ""), str(r.get("assinatura") or "")
    auth = {"Authorization": "Bearer " + token}
    obj = lambda sha: f"{URL}/atualizacao/obj/{sha}"   # noqa: E731
    diz(f"   versao {versao}")
    dman = APP / ".atualizacao" / "baixando" / msha
    if not baixar(obj(msha), dman, msha, auth):
        parar("nao consegui baixar a lista de arquivos do Estudio")
    corpo = dman.read_bytes()
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(PUB_MANIFESTO)).verify(base64.b64decode(ass), corpo)
    except Exception:
        parar("a lista de arquivos veio sem a assinatura do Estudio (pode ser interferencia na rede). Nada foi instalado.")
    man = json.loads(corpo)["arquivos"]
    faltam, total = [], 0
    for rel, (sha, tam) in man.items():
        p = caminho_seguro(rel)
        if p is None:
            continue
        if p.exists() and p.stat().st_size == tam and sha256(p) == sha:
            continue
        faltam.append((p, sha, tam))
        total += tam
    diz(f"   {len(man)} arquivos; faltam {len(faltam)} ({total / 1e6:.0f} MB)")
    feitos, bytes_ok, ruins, t0 = 0, 0, [], time.time()
    with ThreadPoolExecutor(8) as ex:
        fut = {ex.submit(baixar, obj(sha), p, sha, auth, 4, False): (p, sha, tam) for p, sha, tam in faltam}
        for f in as_completed(fut):
            p, sha, tam = fut[f]
            feitos += 1
            if f.result():
                bytes_ok += tam
            else:
                ruins.append(p)
            if feitos % 500 == 0 or feitos == len(faltam):
                diz(f"      {feitos}/{len(faltam)} arquivos, {bytes_ok / 1e6:.0f} MB ({time.time() - t0:.0f} s)")
    if ruins:
        parar(f"{len(ruins)} arquivos nao baixaram (internet instavel). Rode o INSTALAR-ESTUDIO.bat de novo: ele continua de onde parou.")
    d = APP / ".atualizacao"
    (d / "instalado.json").write_text(json.dumps({"versao": versao, "arquivos": man, "seq": int(r.get("seq") or 0)}), encoding="utf-8")
    (APP / "versao.json").write_text(json.dumps({"versao": versao}), encoding="utf-8")
    shutil.rmtree(d / "baixando", ignore_errors=True)
    return versao


# ------------------------------------------------------------------ 4. bibliotecas e programas (fontes oficiais)
def venv_e_bibliotecas():
    if not PYV.exists():
        roda([PY, "-I", "-m", "venv", APP / ".venv"], "criar o ambiente do painel")
    roda([PYV, "-I", "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
          "--progress-bar", "off", "-r", APP / "requirements.txt"], "instalar as bibliotecas do painel (PyPI)")
    certificados_pth()


# Uma linha executada toda vez que o Python do Estudio abre: junta a lista de certificados do certifi a do Windows.
# Windows recem-formatado vem sem varias raizes e o Python (urllib) recusa sites como GitHub e Hugging Face.
PTH_CERT = ('import os, importlib.util as _u; _c = _u.find_spec("certifi"); '
            '_c and os.environ.setdefault("SSL_CERT_FILE", os.path.join(os.path.dirname(_c.origin), "cacert.pem"))\n')


def certificados_pth():
    for sp in (PY.parent / "Lib" / "site-packages", APP / ".venv" / "Lib" / "site-packages"):
        if sp.is_dir():
            (sp / "estudio-certificados.pth").write_text(PTH_CERT, encoding="utf-8")


def node():
    alvo = APP / "ferramentas" / "node"
    if (alvo / "node.exe").exists():
        diz("   Node ja instalado.")
        return
    idx = json.loads(abrir_url("https://nodejs.org/dist/index.json").read())
    ver = next(v["version"] for v in idx if v["version"].startswith(f"v{NODE_MAJOR}.") and v.get("lts"))
    nome = f"node-{ver}-win-x64.zip"
    soma = abrir_url(f"https://nodejs.org/dist/{ver}/SHASUMS256.txt").read().decode()
    esperado = next(l.split()[0] for l in soma.splitlines() if l.strip().endswith(nome))
    z = APP / "ferramentas" / nome
    diz(f"   Node {ver} (nodejs.org, conferido pelo SHASUMS256)...")
    if not baixar(f"https://nodejs.org/dist/{ver}/{nome}", z, esperado):
        parar("nao consegui baixar o Node")
    extrair_pasta_unica(z, alvo)


def ffmpeg():
    alvo = APP / "ferramentas" / "ffmpeg"
    if (alvo / "bin" / "ffmpeg.exe").exists():
        diz("   ffmpeg ja instalado.")
        return
    z = APP / "ferramentas" / "ffmpeg.zip"
    for nome, fonte in (("gyan.dev", _ffmpeg_gyan), ("GitHub do mesmo autor (GyanD/codexffmpeg)", _ffmpeg_github)):
        try:
            url, esperado = fonte()
        except Exception as e:
            diz(f"      {nome} nao respondeu ({type(e).__name__}: {e})")
            continue
        diz(f"   ffmpeg ({nome}, conferido pelo sha256 publicado)...")
        if baixar(url, z, esperado):
            extrair_pasta_unica(z, alvo)
            return
    parar("nao consegui baixar o ffmpeg (gyan.dev e GitHub falharam)")


def _ffmpeg_gyan():
    return FFMPEG, abrir_url(FFMPEG + ".sha256").read().decode().split()[0].strip()


def _ffmpeg_github():
    """Mesmo arquivo do gyan.dev, publicado pelo proprio autor no GitHub; o sha256 vem do GitHub."""
    rel = json.loads(abrir_url("https://api.github.com/repos/GyanD/codexffmpeg/releases/latest",
                               headers={"Accept": "application/vnd.github+json"}).read())
    for a in rel.get("assets", []):
        if a["name"].endswith("-essentials_build.zip") and str(a.get("digest", "")).startswith("sha256:"):
            return a["browser_download_url"], a["digest"].split(":", 1)[1]
    raise ValueError("release sem o zip essentials")


def extrair_pasta_unica(z: Path, alvo: Path):
    tmp = alvo.with_name(alvo.name + "_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(z) as zz:
        zz.extractall(tmp)
    dentro = [p for p in tmp.iterdir()]
    shutil.rmtree(alvo, ignore_errors=True)
    shutil.move(str(dentro[0] if len(dentro) == 1 and dentro[0].is_dir() else tmp), str(alvo))
    shutil.rmtree(tmp, ignore_errors=True)
    z.unlink(missing_ok=True)


def modelo_legenda():
    """Modelo da legenda (Whisper small, ~480 MB, huggingface.co). O painel usa sem internet (HF_HUB_OFFLINE), entao
    precisa estar no PC antes do 1o video: o instalador grande ja levava ele pronto em ~/.cache/huggingface."""
    teste = "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8')"
    if subprocess.run([str(PYV), "-c", teste], env={**env_limpo(), "HF_HUB_OFFLINE": "1"}, capture_output=True).returncode == 0:
        diz("   modelo da legenda ja baixado.")
        return
    diz("   modelo da legenda (Whisper small, ~480 MB, huggingface.co)...")
    roda([PYV, "-c", teste], "baixar o modelo da legenda", env={**env_limpo(), "HF_HUB_DISABLE_TELEMETRY": "1", "HF_HUB_VERBOSITY": "error"})


BLENDER = ("5.2", "5.2.4")   # a mesma versao do instalador grande (preparar.py)


def blender():
    """Blender portatil (skills 3D), de download.blender.org conferido pelo .sha256 publicado. Mesma pasta do .exe."""
    alvo = APP / "ferramentas" / "blender"
    if (alvo / "blender.exe").exists():
        diz("   Blender ja instalado.")
        return True
    serie, ver = BLENDER
    nome = f"blender-{ver}-windows-x64.zip"
    base = f"https://download.blender.org/release/Blender{serie}"
    try:
        somas = abrir_url(f"{base}/blender-{ver}.sha256").read().decode()
        esperado = next(l.split()[0] for l in somas.splitlines() if l.strip().endswith(nome))
    except Exception as e:
        diz(f"   Blender: nao consegui a lista de conferencia ({type(e).__name__}).")
        return False
    diz(f"   Blender {ver} (~400 MB, blender.org, conferido pelo sha256)...")
    z = APP / "ferramentas" / nome
    if not baixar(f"{base}/{nome}", z, esperado):
        return False
    extrair_pasta_unica(z, alvo)
    return (alvo / "blender.exe").exists()


MIKTEX_PACOTES = ["amsmath", "babel-english", "cbfonts-fd", "cm-super", "count1to", "ctex", "doublestroke", "dvisvgm",
                  "everysel", "fontspec", "frcursive", "fundus-calligra", "gnu-freefont", "jknapltx", "mathastext", "microtype",
                  "ms", "multitoc", "physics", "preview", "prelim2e", "ragged2e", "relsize", "rsfs", "setspace", "standalone",
                  "tipa", "wasy", "wasysym", "xcolor", "xkeyval"]   # os mesmos do instalador grande (formulas do Manim)


def miktex():
    """MiKTeX PORTATIL (pasta solta, sem registro do Windows), do miktex.org, com os pacotes que o Manim usa."""
    alvo = APP / "ferramentas" / "miktex"
    bin_ = alvo / "texmfs" / "install" / "miktex" / "bin" / "x64"
    if (bin_ / "latex.exe").exists() and (alvo / ".pronto").exists():
        diz("   MiKTeX ja instalado.")
        return True
    diz("   MiKTeX (formulas nos videos de matematica, ~1 GB, miktex.org). Demora: 10-30 min...")
    fer = APP / "ferramentas"
    z, tmp, repo = fer / "miktexsetup-x64.zip", fer / "_miktexsetup", fer / "_miktex-pacotes"
    if not baixar("https://miktex.org/download/win/miktexsetup-x64.zip", z):
        return False
    shutil.rmtree(tmp, ignore_errors=True)
    with zipfile.ZipFile(z) as zz:
        zz.extractall(tmp)
    exe = next(tmp.rglob("miktexsetup_standalone.exe"))
    env = env_limpo()
    if not (repo / ".baixado").exists():
        if not roda([exe, f"--local-package-repository={repo}", "--package-set=basic", "download"],
                    "MiKTeX (baixar pacotes)", obrigatorio=False, env=env, stdout=subprocess.DEVNULL):
            return False
        (repo / ".baixado").write_text("ok")
    shutil.rmtree(alvo, ignore_errors=True)
    if not roda([exe, f"--local-package-repository={repo}", "--package-set=basic", f"--portable={alvo}", "install"],
                "MiKTeX (instalar)", obrigatorio=False, env=env, stdout=subprocess.DEVNULL):
        return False
    env2 = env_limpo([bin_])
    mx = bin_ / "miktex.exe"
    q = {"env": env2, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    subprocess.run([str(bin_ / "initexmf.exe"), "--set-config-value=[MPM]AutoInstall=1"], **q)
    subprocess.run([str(mx), "packages", "update-package-database"], **q)
    for p in MIKTEX_PACOTES:
        subprocess.run([str(mx), "packages", "install", p], **q)
    subprocess.run([str(mx), "fndb", "refresh"], **q)
    ok = subprocess.run([str(bin_ / "latex.exe"), "--version"], **q).returncode == 0
    if ok:
        (alvo / ".pronto").write_text("ok")
        shutil.rmtree(repo, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
        z.unlink(missing_ok=True)
    return ok


def partes_pesadas():
    """Renderizador (npm), skills no Claude/Codex e as partes grandes (mesmos scripts do pacote)."""
    caminho = [APP / ".venv" / "Scripts", APP / "ferramentas" / "node", APP / "ferramentas" / "ffmpeg" / "bin"]
    env = env_limpo(caminho)
    if (APP / "package.json").exists() and not (APP / "node_modules" / "hyperframes").exists():
        npm = APP / "ferramentas" / "node" / "npm.cmd"
        roda([npm, "ci", "--no-audit", "--no-fund", "--loglevel=error"], "renderizador (npm)", obrigatorio=False, cwd=APP, env=env)
    if (APP / "sistema" / "instalar_skills.py").exists():
        roda([PYV, "-X", "utf8", APP / "sistema" / "instalar_skills.py"], "skills no Claude/Codex", obrigatorio=False, cwd=APP, env=env)
    falhas = []
    for parte in ("clip", "kokoro", "animate"):
        if (APP / "garantir.py").exists() and not any(
                roda([PYV, "-X", "utf8", APP / "garantir.py", parte], f"parte pesada: {parte}", obrigatorio=False, cwd=APP, env=env)
                for _ in range(2)):
            falhas.append(parte)
    for nome, f in (("Blender", blender), ("MiKTeX", miktex)):
        if not any(f() for _ in range(2)):
            falhas.append(nome)
    return falhas


def travar_pip():
    """pip.ini dentro do Python do Estudio: QUALQUER instalacao de biblioteca depois (conserto automatico do painel,
    garantir.py no 1o uso, atualizacao) tambem respeita as versoes travadas. Nao mexe em nada fora da pasta."""
    if not TRAVADAS.exists():
        return
    ini = f"[install]\r\nconstraint = {TRAVADAS}\r\n"
    for pasta in (APP / ".venv", PY.parent):
        if pasta.exists():
            (pasta / "pip.ini").write_text(ini, encoding="utf-8")


# ------------------------------------------------------------------ 5. abrir
def preparar_abertura():
    inst = APP / "instalador"
    inst.mkdir(exist_ok=True)
    shutil.copy2(AQUI / "abrir_estudio.pyw", inst / "abrir_estudio.pyw")
    (APP / "ABRIR-ESTUDIO.bat").write_text(
        '@echo off\r\ncd /d "%~dp0"\r\nstart "" ".venv\\Scripts\\pythonw.exe" "instalador\\abrir_estudio.pyw"\r\n', encoding="ascii")


def gravar_lnk(lnk: Path, alvo: Path, args: str, pasta: Path, icone: Path, descricao: str):
    """Atalho .lnk do Windows escrito direto (formato MS-SHLLINK), sem PowerShell/VBScript (antivirus acusa os dois).
    Caminhos em Unicode: funciona com acento/espaco no nome do usuario."""
    import struct
    import uuid

    def u16(s):
        return struct.pack("<H", len(s)) + s.encode("utf-16-le")

    idlist = b""
    try:   # endereco interno do arquivo, gerado pelo proprio Windows (como num atalho feito no Explorer)
        import ctypes
        sh = ctypes.windll.shell32
        sh.ILCreateFromPathW.restype = ctypes.c_void_p
        sh.ILGetSize.argtypes = [ctypes.c_void_p]
        sh.ILFree.argtypes = [ctypes.c_void_p]
        pidl = sh.ILCreateFromPathW(ctypes.c_wchar_p(str(alvo)))
        if pidl:
            idlist = ctypes.string_at(pidl, sh.ILGetSize(pidl))
            sh.ILFree(pidl)
    except Exception:
        idlist = b""
    flags = 0x02 | 0x04 | 0x10 | 0x20 | 0x40 | 0x80   # LinkInfo, Name, WorkingDir, Arguments, IconLocation, Unicode
    if idlist:
        flags |= 0x01
    cab = struct.pack("<I16sII", 0x4C, uuid.UUID("00021401-0000-0000-C000-000000000046").bytes_le, flags, 0x20)
    cab += b"\0" * 24 + struct.pack("<IiIHHII", 0, 0, 1, 0, 0, 0, 0)   # datas, tamanho, icone 0, janela normal
    caminho = str(alvo)
    vol = struct.pack("<IIII", 17, 3, 0, 16) + b"\0"                   # VolumeID: disco fixo, sem rotulo
    base_a = caminho.encode("mbcs", "replace") + b"\0"
    base_u = caminho.encode("utf-16-le") + b"\0\0"
    h = 0x24
    off_vol, off_base = h, h + len(vol)
    off_suf = off_base + len(base_a)
    off_base_u = off_suf + 1
    off_suf_u = off_base_u + len(base_u)
    corpo = vol + base_a + b"\0" + base_u + b"\0\0"
    info = struct.pack("<IIIIIIIII", h + len(corpo), h, 1, off_vol, off_base, 0, off_suf, off_base_u, off_suf_u) + corpo
    ids = struct.pack("<H", len(idlist)) + idlist if idlist else b""
    dados = cab + ids + info + u16(descricao) + u16(str(pasta)) + u16(args) + u16(str(icone))
    lnk.parent.mkdir(parents=True, exist_ok=True)
    lnk.write_bytes(dados)


def area_de_trabalho() -> Path:
    if LOCAL and os.environ.get("ESTUDIO_TESTE_DESKTOP"):
        return Path(os.environ["ESTUDIO_TESTE_DESKTOP"])
    try:   # a pasta de verdade (pode estar no OneDrive), pelo proprio Windows
        import ctypes
        from ctypes import wintypes
        p = ctypes.c_wchar_p()
        fid = (ctypes.c_byte * 16)(*__import__("uuid").UUID("B4BFCC3A-DB2C-424C-B029-7FE99A87C641").bytes_le)
        if ctypes.windll.shell32.SHGetKnownFolderPath(fid, 0, None, ctypes.byref(p)) == 0:
            r = Path(p.value)
            ctypes.windll.ole32.CoTaskMemFree(p)
            return r
    except Exception:
        pass
    return Path.home() / "Desktop"


def atalhos():
    alvo = APP / ".venv" / "Scripts" / "pythonw.exe"
    args = f'"{APP / "instalador" / "abrir_estudio.pyw"}"'
    icone = APP / "instalador" / "estudio.ico"
    shutil.copy2(AQUI / "estudio.ico", icone)
    feitos = []
    menu = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    for lnk in (area_de_trabalho() / "Estúdio de Vídeos.lnk", menu / "Estúdio de Vídeos.lnk"):
        try:
            gravar_lnk(lnk, alvo, args, APP, icone, "Abre o Estúdio de Vídeos no navegador")
            feitos.append(lnk)
        except Exception as e:
            diz(f"   nao consegui criar o atalho {lnk.parent.name} ({type(e).__name__})")
    return feitos


def abrir():
    subprocess.Popen([str(APP / ".venv" / "Scripts" / "pythonw.exe"), str(APP / "instalador" / "abrir_estudio.pyw")],
                     cwd=str(APP), env=env_limpo(), creationflags=0x00000200 | SEM_JANELA, close_fds=True)


def main():
    global APP, PY, PYV
    ap = argparse.ArgumentParser()
    ap.add_argument("--destino", required=True)
    ap.add_argument("--email", default=os.environ.get("ESTUDIO_EMAIL", ""))
    ap.add_argument("--chave", default=os.environ.get("ESTUDIO_CHAVE", ""))
    ap.add_argument("--basico", action="store_true", help="so o necessario para o painel abrir (partes pesadas no 1o uso)")
    ap.add_argument("--nao-abrir", action="store_true")
    a = ap.parse_args()
    APP = Path(a.destino).resolve()
    PY = APP / "runtime" / "python" / "python.exe"
    PYV = APP / ".venv" / "Scripts" / "python.exe"
    global TRAVADAS
    if TRAVADAS.exists():   # fica junto do Estudio (o zip em Downloads pode ser apagado depois)
        (APP / "instalador").mkdir(parents=True, exist_ok=True)
        shutil.copy2(TRAVADAS, APP / "instalador" / TRAVADAS.name)
        TRAVADAS = APP / "instalador" / TRAVADAS.name
    total =5 if a.basico else 6
    t0 = time.time()
    passo(1, total, "Python completo")
    python_completo()
    passo(2, total, "Sua licenca")
    lic = carregar_licenca()
    token = ativar(lic, a.email, a.chave)
    passo(3, total, "Baixando o Estudio (so com a licenca ativa)")
    versao = baixar_estudio(lic, token)
    passo(4, total, "Bibliotecas do painel (PyPI)")
    venv_e_bibliotecas()
    travar_pip()
    passo(5, total, "Node, ffmpeg e modelo da legenda (sites oficiais)")
    node()
    ffmpeg()
    modelo_legenda()
    falhas = []
    if not a.basico:
        passo(6, total, "Renderizador, skills, Blender e MiKTeX (pode levar 20-40 min)")
        falhas = partes_pesadas()
    preparar_abertura()
    feitos = atalhos()
    if falhas:
        diz(f"\n  QUASE PRONTO: faltou {', '.join(falhas)} (internet instavel).")
        diz("  O painel ja funciona. Rode o INSTALAR-ESTUDIO.bat de novo: ele baixa so o que faltou.")
    else:
        diz(f"\n  TUDO PRONTO: Estudio {versao} em {APP} ({(time.time() - t0) / 60:.1f} min).")
    if feitos:
        diz("  Para abrir depois: atalho \"Estúdio de Vídeos\" na Área de Trabalho e no menu Iniciar.")
    else:
        diz("  Para abrir depois: 2 cliques em ABRIR-ESTUDIO.bat nessa pasta.")
    if not a.nao_abrir:
        abrir()
        diz("  Abrindo o painel no navegador (http://localhost:" + (os.environ.get("ESTUDIO_PORTA") or "8780") + ")...")


if __name__ == "__main__":
    main()
