"""Arquivos sintéticos e servidor simulado. Nenhum teste precisa de internet."""
import socket
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.parse import urlsplit
from zipfile import ZipFile, ZIP_DEFLATED

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

import consulta
from metadados import ErroLeitura, completar_pelo_texto, ler_livro


def epub():
    arquivo = BytesIO()
    with ZipFile(arquivo, "w", ZIP_DEFLATED) as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", """
          <container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
            <rootfiles><rootfile full-path="OPS/dados.opf"/></rootfiles>
          </container>""")
        z.writestr("OPS/dados.opf", """
          <package xmlns="http://www.idpf.org/2007/opf" xmlns:opf="http://www.idpf.org/2007/opf">
            <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
              <dc:title>Subtítulo</dc:title><dc:title id="t">Água &amp; terra</dc:title>
              <meta refines="#t" property="title-type">main</meta>
              <dc:creator opf:role="aut">Lia Sá</dc:creator><dc:creator>João Costa</dc:creator>
              <dc:creator id="tr">P. Silva</dc:creator><meta refines="#tr" property="role">trl</meta>
              <dc:date opf:event="modification">2026</dc:date><dc:date>2021-04</dc:date>
              <dc:publisher>Casa do Mar</dc:publisher><dc:identifier>urn:uuid:1234567890</dc:identifier>
              <dc:identifier>urn:isbn:978-0-306-40615-7</dc:identifier>
            </metadata>
          </package>""")
    return arquivo.getvalue()


def pdf(info=None, xmp=None, senha=None):
    w = PdfWriter()
    w.add_blank_page(width=132, height=220)
    if info:
        w.add_metadata(info)
    if xmp:
        dados = DecodedStreamObject()
        dados.set_data(xmp.encode())
        w.root_object[NameObject("/Metadata")] = w._add_object(dados)
    if senha:
        w.encrypt(senha)
    arquivo = BytesIO()
    w.write(arquivo)
    return arquivo.getvalue()


def resposta(corpo=b"", status=200, local=None):
    res = BytesIO(corpo)
    res.status = status
    res.getheader = lambda chave: local if chave == "Location" else None
    res.length = None
    conn = Mock()
    conn.getresponse.return_value = res
    return conn


class LeituraTest(TestCase):
    def test_epub(self):
        self.assertEqual(ler_livro(BytesIO(epub())), {"formato": "EPUB", "campos": {
            "titulo": "Água & terra", "autor": "Lia Sá, João Costa", "ano": "2021",
            "editora": "Casa do Mar", "isbn": "978-0-306-40615-7"}})

    def test_pdf_info(self):
        dados = pdf({"/Title": "Ensaios", "/Author": "Ana Sá", "/Publisher": "Norte",
                     "/Edition": "3ª", "/CreationDate": "D:20230302000000Z"})
        self.assertEqual(ler_livro(BytesIO(dados)), {"formato": "PDF", "campos": {
            "titulo": "Ensaios", "autor": "Ana Sá", "editora": "Norte", "edicao": "3ª"}})

    def test_pdf_xmp(self):
        dados = pdf({"/Title": "untitled"}, xmp="""
        <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
          xmlns:dc="http://purl.org/dc/elements/1.1/">
          <rdf:Description><dc:title><rdf:Alt><rdf:li>História</rdf:li></rdf:Alt></dc:title>
          <dc:date>2001-01-01</dc:date><dc:creator><rdf:Seq><rdf:li>José</rdf:li></rdf:Seq></dc:creator>
          <dc:identifier>urn:isbn:9780306406157</dc:identifier></rdf:Description>
        </rdf:RDF>""")
        self.assertEqual(ler_livro(BytesIO(dados))["campos"], {
            "titulo": "História", "ano": "2001", "autor": "José", "isbn": "9780306406157"})

    def test_complemento_de_campos_ausentes(self):
        campos = {"titulo": "Ficções"}
        completar_pelo_texto(campos, "Título: outro\nAutor: A. Luz\nEdição: 4ª\n"
                              "ISBN 978-0-306-40615-7\nAno de publicação: 2015")
        self.assertEqual(campos, {"titulo": "Ficções", "autor": "A. Luz", "edicao": "4ª",
                                  "isbn": "978-0-306-40615-7", "ano": "2015"})

    def test_pdf_sem_dados_e_protegido(self):
        self.assertEqual(ler_livro(BytesIO(pdf()))["campos"], {})
        with self.assertRaisesRegex(ErroLeitura, "senha"):
            ler_livro(BytesIO(pdf(senha="senha")))

    def test_formato_invalido(self):
        for dados in (b"", b"<html>", b"PK\x03\x04xyz", b"%PDF-1.7\n"):
            with self.assertRaises(ErroLeitura):
                ler_livro(BytesIO(dados))


class DownloadTest(TestCase):
    def test_http_com_ip_verificado_e_host_original(self):
        conteudo = epub()
        with socket.create_server(("127.0.0.1", 0)) as local:
            cliente = socket.create_connection(local.getsockname(), timeout=3)
            servidor, _ = local.accept()
            servidor.settimeout(3)
        with cliente, servidor, patch("consulta.enderecos_publicos", return_value=["93.184.216.34"]), \
                patch("consulta.socket.create_connection", return_value=cliente) as conectar:
            servidor.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\n\r\n" % len(conteudo) + conteudo)
            dados = consulta.consultar("http://livros.example/livro?x=1&y=2#pagina")
            self.assertEqual(dados["formato"], "EPUB")
            self.assertEqual(conectar.call_args.args[0], ("93.184.216.34", 80))
            requisicao = servidor.recv(2048)
            self.assertIn(b"GET /livro?x=1&y=2 HTTP/1.1", requisicao)
            self.assertIn(b"Host: livros.example", requisicao)

    def test_drive_e_redirecionamento(self):
        drive = "https://drive.google.com/file/d/test_id-7/view?usp=sharing&resourcekey=chave"
        inicio = resposta(status=302, local="https://livros.example/livro")
        fim = resposta(epub())
        with patch("consulta.conexao", side_effect=[inicio, fim]) as conn:
            self.assertEqual(consulta.consultar(drive)["campos"]["titulo"], "Água & terra")
            self.assertEqual(conn.call_args_list[0].args[0].hostname, "drive.usercontent.google.com")
            self.assertEqual(inicio.request.call_args.args[1],
                             "/download?id=test_id-7&export=download&resourcekey=chave")
            self.assertEqual(fim.request.call_args.args[1], "/livro")

    def test_assinatura_em_vez_da_extensao(self):
        with patch("consulta.conexao", return_value=resposta(pdf())):
            self.assertEqual(consulta.consultar("https://livros.example/a.epub")["formato"], "PDF")

    def test_bloqueios(self):
        for url in ("http://127.0.0.1/", "http://[::1]", "http://10.0.0.1",
                    "http://[::ffff:127.0.0.1]/", "http://169.254.169.254/"):
            with self.assertRaises(ErroLeitura):
                consulta.conexao(urlsplit(url))
        for url in ("file:///abc", "ftp://example.com", "", None):
            with self.assertRaises(ErroLeitura):
                consulta.verificar_link(url)

    def test_revalida_destino_apos_redirecionar(self):
        conn = resposta(status=302, local="http://127.0.0.1/")
        with patch("consulta.HTTPSConnection", return_value=conn), patch(
            "consulta.socket.getaddrinfo", side_effect=[
                [(None, None, None, None, ("93.184.216.34", 443))],
                [(None, None, None, None, ("127.0.0.1", 80))],
            ]):
            with self.assertRaisesRegex(ErroLeitura, "públicos"):
                consulta.consultar("https://livros.example/titulo")

    def test_limite_mesmo_sem_content_length(self):
        with patch("consulta.TAMANHO_MAX", 500), patch("consulta.conexao", return_value=resposta(b"a"*501)):
            with self.assertRaisesRegex(ErroLeitura, "64 MB"):
                consulta.consultar("https://livros.example/grande")

    def test_login_pagina_e_arquivo_ausente(self):
        for conn, erro in [(resposta(status=403), "permissão"), (resposta(status=404), "não encontrado"),
                           (resposta(b"<!doctype html>"), "página")]:
            with patch("consulta.conexao", return_value=conn), self.assertRaisesRegex(ErroLeitura, erro):
                consulta.consultar("https://livros.example/arquivo")
