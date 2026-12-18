"""abrir_estudio.pyw - o atalho "Estudio de Videos" chama isto (pythonw.exe: sem janela preta).

    pythonw.exe abrir_estudio.pyw            -> sobe o painel (se ainda nao estiver no ar) e abre o navegador
    pythonw.exe abrir_estudio.pyw --fechar   -> desliga o painel (atalho "Fechar o Estudio de Videos" e o desinstalador)

Codigo aberto e simples de proposito (nada empacotado, nada escondido): e um script Python lido pelo Python oficial.
O painel e o mesmo do iniciar.bat do pacote: .venv\\Scripts\\python.exe editor\\server.py na porta 8780
(ESTUDIO_PORTA muda a porta, ex.: teste). A saida do painel vai para logs\\painel.log.
"""
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
PORTA = os.environ.get("ESTUDIO_PORTA") or "8780"
URL = f"http://localhost:{PORTA}"
LOGS = APP / "logs"
PID = LOGS / "painel.pid"
LOG = LOGS / "painel.log"
SEM_JANELA = 0x08000000          # CREATE_NO_WINDOW
NOVO_GRUPO = 0x00000200          # CREATE_NEW_PROCESS_GROUP (o painel continua quando este script termina)
NOME = "Estúdio de Vídeos"


def no_ar():
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/config", timeout=2).read(1)
        return True
    except urllib.error.HTTPError:   # respondeu (ex.: 402 = falta ativar a licenca): esta no ar
        return True
    except Exception:
        return False


def aviso(msg, erro=False):
    try:
        import tkinter as tk
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        (messagebox.showerror if erro else messagebox.showinfo)(NOME, msg)
        r.destroy()
    except Exception:
        pass


def caminho():
    """PATH novo (o salvo no Windows + as ferramentas do Estudio na frente), igual ao sistema\\atualizar_path.py."""
    nossas = [APP / "runtime" / "python", APP / "runtime" / "python" / "Scripts", APP / "ferramentas" / "node",
              APP / "ferramentas" / "ffmpeg" / "bin", APP / "ferramentas" / "blender",
              APP / "ferramentas" / "miktex" / "texmfs" / "install" / "miktex" / "bin" / "x64"]
    resto = os.environ.get("PATH", "")
    try:
        sys.path.insert(0, str(APP / "editor" / "fabrica" / "lib"))
        import caminhos
        resto = caminhos.atualizar_path()
    except Exception:
        pass
    vistos, partes = set(), []
    for p in [str(x) for x in nossas if x.exists()] + resto.split(";") + [str(APP / ".venv" / "Scripts")]:
        if p and p.lower() not in vistos:
            vistos.add(p.lower())
            partes.append(p)
    return ";".join(partes)


def fechar():
    try:
        pid = int(PID.read_text().strip())
    except (OSError, ValueError):
        return 0
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, creationflags=SEM_JANELA)
    try:
        PID.unlink()
    except OSError:
        pass
    return 0


def subir():
    py = APP / ".venv" / "Scripts" / "python.exe"
    if not py.exists():
        relatar("abrir_sem_venv", False, "")
        aviso("A instalação do Estúdio de Vídeos está incompleta.\n\nRode o instalador (Instalar-Estudio-de-Videos) de novo.", True)
        return None
    LOGS.mkdir(parents=True, exist_ok=True)
    try:
        if LOG.exists():
            LOG.replace(LOGS / "painel-anterior.log")
    except OSError:
        pass
    env = dict(os.environ)
    for k in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV"):
        env.pop(k, None)
    env.update({"PATH": caminho(), "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "ESTUDIO_IA_CONFERIDA": "1",
                "ESTUDIO_PORTA": PORTA, "HYPERFRAMES_NO_UPDATE_CHECK": "1", "HF_HUB_DISABLE_TELEMETRY": "1",
                "HF_HUB_VERBOSITY": "error"})
    saida = open(LOG, "ab")
    p = subprocess.Popen([str(py), str(APP / "editor" / "server.py")], cwd=str(APP), env=env, stdout=saida,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=SEM_JANELA | NOVO_GRUPO, close_fds=True)
    PID.write_text(str(p.pid))
    return p


def esperar_com_janela(p):
    """Janelinha 'Abrindo...' enquanto o painel sobe (a 1a vez leva ate 1 minuto). Fecha sozinha."""
    estado = {"ok": False, "fim": False}
    try:
        import tkinter as tk
        from tkinter import ttk
    except Exception:
        tk = None
    inicio = time.time()

    def checar():
        if no_ar():
            estado["ok"] = True
            return True
        if p.poll() is not None or time.time() - inicio > 180:
            return True
        return False

    if tk is None:
        while not checar():
            time.sleep(1)
        return estado["ok"]
    r = tk.Tk()
    r.title(NOME)
    r.resizable(False, False)
    try:
        r.iconbitmap(str(APP / "recursos" / "estudio.ico"))
    except Exception:
        pass
    tk.Label(r, text="Abrindo o Estúdio de Vídeos...", font=("Segoe UI", 12, "bold")).pack(padx=28, pady=(20, 6))
    tk.Label(r, text="Na primeira vez pode levar até 1 minuto.\nO navegador abre sozinho.", font=("Segoe UI", 10)).pack(padx=28)
    barra = ttk.Progressbar(r, mode="indeterminate", length=280)
    barra.pack(padx=28, pady=(12, 22))
    barra.start(12)
    r.update_idletasks()
    x = (r.winfo_screenwidth() - r.winfo_width()) // 2
    y = (r.winfo_screenheight() - r.winfo_height()) // 3
    r.geometry(f"+{x}+{y}")

    def laco():
        if checar():
            r.destroy()
        else:
            r.after(1000, laco)

    r.after(500, laco)
    r.mainloop()
    return estado["ok"]


