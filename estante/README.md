# Ex Libris

Biblioteca pessoal em português, feita com Python, SQLite, JavaScript e SVG. A interface usa ilustrações em nanquim e aquarela, tipos de impressão e lombadas com cores à escolha. O acervo tem as 12 estantes fixas exibidas na página inicial.

## Como abrir

Use Python 3.9 ou posterior com o módulo padrão SQLite e um navegador atualizado. A leitura de PDFs usa o pacote `pypdf`. O cadastro e a consulta ao acervo local funcionam sem internet. Para verificar links externos, o computador precisa de acesso à internet.

Abra um terminal na pasta que contém `app.py`. Na primeira execução, use os três comandos do seu sistema. Nas próximas vezes, basta o último.

**Linux ou macOS**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --abrir
```

**Windows**

```powershell
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py --abrir
```

Se o navegador não abrir automaticamente, acesse [a biblioteca local](http://127.0.0.1:3000) no computador em que iniciou o programa. Mantenha o terminal aberto durante o uso. Para encerrar, pressione Ctrl+C no terminal. Se a porta 3000 estiver ocupada, acrescente `--porta 3100` ao comando.

A aplicação foi feita para uso individual. Por padrão, aceita conexões apenas do próprio computador. Não possui autenticação. Evite expor o servidor diretamente à internet.

## Sua biblioteca

- **Estantes** mostra as categorias e suas contagens. Clique em uma ilustração para entrar na estante. Clique em uma lombada para abrir a ficha.
- **Adicionar livro** pede título, autoria e estante. A estante atual já vem selecionada. Você pode indicar a cor da lombada, a primeira publicação da obra, o ano da edição consultada, a cidade, a editora, a edição, o ISBN e as notas.
- **Link do livro** é opcional. Cole o endereço completo do Google Drive ou de outra página HTTP ou HTTPS. Ao salvar, a ficha mostra o domínio e o botão **Abrir livro**, que abre o endereço em outra aba. As permissões de acesso do serviço continuam valendo. Para retirar o link, apague o conteúdo do campo em **Editar livro** e salve.
- **Buscar no acervo** abre também pela tecla `/`. A busca aceita termos sem acentos. Pressione Enter para abrir o primeiro resultado ou Esc para fechar.
- Use o **marcador** na lista ou na ficha para guardar um favorito. Um livro adicionado a partir da aba Favoritos já entra marcado.
- **Copiar referência** monta uma referência simples a partir dos campos preenchidos. Para trabalhos acadêmicos, confira os dados da edição e a norma exigida pela instituição.
- **Exportar acervo** no rodapé salva uma planilha CSV em UTF-8 com os dados, notas, referências e links. Confira os endereços privados antes de compartilhar a planilha.

Na primeira execução, o aplicativo oferece 93 livros de exemplo com título, autoria e ano original. Confira os dados dos exemplos antes de usá-los em citações. Para começar do zero, use `--sem-exemplos` na criação do banco ou clique em **Remover exemplos** no rodapé. O botão preserva todas as fichas cadastradas, editadas ou marcadas como favoritas. Os exemplos removidos não voltam ao reiniciar.

## Preencher a ficha a partir de um arquivo

1. Em **Adicionar livro** ou **Editar livro**, cole o link de um PDF ou EPUB. Links de compartilhamento de arquivos do Google Drive também são aceitos.
2. Clique em **Verificar link** ou pressione Enter no campo do endereço. A verificação funciona mesmo antes de informar título e autoria.
3. Revise os dados encontrados. As sugestões para campos vazios já vêm marcadas. Para substituir uma informação existente, marque a sugestão que deseja usar.
4. Clique em **Usar selecionados**, complete a ficha, escolha a estante e salve o livro.

O aplicativo consulta o endereço só quando você solicita a verificação. O download precisa estar disponível sem senha, login ou confirmação do site. A sessão do navegador não é enviada. O endereço de compartilhamento original é preservado. Links privados podem ser salvos e abertos manualmente mesmo quando a leitura automática falha.

O leitor aceita arquivos de até 64 MB e limita cada consulta a 35 segundos. A cópia temporária é descartada depois da leitura. O EPUB fornece título, autoria, editora, ano de publicação e ISBN quando disponíveis no pacote de metadados. No PDF, o leitor examina os metadados e procura campos identificados nas quatro primeiras páginas, inclusive edição e cidade. A data de criação do PDF não é usada como ano da edição. Páginas digitalizadas sem texto pesquisável exigem preenchimento manual se faltarem metadados.

## Dados e cópia de segurança

O aplicativo preserva o banco existente ao atualizar. Fichas de versões anteriores à inclusão do campo de link começam com esse campo vazio.

O arquivo `biblioteca.sqlite3` é criado ao lado de `app.py`. Para uma cópia completa, encerre o programa e copie esse arquivo para um lugar seguro. Para transferir a biblioteca, leve o arquivo para a pasta do aplicativo no outro computador antes de abrir o programa. Guarde uma cópia do banco anterior antes de substituí-lo. O CSV serve para consulta em planilhas.

Para usar outro banco, inclua `--banco caminho/do/acervo.sqlite3` ao iniciar. Cada banco novo pode começar vazio com `--sem-exemplos`.

## Testes

Na pasta do aplicativo, rode `.venv/bin/python -m unittest -v` ou `.venv\Scripts\python.exe -m unittest -v`. A suíte cria bancos temporários separados do acervo pessoal e verifica arquivos de teste sem acessar a internet.

## Tipografia

Newsreader e Source Sans 3 estão incluídas sob a SIL Open Font License. Os termos e créditos estão em `static/fontes/`.
