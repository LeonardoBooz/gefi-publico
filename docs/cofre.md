# Cofre: arquivos cifrados de ponta a ponta

Fotos e PDFs anexados no Gefi (comprovantes de contribuição, recibos de
lançamento, imagens de decisões e projetos) são cifrados **no navegador**
antes de sair do aparelho. O banco guarda só bytes cifrados. Nem quem
administra o servidor, nem quem tem uma cópia do banco, consegue abri-los:
para isso seria preciso a chave privada de alguém autorizado, e ela nunca
chega aberta ao servidor.

Links, vídeos e incorporações não são arquivos e continuam como antes.

## Peças

| Onde | O quê |
| --- | --- |
| `CHAVE_USUARIO` | Por pessoa: a chave pública (aberta) e a privada **cifrada duas vezes**, pela frase de segurança e pelo código de recuperação. |
| `ANEXO.cifrado`, `iv`, `mime` | O arquivo cifrado com AES-256-GCM, com uma chave nova para cada arquivo. |
| `ANEXO_CHAVE` | A chave do arquivo, cifrada com a pública de cada pessoa autorizada. Uma linha por pessoa. |

Algoritmos (Web Crypto; o espelho em Python dos testes é `tests/cofre_cliente.py`):

- par por pessoa: RSA-OAEP 3072 / SHA-256;
- arquivo: AES-256-GCM, chave e IV aleatórios;
- frase e código → chave: PBKDF2-SHA256, 600 mil iterações (o servidor recusa menos de 100 mil), sal aleatório.

Código do navegador: `frontend/src/cofre/` (`cripto.ts`, `useCofre.ts`, `Destravar.tsx`).
Servidor: `src/service/cofre.py`, `src/service/anexos.py`, `src/controller/cofre_router.py`.

## Fluxos

**Criar o cofre.** Na primeira vez que a pessoa vai anexar ou ver um arquivo,
ela cria uma frase de segurança. O navegador gera o par de chaves, cifra a
privada com a frase e com um código de recuperação aleatório, e mostra o
código uma única vez. A frase é separada da senha de entrada: funciona igual
para quem entra com Google, e o "esqueci a senha" por e-mail não mexe nela.

**Destravar.** A privada aberta vive só na memória da aba. Recarregar a página
ou sair tranca de novo.

**Anexar.** O navegador pede `GET {dono}/anexos/destinatarios` (os
autorizados e as públicas deles), gera a chave do arquivo, cifra o arquivo e
cifra a chave para cada autorizado que já tem cofre. O servidor confere que a
chave de quem envia está incluída e que nenhuma vai para quem não pode ver.

**Abrir.** `GET /anexos/{id}/conteudo` devolve os bytes cifrados e a chave do
arquivo cifrada para quem pediu. O navegador decifra e mostra num `blob:`.

**Quem chega depois** (novo membro, novo tesoureiro, ou quem criou o cofre
depois do envio) ainda não tem a chave. Quando alguém que já tem acesso abre o
arquivo, o navegador dessa pessoa cifra a chave para quem falta e a envia
(`POST /anexos/{id}/chaves`). Até lá, quem chegou vê "aguardando alguém com
acesso abrir".

**Esqueci a frase.** O código de recuperação abre a privada, e o navegador a
tranca com uma frase nova (`PUT /cofre/chave/frase`).

**Perdi a frase e o código.** Não há como recuperar, nem pelo Gefi. A pessoa
pode criar chaves novas (`PUT /cofre/chave`). Os arquivos de grupo voltam
quando alguém com acesso abrir cada um. Os que só ela podia abrir se perdem.

**Imagens de antes do cofre.** Ficaram em disco, sem cifra (`ANEXO.arquivo`).
Na primeira vez que alguém autorizado as abre com o cofre destravado, o
navegador cifra e devolve (`POST /anexos/{id}/cifrar`), e a cópia aberta sai
do disco.

## Quem é autorizado

O servidor decide quem pode **receber** a chave de cada arquivo. É a única
coisa que ele controla:

- decisão, projeto e transação: os membros do caixa (na conta pessoal, só o dono);
- comprovante de pagamento de contribuição: quem deve, quem declarou e a
  tesouraria. Os outros membros não veem: costuma trazer dados bancários.

Quem perde o acesso (sai do caixa) deixa de receber os bytes, mas pode ter
guardado a chave de arquivos que já abriu. Isso vale para qualquer
criptografia de ponta a ponta: o que alguém já viu, já viu.

## O que isso não protege

- **Um servidor comprometido de forma ativa** poderia entregar um JavaScript
  alterado que capturasse a frase. A criptografia de ponta a ponta na web
  protege o que está **guardado** (o banco, os backups, quem administra), não
  um ataque à própria entrega do site.
- **Metadados** continuam visíveis para o servidor: que existe um anexo, de
  que tipo, o tamanho, o título e quem o enviou.
- **Uma frase fraca.** Com uma cópia do banco, dá para tentar adivinhar a frase
  fora do servidor. O PBKDF2 encarece cada tentativa, mas não salva uma frase
  óbvia.
