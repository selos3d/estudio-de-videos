# Estúdio de Vídeos Automático — instalador

Este repositório tem **só o instalador** (menos de 100 KB). O Estúdio em si é baixado depois, direto do nosso servidor,
**só com a sua chave de acesso** (EV-XXXX-XXXX-XXXX, que chegou no e-mail da compra).

## Como instalar (Windows 10 ou 11)

1. Baixe o zip: **[Estudio-Instalador.zip](https://github.com/selos3d/estudio-de-videos/releases/latest/download/Estudio-Instalador.zip)**
   (ou clique no botão verde **Code → Download ZIP**). Não precisa de conta no GitHub.
2. Clique com o botão direito no zip → **Extrair tudo**.
3. Abra a pasta e dê 2 cliques em **INSTALAR-ESTUDIO.bat**.
4. Digite o **e-mail da compra** e a **chave**.
5. Espere aparecer **TUDO PRONTO** (uns 15 minutos, depende da internet). O painel abre sozinho no navegador.

**Ou peça à Claude:** abra a pasta extraída no Claude Code e diga *"instala o Estúdio de Vídeos desta pasta"*.
Ela pede o e-mail e a chave e faz o resto sozinha (as instruções para ela estão em `CLAUDE.md`).

Vem tudo: o painel, todos os estilos e skills de vídeo do Estúdio (também instaladas na Claude), vozes, legenda, Blender e fórmulas.

Para abrir de novo: 2 cliques no atalho **Estúdio de Vídeos** na Área de Trabalho ou no menu Iniciar.

Se a internet cair no meio, aparece **QUASE PRONTO**: é só rodar o INSTALAR-ESTUDIO.bat de novo, ele baixa só o que faltou.

## O que o instalador baixa (tudo de site oficial, conferido)

| O quê | De onde |
|---|---|
| Python 3.12 | python.org (pacote oficial no nuget.org, conferido pelo SHA256) |
| O Estúdio | servidor da licença, só para chave ativa, cada arquivo conferido + lista assinada |
| Bibliotecas Python | PyPI, nas versões exatas testadas (`instalador/bibliotecas-travadas.txt`) |
| Node.js | nodejs.org (conferido pelo SHASUMS256) |
| ffmpeg | gyan.dev ou, se ele estiver fora do ar, o GitHub do mesmo autor (conferido pelo sha256 publicado) |
| Visual C++ (só se faltar no Windows) | site oficial da Microsoft (conferida a assinatura da Microsoft) |
| Blender | download.blender.org (conferido pelo sha256 publicado) |
| MiKTeX (fórmulas) | miktex.org (versão portátil) |

Não mexe no PATH nem no registro do Windows. Só em Windows recém-formatado, que vem sem o **Visual C++** da Microsoft,
aparece uma janela do Windows pedindo permissão para instalá-lo: clique **Sim**. Pode rodar de novo: só baixa o que faltar.
As atualizações chegam sozinhas pelo próprio painel.
