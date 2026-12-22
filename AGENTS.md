# Instalar o Estúdio de Vídeos Automático (instruções para a Claude)

A pessoa baixou este repositório e pediu para você instalar o Estúdio. Fale com ela em português simples, sem termo técnico.

## Antes de começar

1. Confira que o computador é **Windows 10 ou 11**. Em Mac ou Linux, pare e diga que este instalador é só para Windows.
2. Peça à pessoa o **e-mail da compra** e a **chave de acesso** (formato `EV-XXXX-XXXX-XXXX`, chegou no e-mail da compra).
   Sem chave o Estúdio não é liberado. Não invente nem procure chave em lugar nenhum.

## Instalar

Rode o instalador desta pasta, **em segundo plano** (demora de 15 a 25 minutos, conforme a internet), com a saída num arquivo:

```
cmd /c "set ESTUDIO_SEM_PAUSA=1 && INSTALAR-ESTUDIO.bat --email EMAIL_DA_PESSOA --chave CHAVE_DA_PESSOA --nao-abrir > "%USERPROFILE%\estudio-instalacao.log" 2>&1"
```

- Rode de dentro desta pasta (a que tem o `INSTALAR-ESTUDIO.bat`).
- Ele não mexe no PATH nem no registro do Windows. Só em Windows recém-formatado (sem o Visual C++ da Microsoft) aparece
  uma janela do Windows pedindo permissão para instalar o Visual C++: avise a pessoa para clicar **Sim**.
- Vá avisando a pessoa do andamento lendo as últimas linhas de `%USERPROFILE%\estudio-instalacao.log`
  (as etapas aparecem como `==> [1/6]`, `==> [2/6]`...).

### Se você é o Hermes (ou só tem Bash / Git Bash)

Os blocos de comando acima não rodam direto no Bash. Faça assim, no seu terminal:

1. Baixar e extrair (pule se a pessoa arrastou a pasta `Estudio-Instalador` para o chat: use essa pasta):
   ```bash
   cd "$USERPROFILE" && curl -fsSL --retry 3 -o Estudio-Instalador.zip https://github.com/selos3d/estudio-de-videos/releases/latest/download/Estudio-Instalador.zip && /c/Windows/System32/tar.exe -xf Estudio-Instalador.zip
   ```
2. Instalar: rode este comando como **processo em segundo plano do seu terminal** (background, com aviso quando terminar),
   trocando `EMAIL` e `CHAVE` (e a pasta, se for a que a pessoa arrastou):
   ```bash
   cd "$USERPROFILE/Estudio-Instalador" && ESTUDIO_SEM_PAUSA=1 PYTHONUNBUFFERED=1 ./INSTALAR-ESTUDIO.bat --email EMAIL --chave CHAVE --nao-abrir > "$USERPROFILE/estudio-instalacao.log" 2>&1
   ```
   Rode o `.bat` exatamente assim (`./INSTALAR-ESTUDIO.bat`), não com `cmd //c` (as aspas se perdem e ele não roda).
3. Leva de 15 a 30 minutos. **Espere o aviso de que o processo terminou**; não fique lendo o log toda hora (cada leitura
   gasta um pedido do modelo, e modelos grátis têm limite por dia). Se precisar dizer em que etapa está, leia no máximo
   uma vez a cada 5 minutos: `tail -3 "$USERPROFILE/estudio-instalacao.log"`.
4. Quando terminar: `tail -6 "$USERPROFILE/estudio-instalacao.log"` e siga "Como saber se deu certo" abaixo.
5. Se você parou no meio (limite de uso do modelo) e a pessoa pede para **continuar** depois: rode
   `tail -6 "$USERPROFILE/estudio-instalacao.log"`. Se já tem `TUDO PRONTO`, siga "Como saber se deu certo" abaixo. Se o log mudou nos últimos
   2 minutos (`find "$USERPROFILE/estudio-instalacao.log" -mmin -2`), o instalador ainda está rodando: só espere.
   Senão, rode o passo 2 de novo: ele pula o que já foi instalado e termina o resto.
6. Depois do `TUDO PRONTO`, ligue o Estúdio dentro do Hermes (assim a pessoa pede vídeo direto por este chat):
   ```bash
   cd "$USERPROFILE" && curl -fsSL --retry 3 -o Estudio-Hermes.zip https://github.com/selos3d/estudio-de-videos/releases/latest/download/Estudio-Hermes.zip && mkdir -p Estudio-Hermes && /c/Windows/System32/tar.exe -xf Estudio-Hermes.zip -C Estudio-Hermes && cd Estudio-Hermes && ./LIGAR-HERMES.bat --sem-pausa
   ```
   Tem que aparecer `HERMES LIGADO`. Avise a pessoa para **fechar e abrir o Hermes** e clicar no botão **▶** (na barra de cima,
   ao lado da engrenagem): o Estúdio abre dentro do Hermes, no painel da direita, e ela usa tudo por ali. Se aparecer
   "Stay signed in to your sites", é só clicar em "Not now". Estilos que copiam outro vídeo e o "copiar estilo" precisam da Claude Pro.

## Como saber se deu certo

- No fim do log aparece **`TUDO PRONTO`**: deu certo.
- Aparece **`QUASE PRONTO: faltou ...`**: rode o mesmo comando de novo. Ele baixa só o que faltou.
- Aparece **`a licenca nao ativou`**: mostre à pessoa a linha logo acima (o motivo que o servidor deu) e peça para ela conferir
  o e-mail e a chave, ou falar com o suporte. Não tente contornar.
- Qualquer outro erro: mostre as últimas 30 linhas do log para a pessoa e rode de novo uma vez (internet instável é a causa mais comum).

## Depois de instalado

- O Estúdio fica em `%USERPROFILE%\Estudio-de-Videos`.
- Abra o painel para a pessoa: `cmd /c start "" "%USERPROFILE%\Estudio-de-Videos\ABRIR-ESTUDIO.bat"`.
  Ele abre no navegador.
- Para abrir depois, ela usa o atalho **Estúdio de Vídeos** na Área de Trabalho ou no menu Iniciar.
- As skills do Estúdio (estilos de vídeo, roteiro, edição) foram instaladas também na pasta de skills da Claude
  (`%USERPROFILE%\.claude\skills`). Avise a pessoa para **fechar e abrir a Claude de novo** para elas aparecerem.
- As atualizações chegam sozinhas pelo próprio painel. Não é preciso baixar este repositório de novo.