def fim_log(n=6):
    try:
        return "\n".join(LOG.read_text(encoding="utf-8", errors="replace").strip().splitlines()[-n:])
    except OSError:
        return ""


def relatar(etapa, ok, erro=""):
    """09/12: o painel não abriu -> manda pro servidor só a etapa e o fim do erro (sem nome, e-mail nem pasta do aluno).
    Sem internet: ignora calado. Antes disso essa falha não deixava rastro nenhum."""
    if os.environ.get("ESTUDIO_TESTE") and not os.environ.get("ESTUDIO_RELATO_TESTE"):
        return
    try:
        import hashlib, json, platform, re
        erro = re.sub(r"(?i)[a-z]:[\\/]+(users|usuarios|usuários)[\\/]+[^\\/\n'\"]+", "~", str(erro or ""))
        erro = erro.replace(str(APP), "<app>")[-400:]
        maq = hashlib.sha256(("est:" + platform.node() + os.environ.get("USERNAME", "")).encode()).hexdigest()[:24]
        corpo = json.dumps({"etapa": etapa, "ok": bool(ok), "erro": erro, "so": platform.platform()[:60],
                            "versao": "atalho", "maquina": maq}).encode()
        urllib.request.urlopen(urllib.request.Request("https://licenca.estudioautomatico.app/relato", data=corpo,
                               headers={"Content-Type": "application/json", "User-Agent": "EstudioAtalho/1.0"}), timeout=6).read()
    except Exception:
        pass


def consertar():
    """04/12: o painel não abriu porque falta uma biblioteca ("No module named 'fastapi'") ou uma DLL não carregou.
    Reinstala as bibliotecas pelas rodas que o instalador deixou (sem internet) e confere pip/numpy/Visual C++.
    Devolve True se rodou o conserto (aí vale tentar abrir de novo)."""
    py = APP / ".venv" / "Scripts" / "python.exe"
    rodas = APP / "instalador" / "wheels"
    req = APP / "requirements.txt"
    rep = APP / "sistema" / "reparar_python.py"
    if not py.exists():
        return False
    aviso("O Estúdio de Vídeos encontrou uma peça faltando e vai se consertar sozinho.\n\n"
          "Clique em OK e espere (de 2 a 10 minutos). Se o Windows perguntar \"Permitir alterações?\", clique em Sim.\n"
          "O Estúdio abre sozinho no final.")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "VIRTUAL_ENV")}
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"})
    with open(LOGS / "conserto.log", "ab") as saida:
        try:
            if rep.exists():
                subprocess.run([str(py), "-I", str(rep), "--app", str(APP)], cwd=str(APP), env=env, stdout=saida,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=SEM_JANELA, timeout=3600)
            if req.exists():
                cmd = [str(py), "-I", "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location", "-q", "-r", str(req)]
                if rodas.is_dir():
                    cmd[5:5] = ["--no-index", "--find-links", str(rodas)]
                subprocess.run(cmd, cwd=str(APP), env=env, stdout=saida, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                               creationflags=SEM_JANELA, timeout=3600)
        except Exception as e:
            saida.write(f"conserto: {e}\n".encode("utf-8", "replace"))
    return True


def main():
    if "--fechar" in sys.argv:
        return fechar()
    if no_ar():
        webbrowser.open(URL)
        return 0
    p = subir()
    if p is None:
        return 1
    if esperar_com_janela(p):
        if "--sem-navegador" not in sys.argv:
            webbrowser.open(URL)
        return 0
    fim = fim_log()
    relatar("abrir", False, fim[-400:])
    if p.poll() is not None and any(x in fim for x in ("ModuleNotFoundError", "DLL load failed", "ImportError")) and consertar():
        p = subir()
        if p is not None and esperar_com_janela(p):
            if "--sem-navegador" not in sys.argv:
                webbrowser.open(URL)
            return 0
        fim = fim_log()
        if p is None:
            return 1
    relatar("abrir_depois_conserto", False, fim[-400:])
    aviso("O Estúdio de Vídeos não conseguiu abrir.\n\n" + fim[-700:] +
          f"\n\nDetalhes em:\n{LOG}\n\nMande esse arquivo para o suporte.", True)
    if p.poll() is None:
        fechar()
    return 1


if __name__ == "__main__":
    sys.exit(main())
