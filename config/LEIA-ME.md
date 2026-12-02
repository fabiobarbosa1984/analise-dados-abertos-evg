Pasta montada no contêiner em /config (docs/CONTAINER.md):

- campanhas.csv: campanhas cadastradas no painel (copie o seu campanhas.csv para cá).
- usuarios.txt: senha de acesso OPCIONAL. Uma linha por usuário, incluída com
  docker compose exec bi-evg python bi/protecao_http.py <usuário>
  Sem este arquivo, o painel não pede senha.

Nada aqui é versionado, exceto este arquivo.
