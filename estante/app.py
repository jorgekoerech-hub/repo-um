"""Ex Libris — biblioteca pessoal em Python 3 e SQLite."""
import argparse
import base64
import binascii
import ipaddress
import secrets
import json
import re
import sqlite3
from contextlib import closing, suppress
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from acervo import ESTANTES, EXEMPLOS
from consulta import TAMANHO_MAX, link_valido, verificar_link
from leitor import Sessoes
from narracao import Narracao

BASE = Path(__file__).resolve().parent
STATIC = BASE / "static"
MIME = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".webp": "image/webp",
    ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8",
}
LIMITES = {
    "titulo": 300, "autor": 250, "editora": 160, "edicao": 60,
    "cidade": 100, "isbn": 32, "notas": 5000, "link": 4096,
}
CORES = ("azul", "telha", "areia", "verde", "ocre", "vinho", "celeste", "preto", "rosa", "oliva")
CAMPOS = (*LIMITES, "estante", "ano", "original", "cor", "favorito")


def validar(dados):
    if not isinstance(dados, dict):
        raise ValueError("Envie os dados do livro.")
    livro = {}
    for campo, limite in LIMITES.items():
        valor = dados.get(campo, "")
        if not isinstance(valor, str) or len(valor.strip()) > limite or "\0" in valor:
            raise ValueError(f"Confira o campo {campo}. O limite é de {limite} caracteres.")
        livro[campo] = valor.strip()
    if not livro["titulo"] or not livro["autor"]:
        raise ValueError("Informe o título e a autoria.")
    if livro["link"] and not link_valido(livro["link"]):
        raise ValueError("Informe um link válido que comece com https:// ou http://.")
    for campo in ("ano", "original"):
        ano = dados.get(campo)
        if ano in ("", None):
            livro[campo] = None
        elif type(ano) in (int, str) and re.fullmatch(r"[1-9][0-9]{0,3}", str(ano)):
            livro[campo] = int(ano)
        else:
            raise ValueError("Use um ano entre 1 e 9999.")
    estante = dados.get("estante")
    if not isinstance(estante, str) or estante not in ESTANTES:
        raise ValueError("Selecione uma das estantes.")
    livro["estante"] = estante
    livro["cor"] = dados.get("cor", CORES[0])
    if livro["cor"] not in CORES:
        raise ValueError("Escolha a cor da lombada.")
    favorito = dados.get("favorito", False)
    if type(favorito) is not bool:
        raise ValueError("Marcação de favorito inválida.")
    livro["favorito"] = int(favorito)
    return livro


FICHA = """SELECT livros.*, capas.versao AS capa FROM livros
           LEFT JOIN capas ON capas.livro = livros.id"""


def salvar_capa(con, chave, ficha):
    if "imagem" not in ficha:
        return
    imagem = ficha["imagem"]
    if imagem is None:
        con.execute("DELETE FROM capas WHERE livro=?", (chave,))
        return
    prefixo = "data:image/jpeg;base64,"
    try:
        if not isinstance(imagem, str) or not imagem.startswith(prefixo):
            raise ValueError
        dados = base64.b64decode(imagem[len(prefixo):], validate=True)
        if len(dados) > 1024 * 1024 or not dados.startswith(b"\xff\xd8\xff") or not dados.endswith(b"\xff\xd9"):
            raise ValueError
    except (binascii.Error, ValueError):
        raise ValueError("Capa inválida. Escolha uma imagem de até 1 MB após a redução.") from None
    con.execute("INSERT OR REPLACE INTO capas (livro, versao, imagem) VALUES (?, ?, ?)",
                (chave, secrets.token_hex(8), dados))


def registro(row):
    d = dict(row)
    for campo in ("favorito", "exemplo"):
        d[campo] = bool(d[campo])
    return d


def iniciar(db, exemplos):
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("""CREATE TABLE IF NOT EXISTS capas (
            livro INTEGER PRIMARY KEY, versao TEXT NOT NULL, imagem BLOB NOT NULL
        )""")
        colunas = {row[1] for row in con.execute("PRAGMA table_info(livros)")}
        if colunas:
            if "link" not in colunas:
                con.execute("ALTER TABLE livros ADD COLUMN link TEXT NOT NULL DEFAULT ''")
            return
        con.execute("""
            CREATE TABLE livros (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                titulo TEXT NOT NULL, autor TEXT NOT NULL, estante TEXT NOT NULL,
                original INTEGER, ano INTEGER, cor TEXT NOT NULL,
                editora TEXT NOT NULL DEFAULT '', edicao TEXT NOT NULL DEFAULT '',
                cidade TEXT NOT NULL DEFAULT '', isbn TEXT NOT NULL DEFAULT '',
                notas TEXT NOT NULL DEFAULT '', favorito INTEGER NOT NULL DEFAULT 0,
                exemplo INTEGER NOT NULL DEFAULT 0, link TEXT NOT NULL DEFAULT ''
            )
        """)
        if exemplos:
            con.executemany("""
                INSERT INTO livros (estante, titulo, autor, original, cor, exemplo)
                VALUES (?, ?, ?, ?, ?, 1)
            """, ((slug, titulo, autor, ano, CORES[(i + n * 3) % len(CORES)])
                  for n, (slug, titles) in enumerate(EXEMPLOS.items())
                  for i, (titulo, autor, ano) in enumerate(titles)))


