"""Testes de integração da API em um banco temporário e isolado."""
import json
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path

from app import ESTANTES, servidor


class BibliotecaTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / "teste.sqlite3"
        self.start()
        self.addCleanup(self.stop)
        self.ficha = {
            "estante": "literatura-nacional", "titulo": "Água viva", "autor": "Clarice Lispector",
            "ano": "1998", "original": 1973, "editora": "Rocco", "cidade": "Rio de Janeiro",
            "cor": "azul", "notas": "Uma anotação.\nOutra linha.", "favorito": True,
        }

    def start(self, exemplos=True):
        self.server = servidor("127.0.0.1", 0, self.db, exemplos)
        self.thread = threading.Thread(target=self.server.serve_forever, args=(.05,), daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, data=None, status=200, **headers):
        con = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            con.request(method, path, body=json.dumps(data) if data is not None else None,
                        headers={"Content-Type": "application/json", "X-Ex-Libris": "1", **headers})
            response = con.getresponse()
            raw = response.read()
            self.assertEqual(response.status, status, raw[:400])
            return json.loads(raw) if raw and "application/json" in response.headers["Content-Type"] else raw
        finally:
            con.close()

    def test_estantes(self):
        self.assertIn(b"Ex Libris", self.request("GET", "/"))
        self.assertIn(b"function home()", self.request("GET", "/estante.js"))
        acervo = self.request("GET", "/api/acervo")
        self.assertEqual(list(ESTANTES), list(acervo["estantes"]))
        self.assertEqual(len(ESTANTES), 12)
        self.assertEqual(set(ESTANTES), {b["estante"] for b in acervo["livros"]})

    def test_cadastro_edicao_exclusao_persistencia(self):
        self.request("DELETE", "/api/exemplos")
        livro = self.request("POST", "/api/livros", self.ficha, 201)
        self.assertFalse(livro["exemplo"])
        self.assertEqual(livro["ano"], 1998)
        self.assertTrue(livro["favorito"])
        path = f"/api/livros/{livro['id']}"
        edicao = self.request("PUT", path, {**livro, "titulo": "Água viva (edição de bolso)", "estante":"humanidades"})
        self.assertEqual(edicao["estante"], "humanidades")
        self.stop()
        self.start()
        self.assertEqual(self.request("GET", "/api/acervo")["livros"], [edicao])
        self.request("DELETE", path)
        self.request("DELETE", path, status=404)
        self.assertEqual(self.request("GET", "/api/acervo")["livros"], [])
        self.stop()
        self.start()
        self.assertEqual(self.request("GET", "/api/acervo")["livros"], [])

    def test_remover_exemplos_preserva_alterados_e_cadastros(self):
        exemplo = self.request("GET", "/api/acervo")["livros"][0]
        salvo = self.request("PUT", "/api/livros/" + str(exemplo["id"]), {**exemplo, "favorito": True})
        novo = self.request("POST", "/api/livros", self.ficha, 201)
        self.request("DELETE", "/api/exemplos")
        self.assertEqual(self.request("GET", "/api/acervo")["livros"], [salvo, novo])

    def test_validacao(self):
        for invalido in ({"titulo": "   "}, {"autor": ""}, {"estante": "outra"}, {"cor": "ouro"},
                         {"ano": 0}, {"ano": "abc"}, {"original": 12345}, {"notas": "a"*5001}):
            self.request("POST", "/api/livros", {**self.ficha, **invalido}, 400)
        self.request("POST", "/api/livros", self.ficha, 403, **{"Sec-Fetch-Site":"cross-site"})
        self.request("DELETE", "/api/exemplos", status=403, **{"X-Ex-Libris":"0"})
        self.request("GET", "/../app.py", status=404)
        self.request("GET", "/biblioteca.sqlite3", status=404)

    def test_banco_sem_exemplos(self):
        self.stop()
        self.db = self.db.with_name("vazio.sqlite3")
        self.start(exemplos=False)
        self.assertEqual(self.request("GET", "/api/acervo")["livros"], [])


if __name__ == "__main__":
    unittest.main()
