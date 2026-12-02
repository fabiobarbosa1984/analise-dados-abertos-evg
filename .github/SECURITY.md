# Política de segurança

## Versões cobertas

Só a versão mais recente (ramo `main` e a última entrada do [CHANGELOG](../docs/CHANGELOG.md)) recebe correções de
segurança.

## Como relatar uma vulnerabilidade

**Não abra uma *issue* pública.** Use o relato privado do GitHub
(**Security → Report a vulnerability** no repositório) e informe:

- o que é possível fazer e qual o impacto;
- como reproduzir (versão, modo de execução: local no Windows ou contêiner, passos);
- se possível, uma sugestão de correção.

Confirmamos o recebimento em até 5 dias úteis e combinamos o prazo de correção conforme a gravidade. Quem
relatar será creditado no CHANGELOG, se quiser.

## O que é este sistema, em uma frase

Painel analítico sobre **dados abertos e anonimizados** de matrículas da Escola Virtual.Gov, cruzados com dados
públicos do IBGE, INEP e Portal da Transparência. Não tem cadastro de usuários e não guarda dados pessoais.

## Onde está o detalhe

- **[docs/SEGURANCA.md](../docs/SEGURANCA.md)**: modelo de ameaças, controles por camada, dados pessoais (LGPD),
  resultado das varreduras, triagem da análise estática, riscos residuais, dependências e licenças, endereços
  externos e lista de verificação de implantação.
- **[docs/CONTAINER.md](../docs/CONTAINER.md)**: implantação em contêineres (imagem, compose, proxy, volumes,
  autenticação, TLS, atualização e operação).
