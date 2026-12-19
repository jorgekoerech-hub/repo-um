"""Exemplos sintéticos e áudio simulado. Nada é enviado à internet."""
import base64
import json
import os
import tempfile
import unittest
import wave
from io import BytesIO
from pathlib import Path
from unittest.mock import patch, MagicMock
from zipfile import ZipFile

import pymupdf

from leitor import Sessoes, trechos, primeira_pagina
from narracao import Narracao, audio_conversa
from metadados import ErroLeitura


def criar_pdf():
    with pymupdf.open() as doc:
        pagina = doc.new_page(width=360, height=490)
        pagina.draw_rect(pagina.rect, fill=(0.09, .27, .32), color=None)
        pagina.insert_text((28, 100), "O mar e a casa", fontsize=36, fontname="tiro", color=(1,.95,.85))
        pagina.insert_text((28, 135), "Maria de Sá", fontsize=20, fontname="tiro", color=(1,.95,.85))
        pagina.draw_line((28,170), (330,170),color=(.9,.66,.25),width=2)
        pagina = doc.new_page(width=360, height=490)
        pagina.insert_text((33, 60), "A janela", fontsize=26, fontname="tiro")
        pagina.insert_text((33, 103), "Naquela tarde, a casa inteira ouvia o mar.", fontsize=15, fontname="tiro")
        doc.new_page(width=360, height=490)
        doc.set_metadata({"title":"O mar e a casa", "author":"Maria de Sá"})
        return doc.tobytes()


