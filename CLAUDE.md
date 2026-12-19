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