class Servidor(ThreadingHTTPServer):
    def server_close(self):
        super().server_close()
        if hasattr(self, "sessoes"):
            self.sessoes.encerrar()


class Biblioteca(BaseHTTPRequestHandler):
    server_version = "ExLibris"
    protocol_version = "HTTP/1.0"

    def responder(self, body, tipo, status=200):
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; base-uri 'none'; form-action 'self'")
        self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "no-cache")
        # O navegador pode cancelar a consulta ao trocar de link ou fechar a ficha.
        with suppress(BrokenPipeError, ConnectionResetError):
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

    def json(self, obj, status=200):
        self.responder(json.dumps(obj).encode(), "application/json; charset=utf-8", status)

    def servir(self, path):
        if path == "/":
            path = "/index.html"
        arquivo = (STATIC / path.lstrip("/")).resolve()
        if STATIC not in arquivo.parents or arquivo.suffix not in MIME or not arquivo.is_file():
            return self.json({"erro": "Página não encontrada."}, 404)
        self.responder(arquivo.read_bytes(), MIME.get(arquivo.suffix, "application/octet-stream"))

    def receber(self, limite=65536):
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Envie uma ficha em JSON.")
        tamanho = int(self.headers.get("Content-Length", 0))
        if not 0 < tamanho <= limite:
            raise ValueError("Tamanho de ficha inválido.")
        try:
            dados = json.loads(self.rfile.read(tamanho))
            if not isinstance(dados, dict):
                raise ValueError("Formato de dados inválido.")
            return dados
        except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
            raise ValueError("Não foi possível ler a ficha.") from exc

    def api(self, con, path):
        con.row_factory = sqlite3.Row
        if self.command in ("GET", "HEAD") and path == "/api/acervo":
            livros = con.execute(FICHA + " ORDER BY livros.id")
            return {"estantes": ESTANTES, "livros": [registro(l) for l in livros]}, 200

        capa = re.fullmatch(r"/api/livros/([1-9][0-9]{0,17})/capa", path)
        if capa and self.command == "GET":
            row = con.execute("SELECT imagem FROM capas WHERE livro=?", (int(capa[1]),)).fetchone()
            if row:
                return row["imagem"], 200, "image/jpeg"
            return {"erro": "Capa não encontrada."}, 404

        # Escritas exigem um cabeçalho do cliente da aplicação. Não habilitamos CORS.
        if self.headers.get("X-Ex-Libris") != "1" or self.headers.get("Sec-Fetch-Site") == "cross-site":
            return {"erro": "Ação não permitida."}, 403
        if path.startswith("/api/tts/"):
            return self.voz(path)
        abrir = re.fullmatch(r"/api/livros/([1-9][0-9]{0,17})/leitura", path)
        if abrir and self.command == "POST":
            row = con.execute("SELECT link FROM livros WHERE id=?", (int(abrir[1]),)).fetchone()
            if not row:
                return {"erro": "Livro não encontrado."}, 404
            if self.headers.get_content_type() == "application/octet-stream":
                tamanho = int(self.headers.get("Content-Length", 0))
                if not 0 < tamanho <= TAMANHO_MAX:
                    raise ValueError("Escolha um PDF ou EPUB de até 64 MB.")
                return self.server.sessoes.abrir(None, self.rfile.read(tamanho)), 200
            numero = self.receber().get("pagina", 1)
            if type(numero) is not int or numero < 1:
                raise ValueError("Página inválida.")
            if not link_valido(row["link"]):
                raise ValueError("Este livro não tem link. Selecione um arquivo do computador.")
            return self.server.sessoes.abrir(row["link"], pagina=numero), 200
        leitura = re.fullmatch(r"/api/leitura/([a-f0-9]{40})(?:/([1-9][0-9]{0,6}))?", path)
        if leitura:
            if self.command == "DELETE" and not leitura[2]:
                self.server.sessoes.fechar(leitura[1])
                return {}, 200
            if self.command == "GET" and leitura[2]:
                return self.server.sessoes.pagina(leitura[1], int(leitura[2])), 200
        if self.command == "POST" and path == "/api/verificar-link":
            dados = self.receber()
            link = dados.get("link")
            resultado = verificar_link(link)
            limites = {**LIMITES, "ano": 4}
            resultado["campos"] = {
                k: v for k, v in resultado["campos"].items()
                if k in limites and len(v) <= limites[k]
            }
            return resultado, 200
        if self.command == "DELETE" and path == "/api/exemplos":
            n = con.execute("DELETE FROM livros WHERE exemplo=1").rowcount
            return {"removidos": n}, 200

        match = re.fullmatch(r"/api/livros/([1-9][0-9]{0,17})", path)
        if self.command == "POST" and path == "/api/livros":
            ficha = self.receber(1500000)
            dados = validar(ficha)
            campos = ", ".join(CAMPOS)
            valores = ", ".join(":" + k for k in CAMPOS)
            novo = con.execute(f"INSERT INTO livros ({campos}) VALUES ({valores})", dados)
            chave = novo.lastrowid
            status = HTTPStatus.CREATED
        elif match and self.command in ("PUT", "DELETE"):
            chave = int(match[1])
            if self.command == "DELETE":
                if not con.execute("DELETE FROM livros WHERE id = ?", (chave,)).rowcount:
                    return {"erro": "Livro não encontrado. Atualize a página."}, 404
                con.execute("DELETE FROM capas WHERE livro=?", (chave,))
                return {"id": chave}, 200
            ficha = self.receber(1500000)
            dados = validar(ficha)
            atribuicoes = ", ".join(f"{k}=:{k}" for k in CAMPOS)
            alteracao = con.execute(f"UPDATE livros SET {atribuicoes}, exemplo=0 WHERE id=:id",
                                    {**dados, "id": chave})
            if not alteracao.rowcount:
                return {"erro": "Livro não encontrado. Atualize a página."}, 404
            status = HTTPStatus.OK
        else:
            return {"erro": "Endereço inválido."}, 404
        salvar_capa(con, chave, ficha)
        row = con.execute(FICHA + " WHERE livros.id=?", (chave,)).fetchone()
        if row is None:
            return {"erro": "Livro não encontrado. Atualize a página."}, 404
        return registro(row), status

    def voz(self, path):
        host = urlsplit("//" + self.headers.get("Host", "")).hostname
        if host not in ("localhost", "127.0.0.1", "::1") or not ipaddress.ip_address(self.client_address[0]).is_loopback:
            return {"erro": "Para configurar ou usar a voz, abra o aplicativo no computador local."}, 403
        servico = self.server.narracao
        if path == "/api/tts/config":
            if self.command == "GET":
                return servico.publica(), 200
            if self.command == "PUT":
                return servico.salvar(self.receber()), 200
        if path == "/api/tts/modelos" and self.command == "GET":
            return servico.modelos(), 200
        if path == "/api/tts/narrar" and self.command == "POST":
            texto = self.server.sessoes.trecho(self.receber())
            audio = servico.sintetizar(texto)
            wav = audio.startswith(b"RIFF") and audio[8:12] == b"WAVE"
            return audio, 200, "audio/wav" if wav else "audio/mpeg"
        return {"erro": "Operação de voz inválida."}, 404

    def processar(self):
        try:
            path = urlsplit(self.path).path
            if self.command in ("GET", "HEAD") and not path.startswith("/api/"):
                return self.servir(path)
            with closing(sqlite3.connect(self.server.db)) as con, con:
                resposta = self.api(con, path)
            if len(resposta) == 3:
                obj, status, tipo = resposta
                self.responder(obj, tipo, status)
            else:
                self.json(*resposta)
        except ValueError as exc:
            self.json({"erro": str(exc)}, 400)
        except sqlite3.Error:
            self.json({"erro": "Falha no acesso ao acervo. Verifique o banco de dados."}, 500)

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = processar


def servidor(host, porta, db, exemplos=True):
    iniciar(db, exemplos)
    httpd = Servidor((host, porta), Biblioteca)
    httpd.sessoes = Sessoes()
    httpd.narracao = Narracao(db)
    httpd.db = db
    return httpd


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--abrir", action="store_true", help="abrir o navegador local ao iniciar")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--porta", type=int, default=3000)
    parser.add_argument("--banco", type=Path, default=BASE / "biblioteca.sqlite3")
    parser.add_argument("--sem-exemplos", action="store_true",
                        help="começar um banco novo sem livros de exemplo")
    args = parser.parse_args()
    with servidor(args.host, args.porta, args.banco, not args.sem_exemplos) as httpd:
        endereco = f"http://{args.host}:{httpd.server_port}"
        print(f"Ex Libris em {endereco}  |  {args.banco}", flush=True)
        if args.abrir:
            import webbrowser
            webbrowser.open(endereco)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
