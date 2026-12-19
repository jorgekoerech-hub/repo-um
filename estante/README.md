# Ex Libris

Biblioteca pessoal em português, feita com Python, SQLite, JavaScript e SVG. A interface usa ilustrações em nanquim e aquarela, tipos de impressão e lombadas com cores à escolha. O acervo tem as 12 estantes fixas exibidas na página inicial.

## Como abrir

Use Python 3.9 ou posterior com SQLite e um navegador atualizado. A extração de dados do PDF usa `pypdf`. O leitor de PDF e EPUB usa [PyMuPDF](https://pymupdf.readthedocs.io/), distribuído sob licença AGPL ou comercial. O acervo e a leitura de arquivos locais funcionam sem internet. A verificação de links e a narração via OpenRouter precisam de conexão.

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

Se já instalou uma versão anterior, pare o servidor com Ctrl+C, execute `git pull --ff-only origin ex-libris` e repita os dois últimos comandos acima para instalar os novos pacotes e iniciar a versão atualizada.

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

O aplicativo consulta o endereço quando você pede a verificação ou abre o livro no leitor. O download precisa estar disponível sem senha, login ou confirmação do site. A sessão do navegador não é enviada. O endereço de compartilhamento original é preservado. Links privados podem ser salvos e abertos manualmente mesmo quando a leitura automática falha.

O leitor aceita arquivos de até 64 MB e limita cada consulta a 35 segundos. A cópia temporária é descartada depois da leitura. O EPUB fornece título, autoria, editora, ano de publicação e ISBN quando disponíveis no pacote de metadados. No PDF, o leitor examina os metadados e procura campos identificados nas quatro primeiras páginas, inclusive edição e cidade. A data de criação do PDF não é usada como ano da edição. Páginas digitalizadas sem texto pesquisável exigem preenchimento manual se faltarem metadados.

## Capas e leitura

Em **Adicionar livro** ou **Editar livro**, use **Escolher imagem** para enviar uma capa JPG, PNG ou WebP de até 12 MB. A imagem é reduzida antes de gravar no banco. Outra opção é usar **Verificar link** e selecionar **Usar a primeira página** quando a miniatura estiver disponível. A alteração só entra no acervo depois de salvar a ficha.

Clique na lombada para ver a ficha lateral. Clique na capa ou em **Ler livro** para abrir o leitor. Se o livro não tem link ou se o site bloqueia o download, escolha uma cópia local em PDF ou EPUB. A cópia é temporária e sai da sessão ao fechar o leitor. O aplicativo preserva o link original na ficha.

Use as setas ou digite o número da página e pressione Enter. Os botões **−** e **+** mudam o zoom. **Texto** mostra o texto extraído da página e **Original** volta à visualização do documento. O EPUB é paginado pelo leitor e a numeração pode variar em relação a outros aplicativos.

## Narração de uma página com o OpenRouter

1. Abra a engrenagem **Configurações** no cabeçalho ou dentro do leitor. O recurso de voz funciona no computador que executa o aplicativo, em `localhost` ou `127.0.0.1`.
2. Insira sua chave de API do [OpenRouter](https://openrouter.ai/keys). Se a chave já estiver salva, deixe o campo vazio para mantê-la.
3. Em **Modelo de narração**, digite ou selecione o identificador completo. A lista ao lado de **Voz** muda com o modelo. Você também pode digitar o nome da voz.
   - Para `google/gemini-2.5-pro-tts`, o aplicativo sugere `Kore` quando ainda não há voz escolhida. Clique em **30 vozes** para ver as sugestões locais do Gemini Pro e Flash.
   - Para `openai/gpt-audio-mini`, deixe **Voz** em branco para usar `alloy` ou escolha outra voz da lista.
4. Clique em **Salvar configurações**. No rodapé do leitor, use o alto-falante **Ouvir página**. Você pode pausar, retomar ou parar. A narração termina ao mudar de página ou fechar o leitor. Páginas que têm apenas imagens e nenhum texto extraível ficam sem narração.

**Catálogo de vozes** — O botão **Atualizar modelos do OpenRouter** consulta o catálogo público sem enviar a chave. Quando o catálogo informa as vozes de um modelo de síntese, a lista passa a mostrar essas opções. Se a consulta falhar ou vier sem vozes, as sugestões locais continuam disponíveis. A disponibilidade de cada modelo e voz depende do OpenRouter e do provedor.

**Modelos compatíveis.** O aplicativo usa a rota `/chat/completions` para `openai/gpt-audio-mini` e `openai/gpt-audio`. Recebe o áudio PCM16 por partes e o reúne em WAV para reprodução. Esses modelos de conversa recebem uma instrução de leitura literal e podem alterar a redação. Para os demais identificadores, use modelos de síntese de voz da rota `/audio/speech` com saída MP3.

**Privacidade e custos.** A voz é gerada por IA. Somente ao iniciar a narração, o aplicativo envia ao OpenRouter o texto da página aberta, dividido em trechos para páginas extensas. Cada pedido pode consumir créditos, inclusive se você interromper a reprodução depois do envio. O aplicativo não envia o arquivo inteiro, o link ou as notas para o serviço. O áudio permanece apenas em memória durante a reprodução.

A chave fica **sem criptografia** em um arquivo local ao lado do banco, normalmente `biblioteca.sqlite3.tts.json`. Esse arquivo é ignorado pelo Git. Não o compartilhe. A chave salva não é devolvida pela API do aplicativo nem incluída no CSV. Ao trocar o modelo, deixe a chave em branco para manter a anterior ou marque **Remover a chave salva** para excluí-la. Para limitar os gastos, você pode usar uma chave com limite de créditos.

## Dados e cópia de segurança

O aplicativo preserva o banco existente ao atualizar. As capas ficam no banco junto das fichas. Fichas de versões anteriores à inclusão do campo de link começam com esse campo vazio.

O arquivo `biblioteca.sqlite3` é criado ao lado de `app.py`. Para uma cópia completa, encerre o programa e copie esse arquivo para um lugar seguro. Para transferir a biblioteca, leve o arquivo para a pasta do aplicativo no outro computador antes de abrir o programa. Guarde uma cópia do banco anterior antes de substituí-lo. O CSV serve para consulta em planilhas.

Para usar outro banco, inclua `--banco caminho/do/acervo.sqlite3` ao iniciar. Cada banco novo pode começar vazio com `--sem-exemplos`.

## Testes

Na pasta do aplicativo, rode `.venv/bin/python -m unittest -v` ou `.venv\Scripts\python.exe -m unittest -v`. A suíte cria bancos temporários separados do acervo pessoal e verifica arquivos de teste sem acessar a internet.

## Tipografia

Newsreader e Source Sans 3 estão incluídas sob a SIL Open Font License. Os termos e créditos estão em `static/fontes/`.