def criar_epub():
    arquivo = BytesIO()
    with ZipFile(arquivo, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr("META-INF/container.xml", """
          <container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" version="1.0">
            <rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles>
          </container>""")
        z.writestr("content.opf", """
          <package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
            <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
              <dc:title>Um dia</dc:title><dc:identifier id="id">teste</dc:identifier><dc:language>pt</dc:language>
            </metadata>
            <manifest><item id="texto" href="texto.xhtml" media-type="application/xhtml+xml"/></manifest>
            <spine><itemref idref="texto"/></spine>
          </package>""")
        z.writestr("texto.xhtml", '<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Um dia</title></head>'
                   '<body><h1>Um dia</h1>' + '<p>Foi numa tarde de outono que saímos da cidade.</p>' * 50
                   + '</body></html>')
    return arquivo.getvalue()


class LeitorTest(unittest.TestCase):
    def setUp(self):
        self.s = Sessoes()
        self.addCleanup(self.s.encerrar)

    def test_leitura_pdf(self):
        dados = self.s.abrir(None, criar_pdf())
        token = dados["sessao"]
        self.assertEqual(dados["total"], 3)
        self.assertTrue(dados["imagem"].startswith("data:image/jpeg;base64,"))
        self.assertIn("O mar e a casa", dados["texto"])
        segunda = self.s.pagina(token, 2)
        self.assertIn("Naquela tarde", segunda["texto"])
        self.assertIn("Naquela tarde", self.s.trecho({"sessao":token, "pagina":2}))
        with self.assertRaises(ErroLeitura):
            self.s.trecho({"sessao":token, "pagina":1})
        self.assertEqual(self.s.pagina(token, 3)["partes"], 0)
        self.s.fechar(token)
        self.assertFalse(list(Path(self.s.temp.name).iterdir()))
        with self.assertRaises(ErroLeitura):
            self.s.pagina(token, 1)

    def test_leitura_epub(self):
        dados = self.s.abrir(None, criar_epub())
        self.assertEqual(dados["formato"], "EPUB")
        self.assertGreater(dados["total"], 1)
        self.assertIn("outono", dados["texto"])
        self.assertIn("outono", self.s.pagina(dados["sessao"], 2)["texto"])

    def test_capa(self):
        img = primeira_pagina(BytesIO(criar_pdf()))
        self.assertTrue(base64.b64decode(img.split(",")[1]).startswith(b"\xff\xd8\xff"))

    def test_recusa_invalido(self):
        with self.assertRaises(ErroLeitura):
            self.s.abrir(None, b"<script>teste</script>")
        self.assertEqual(self.s.dados, {})

    def test_trechos(self):
        texto = "A voz continua. " * 543
        partes = trechos(texto)
        self.assertEqual(" ".join(partes), texto.strip())
        self.assertTrue(all(0 < len(p) <= 1600 for p in partes))
        self.assertEqual(trechos("  "), [])


class VozTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cfg = Narracao(Path(tmp.name) / "teste.sqlite3")
        self.dados = {"chave":"segredo-teste", "modelo":"teste/voz", "voz":"Ana"}

    def test_alterar_preservar_e_apagar_chave(self):
        self.assertFalse(self.cfg.publica()["temChave"])
        publica = self.cfg.salvar(self.dados)
        self.assertNotIn("segredo-teste", json.dumps(publica))
        if os.name != "nt":
            self.assertEqual(self.cfg.arquivo.stat().st_mode & 0o077, 0)
        self.cfg.salvar({"modelo":"teste/outro", "chave":"", "voz":"Rui"})
        with patch("narracao.requisitar", return_value=b"audio") as pedido:
            self.assertEqual(self.cfg.sintetizar("Página dois"), b"audio")
            pedido.assert_called_once_with("segredo-teste", {"model":"teste/outro", "voice":"Rui",
                                           "input":"Página dois", "response_format":"mp3"})
        self.assertFalse(self.cfg.salvar({"remover":True})["temChave"])
        with self.assertRaises(ValueError):
            self.cfg.sintetizar("Página dois")

    def test_catalogo(self):
        exemplo = {"data":[{"id":"teste/voz","output_modalities":[
            {"type":"speech","supported_parameters":{"voice":{"values":["Rui","Ana"]}}}]}]}
        with patch("narracao.requisitar", return_value=json.dumps(exemplo).encode()):
            self.assertEqual(self.cfg.modelos(), [{"id":"teste/voz", "vozes":["Ana","Rui"]}])

    def test_gemini_vozes_dos_provedores(self):
        modelo = "google/gemini-2.5-pro-tts"
        def provedor(nomes):
            return {"output_modalities": [
                {"type": "speech", "supported_parameters": {"voice": {"type": "enum", "values": nomes}}}
            ]}
        dados = {"data": [None, {
            "id": modelo, "output_modalities": [{"type": "speech", "supported_parameters": {}}],
            "endpoints": [provedor(["Puck", "Kore"]), provedor(["Kore", "Aoede", "", None])],
        }]}
        with patch("narracao.requisitar", return_value=json.dumps(dados).encode()) as pedido:
            self.assertEqual(self.cfg.modelos(), [{"id": modelo, "vozes": ["Aoede", "Kore", "Puck"]}])
            pedido.assert_called_once_with("")

    def test_gemini_preserva_modelo_e_voz(self):
        modelo = "google/gemini-2.5-pro-tts"
        self.cfg.salvar({**self.dados, "modelo": modelo, "voz": "Puck"})
        with patch("narracao.requisitar", return_value=b"audio") as pedido:
            self.cfg.sintetizar("Olá")
            pedido.assert_called_once_with("segredo-teste", {
                "model": modelo, "input": "Olá", "response_format": "mp3", "voice": "Puck",
            })

    def test_openrouter(self):
        self.cfg.salvar(self.dados)
        con = MagicMock()
        res = con.getresponse.return_value.__enter__.return_value
        res.status = 200
        res.getheader.return_value = "audio/mpeg"
        res.read.return_value = b"ID3-teste"
        with patch("narracao.HTTPSConnection", return_value=con) as conectar:
            self.assertEqual(self.cfg.sintetizar("Olá"), b"ID3-teste")
            self.assertEqual(conectar.call_args.args[0], "openrouter.ai")
            metodo, url, corpo, cab = con.request.call_args.args
            self.assertEqual((metodo, url), ("POST", "/api/v1/audio/speech"))
            self.assertEqual(json.loads(corpo)["input"], "Olá")
            self.assertEqual(cab["Authorization"], "Bearer segredo-teste")
            res.status = 401
            with self.assertRaisesRegex(ValueError, "chave"):
                self.cfg.sintetizar("Olá")

    def test_gpt_audio_mini_conversa_e_wav(self):
        self.cfg.salvar({**self.dados, "modelo":"openai/gpt-audio-mini", "voz":""})
        dados = [b"\x01\x02\x03\x04", b"\x05\x06"]
        fluxo = b": OPENROUTER PROCESSING\r\n\r\n"
        for parte in dados:
            delta = {"audio":{"data":base64.b64encode(parte).decode(), "transcript":"Olá"}}
            fluxo += b"data: " + json.dumps({"choices":[{"delta":delta}]}).encode() + b"\r\n\r\n"
        fluxo += b'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
        con = MagicMock()
        res = con.getresponse.return_value.__enter__.return_value
        res.status = 200
        res.getheader.return_value = "text/event-stream; charset=utf-8"
        res.readline.side_effect = BytesIO(fluxo).readline
        with patch("narracao.HTTPSConnection", return_value=con):
            audio = self.cfg.sintetizar("Olá, mundo.")
        con.request.assert_called_once()
        metodo, rota, corpo, headers = con.request.call_args.args
        self.assertEqual((metodo, rota), ("POST", "/api/v1/chat/completions"))
        self.assertEqual(headers["Accept"], "text/event-stream")
        pedido = json.loads(corpo)
        self.assertEqual(pedido["model"], "openai/gpt-audio-mini")
        self.assertEqual(pedido["modalities"], ["text", "audio"])
        self.assertTrue(pedido["stream"])
        self.assertEqual(pedido["audio"], {"voice":"alloy", "format":"pcm16"})
        self.assertNotIn("response_format", pedido)
        self.assertEqual(pedido["messages"][-1], {"role":"user","content":"Olá, mundo."})
        with wave.open(BytesIO(audio), "rb") as wav:
            self.assertEqual((wav.getframerate(), wav.getnchannels(), wav.getsampwidth()), (24000, 1, 2))
            self.assertEqual(wav.readframes(3), b"".join(dados))

    def test_gpt_audio_preserva_voz_e_traduz_recusa(self):
        self.cfg.salvar({**self.dados, "modelo":"openai/gpt-audio-mini", "voz":"Echo"})
        con = MagicMock()
        res = con.getresponse.return_value.__enter__.return_value
        res.status = 400
        res.read.return_value = json.dumps({"error":{"message":"Provider returned error",
            "metadata":{"raw":"Unsupported voice. segredo-teste"}}}).encode()
        with patch("narracao.HTTPSConnection", return_value=con):
            with self.assertRaisesRegex(ValueError, "voz.*alloy") as erro:
                self.cfg.sintetizar("Frase da página.")
        self.assertNotIn("segredo-teste", str(erro.exception))
        self.assertEqual(json.loads(con.request.call_args.args[2])["audio"]["voice"], "echo")
        con.request.assert_called_once()

    def test_stream_interrompido_sem_som_ou_com_erro(self):
        for fluxo, erro in [
            ('data: {"choices":[{"delta":{"audio":{"data":"AgE="}}}]}\n\n', "interrompida"),
            ('data: {"choices":[{"delta":{"content":"Olá"}}]}\n\ndata: [DONE]\n\n', "não retornou áudio"),
            ('data: {"error":{"code":402,"message":"insufficient credits"}}\n\n', "Saldo"),
            ('data: {"choices":[{"delta":{"audio":{"data":"$"}}}]}\n\n', "inválido"),
        ]:
            with self.subTest(erro=erro), self.assertRaisesRegex(ValueError, erro):
                audio_conversa(BytesIO(fluxo.encode()))
